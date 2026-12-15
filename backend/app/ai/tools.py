"""The assistant's tools — the only things the model can do.

Read tools run straight away and return data from the database. Write tools
never write: they validate the request with the same schemas as the manual
forms, look up real prices and stock, and return a *proposal* that the user
must confirm with a tap (docs/03-ai-assistant.md §3–4). `execute_action` runs
a confirmed proposal through the ordinary services, so every rule that holds
for the buttons holds for the assistant.

`business_id` and the user are never tool arguments: they come from the
signed-in session (ToolContext), so the model can't reach another business.
"""

import json
import uuid
from dataclasses import dataclass
import datetime as dt
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.numbers import parse_number
from app.core import bs_calendar
from app.core.security import AuthenticatedUser
from app.schemas.bookkeeping import (
    ExpenseCategory,
    IncomeCategory,
    PartyName,
    TransactionCreate,
)
from app.schemas.credit import CreditEntryCreate, CustomerIn
from app.schemas.identity import Role
from app.schemas.inventory import (
    Money,
    Note,
    PositiveQuantity,
    ProductCreate,
    ProductName,
    ProductOut,
    Quantity,
    StockChange,
    Unit,
)
from app.services import bookkeeping, credit, inventory

PaymentMethod = Literal["cash", "qr_wallet", "bank", "other"]
# A sale can also be on credit (udhaaro): the customer pays later.
SalePayment = Literal["cash", "qr_wallet", "bank", "other", "credit"]

ZERO = Decimal(0)


def _number(value: object) -> object:
    """Accept "५", "पाँच", "1,250" as well as plain numbers."""
    parsed = parse_number(value)
    return parsed if parsed is not None else value


Num = BeforeValidator(_number)
Day = Literal["today", "yesterday"]


@dataclass
class ToolContext:
    db: AsyncSession
    user: AuthenticatedUser
    business_id: uuid.UUID
    role: Role


class ToolFailure(Exception):
    """A tool couldn't do what was asked; the model gets the reason and asks the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Proposal:
    tool_name: str
    validated_args: dict[str, Any]
    preview: dict[str, Any]


# ── argument models (validated before anything happens) ─────────────


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FindProductsArgs(_Args):
    query: Annotated[str, Field(min_length=1, max_length=60)]


class NoArgs(_Args):
    pass


class SummaryArgs(_Args):
    period: Literal["today", "yesterday", "this_month", "last_month", "date"] = "today"
    date: dt.date | None = None


class RecentArgs(_Args):
    type: Literal["sale", "purchase", "income", "expense"] | None = None
    limit: Annotated[int, Num, Field(ge=1, le=10)] = 5


class _Line(_Args):
    """A listed product (`product_id`) or an item not in the product list
    (`name` + `unit`, recorded without stock). The price is per unit or, as
    people usually say it ("5 kg for 1000"), the line's total."""

    product_id: uuid.UUID | None = None
    name: ProductName | None = None
    unit: Unit | None = None
    quantity: Annotated[PositiveQuantity, Num]
    line_total: Annotated[Money | None, Num] = None

    @model_validator(mode="after")
    def _product_or_name(self) -> "_Line":
        if (self.product_id is None) == (self.name is None):
            raise ValueError("give either product_id (a listed product) or name and unit (an unlisted item)")
        if self.product_id is not None and self.unit is not None:
            raise ValueError("a listed product takes its unit from the product list")
        if self.name is not None and self.unit is None:
            raise ValueError("an unlisted item needs a unit")
        return self


class SaleLine(_Line):
    unit_price: Annotated[Money | None, Num] = None


class PurchaseLine(_Line):
    unit_cost: Annotated[Money | None, Num] = None


class RecordSaleArgs(_Args):
    items: Annotated[list[SaleLine], Field(min_length=1, max_length=20)]
    payment_method: SalePayment = "cash"
    customer_id: uuid.UUID | None = None
    customer_name: PartyName | None = None
    discount: Annotated[Money | None, Num] = None
    day: Day = "today"


class RecordPurchaseArgs(_Args):
    items: Annotated[list[PurchaseLine], Field(min_length=1, max_length=20)]
    payment_method: PaymentMethod = "cash"
    supplier_name: PartyName | None = None
    day: Day = "today"


class RecordExpenseArgs(_Args):
    amount: Annotated[Money, Num, Field(gt=0)]
    category: ExpenseCategory = "other"
    note: Note | None = None
    payment_method: PaymentMethod = "cash"
    day: Day = "today"


class RecordIncomeArgs(_Args):
    amount: Annotated[Money, Num, Field(gt=0)]
    category: IncomeCategory = "other"
    note: Note | None = None
    payment_method: PaymentMethod = "cash"
    day: Day = "today"


