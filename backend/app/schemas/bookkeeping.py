"""Request/response schemas for sales, purchases, income and expenses.

Mirrors migrations 0004–0005. Money stays Decimal end to end and serialises as a
string — never a float. The client never sends totals: line totals and the
transaction total are computed by the database.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator, model_validator

from app.core import bs_calendar
from app.schemas.identity import Address, PanNumber, Phone, _Input
from app.schemas.inventory import CreatedVia, DecimalStr, Money, Note, PositiveQuantity, ProductName, Unit

TransactionType = Literal["sale", "purchase", "income", "expense"]
TransactionStatus = Literal["posted", "voided"]
# credit = sold on udhaaro: the customer pays later (sales only, migration 0009).
PaymentMethod = Literal["cash", "qr_wallet", "bank", "other", "credit"]
ExpenseCategory = Literal["rent", "salary", "transport", "utilities", "supplies", "repairs", "marketing", "other"]
IncomeCategory = Literal["service", "commission", "interest", "other"]

EXPENSE_CATEGORIES: tuple[str, ...] = ExpenseCategory.__args__  # type: ignore[attr-defined]
INCOME_CATEGORIES: tuple[str, ...] = IncomeCategory.__args__  # type: ignore[attr-defined]

PartyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
VoidReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
PositiveMoney = Annotated[Money, Field(gt=0)]

# How far ahead of the server clock occurred_at may be (phone clocks drift).
FUTURE_TOLERANCE = timedelta(minutes=10)


class ItemIn(_Input):
    """A product line (`product_id`) or a free-text line (`name` + `unit_price`)."""

    product_id: uuid.UUID | None = None
    name: ProductName | None = None
    unit: Unit | None = None
    quantity: PositiveQuantity
    # Product lines default to the product's selling (sale) or purchase (purchase) price.
    unit_price: Money | None = None

    @model_validator(mode="after")
    def product_or_free_text(self) -> "ItemIn":
        if self.product_id is not None:
            if self.name is not None or self.unit is not None:
                raise ValueError("A product line takes its name and unit from the product")
        elif self.name is None or self.unit_price is None:
            raise ValueError("A line without a product needs a name and a unit_price")
        return self


class BillCustomerIn(_Input):
    """Buyer details for a PAN bill — all optional. Without a name, the
    sale's customer (party_name) is used."""

    customer_name: PartyName | None = None
    customer_pan: PanNumber | None = None
    customer_address: Address | None = None
    customer_phone: Phone | None = None


