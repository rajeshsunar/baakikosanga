"""Request/response schemas for PAN bills (Phase 5).

Mirrors migration 0005. A bill is always for a sale; its lines, discount and
totals are copied from the sale by the database. The client only supplies
the optional customer details. No VAT anywhere (brief §4).
"""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.bookkeeping import BillCustomerIn, PaymentMethod, VoidReason
from app.schemas.identity import _Input
from app.schemas.inventory import CreatedVia, DecimalStr, Unit

BillStatus = Literal["issued", "cancelled"]
BillLanguage = Literal["ne", "en"]
PaperSize = Literal["a4", "a5"]


class BillCreate(BillCustomerIn):
    """Bill an existing sale."""

    transaction_id: uuid.UUID


class CancelIn(_Input):
    reason: VoidReason


class BillItemOut(BaseModel):
    line_no: int
    product_id: uuid.UUID | None
    description: str
    unit: Unit
    quantity: DecimalStr
    unit_price: DecimalStr
    line_total: DecimalStr


class BillOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    bill_number: str
    fiscal_year: str
    bill_date: date
    # "2083-08-27"
    bill_date_bs: str
    issued_at: datetime
    issued_by_name: str | None
    customer_name: str | None
    total_amount: DecimalStr
    status: BillStatus
    cancelled_at: datetime | None
    cancel_reason: str | None


class BillDetailOut(BillOut):
    seller_name: str
    seller_name_ne: str | None
    seller_pan: str
    seller_address: str | None
    seller_phone: str | None
    customer_pan: str | None
    customer_address: str | None
    customer_phone: str | None
    payment_method: PaymentMethod
    subtotal: DecimalStr
    discount_amount: DecimalStr
    cancelled_by_name: str | None
    created_via: CreatedVia
    amount_in_words_en: str
    amount_in_words_ne: str
    items: list[BillItemOut]


class BillPage(BaseModel):
    items: list[BillOut]
    next_cursor: str | None