class FindCustomersArgs(_Args):
    query: Annotated[str, Field(max_length=60)] = ""


class CreditGivenArgs(_Args):
    customer_id: uuid.UUID | None = None
    customer_name: PartyName | None = None
    amount: Annotated[Money, Num, Field(gt=0)]
    note: Note | None = None
    day: Day = "today"


class CreditPaymentArgs(_Args):
    customer_id: uuid.UUID | None = None
    customer_name: PartyName | None = None
    amount: Annotated[Money, Num, Field(gt=0)]
    payment_method: PaymentMethod = "cash"
    day: Day = "today"


class AdjustStockArgs(_Args):
    product_id: uuid.UUID
    change: Literal["in", "out"]
    quantity: Annotated[Quantity, Num, Field(gt=0)]
    reason: Literal["purchase", "return", "opening", "damage", "adjustment"] | None = None
    note: Note | None = None


class AddProductArgs(_Args):
    name: ProductName
    name_ne: ProductName | None = None
    unit: Unit = "pcs"
    selling_price: Annotated[Money | None, Num] = None
    purchase_price: Annotated[Money | None, Num] = None
    opening_stock: Annotated[Quantity, Num] = Decimal(0)
    aliases: Annotated[list[Annotated[str, Field(max_length=60)]], Field(max_length=10)] = []


# ── definitions the model sees (plain JSON Schema: every provider accepts it) ──

_DAY = {"type": "string", "enum": ["today", "yesterday"], "description": "When it happened. Default today."}
_PAYMENT = {
    "type": "string",
    "enum": ["cash", "qr_wallet", "bank", "other"],
    "description": "How it was paid. qr_wallet = eSewa/Khalti/Fonepay QR. Default cash.",
}
_SALE_PAYMENT = {
    "type": "string",
    "enum": ["cash", "qr_wallet", "bank", "other", "credit"],
    "description": "How it was paid. qr_wallet = eSewa/Khalti/Fonepay QR. credit = udhaaro (उधारो): the customer "
    "pays later and it is added to what they owe; then the customer is required. Default cash.",
}
_CUSTOMER_ID = {
    "type": "string",
    "description": "customer_id exactly as returned by find_customers.",
}
_CUSTOMER_NAME = {
    "type": "string",
    "description": "Only when find_customers found no such customer: the new customer's name, written the way "
    "the user reads (Devanagari for Nepali names). They are added as a new customer.",
}
_PRODUCT_ID = {
    "type": "string",
    "description": "product_id exactly as returned by find_products. Leave out for an item not in the list.",
}
_ITEM_NAME = {
    "type": "string",
    "description": (
        "Only for an item find_products didn't find: its name, written the way the user reads (Devanagari for "
        "Nepali words: चामल, not chamal). It is recorded without stock."
    ),
}
_ITEM_UNIT = {
    "type": "string",
    "enum": ["pcs", "kg", "g", "ltr", "ml", "packet", "box", "plate", "service"],
    "description": "Only with name: the unit the quantity is in.",
}
_LINE_TOTAL = {
    "type": "number",
    "description": "The total for this line when the user said one amount for all of it, e.g. '5 kg for 1000' "
    "→ quantity 5, line_total 1000. Use instead of the per-unit price.",
}

