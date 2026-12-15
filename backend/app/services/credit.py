"""Customer credit (udhaaro / बाँकी) — business rules.

Writes go through the database functions of migration 0009, which check the
caller's membership, lock the customer, keep the ledger append-only and
write the audit log. Balances are summed by the database from posted
entries; nothing is stored that could drift.
"""

import hashlib
import json
import uuid
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Numeric, and_, case, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import bs_calendar
from app.core.errors import http_error_from_db
from app.core.security import AuthenticatedUser
from app.models import CreditEntry, Customer, TransactionItem, User
from app.schemas.credit import (
    CreditEntryCreate,
    CreditEntryOut,
    CreditSummary,
    CustomerDetailOut,
    CustomerIn,
    CustomerList,
    CustomerOut,
)
from app.schemas.identity import Role
from app.schemas.inventory import CreatedVia
from app.services.bookkeeping import _canonical, _describe
from app.services.identity import get_role, require_owner

ZERO = Decimal("0.00")
_NOT_FOUND = HTTPException(
    status.HTTP_404_NOT_FOUND, detail={"code": "customer_not_found", "message": "Customer not found"}
)


def _raise_mapped(exc: DBAPIError) -> Any:
    mapped = http_error_from_db(exc)
    if mapped is None:
        raise exc
    raise mapped from None


