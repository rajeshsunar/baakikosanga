"""Customer credit (udhaaro / बाँकी) — mirrors migration 0009.

A customer's balance = credit given − payments received, over posted
entries. Positive: the customer owes the shop. Money is Decimal, serialised
as a string.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.core import bs_calendar
from app.schemas.bookkeeping import FUTURE_TOLERANCE, PartyName, PositiveMoney, VoidReason
from app.schemas.identity import Address, BusinessPhone, _Input
from app.schemas.inventory import CreatedVia, DecimalStr, Note

CreditKind = Literal["given", "received"]
CreditStatus = Literal["posted", "voided"]
# How a payment came in. ('credit' is a way to sell, not to pay.)
PaidBy = Literal["cash", "qr_wallet", "bank", "other"]


class CustomerIn(_Input):
    name: PartyName
    phone: BusinessPhone | None = None
    address: Address | None = None
    note: Note | None = None


class CreditEntryCreate(_Input):
    kind: CreditKind
    amount: PositiveMoney
    # 'received' only; defaults to cash.
    payment_method: PaidBy | None = None
    note: Note | None = None
    occurred_at: AwareDatetime | None = None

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
    def payment_for_received_only(self) -> "CreditEntryCreate":
        if self.kind == "received":
            self.payment_method = self.payment_method or "cash"
        elif self.payment_method is not None:
            raise ValueError("Only a payment received has a payment_method")
        return self


class CreditVoidIn(_Input):
    reason: VoidReason


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    address: str | None
    note: str | None
    # What the customer owes now (negative: the shop owes them).
    balance: DecimalStr
    # Latest posted entry, if any.
    last_entry_at: datetime | None
    created_at: datetime


class CreditEntryOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    kind: CreditKind
    amount: DecimalStr
    occurred_at: datetime
    occurred_bs: str
    payment_method: PaidBy | None
    note: str | None
    # The credit sale it came from.
    transaction_id: uuid.UUID | None
    transaction_description: str | None = None
    status: CreditStatus
    voided_at: datetime | None
    void_reason: str | None
    created_by_name: str | None
    created_via: CreatedVia
    # Balance right after this entry (posted entries only; null when voided).
    running_balance: DecimalStr | None = None


class CustomerDetailOut(CustomerOut):
    total_given: DecimalStr
    total_received: DecimalStr
    entries: list[CreditEntryOut]


class CustomerList(BaseModel):
    items: list[CustomerOut]
    # Sum of positive balances: what all customers owe together.
    total_receivable: DecimalStr
    customers_owing: int


class CreditSummary(BaseModel):
    """Dashboard: what customers owe, and the few who owe most."""

    total_receivable: DecimalStr
    customers_owing: int
    top: list[CustomerOut] = Field(default_factory=list)