DEFINITIONS: dict[str, dict[str, Any]] = {
    "find_products": {
        "description": (
            "Search this shop's products by name, Nepali name or alias. Returns each match with its product_id, "
            "unit, selling price and stock on hand. Always use this before any product-related answer or "
            "proposal. If nothing matches, try the other script (कोक ↔ coke) or a shorter word."
        ),
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Product name or part of it."}},
            "required": ["query"],
        },
    },
    "list_low_stock": {
        "description": "Products at or below their low-stock level.",
        "parameters": {"type": "object", "properties": {}},
    },
    "get_summary": {
        "description": (
            "Totals for a period: sales, other income, expenses, number of transactions, and for the owner "
            "purchases and profit. Days and months are Nepal time; months are Bikram Sambat months."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["today", "yesterday", "this_month", "last_month", "date"]},
                "date": {"type": "string", "description": "AD date YYYY-MM-DD, only for period=date."},
            },
            "required": ["period"],
        },
    },
    "get_recent_transactions": {
        "description": "The latest recorded transactions, newest first.",
        "parameters": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["sale", "purchase", "income", "expense"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
        },
    },
    "record_sale": {
        "description": (
            "PROPOSE a sale (nothing is saved until the user taps Confirm). Put every item the user sold in "
            "this message into one call. For a listed product leave the price out to use its usual price; "
            "include unit_price or line_total only if the user said a price. Items not in the product list "
            "go in with name + unit + a price."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": _PRODUCT_ID,
                            "name": _ITEM_NAME,
                            "unit": _ITEM_UNIT,
                            "quantity": {"type": "number"},
                            "unit_price": {"type": "number", "description": "Price per unit, if the user said it."},
                            "line_total": _LINE_TOTAL,
                        },
                        "required": ["quantity"],
                    },
                },
                "payment_method": _SALE_PAYMENT,
                "customer_id": _CUSTOMER_ID,
                "customer_name": {
                    "type": "string",
                    "description": "Who bought. For a credit sale use customer_id, or this for a new customer.",
                },
                "discount": {"type": "number", "description": "Rupees off the whole sale, if the user said so."},
                "day": _DAY,
            },
            "required": ["items"],
        },
    },
    "record_purchase": {
        "description": (
            "PROPOSE a stock purchase from a supplier (adds stock and records money out). Needs the cost: per "
            "unit (unit_cost) or for the whole line (line_total). Put every item bought into one call."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": _PRODUCT_ID,
                            "name": _ITEM_NAME,
                            "unit": _ITEM_UNIT,
                            "quantity": {"type": "number"},
                            "unit_cost": {"type": "number", "description": "Price paid per unit."},
                            "line_total": _LINE_TOTAL,
                        },
                        "required": ["quantity"],
                    },
                },
                "payment_method": _PAYMENT,
                "supplier_name": {"type": "string"},
                "day": _DAY,
            },
            "required": ["items"],
        },
    },
    "record_expense": {
        "description": "PROPOSE one expense (money spent that isn't stock). For several expenses, call it once for each.",
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "number"},
                "category": {
                    "type": "string",
                    "enum": ["rent", "salary", "transport", "utilities", "supplies", "repairs", "marketing", "other"],
                },
                "note": {"type": "string"},
                "payment_method": _PAYMENT,
                "day": _DAY,
            },
            "required": ["amount", "category"],
        },
    },
    "record_income": {
        "description": "PROPOSE other income that isn't a product sale (service fee, commission, interest).",
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "number"},
                "category": {"type": "string", "enum": ["service", "commission", "interest", "other"]},
                "note": {"type": "string"},
                "payment_method": _PAYMENT,
                "day": _DAY,
            },
            "required": ["amount", "category"],
        },
    },
    "find_customers": {
        "description": (
            "Search the shop's credit customers (उधारो / बाँकी) by name or phone. Returns each one's customer_id, "
            "name and balance (what they owe now; negative = paid in advance), and the total all customers owe. "
            "With an empty query: the customers who owe the most. Use before any credit record and to answer "
            "how much someone owes. If nothing matches, try the other script (Ram ↔ राम) or part of the name."
        ),
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Name or phone, or empty for top owing."}},
        },
    },
    "record_credit_given": {
        "description": (
            "PROPOSE credit given to a customer (udhaaro diye): an amount they now owe, with what it was for in "
            "note (the goods, e.g. 'चामल ५ केजी, तेल १ लिटर'). Use this when the user gives one amount. When "
            "they list items with quantities from the product list, use record_sale with payment_method credit "
            "instead, so stock goes down too."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": _CUSTOMER_ID,
                "customer_name": _CUSTOMER_NAME,
                "amount": {"type": "number"},
                "note": {"type": "string", "description": "What was taken on credit, in the user's words."},
                "day": _DAY,
            },
            "required": ["amount"],
        },
    },
    "record_credit_payment": {
        "description": (
            "PROPOSE money a customer paid back towards what they owe (baaki tiryo). Can't be more than they owe."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": _CUSTOMER_ID,
                "customer_name": {"type": "string", "description": "Only if you have no customer_id."},
                "amount": {"type": "number"},
                "payment_method": _PAYMENT,
                "day": _DAY,
            },
            "required": ["amount"],
        },
    },
    "adjust_stock": {
        "description": (
            "PROPOSE a stock correction with no money involved: stock found/returned/opening (in) or damaged/"
            "lost (out). For stock that was bought, use record_purchase instead."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": _PRODUCT_ID,
                "change": {"type": "string", "enum": ["in", "out"]},
                "quantity": {"type": "number"},
                "reason": {"type": "string", "enum": ["return", "opening", "damage", "adjustment"]},
                "note": {"type": "string"},
            },
            "required": ["product_id", "change", "quantity"],
        },
    },
    "add_product": {
        "description": "PROPOSE adding one new product to the shop's list. For several products, call it once for each.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name in English/Roman letters, e.g. 'Basmati Rice'."},
                "name_ne": {"type": "string", "description": "Name in Nepali (Devanagari), if known."},
                "unit": {"type": "string", "enum": ["pcs", "kg", "g", "ltr", "ml", "packet", "box", "plate", "service"]},
                "selling_price": {"type": "number"},
                "purchase_price": {"type": "number"},
                "opening_stock": {"type": "number"},
                "aliases": {"type": "array", "items": {"type": "string"}, "description": "Other names people use."},
            },
            "required": ["name", "unit"],
        },
    },
}