class TransactionCreate(_Input):
    type: TransactionType
    # sale / purchase
    items: list[ItemIn] | None = Field(default=None, max_length=100)
    # income / expense
    amount: PositiveMoney | None = None
    category: ExpenseCategory | IncomeCategory | None = None
    payment_method: PaymentMethod = "cash"
    party_name: PartyName | None = None
    note: Note | None = None
    # Defaults to now. Back-dating is allowed ("yesterday's sales").
    occurred_at: AwareDatetime | None = None
    # Sale only (Q15): taken off the line totals; never more than they add up to.
    discount: Money | None = None
    # Sale only: also issue a PAN bill for it, in the same step.
    bill: BillCustomerIn | None = None
    # Credit sales only (payment_method = credit): who owes the money.
    customer_id: uuid.UUID | None = None
    # Purchase only: how much was paid now. Omitted = paid in full; less than
    # the total leaves the rest to pay later (see PurchasePaymentIn).
    amount_paid: Money | None = None

    @field_validator("occurred_at")
    @classmethod
    def within_calendar(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value > datetime.now(UTC) + FUTURE_TOLERANCE:
            raise ValueError("occurred_at can't be in the future")
        local_day = value.astimezone(bs_calendar.NEPAL_TZ).date()
        if not bs_calendar.FIRST_AD <= local_day <= bs_calendar.LAST_AD:
            raise ValueError("occurred_at is outside the supported calendar")
        return value

    @model_validator(mode="after")
    def shape_matches_type(self) -> "TransactionCreate":
        if self.payment_method == "credit":
            if self.type != "sale":
                raise ValueError("Only a sale can be on credit")
            if self.customer_id is None:
                raise ValueError("A credit sale needs a customer_id")
        elif self.customer_id is not None:
            raise ValueError("customer_id is only for a credit sale")
        if self.amount_paid is not None and self.type != "purchase":
            raise ValueError("amount_paid is only for a purchase")
        if self.type in ("sale", "purchase"):
            if not self.items:
                raise ValueError(f"A {self.type} needs at least one item")
            if self.amount is not None or self.category is not None:
                raise ValueError(f"A {self.type} takes items, not amount or category")
            if self.type != "sale" and (self.discount or self.bill is not None):
                raise ValueError("Only a sale can have a discount or a bill")
        else:
            if self.items:
                raise ValueError(f"An {self.type} takes amount and category, not items")
            if self.amount is None:
                raise ValueError(f"An {self.type} needs an amount")
            if self.discount or self.bill is not None:
                raise ValueError("Only a sale can have a discount or a bill")
            allowed = EXPENSE_CATEGORIES if self.type == "expense" else INCOME_CATEGORIES
            self.category = self.category or "other"
            if self.category not in allowed:
                raise ValueError(f"category must be one of {', '.join(allowed)}")
        return self


class VoidIn(_Input):
    reason: VoidReason


class TransactionItemOut(BaseModel):
    line_no: int
    product_id: uuid.UUID | None
    product_name: str
    unit: Unit
    quantity: DecimalStr
    unit_price: DecimalStr
    line_total: DecimalStr
    # null for staff (D12).
    unit_cost_at_time: DecimalStr | None


class TransactionOut(BaseModel):
    id: uuid.UUID
    type: TransactionType
    occurred_at: datetime
    # The BS date it happened on, Nepal time — "2083-08-27".
    occurred_bs: str
    # Sales: total = line totals − discount.
    total_amount: DecimalStr
    discount_amount: DecimalStr
    category: str | None
    payment_method: PaymentMethod
    party_name: str | None
    note: str | None
    status: TransactionStatus
    voided_at: datetime | None
    void_reason: str | None
    voided_by_name: str | None
    created_by_name: str | None
    created_via: CreatedVia
    created_at: datetime
    # "Coke × 5, Fanta × 2" for sales/purchases; null for income/expense.
    description: str | None
    item_count: int
    # The sale's valid (not cancelled) PAN bill, if any.
    bill_id: uuid.UUID | None = None
    bill_number: str | None = None
    # Credit sales: the customer who owes it.
    credit_customer_id: uuid.UUID | None = None
    credit_customer_name: str | None = None


class TransactionDetailOut(TransactionOut):
    items: list[TransactionItemOut]
    # Purchases paid in part: what was left unpaid, paid since, and still owed.
    # All null when the purchase was paid in full (and for other types).
    purchase_unpaid: DecimalStr | None = None
    purchase_paid_later: DecimalStr | None = None
    purchase_still_owed: DecimalStr | None = None


class PurchasePaymentIn(_Input):
    """A later payment on a purchase that wasn't fully paid."""

    amount: PositiveMoney
    payment_method: Literal["cash", "qr_wallet", "bank", "other"] = "cash"
    note: Note | None = None


class PayableOut(BaseModel):
    """A purchase with money still to pay."""

    transaction_id: uuid.UUID
    occurred_at: datetime
    occurred_bs: str
    party_name: str | None
    description: str | None
    total_amount: DecimalStr
    unpaid_at_purchase: DecimalStr
    paid_later: DecimalStr
    still_owed: DecimalStr


class PayablesOut(BaseModel):
    total_owed: DecimalStr
    items: list[PayableOut]


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    # Pass as `cursor` to get the next (older) page; null when there's no more.
    next_cursor: str | None


TransactionStatusFilter = Literal["posted", "voided", "all"]


# ── summaries ───────────────────────────────────────────────────────


class DaySummary(BaseModel):
    date: date
    bs_date: str
    sales: DecimalStr
    income: DecimalStr
    expenses: DecimalStr


class Summary(BaseModel):
    """Totals over posted (not voided) transactions in a Nepal-time period.

    Profit is the trading view (D13):
        sales − cost of goods sold + other income − expenses
    Purchases are not an expense here: they become stock, and count as cost
    only when that stock is sold.
    """

    period: Literal["day", "month"]
    start_date: date
    end_date: date
    bs_year: int
    bs_month: int
    bs_day: int | None
    sales: DecimalStr
    income: DecimalStr
    expenses: DecimalStr
    transaction_count: int
    # Owner only — null for staff (Q4, D12).
    purchases: DecimalStr | None
    money_in: DecimalStr | None
    money_out: DecimalStr | None
    cost_of_goods_sold: DecimalStr | None
    profit: DecimalStr | None
    # Sale lines with no purchase price: their cost is unknown, so profit may
    # be overstated. The app says so instead of hiding it.
    unpriced_sale_lines: int | None
    days: list[DaySummary] | None


class TodayProfitCash(BaseModel):
    """Today's two views of the money, side by side on the owner's dashboard.

    Profit (trading view, as in Summary):
        gross_profit     = sales − cost_of_goods_sold
        operating_profit = gross_profit + income − expenses
    Cash (what actually came in and went out today):
        cash_in  = cash_sales (sales not on credit) + income + credit_received
        cash_out = purchases − purchases_unpaid + purchase_payments + expenses
        net_cash = cash_in − cash_out
    Owner only: every field is null for staff (D12).
    """

    purchases: DecimalStr | None = None
    # Part of today's purchases left to pay later (not cash out today).
    purchases_unpaid: DecimalStr | None = None
    # Paid today on earlier unpaid purchases (cash out today).
    purchase_payments: DecimalStr | None = None
    # Everything still owed on purchases, all time.
    payables: DecimalStr | None = None
    cost_of_goods_sold: DecimalStr | None = None
    gross_profit: DecimalStr | None = None
    operating_profit: DecimalStr | None = None
    # Sale lines with no purchase price: profit may be overstated.
    unpriced_items: int | None = None
    cash_sales: DecimalStr | None = None
    credit_sales: DecimalStr | None = None
    # Payments customers made today on what they owe (credit_entries 'received').
    credit_received: DecimalStr | None = None
    cash_in: DecimalStr | None = None
    cash_out: DecimalStr | None = None
    net_cash: DecimalStr | None = None


class MoneyDashboard(BaseModel):
    today: Summary
    recent: list[TransactionOut]
    today_profit_cash: TodayProfitCash
