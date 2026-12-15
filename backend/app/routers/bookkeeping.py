"""Sales, purchases, income, expenses, summaries and the dashboard.

Staff record sales and expenses; purchases, other income and voiding are
owner-only (Q4). Profit and cost figures are owner-only (D12, D13).
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Response, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.bookkeeping import (
    PayablesOut,
    PurchasePaymentIn,
    Summary,
    TransactionCreate,
    TransactionDetailOut,
    TransactionPage,
    TransactionStatusFilter,
    TransactionType,
    VoidIn,
)
from app.schemas.dashboard import DashboardOut
from app.services import bookkeeping, credit, export, inventory
from app.services.identity import get_role

router = APIRouter(prefix="/businesses/{business_id}", tags=["bookkeeping"])


@router.get("/dashboard", response_model=DashboardOut)
async def read_dashboard(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> DashboardOut:
    role = await get_role(db, user, business_id)
    return DashboardOut(
        stock=await inventory.stock_summary(db, business_id, role),
        money=await bookkeeping.money_dashboard(db, business_id, role),
        credit=await credit.credit_summary(db, business_id),
    )


@router.post("/transactions", response_model=TransactionDetailOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    business_id: uuid.UUID,
    data: TransactionCreate,
    user: CurrentUser,
    db: UserDB,
    idempotency_key: Annotated[
        uuid.UUID,
        Header(
            alias="Idempotency-Key",
            description="A new UUID per save. Retrying with the same key returns the original "
            "transaction instead of recording it twice.",
        ),
    ],
) -> TransactionDetailOut:
    return await bookkeeping.create_transaction(db, user, business_id, data, idempotency_key)


@router.get("/transactions", response_model=TransactionPage)
async def list_transactions(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    type_filter: Annotated[TransactionType | None, Query(alias="type")] = None,
    status_filter: Annotated[TransactionStatusFilter, Query(alias="status")] = "all",
    from_date: Annotated[date | None, Query(alias="from", description="Nepal-time day, inclusive")] = None,
    to_date: Annotated[date | None, Query(alias="to", description="Nepal-time day, inclusive")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
) -> TransactionPage:
    return await bookkeeping.list_transactions(
        db,
        user,
        business_id,
        type_filter=type_filter,
        status_filter=status_filter,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        cursor=cursor,
    )


@router.get("/transactions/export", response_class=Response)
async def export_transactions(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    bs_year: Annotated[int, Query()],
    bs_month: Annotated[int, Query(ge=1, le=12)],
    lang: Literal["ne", "en"] = "en",
) -> Response:
    """Owner only: a BS month's transactions as CSV (for the accountant)."""
    filename, body = await export.transactions_csv(db, user, business_id, bs_year, bs_month, lang)
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get("/transactions/{transaction_id}", response_model=TransactionDetailOut)
async def read_transaction(
    business_id: uuid.UUID, transaction_id: uuid.UUID, user: CurrentUser, db: UserDB
) -> TransactionDetailOut:
    return await bookkeeping.get_transaction(db, user, business_id, transaction_id)


@router.post("/transactions/{transaction_id}/void", response_model=TransactionDetailOut)
async def void_transaction(
    business_id: uuid.UUID, transaction_id: uuid.UUID, data: VoidIn, user: CurrentUser, db: UserDB
) -> TransactionDetailOut:
    """Owner only. Reverses any stock it moved; the record stays, marked voided."""
    return await bookkeeping.void_transaction(db, user, business_id, transaction_id, data.reason)


@router.post("/transactions/{transaction_id}/payments", response_model=TransactionDetailOut)
async def pay_purchase(
    business_id: uuid.UUID,
    transaction_id: uuid.UUID,
    data: PurchasePaymentIn,
    user: CurrentUser,
    db: UserDB,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
) -> TransactionDetailOut:
    """Owner only. Pays some or all of what's left on a purchase that wasn't fully paid."""
    return await bookkeeping.pay_purchase(db, user, business_id, transaction_id, data, idempotency_key)


@router.get("/payables", response_model=PayablesOut)
async def read_payables(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> PayablesOut:
    """Owner only. Purchases with money still to pay."""
    return await bookkeeping.list_payables(db, user, business_id)


@router.get("/summary", response_model=Summary)
async def read_summary(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    period: Literal["day", "month"] = "day",
    day: Annotated[date | None, Query(alias="date", description="AD date for period=day; default today")] = None,
    bs_year: Annotated[int | None, Query(description="For period=month; default this BS month")] = None,
    bs_month: Annotated[int | None, Query(ge=1, le=12)] = None,
) -> Summary:
    return await bookkeeping.summary(
        db, user, business_id, period=period, day=day, bs_year=bs_year, bs_month=bs_month
    )