READ_TOOLS = ("find_products", "list_low_stock", "get_summary", "get_recent_transactions", "find_customers")
CREDIT_TOOLS = ("record_credit_given", "record_credit_payment")
WRITE_TOOLS = (
    "record_sale",
    "record_purchase",
    "record_expense",
    "record_income",
    "adjust_stock",
    "add_product",
    *CREDIT_TOOLS,
)
# Q18: staff can record sales, expenses and customer credit through the
# assistant (as on the screens); the rest is owner-only.
STAFF_TOOLS = (*READ_TOOLS, "record_sale", "record_expense", *CREDIT_TOOLS)

ARGS: dict[str, type[_Args]] = {
    "find_products": FindProductsArgs,
    "list_low_stock": NoArgs,
    "get_summary": SummaryArgs,
    "get_recent_transactions": RecentArgs,
    "record_sale": RecordSaleArgs,
    "record_purchase": RecordPurchaseArgs,
    "record_expense": RecordExpenseArgs,
    "record_income": RecordIncomeArgs,
    "adjust_stock": AdjustStockArgs,
    "add_product": AddProductArgs,
    "find_customers": FindCustomersArgs,
    "record_credit_given": CreditGivenArgs,
    "record_credit_payment": CreditPaymentArgs,
}


def tool_names(role: Role) -> tuple[str, ...]:
    return (*READ_TOOLS, *WRITE_TOOLS) if role == "owner" else STAFF_TOOLS


def definitions(role: Role) -> list[dict[str, Any]]:
    return [{"type": "function", "function": {"name": name, **DEFINITIONS[name]}} for name in tool_names(role)]


def parse_args(name: str, role: Role, raw: str) -> _Args:
    if name not in tool_names(role):
        raise ToolFailure("not_allowed", f"'{name}' isn't available to this user.")
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        raise ToolFailure("invalid_arguments", "The arguments weren't valid JSON.") from None
    if not isinstance(data, dict):
        raise ToolFailure("invalid_arguments", "Arguments must be an object.")
    # Some models send optional fields as null; treat that as "not given".
    data = {key: value for key, value in data.items() if value is not None}
    try:
        return ARGS[name].model_validate(data)
    except ValidationError as exc:
        raise ToolFailure("invalid_arguments", _validation_message(exc)) from None


def _validation_message(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:5]:
        where = ".".join(str(p) for p in error["loc"]) or "arguments"
        parts.append(f"{where}: {error['msg']}")
    return "; ".join(parts)


def _http_failure(exc: HTTPException) -> ToolFailure:
    detail = exc.detail
    if isinstance(detail, dict):
        return ToolFailure(str(detail.get("code", "error")), str(detail.get("message", "")))
    return ToolFailure("error", str(detail))


# ── read tools ───────────────────────────────────────────────────────


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _qty(value: Decimal) -> str:
    return format(value.normalize(), "f")


def product_view(product: ProductOut) -> dict[str, Any]:
    return {
        "product_id": str(product.id),
        "name": product.name,
        "name_ne": product.name_ne,
        "unit": product.unit,
        "selling_price": _money(product.selling_price),
        "quantity_on_hand": _qty(product.quantity_on_hand) if product.track_stock else None,
        "low_stock": product.is_low_stock if product.track_stock else False,
    }


async def _find(ctx: ToolContext, query: str) -> list[ProductOut]:
    found = await inventory.list_products(ctx.db, ctx.user, ctx.business_id, q=query)
    if not found:
        # "coke 500ml" → try each word ("coke", "500ml").
        seen: dict[uuid.UUID, ProductOut] = {}
        for word in query.split():
            if len(word) >= 3:
                for product in await inventory.list_products(ctx.db, ctx.user, ctx.business_id, q=word):
                    seen.setdefault(product.id, product)
        found = list(seen.values())
    return found


async def find_products(ctx: ToolContext, args: FindProductsArgs) -> dict[str, Any]:
    found = await _find(ctx, args.query)
    return {"match_count": len(found), "products": [product_view(p) for p in found[:8]]}


async def list_low_stock(ctx: ToolContext, args: NoArgs) -> dict[str, Any]:
    found = await inventory.list_products(ctx.db, ctx.user, ctx.business_id, low_stock=True)
    return {"low_stock_count": len(found), "products": [product_view(p) for p in found[:15]]}


