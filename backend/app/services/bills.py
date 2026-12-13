"""PAN bills — business rules for Phase 5.

Writes go through create_bill() / cancel_bill() in the database (migration
0005): numbering, the seller snapshot and the copied lines and totals happen
there, atomically. This module checks access, shapes responses and renders
PDFs.
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select, text, tuple_
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.bills import pdf
from app.core import bs_calendar
from app.core.amount_words import amount_in_words_en, amount_in_words_ne
from app.core.security import AuthenticatedUser
from app.models import Bill, BillItem, User
from app.schemas.bills import (
    BillCreate,
    BillDetailOut,
    BillItemOut,
    BillLanguage,
    BillOut,
    BillPage,
    BillStatus,
    PaperSize,
)
from app.schemas.bookkeeping import BillCustomerIn
from app.schemas.inventory import CreatedVia
from app.services.bookkeeping import _raise_mapped, get_transaction
from app.services.identity import get_role, require_owner

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "bill_not_found", "message": "Bill not found"})

_Issuer = aliased(User)
_Canceller = aliased(User)


# ── writes ──────────────────────────────────────────────────────────


async def issue_bill(
    db: AsyncSession,
    transaction_id: uuid.UUID,
    customer: BillCustomerIn,
    via: CreatedVia = "manual",
    *,
    reuse_existing: bool = False,
) -> uuid.UUID:
    """Calls create_bill(). With `reuse_existing` (a retried "record sale with
    bill" request), a sale that already has a bill — even a since-cancelled
    one — gets no new bill."""
    if reuse_existing:
        existing = await db.scalar(
            select(Bill.id).where(Bill.transaction_id == transaction_id).order_by(Bill.issued_at.desc()).limit(1)
        )
        if existing is not None:
            return existing
    bill_id: uuid.UUID = await db.scalar(
        text("select public.create_bill(:tx, :name, :pan, :address, :phone, :via)"),
        {
            "tx": transaction_id,
            "name": customer.customer_name,
            "pan": customer.customer_pan,
            "address": customer.customer_address,
            "phone": customer.customer_phone,
            "via": via,
        },
    )
    return bill_id


async def create_bill(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, data: BillCreate, via: CreatedVia = "manual"
) -> BillDetailOut:
    """Bills an existing sale of THIS business."""
    # 404 unless the sale belongs to this business and the caller can see it.
    await get_transaction(db, user, business_id, data.transaction_id)
    try:
        bill_id = await issue_bill(db, data.transaction_id, data, via)
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_detail(db, business_id, bill_id)


async def cancel_bill(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    bill_id: uuid.UUID,
    reason: str,
    via: CreatedVia = "manual",
) -> BillDetailOut:
    role = await get_role(db, user, business_id)
    await _load_detail(db, business_id, bill_id)  # belongs to this business
    require_owner(role)
    try:
        await db.scalar(
            text("select public.cancel_bill(:id, :reason, :via)"), {"id": bill_id, "reason": reason, "via": via}
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_detail(db, business_id, bill_id)


# ── reads ───────────────────────────────────────────────────────────


def _query(business_id: uuid.UUID) -> Any:
    return (
        select(
            Bill,
            func.coalesce(_Issuer.full_name, _Issuer.email).label("issued_by_name"),
            func.coalesce(_Canceller.full_name, _Canceller.email).label("cancelled_by_name"),
        )
        .outerjoin(_Issuer, _Issuer.id == Bill.issued_by)
        .outerjoin(_Canceller, _Canceller.id == Bill.cancelled_by)
        .where(Bill.business_id == business_id)
    )


def _summary(row: Any) -> dict[str, Any]:
    bill: Bill = row.Bill
    return {
        "id": bill.id,
        "transaction_id": bill.transaction_id,
        "bill_number": bill.bill_number,
        "fiscal_year": bill.fiscal_year,
        "bill_date": bill.bill_date,
        "bill_date_bs": str(bs_calendar.to_bs(bill.bill_date)),
        "issued_at": bill.issued_at,
        "issued_by_name": row.issued_by_name,
        "customer_name": bill.customer_name,
        "total_amount": bill.total_amount,
        "status": bill.status,
        "cancelled_at": bill.cancelled_at,
        "cancel_reason": bill.cancel_reason,
    }


async def _load_detail(db: AsyncSession, business_id: uuid.UUID, bill_id: uuid.UUID) -> BillDetailOut:
    row = (
        await db.execute(_query(business_id).where(Bill.id == bill_id).execution_options(populate_existing=True))
    ).first()
    if row is None:
        raise _NOT_FOUND
    bill: Bill = row.Bill
    items = await db.scalars(
        select(BillItem)
        .where(BillItem.business_id == business_id, BillItem.bill_id == bill_id)
        .order_by(BillItem.line_no)
    )
    return BillDetailOut(
        **_summary(row),
        seller_name=bill.seller_name,
        seller_name_ne=bill.seller_name_ne,
        seller_pan=bill.seller_pan,
        seller_address=bill.seller_address,
        seller_phone=bill.seller_phone,
        customer_pan=bill.customer_pan,
        customer_address=bill.customer_address,
        customer_phone=bill.customer_phone,
        payment_method=bill.payment_method,
        subtotal=bill.subtotal,
        discount_amount=bill.discount_amount,
        cancelled_by_name=row.cancelled_by_name,
        created_via=bill.created_via,
        amount_in_words_en=amount_in_words_en(bill.total_amount),
        amount_in_words_ne=amount_in_words_ne(bill.total_amount),
        items=[
            BillItemOut(
                line_no=item.line_no,
                product_id=item.product_id,
                description=item.description,
                unit=item.unit,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
            for item in items
        ],
    )


async def get_bill(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, bill_id: uuid.UUID
) -> BillDetailOut:
    await get_role(db, user, business_id)
    return await _load_detail(db, business_id, bill_id)


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        at, _, raw_id = cursor.rpartition("_")
        parsed = datetime.fromisoformat(at)
        if parsed.tzinfo is None:
            raise ValueError
        return parsed, uuid.UUID(raw_id)
    except ValueError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "invalid_cursor", "message": "Invalid cursor"}
        ) from None


async def list_bills(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    *,
    fiscal_year: str | None = None,
    status_filter: BillStatus | None = None,
    limit: int = 30,
    cursor: str | None = None,
) -> BillPage:
    """Newest first."""
    await get_role(db, user, business_id)
    query = _query(business_id)
    if fiscal_year is not None:
        query = query.where(Bill.fiscal_year == fiscal_year)
    if status_filter is not None:
        query = query.where(Bill.status == status_filter)
    if cursor is not None:
        at, cursor_id = _decode_cursor(cursor)
        query = query.where(tuple_(Bill.issued_at, Bill.id) < tuple_(at, cursor_id))
    rows = (
        await db.execute(
            query.order_by(Bill.issued_at.desc(), Bill.id.desc())
            .limit(limit + 1)
            .execution_options(populate_existing=True)
        )
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    last = rows[-1].Bill if rows else None
    return BillPage(
        items=[BillOut(**_summary(row)) for row in rows],
        next_cursor=f"{last.issued_at.isoformat()}_{last.id}" if has_more and last else None,
    )


async def bill_pdf(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    bill_id: uuid.UUID,
    language: BillLanguage,
    paper: PaperSize,
) -> tuple[str, bytes]:
    """(file name, PDF bytes)."""
    bill = await get_bill(db, user, business_id, bill_id)
    try:
        document = pdf.render_pdf(bill, language, paper, bill.issued_by_name)
    except pdf.PdfUnavailable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "pdf_unavailable", "message": "PDF printing isn't set up on this server yet"},
        ) from None
    return f"bill-{bill.bill_number.replace('/', '-')}.pdf", document