def request_hash(customer_id: uuid.UUID, data: CreditEntryCreate) -> str:
    body = json.dumps({"customer_id": str(customer_id)} | data.model_dump(), default=_canonical, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


# ── balances ───────────────────────────────────────────────────────

_signed = case((CreditEntry.kind == "given", CreditEntry.amount), else_=-CreditEntry.amount)


def _balances(business_id: uuid.UUID) -> Any:
    """Per customer: balance, total given, total received, last entry time."""
    return (
        select(
            CreditEntry.customer_id.label("customer_id"),
            func.sum(_signed).label("balance"),
            func.sum(case((CreditEntry.kind == "given", CreditEntry.amount), else_=0)).label("given"),
            func.sum(case((CreditEntry.kind == "received", CreditEntry.amount), else_=0)).label("received"),
            func.max(CreditEntry.occurred_at).label("last_entry_at"),
        )
        .where(CreditEntry.business_id == business_id, CreditEntry.status == "posted")
        .group_by(CreditEntry.customer_id)
        .subquery()
    )


def _customer_query(business_id: uuid.UUID) -> Any:
    b = _balances(business_id)
    return (
        select(
            Customer,
            func.coalesce(b.c.balance, 0).cast(Numeric(14, 2)).label("balance"),
            func.coalesce(b.c.given, 0).cast(Numeric(14, 2)).label("given"),
            func.coalesce(b.c.received, 0).cast(Numeric(14, 2)).label("received"),
            b.c.last_entry_at,
        )
        .outerjoin(b, b.c.customer_id == Customer.id)
        .where(Customer.business_id == business_id)
    ), b


def _customer_out(row: Any) -> CustomerOut:
    customer: Customer = row.Customer
    return CustomerOut(
        id=customer.id,
        name=customer.name,
        phone=customer.phone,
        address=customer.address,
        note=customer.note,
        balance=row.balance,
        last_entry_at=row.last_entry_at,
        created_at=customer.created_at,
    )


async def _totals(db: AsyncSession, business_id: uuid.UUID) -> tuple[Decimal, int]:
    b = _balances(business_id)
    total, owing = (
        await db.execute(
            select(func.coalesce(func.sum(b.c.balance), 0), func.count()).where(b.c.balance > 0)
        )
    ).one()
    return Decimal(total).quantize(ZERO), owing


# ── customers ──────────────────────────────────────────────────────


async def list_customers(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, search: str | None = None
) -> CustomerList:
    """Who owes most first, then by name."""
    await get_role(db, user, business_id)
    query, b = _customer_query(business_id)
    if search:
        pattern = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(func.coalesce(Customer.name, "").ilike(pattern) | func.coalesce(Customer.phone, "").like(pattern))
    rows = (
        await db.execute(
            query.order_by(func.coalesce(b.c.balance, 0).desc(), func.lower(Customer.name))
            .limit(500)
            .execution_options(populate_existing=True)
        )
    ).all()
    total, owing = await _totals(db, business_id)
    return CustomerList(items=[_customer_out(row) for row in rows], total_receivable=total, customers_owing=owing)


async def credit_summary(db: AsyncSession, business_id: uuid.UUID) -> CreditSummary:
    """For the dashboard; the caller has already checked membership."""
    query, b = _customer_query(business_id)
    rows = (
        await db.execute(
            query.where(b.c.balance > 0)
            .order_by(b.c.balance.desc(), func.lower(Customer.name))
            .limit(3)
            .execution_options(populate_existing=True)
        )
    ).all()
    total, owing = await _totals(db, business_id)
    return CreditSummary(total_receivable=total, customers_owing=owing, top=[_customer_out(row) for row in rows])


async def create_customer(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, data: CustomerIn
) -> CustomerDetailOut:
    await get_role(db, user, business_id)
    try:
        customer_id = await db.scalar(
            text("select (public.create_customer(:business_id, :name, :phone, :address, :note)).id"),
            {"business_id": business_id} | data.model_dump(),
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await get_customer(db, user, business_id, customer_id)


async def update_customer(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, customer_id: uuid.UUID, data: CustomerIn
) -> CustomerDetailOut:
    await get_customer(db, user, business_id, customer_id)
    try:
        await db.execute(
            text("select public.update_customer(:id, :name, :phone, :address, :note)"),
            {"id": customer_id} | data.model_dump(),
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await get_customer(db, user, business_id, customer_id)


async def get_customer(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, customer_id: uuid.UUID
) -> CustomerDetailOut:
    role = await get_role(db, user, business_id)
    query, _ = _customer_query(business_id)
    row = (
        await db.execute(query.where(Customer.id == customer_id).execution_options(populate_existing=True))
    ).first()
    if row is None:
        raise _NOT_FOUND
    return CustomerDetailOut(
        **_customer_out(row).model_dump(),
        total_given=row.given,
        total_received=row.received,
        entries=await _entries(db, business_id, customer_id, role),
    )


async def _entries(
    db: AsyncSession, business_id: uuid.UUID, customer_id: uuid.UUID, role: Role
) -> list[CreditEntryOut]:
    """Newest first, with the balance after each posted entry."""
    rows = (
        await db.execute(
            select(CreditEntry, func.coalesce(User.full_name, User.email).label("created_by_name"))
            .outerjoin(User, User.id == CreditEntry.created_by)
            .where(CreditEntry.business_id == business_id, CreditEntry.customer_id == customer_id)
            .order_by(CreditEntry.occurred_at, CreditEntry.created_at, CreditEntry.id)
            .execution_options(populate_existing=True)
        )
    ).all()

    linked = [row.CreditEntry.transaction_id for row in rows if row.CreditEntry.transaction_id]
    descriptions: dict[uuid.UUID, str | None] = {}
    if linked:
        items: dict[uuid.UUID, list[TransactionItem]] = {}
        for item in await db.scalars(
            select(TransactionItem)
            .where(TransactionItem.business_id == business_id, TransactionItem.transaction_id.in_(linked))
            .order_by(TransactionItem.transaction_id, TransactionItem.line_no)
        ):
            items.setdefault(item.transaction_id, []).append(item)
        descriptions = {tx_id: _describe(lines) for tx_id, lines in items.items()}

    running = ZERO
    out: list[CreditEntryOut] = []
    for row in rows:
        entry: CreditEntry = row.CreditEntry
        after = None
        if entry.status == "posted":
            running += entry.amount if entry.kind == "given" else -entry.amount
            after = running
        out.append(
            CreditEntryOut(
                id=entry.id,
                customer_id=entry.customer_id,
                kind=entry.kind,
                amount=entry.amount,
                occurred_at=entry.occurred_at,
                occurred_bs=str(bs_calendar.to_bs(entry.occurred_at.astimezone(bs_calendar.NEPAL_TZ).date())),
                payment_method=entry.payment_method,
                note=entry.note,
                transaction_id=entry.transaction_id,
                transaction_description=descriptions.get(entry.transaction_id) if entry.transaction_id else None,
                status=entry.status,
                voided_at=entry.voided_at,
                void_reason=entry.void_reason,
                created_by_name=row.created_by_name,
                created_via=entry.created_via,
                running_balance=after,
            )
        )
    out.reverse()
    return out


# ── entries ────────────────────────────────────────────────────────


async def record_entry(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    customer_id: uuid.UUID,
    data: CreditEntryCreate,
    idempotency_key: uuid.UUID,
    via: CreatedVia = "manual",
) -> CustomerDetailOut:
    await get_role(db, user, business_id)
    try:
        await db.scalar(
            text(
                "select public.record_credit_entry(:business_id, :customer_id, :kind, :amount, :payment_method,"
                " :note, :occurred_at, null, :via, :key, :hash)"
            ),
            {
                "business_id": business_id,
                "customer_id": customer_id,
                "kind": data.kind,
                "amount": data.amount,
                "payment_method": data.payment_method,
                "note": data.note,
                "occurred_at": data.occurred_at,
                "via": via,
                "key": idempotency_key,
                "hash": request_hash(customer_id, data),
            },
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await get_customer(db, user, business_id, customer_id)


async def void_entry(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    entry_id: uuid.UUID,
    reason: str,
    via: CreatedVia = "manual",
) -> CustomerDetailOut:
    role = await get_role(db, user, business_id)
    customer_id = await db.scalar(
        select(CreditEntry.customer_id).where(
            and_(CreditEntry.business_id == business_id, CreditEntry.id == entry_id)
        )
    )
    if customer_id is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "credit_entry_not_found", "message": "Credit entry not found"},
        )
    require_owner(role)
    try:
        await db.scalar(
            text("select public.void_credit_entry(:id, :reason, :via)"),
            {"id": entry_id, "reason": reason, "via": via},
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await get_customer(db, user, business_id, customer_id)
