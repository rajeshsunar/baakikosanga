"""Request/response schemas for categories, products and stock.

Validation mirrors migration 0003's CHECK constraints. Money is NUMERIC(14,2)
and quantities NUMERIC(14,3); both are Decimal here and serialise as strings,
so "2.5 kg" stays exactly 2.5 all the way to the screen.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.identity import _Input, _Patch

Unit = Literal["pcs", "kg", "g", "ltr", "ml", "packet", "box", "plate", "service"]
MovementReason = Literal["opening", "purchase", "sale", "adjustment", "damage", "return", "void_reversal"]
CreatedVia = Literal["manual", "assistant_text", "assistant_voice"]

CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]

# Largest values NUMERIC(14,2) / NUMERIC(14,3) can hold.
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=3)]
PositiveQuantity = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=3)]

# Output: always a decimal string in JSON, never a float.
DecimalStr = Annotated[Decimal, Field(json_schema_extra={"type": "string"})]


def _clean_aliases(values: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for value in values:
        alias = " ".join(value.split())
        if not alias:
            continue
        if len(alias) > 60:
            raise ValueError("Each alias must be at most 60 characters")
        if alias.casefold() not in seen:
            seen.add(alias.casefold())
            cleaned.append(alias)
    if len(cleaned) > 20:
        raise ValueError("At most 20 aliases")
    return cleaned


Aliases = Annotated[list[str], AfterValidator(_clean_aliases)]


# ── categories ──────────────────────────────────────────────────────


class CategoryCreate(_Input):
    name: CategoryName
    name_ne: CategoryName | None = None
    sort_order: int = Field(default=0, ge=-1000, le=1000)


class CategoryUpdate(_Patch):
    NOT_NULLABLE: ClassVar[tuple[str, ...]] = ("name", "sort_order")

    name: CategoryName | None = None
    name_ne: CategoryName | None = None
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    name_ne: str | None
    sort_order: int


# ── products ────────────────────────────────────────────────────────


class ProductCreate(_Input):
    name: ProductName
    name_ne: ProductName | None = None
    aliases: Aliases = []
    category_id: uuid.UUID | None = None
    unit: Unit = "pcs"
    selling_price: Money | None = None
    purchase_price: Money | None = None
    low_stock_threshold: Quantity | None = None
    track_stock: bool = True
    # Booked as an 'opening' movement in the same transaction.
    opening_stock: Quantity = Decimal(0)

    @model_validator(mode="after")
    def opening_stock_needs_tracking(self) -> "ProductCreate":
        if self.opening_stock and not self.track_stock:
            raise ValueError("opening_stock requires track_stock")
        return self


class ProductUpdate(_Patch):
    NOT_NULLABLE: ClassVar[tuple[str, ...]] = ("name", "aliases", "unit", "track_stock", "is_active")

    name: ProductName | None = None
    name_ne: ProductName | None = None
    aliases: Aliases | None = None
    category_id: uuid.UUID | None = None
    unit: Unit | None = None
    selling_price: Money | None = None
    purchase_price: Money | None = None
    low_stock_threshold: Quantity | None = None
    track_stock: bool | None = None
    is_active: bool | None = None


class ProductOut(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID | None
    category_name: str | None
    name: str
    name_ne: str | None
    aliases: list[str]
    unit: Unit
    selling_price: DecimalStr | None
    # null for staff: cost prices reveal margins (Q4 — staff can't see profit).
    purchase_price: DecimalStr | None
    low_stock_threshold: DecimalStr | None
    effective_low_stock_threshold: DecimalStr
    track_stock: bool
    is_active: bool
    quantity_on_hand: DecimalStr
    is_low_stock: bool
    last_movement_at: datetime | None
    created_at: datetime
    updated_at: datetime


ProductStatus = Literal["active", "inactive", "all"]


class ProductDeleteOut(BaseModel):
    """`deleted` when the product had no history; otherwise it is kept for
    the records and `deactivated` instead."""

    result: Literal["deleted", "deactivated"]
    product: ProductOut | None


# ── stock ───────────────────────────────────────────────────────────

StockInReason = Literal["purchase", "return", "opening"]
StockOutReason = Literal["damage", "adjustment"]


class StockChange(_Input):
    """A manual stock change, in shopkeeper terms.

    in    — `quantity` arrived (purchase / return / opening)
    out   — `quantity` left without a sale (damage / adjustment)
    count — the shelf was counted: `quantity` is what's there now; the
            difference is booked as an adjustment
    """

    action: Literal["in", "out", "count"]
    quantity: Quantity
    reason: StockInReason | StockOutReason | None = None
    unit_cost: Money | None = None
    note: Note | None = None

    @model_validator(mode="after")
    def consistent(self) -> "StockChange":
        if self.action == "count":
            if self.reason not in (None, "adjustment"):
                raise ValueError("A stock count is always an adjustment")
            if self.unit_cost is not None:
                raise ValueError("unit_cost is only for stock in")
            return self
        if self.quantity == 0:
            raise ValueError("quantity must be greater than 0")
        if self.action == "in":
            self.reason = self.reason or "purchase"
            if self.reason not in ("purchase", "return", "opening"):
                raise ValueError("Stock in reason must be purchase, return or opening")
        else:
            self.reason = self.reason or "adjustment"
            if self.reason not in ("damage", "adjustment"):
                raise ValueError("Stock out reason must be damage or adjustment")
            if self.unit_cost is not None:
                raise ValueError("unit_cost is only for stock in")
        return self


class MovementOut(BaseModel):
    id: uuid.UUID
    quantity_delta: DecimalStr
    reason: MovementReason
    unit_cost: DecimalStr | None
    note: str | None
    created_via: CreatedVia
    created_by_name: str | None
    created_at: datetime


class StockChangeOut(BaseModel):
    product: ProductOut


# ── dashboard ───────────────────────────────────────────────────────


class StockSummary(BaseModel):
    active_products: int
    low_stock_count: int
    out_of_stock_count: int
    # Σ quantity × purchase price over positive stock; null for staff.
    stock_value: DecimalStr | None
    # Products without a purchase price aren't in stock_value; say how many.
    unpriced_products: int
    low_stock: list[ProductOut]


class DashboardOut(BaseModel):
    stock: StockSummary