async def get_summary(ctx: ToolContext, args: SummaryArgs) -> dict[str, Any]:
    today = bookkeeping.nepal_today()
    try:
        if args.period in ("today", "yesterday", "date"):
            if args.period == "date" and args.date is None:
                raise ToolFailure("invalid_arguments", "period=date needs a date (YYYY-MM-DD).")
            day = today if args.period == "today" else today - timedelta(days=1) if args.period == "yesterday" else args.date
            result = await bookkeeping.summary(ctx.db, ctx.user, ctx.business_id, period="day", day=day)
        else:
            current = bs_calendar.to_bs(today)
            year, month = current.year, current.month
            if args.period == "last_month":
                year, month = (year, month - 1) if month > 1 else (year - 1, 12)
            result = await bookkeeping.summary(
                ctx.db, ctx.user, ctx.business_id, period="month", bs_year=year, bs_month=month
            )
    except HTTPException as exc:
        raise _http_failure(exc) from None
    data = result.model_dump(mode="json", exclude={"days"})
    # Staff don't see cost or profit (D12): leave those keys out rather than null.
    return {key: value for key, value in data.items() if value is not None}


async def get_recent_transactions(ctx: ToolContext, args: RecentArgs) -> dict[str, Any]:
    page = await bookkeeping.list_transactions(
        ctx.db, ctx.user, ctx.business_id, type_filter=args.type, status_filter="posted", limit=args.limit
    )
    return {
        "transactions": [
            {
                "id": str(t.id),
                "type": t.type,
                "date_bs": t.occurred_bs,
                "total_amount": _money(t.total_amount),
                "description": t.description,
                "category": t.category,
                "party_name": t.party_name,
                "payment_method": t.payment_method,
            }
            for t in page.items
        ]
    }


async def find_customers(ctx: ToolContext, args: FindCustomersArgs) -> dict[str, Any]:
    found = await credit.list_customers(ctx.db, ctx.user, ctx.business_id, search=args.query or None)
    return {
        "match_count": len(found.items),
        "total_receivable": _money(found.total_receivable),
        "customers": [
            {"customer_id": str(c.id), "name": c.name, "phone": c.phone, "balance": _money(c.balance)}
            for c in found.items[:8]
        ],
    }


READERS = {
    "find_customers": find_customers,
    "find_products": find_products,
    "list_low_stock": list_low_stock,
    "get_summary": get_summary,
    "get_recent_transactions": get_recent_transactions,
}


# ── write tools: build a proposal, never write ───────────────────────


async def _product(ctx: ToolContext, product_id: uuid.UUID) -> ProductOut:
    try:
        product = await inventory.get_product(ctx.db, ctx.user, ctx.business_id, product_id)
    except HTTPException:
        raise ToolFailure(
            "product_not_found", "No product with that product_id here; call find_products first."
        ) from None
    if not product.is_active:
        raise ToolFailure("product_inactive", f"'{product.name}' is deactivated.")
    return product


def _validated(model: type[BaseModel], data: dict[str, Any]) -> BaseModel:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ToolFailure("invalid_arguments", _validation_message(exc)) from None


CENT = Decimal("0.01")


def _price_from_total(line_total: Decimal, quantity: Decimal) -> tuple[Decimal, Decimal]:
    """Per-unit price for "5 kg for 1000". Totals are rounded to paisa, so when
    the division isn't exact (7 for 1500) the price is rounded up and the
    extra paisa is returned, to be taken off as a discount."""
    price = (line_total / quantity).quantize(CENT, rounding="ROUND_CEILING")
    return price, (price * quantity).quantize(CENT) - line_total


async def _line_view(
    ctx: ToolContext, line: _Line, stated_price: Decimal | None, kind: Literal["sale", "purchase"]
) -> tuple[dict[str, Any], dict[str, Any], Decimal]:
    """(item for the transaction, line for the preview, extra paisa from rounding)."""
    extra = ZERO
    if line.line_total is not None:
        if stated_price is not None:
            raise ToolFailure("invalid_arguments", "Give either a per-unit price or line_total, not both.")
        stated_price, extra = _price_from_total(line.line_total, line.quantity)
        if extra and kind == "purchase":
            raise ToolFailure(
                "price_not_exact",
                f"{line.line_total} for {_qty(line.quantity)} isn't an exact price per unit; ask the cost per unit.",
            )
    if line.product_id is None:
        if stated_price is None:
            raise ToolFailure("price_required", f"Ask the user the price of '{line.name}'.")
        item = {"name": line.name, "unit": line.unit, "quantity": str(line.quantity), "unit_price": str(stated_price)}
        shown = {
            "product_id": None,
            "name": line.name,
            "name_ne": None,
            "unit": line.unit,
            "unlisted": True,
            "usual_price": None,
            "on_hand": None,
            "short_of_stock": False,
        }
        price = stated_price
    else:
        product = await _product(ctx, line.product_id)
        usual = product.selling_price if kind == "sale" else product.purchase_price
        price = stated_price if stated_price is not None else usual
        if price is None:
            word = "selling price" if kind == "sale" else "purchase cost"
            raise ToolFailure("price_required", f"'{product.name}' has no {word}; ask the user the price.")
        item = {"product_id": str(product.id), "quantity": str(line.quantity), "unit_price": str(price)}
        shown = {
            "product_id": str(product.id),
            "name": product.name,
            "name_ne": product.name_ne,
            "unit": product.unit,
            "unlisted": False,
            # Shown when the user named a price different from the usual one —
            # a mis-heard number is easy to spot.
            "usual_price": _money(product.selling_price) if kind == "sale" and price != product.selling_price else None,
            "on_hand": _qty(product.quantity_on_hand) if product.track_stock else None,
            "short_of_stock": kind == "sale" and product.track_stock and product.quantity_on_hand < line.quantity,
        }
    total = (price * line.quantity).quantize(CENT)
    shown |= {"quantity": _qty(line.quantity), "unit_price": _money(price), "line_total": _money(total)}
    return item, shown, extra


async def propose_sale(ctx: ToolContext, args: RecordSaleArgs) -> Proposal:
    items, lines = [], []
    subtotal = rounding = ZERO
    for line in args.items:
        item, shown, extra = await _line_view(ctx, line, line.unit_price, "sale")
        items.append(item)
        lines.append(shown)
        subtotal += Decimal(shown["line_total"])
        rounding += extra
    discount = (args.discount or ZERO) + rounding
    if discount > subtotal:
        raise ToolFailure("invalid_arguments", "The discount is more than the sale total.")
    customer = None
    if args.payment_method == "credit":
        customer = await _resolve_customer(ctx, args.customer_id, args.customer_name, allow_new=True)
        if subtotal - discount <= 0:
            raise ToolFailure("invalid_arguments", "A credit sale needs a total above zero.")
    elif args.customer_id is not None:
        raise ToolFailure("invalid_arguments", "customer_id is only for a credit sale (payment_method credit).")
    data: dict[str, Any] = {
        "type": "sale",
        "items": items,
        "payment_method": args.payment_method,
        "party_name": customer["name"] if customer else args.customer_name,
        "discount": str(discount) if discount else None,
    }
    # A new customer has no id until confirmed: check the rest with a stand-in.
    _validated(TransactionCreate, data | ({"customer_id": str(uuid.uuid4())} if customer else {}))
    stored = dict(data)
    if customer:
        stored |= {"customer_id": customer["customer_id"], "new_customer_name": customer["new_name"]}
    return Proposal(
        "record_sale",
        {**stored, "day": args.day},
        {
            "kind": "sale",
            "lines": lines,
            "subtotal": _money(subtotal),
            "discount": _money(discount),
            "total": _money(subtotal - discount),
            "payment_method": args.payment_method,
            "party_name": data["party_name"],
            "customer": _customer_preview(customer, subtotal - discount) if customer else None,
            "day": args.day,
        },
    )


async def propose_purchase(ctx: ToolContext, args: RecordPurchaseArgs) -> Proposal:
    items, lines = [], []
    subtotal = ZERO
    for line in args.items:
        if line.unit_cost is None and line.line_total is None:
            raise ToolFailure("price_required", "A purchase needs what was paid: ask the cost.")
        item, shown, _ = await _line_view(ctx, line, line.unit_cost, "purchase")
        items.append(item)
        lines.append(shown)
        subtotal += Decimal(shown["line_total"])
    data = {
        "type": "purchase",
        "items": items,
        "payment_method": args.payment_method,
        "party_name": args.supplier_name,
    }
    _validated(TransactionCreate, data)
    return Proposal(
        "record_purchase",
        {**data, "day": args.day},
        {
            "kind": "purchase",
            "lines": lines,
            "subtotal": _money(subtotal),
            "discount": "0.00",
            "total": _money(subtotal),
            "payment_method": args.payment_method,
            "party_name": args.supplier_name,
            "day": args.day,
        },
    )


async def _propose_money(
    ctx: ToolContext, name: str, kind: Literal["expense", "income"], args: RecordExpenseArgs | RecordIncomeArgs
) -> Proposal:
    data = {
        "type": kind,
        "amount": str(args.amount),
        "category": args.category,
        "note": args.note,
        "payment_method": args.payment_method,
    }
    _validated(TransactionCreate, data)
    return Proposal(
        name,
        {**data, "day": args.day},
        {
            "kind": kind,
            "amount": _money(args.amount),
            "total": _money(args.amount),
            "category": args.category,
            "note": args.note,
            "payment_method": args.payment_method,
            "day": args.day,
        },
    )


async def propose_expense(ctx: ToolContext, args: RecordExpenseArgs) -> Proposal:
    return await _propose_money(ctx, "record_expense", "expense", args)


async def propose_income(ctx: ToolContext, args: RecordIncomeArgs) -> Proposal:
    return await _propose_money(ctx, "record_income", "income", args)


async def propose_stock(ctx: ToolContext, args: AdjustStockArgs) -> Proposal:
    product = await _product(ctx, args.product_id)
    if not product.track_stock:
        raise ToolFailure("stock_not_tracked", f"Stock isn't tracked for '{product.name}'.")
    reason = args.reason or ("adjustment" if args.change == "out" else "return")
    if reason == "purchase":
        raise ToolFailure("use_record_purchase", "For stock that was bought, use record_purchase with the cost.")
    change = _validated(
        StockChange, {"action": args.change, "quantity": str(args.quantity), "reason": reason, "note": args.note}
    )
    after = product.quantity_on_hand + (args.quantity if args.change == "in" else -args.quantity)
    return Proposal(
        "adjust_stock",
        {"product_id": str(product.id), **change.model_dump(mode="json")},
        {
            "kind": "stock",
            "product_id": str(product.id),
            "name": product.name,
            "name_ne": product.name_ne,
            "unit": product.unit,
            "change": args.change,
            "quantity": _qty(args.quantity),
            "reason": reason,
            "note": args.note,
            "on_hand_before": _qty(product.quantity_on_hand),
            "on_hand_after": _qty(after),
        },
    )


async def propose_product(ctx: ToolContext, args: AddProductArgs) -> Proposal:
    data = _validated(
        ProductCreate,
        {
            "name": args.name,
            "name_ne": args.name_ne,
            "unit": args.unit,
            "selling_price": args.selling_price,
            "purchase_price": args.purchase_price,
            "opening_stock": args.opening_stock,
            "aliases": args.aliases,
            "track_stock": args.unit != "service",
        },
    )
    existing = await inventory.list_products(ctx.db, ctx.user, ctx.business_id, q=args.name)
    if any(p.name.casefold() == args.name.casefold() for p in existing):
        raise ToolFailure("duplicate_name", f"A product named '{args.name}' already exists.")
    return Proposal(
        "add_product",
        data.model_dump(mode="json"),
        {
            "kind": "product",
            "name": args.name,
            "name_ne": args.name_ne,
            "unit": args.unit,
            "selling_price": _money(args.selling_price),
            "purchase_price": _money(args.purchase_price),
            "opening_stock": _qty(args.opening_stock),
        },
    )


async def _resolve_customer(
    ctx: ToolContext, customer_id: uuid.UUID | None, customer_name: str | None, *, allow_new: bool
) -> dict[str, Any]:
    """An existing customer by id or name, or (allow_new) a new one to be
    added on confirm. Several possible matches → ask the user which."""
    if customer_id is not None:
        try:
            found = await credit.get_customer(ctx.db, ctx.user, ctx.business_id, customer_id)
        except HTTPException:
            raise ToolFailure(
                "customer_not_found", "No customer with that customer_id here; call find_customers first."
            ) from None
        return {"customer_id": str(found.id), "name": found.name, "new_name": None, "balance": found.balance}
    if not customer_name:
        raise ToolFailure("customer_required", "Credit needs the customer: ask the user who it is for.")
    matches = (await credit.list_customers(ctx.db, ctx.user, ctx.business_id, search=customer_name)).items
    exact = [c for c in matches if c.name.casefold() == customer_name.casefold()]
    match = exact[0] if exact else matches[0] if len(matches) == 1 else None
    if match is not None:
        return {"customer_id": str(match.id), "name": match.name, "new_name": None, "balance": match.balance}
    if matches:
        names = ", ".join(c.name for c in matches[:6])
        raise ToolFailure("several_customers", f"Several customers match '{customer_name}': {names}. Ask which one.")
    if not allow_new:
        raise ToolFailure(
            "customer_not_found",
            f"No customer named '{customer_name}'. Try find_customers with the other script, or ask the user.",
        )
    return {"customer_id": None, "name": customer_name, "new_name": customer_name, "balance": ZERO}


def _customer_preview(customer: dict[str, Any], change: Decimal) -> dict[str, Any]:
    """`change`: + for credit given, − for a payment."""
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "new": customer["new_name"] is not None,
        "balance_before": _money(customer["balance"]),
        "balance_after": _money(customer["balance"] + change),
    }


async def propose_credit_given(ctx: ToolContext, args: CreditGivenArgs) -> Proposal:
    customer = await _resolve_customer(ctx, args.customer_id, args.customer_name, allow_new=True)
    entry = _validated(CreditEntryCreate, {"kind": "given", "amount": str(args.amount), "note": args.note})
    return Proposal(
        "record_credit_given",
        {
            "customer_id": customer["customer_id"],
            "new_customer_name": customer["new_name"],
            **entry.model_dump(mode="json", exclude={"occurred_at"}),
            "day": args.day,
        },
        {
            "kind": "credit_given",
            "customer": _customer_preview(customer, args.amount),
            "amount": _money(args.amount),
            "note": args.note,
            "day": args.day,
        },
    )


async def propose_credit_payment(ctx: ToolContext, args: CreditPaymentArgs) -> Proposal:
    customer = await _resolve_customer(ctx, args.customer_id, args.customer_name, allow_new=False)
    owed = customer["balance"]
    if owed <= 0:
        raise ToolFailure("nothing_owed", f"{customer['name']} doesn't owe anything now.")
    if args.amount > owed:
        raise ToolFailure(
            "exceeds_balance", f"{customer['name']} owes only {_money(owed)}; ask the user to check the amount."
        )
    entry = _validated(
        CreditEntryCreate,
        {"kind": "received", "amount": str(args.amount), "payment_method": args.payment_method},
    )
    return Proposal(
        "record_credit_payment",
        {
            "customer_id": customer["customer_id"],
            "new_customer_name": None,
            **entry.model_dump(mode="json", exclude={"occurred_at"}),
            "day": args.day,
        },
        {
            "kind": "credit_payment",
            "customer": _customer_preview(customer, -args.amount),
            "amount": _money(args.amount),
            "payment_method": args.payment_method,
            "day": args.day,
        },
    )


PROPOSERS = {
    "record_credit_given": propose_credit_given,
    "record_credit_payment": propose_credit_payment,
    "record_sale": propose_sale,
    "record_purchase": propose_purchase,
    "record_expense": propose_expense,
    "record_income": propose_income,
    "adjust_stock": propose_stock,
    "add_product": propose_product,
}


# ── executing a confirmed proposal ───────────────────────────────────


def _occurred_at(day: str) -> datetime | None:
    if day != "yesterday":
        return None  # now
    yesterday = bookkeeping.nepal_today() - timedelta(days=1)
    return datetime.combine(yesterday, time(12), bs_calendar.NEPAL_TZ)


async def _customer_for(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, args: dict[str, Any]
) -> uuid.UUID:
    """The proposal's customer; a new one is added now (unless someone added
    the same name in the meantime)."""
    if args.get("customer_id"):
        return uuid.UUID(args["customer_id"])
    name = args["new_customer_name"]
    for existing in (await credit.list_customers(db, user, business_id, search=name)).items:
        if existing.name.casefold() == name.casefold():
            return existing.id
    return (await credit.create_customer(db, user, business_id, CustomerIn(name=name))).id


async def execute_action(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    action_id: uuid.UUID,
    tool_name: str,
    args: dict[str, Any],
) -> tuple[Literal["transaction", "product", "customer"], uuid.UUID]:
    """Run a confirmed proposal through the normal services (which re-check
    roles, prices, stock and every other rule against current data)."""
    via = "assistant_text"
    if tool_name in ("record_sale", "record_purchase", "record_expense", "record_income"):
        payload = {key: value for key, value in args.items() if key not in ("day", "new_customer_name")}
        if payload.get("payment_method") == "credit":
            payload["customer_id"] = str(await _customer_for(db, user, business_id, args))
        data = TransactionCreate.model_validate({**payload, "occurred_at": _occurred_at(args.get("day", "today"))})
        # The action id is the idempotency key: a repeated confirm can't record twice.
        created = await bookkeeping.create_transaction(db, user, business_id, data, action_id, via)
        return "transaction", created.id
    if tool_name in CREDIT_TOOLS:
        customer_id = await _customer_for(db, user, business_id, args)
        entry = CreditEntryCreate.model_validate(
            {
                "kind": args["kind"],
                "amount": args["amount"],
                "payment_method": args.get("payment_method"),
                "note": args.get("note"),
                "occurred_at": _occurred_at(args.get("day", "today")),
            }
        )
        await credit.record_entry(db, user, business_id, customer_id, entry, action_id, via)
        return "customer", customer_id
    if tool_name == "adjust_stock":
        payload = dict(args)
        product_id = uuid.UUID(payload.pop("product_id"))
        product = await inventory.change_stock(
            db, user, business_id, product_id, StockChange.model_validate(payload), via
        )
        return "product", product.id
    if tool_name == "add_product":
        product = await inventory.create_product(db, user, business_id, ProductCreate.model_validate(args), via)
        return "product", product.id
    raise ValueError(f"unknown tool {tool_name}")
