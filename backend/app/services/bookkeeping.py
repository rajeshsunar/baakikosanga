"""Sales, purchases, income and expenses — business rules for Phase 4.

Writes go through the database functions record_transaction() and
void_transaction() (migration 0004), which compute every total, move stock
and write the audit log atomically. This module checks roles first, shapes
requests and responses, and computes summaries.

Money never passes through a float: amounts are Decimal in Python and
NUMERIC in Postgres, and summaries are summed by the database.
"""

import hashlib
import json
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select, text, tuple_
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import bs_calendar
from app.core.errors import http_error_from_db
from app.core.security import AuthenticatedUser
from app.models import Bill, CreditEntry, Customer, Transaction, TransactionItem, User
from app.schemas.bookkeeping import (
    PayableOut,
    PayablesOut,
    PurchasePaymentIn,
    DaySummary,
    MoneyDashboard,
    Summary,
    TodayProfitCash,
    TransactionCreate,
    TransactionDetailOut,
    TransactionItemOut,
    TransactionOut,
    TransactionPage,
    TransactionStatusFilter,
    TransactionType,
)
from app.schemas.identity import Role
from app.schemas.inventory import CreatedVia
from app.services.identity import get_role, require_owner

ZERO = Decimal("0.00")
_NOT_FOUND = HTTPException(
    status.HTTP_404_NOT_FOUND, detail={"code": "transaction_not_found", "message": "Transaction not found"}
)


def _raise_mapped(exc: DBAPIError) -> Any:
    mapped = http_error_from_db(exc)
    if mapped is None:
        raise exc
    raise mapped from None


def nepal_today() -> date:
    return datetime.now(bs_calendar.NEPAL_TZ).date()


def _day_start(day: date) -> datetime:
    """Midnight in Nepal at the start of `day`."""
    return datetime.combine(day, time.min, bs_calendar.NEPAL_TZ)


def _bs(day: date) -> str:
    return str(bs_calendar.to_bs(day))


def _format_quantity(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _canonical(value: object) -> str:
    """JSON encoding where equal values encode equally: 500 == 500.00, and
    the same instant in any time zone."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    return str(value)


def request_hash(data: TransactionCreate) -> str:
    """Fingerprint of a request, so a reused Idempotency-Key with a
    *different* body is refused rather than silently answered."""
    body = json.dumps(data.model_dump(), default=_canonical, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


# ── writes ──────────────────────────────────────────────────────────


async def create_transaction(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    data: TransactionCreate,
    idempotency_key: uuid.UUID,
    via: CreatedVia = "manual",
) -> TransactionDetailOut:
    role = await get_role(db, user, business_id)
    if data.type in ("purchase", "income"):
        require_owner(role)

    items = None
    if data.items is not None:
        # Decimals travel as strings so nothing is rounded on the way.
        items = json.dumps(
            [
                {
                    "product_id": str(item.product_id) if item.product_id else None,
                    "name": item.name,
                    "unit": item.unit,
                    "quantity": str(item.quantity),
                    "unit_price": str(item.unit_price) if item.unit_price is not None else None,
                }
                for item in data.items
            ]
        )
    try:
        transaction_id = await db.scalar(
            text(
                "select public.record_transaction(:business_id, :type, cast(:items as jsonb), :amount, :category,"
                " :payment_method, :party_name, :note, :occurred_at, :via, :key, :hash, :discount)"
            ),
            {
                "business_id": business_id,
                "type": data.type,
                "items": items,
                "amount": data.amount,
                "category": data.category,
                "payment_method": data.payment_method,
                "party_name": data.party_name,
                "note": data.note,
                "occurred_at": data.occurred_at,
                "via": via,
                "key": idempotency_key,
                "hash": request_hash(data),
                "discount": data.discount or ZERO,
            },
        )
        if data.payment_method == "credit":
            # Same database transaction: the sale and the customer's credit are
            # saved together or not at all. A retried request finds the entry.
            await db.scalar(
                text(
                    "select public.record_credit_entry(:business_id, :customer_id, 'given', null, null, null,"
                    " null, :transaction_id, :via, null, null)"
                ),
                {
                    "business_id": business_id,
                    "customer_id": data.customer_id,
                    "transaction_id": transaction_id,
                    "via": via,
                },
            )
        if data.type == "purchase" and data.amount_paid is not None:
            # Same database transaction: the purchase and what's left to pay are
            # saved together. A retried request finds the same entry.
            await db.scalar(
                text("select public.record_purchase_due(:business_id, :transaction_id, :paid, :via)"),
                {"business_id": business_id, "transaction_id": transaction_id, "paid": data.amount_paid, "via": via},
            )
        if data.bill is not None:
            # Same database transaction: the sale and its bill are saved together
            # or not at all. A retried request finds the bill already issued.
            from app.services.bills import issue_bill  # bills imports this module

            await issue_bill(db, transaction_id, data.bill, via, reuse_existing=True)
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_detail(db, business_id, transaction_id, role)


async def void_transaction(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    transaction_id: uuid.UUID,
    reason: str,
    via: CreatedVia = "manual",
) -> TransactionDetailOut:
    role = await get_role(db, user, business_id)
    # Confirms it belongs to THIS business (and is visible) before anything else.
    await _load_detail(db, business_id, transaction_id, role)
    require_owner(role)
    try:
        await db.scalar(
            text("select public.void_transaction(:id, :reason, :via)"),
            {"id": transaction_id, "reason": reason, "via": via},
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_detail(db, business_id, transaction_id, role)


# ── reads ───────────────────────────────────────────────────────────

_Creator = aliased(User)
_Voider = aliased(User)


def _transaction_query(business_id: uuid.UUID) -> Any:
    return (
        select(
            Transaction,
            func.coalesce(_Creator.full_name, _Creator.email).label("created_by_name"),
            func.coalesce(_Voider.full_name, _Voider.email).label("voided_by_name"),
            Bill.id.label("bill_id"),
            Bill.bill_number.label("bill_number"),
            Customer.id.label("credit_customer_id"),
            Customer.name.label("credit_customer_name"),
        )
        .outerjoin(_Creator, _Creator.id == Transaction.created_by)
        .outerjoin(_Voider, _Voider.id == Transaction.voided_by)
        # At most one issued bill per sale (unique index in migration 0005).
        .outerjoin(
            Bill,
            and_(Bill.business_id == Transaction.business_id, Bill.transaction_id == Transaction.id, Bill.status == "issued"),
        )
        # At most one credit entry per sale (unique index in migration 0009).
        .outerjoin(
            CreditEntry,
            and_(CreditEntry.business_id == Transaction.business_id, CreditEntry.transaction_id == Transaction.id),
        )
        .outerjoin(Customer, and_(Customer.business_id == CreditEntry.business_id, Customer.id == CreditEntry.customer_id))
        .where(Transaction.business_id == business_id)
    )


async def _load_items(
    db: AsyncSession, business_id: uuid.UUID, transaction_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[TransactionItem]]:
    by_transaction: dict[uuid.UUID, list[TransactionItem]] = defaultdict(list)
    if not transaction_ids:
        return by_transaction
    rows = await db.scalars(
        select(TransactionItem)
        .where(TransactionItem.business_id == business_id, TransactionItem.transaction_id.in_(transaction_ids))
        .order_by(TransactionItem.transaction_id, TransactionItem.line_no)
    )
    for item in rows:
        by_transaction[item.transaction_id].append(item)
    return by_transaction


def _describe(items: list[TransactionItem]) -> str | None:
    if not items:
        return None
    parts = [f"{item.product_name} × {_format_quantity(item.quantity)}" for item in items[:3]]
    if len(items) > 3:
        parts.append(f"+{len(items) - 3}")
    return ", ".join(parts)


def _transaction_out(row: Any, items: list[TransactionItem]) -> dict[str, Any]:
    tx: Transaction = row.Transaction
    return {
        "id": tx.id,
        "type": tx.type,
        "occurred_at": tx.occurred_at,
        "occurred_bs": _bs(tx.occurred_at.astimezone(bs_calendar.NEPAL_TZ).date()),
        "total_amount": tx.total_amount,
        "discount_amount": tx.discount_amount,
        "category": tx.category,
        "payment_method": tx.payment_method,
        "party_name": tx.party_name,
        "note": tx.note,
        "status": tx.status,
        "voided_at": tx.voided_at,
        "void_reason": tx.void_reason,
        "voided_by_name": row.voided_by_name,
        "created_by_name": row.created_by_name,
        "created_via": tx.created_via,
        "created_at": tx.created_at,
        "description": _describe(items),
        "item_count": len(items),
        "bill_id": row.bill_id,
        "bill_number": row.bill_number,
        "credit_customer_id": row.credit_customer_id,
        "credit_customer_name": row.credit_customer_name,
    }


async def _load_detail(
    db: AsyncSession, business_id: uuid.UUID, transaction_id: uuid.UUID, role: Role
) -> TransactionDetailOut:
    row = (
        await db.execute(
            _transaction_query(business_id)
            .where(Transaction.id == transaction_id)
            .execution_options(populate_existing=True)
        )
    ).first()
    # Staff can't see purchases at all (RLS hides them too).
    if row is None or (row.Transaction.type == "purchase" and role != "owner"):
        raise _NOT_FOUND
    items = (await _load_items(db, business_id, [transaction_id]))[transaction_id]
    dues: dict[str, Any] = {}
    if row.Transaction.type == "purchase":
        due = (
            await db.execute(
                text(
                    "select coalesce(sum(amount) filter (where kind = 'due'), 0) as unpaid,"
                    " coalesce(sum(amount) filter (where kind = 'paid'), 0) as paid, count(*) as n"
                    " from public.purchase_dues where business_id = :b and transaction_id = :t"
                ),
                {"b": business_id, "t": transaction_id},
            )
        ).one()
        if due.n:
            still = Decimal(due.unpaid) - Decimal(due.paid) if row.Transaction.status == "posted" else ZERO
            dues = {
                "purchase_unpaid": Decimal(due.unpaid),
                "purchase_paid_later": Decimal(due.paid),
                "purchase_still_owed": still,
            }
    return TransactionDetailOut(
        **dues,
        **_transaction_out(row, items),
        items=[
            TransactionItemOut(
                line_no=item.line_no,
                product_id=item.product_id,
                product_name=item.product_name,
                unit=item.unit,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
                unit_cost_at_time=item.unit_cost_at_time if role == "owner" else None,
            )
            for item in items
        ],
    )


async def get_transaction(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, transaction_id: uuid.UUID
) -> TransactionDetailOut:
    role = await get_role(db, user, business_id)
    return await _load_detail(db, business_id, transaction_id, role)


def _encode_cursor(tx: Transaction) -> str:
    return f"{tx.occurred_at.isoformat()}_{tx.id}"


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


async def list_transactions(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    *,
    type_filter: TransactionType | None = None,
    status_filter: TransactionStatusFilter = "all",
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = 30,
    cursor: str | None = None,
) -> TransactionPage:
    """Newest first. Dates are Nepal-time days, inclusive."""
    role = await get_role(db, user, business_id)
    query = _transaction_query(business_id)
    if role != "owner":
        query = query.where(Transaction.type != "purchase")
    if type_filter is not None:
        query = query.where(Transaction.type == type_filter)
    if status_filter != "all":
        query = query.where(Transaction.status == status_filter)
    if from_date is not None:
        query = query.where(Transaction.occurred_at >= _day_start(from_date))
    if to_date is not None:
        query = query.where(Transaction.occurred_at < _day_start(to_date + timedelta(days=1)))
    if cursor is not None:
        at, cursor_id = _decode_cursor(cursor)
        query = query.where(tuple_(Transaction.occurred_at, Transaction.id) < tuple_(at, cursor_id))

    rows = (
        await db.execute(
            query.order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
            .limit(limit + 1)
            .execution_options(populate_existing=True)
        )
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = await _load_items(db, business_id, [row.Transaction.id for row in rows])
    return TransactionPage(
        items=[TransactionOut(**_transaction_out(row, items[row.Transaction.id])) for row in rows],
        next_cursor=_encode_cursor(rows[-1].Transaction) if has_more and rows else None,
    )


# ── summaries ───────────────────────────────────────────────────────


def _period_bounds(
    period: Literal["day", "month"], day: date | None, bs_year: int | None, bs_month: int | None
) -> tuple[date, date]:
    try:
        if period == "day":
            day = day or nepal_today()
            bs_calendar.to_bs(day)  # range check
            return day, day
        if bs_year is None or bs_month is None:
            if bs_year is not None or bs_month is not None:
                raise bs_calendar.OutOfRange("give both bs_year and bs_month")
            current = bs_calendar.to_bs(nepal_today())
            bs_year, bs_month = current.year, current.month
        return bs_calendar.month_range(bs_year, bs_month)
    except bs_calendar.OutOfRange as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "invalid_period", "message": str(exc)}
        ) from None


async def summary(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    *,
    period: Literal["day", "month"] = "day",
    day: date | None = None,
    bs_year: int | None = None,
    bs_month: int | None = None,
) -> Summary:
    role = await get_role(db, user, business_id)
    return await _summary(db, business_id, role, period, *_period_bounds(period, day, bs_year, bs_month))


async def _summary(
    db: AsyncSession, business_id: uuid.UUID, role: Role, period: Literal["day", "month"], start: date, end: date
) -> Summary:
    in_period = and_(
        Transaction.business_id == business_id,
        Transaction.status == "posted",
        Transaction.occurred_at >= _day_start(start),
        Transaction.occurred_at < _day_start(end + timedelta(days=1)),
    )
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    count = 0
    for tx_type, amount, n in await db.execute(
        select(Transaction.type, func.sum(Transaction.total_amount), func.count())
        .where(in_period)
        .group_by(Transaction.type)
    ):
        if tx_type == "purchase" and role != "owner":
            continue
        totals[tx_type] = amount
        count += n

    sales, income, expenses, purchases = totals["sale"], totals["income"], totals["expense"], totals["purchase"]
    start_bs = bs_calendar.to_bs(start)
    is_owner = role == "owner"

    cogs: Decimal | None = None
    unpriced: int | None = None
    if is_owner:
        cogs, unpriced = (
            await db.execute(
                select(
                    func.coalesce(func.sum(func.round(TransactionItem.quantity * TransactionItem.unit_cost_at_time, 2)), 0),
                    func.count().filter(TransactionItem.unit_cost_at_time.is_(None)),
                )
                .select_from(TransactionItem)
                .join(
                    Transaction,
                    and_(
                        Transaction.business_id == TransactionItem.business_id,
                        Transaction.id == TransactionItem.transaction_id,
                    ),
                )
                .where(in_period, Transaction.type == "sale")
            )
        ).one()
        cogs = Decimal(cogs).quantize(ZERO)

    days = None
    if period == "month":
        local_day = func.date(func.timezone("Asia/Kathmandu", Transaction.occurred_at))
        per_day: dict[date, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
        for day, tx_type, amount in await db.execute(
            select(local_day, Transaction.type, func.sum(Transaction.total_amount))
            .where(in_period, Transaction.type.in_(("sale", "income", "expense")))
            .group_by(local_day, Transaction.type)
        ):
            per_day[day][tx_type] = amount
        days = [
            DaySummary(
                date=d,
                bs_date=_bs(d),
                sales=per_day[d]["sale"],
                income=per_day[d]["income"],
                expenses=per_day[d]["expense"],
            )
            for d in (start + timedelta(days=i) for i in range((end - start).days + 1))
        ]

    return Summary(
        period=period,
        start_date=start,
        end_date=end,
        bs_year=start_bs.year,
        bs_month=start_bs.month,
        bs_day=start_bs.day if period == "day" else None,
        sales=sales,
        income=income,
        expenses=expenses,
        transaction_count=count,
        purchases=purchases if is_owner else None,
        money_in=sales + income if is_owner else None,
        money_out=purchases + expenses if is_owner else None,
        cost_of_goods_sold=cogs,
        profit=sales - cogs + income - expenses if cogs is not None else None,
        unpriced_sale_lines=unpriced,
        days=days,
    )


async def money_dashboard(db: AsyncSession, business_id: uuid.UUID, role: Role) -> MoneyDashboard:
    today = nepal_today()
    query = _transaction_query(business_id)
    if role != "owner":
        query = query.where(Transaction.type != "purchase")
    rows = (
        await db.execute(
            query.order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
            .limit(5)
            .execution_options(populate_existing=True)
        )
    ).all()
    items = await _load_items(db, business_id, [row.Transaction.id for row in rows])
    today_summary = await _summary(db, business_id, role, "day", today, today)
    profit_cash = TodayProfitCash()
    if role == "owner":
        start, end = _day_start(today), _day_start(today + timedelta(days=1))
        credit_sales = (
            await db.execute(
                select(func.coalesce(func.sum(Transaction.total_amount), 0)).where(
                    Transaction.business_id == business_id,
                    Transaction.status == "posted",
                    Transaction.type == "sale",
                    Transaction.payment_method == "credit",
                    Transaction.occurred_at >= start,
                    Transaction.occurred_at < end,
                )
            )
        ).scalar_one()
        credit_received = (
            await db.execute(
                select(func.coalesce(func.sum(CreditEntry.amount), 0)).where(
                    CreditEntry.business_id == business_id,
                    CreditEntry.status == "posted",
                    CreditEntry.kind == "received",
                    CreditEntry.occurred_at >= start,
                    CreditEntry.occurred_at < end,
                )
            )
        ).scalar_one()
        dues = (
            await db.execute(
                text(
                    "select"
                    " coalesce(sum(d.amount) filter (where d.kind = 'due'"
                    "   and t.occurred_at >= :start and t.occurred_at < :end), 0) as unpaid_today,"
                    " coalesce(sum(d.amount) filter (where d.kind = 'paid'"
                    "   and d.occurred_at >= :start and d.occurred_at < :end), 0) as paid_today,"
                    " coalesce(sum(case when d.kind = 'due' then d.amount else -d.amount end), 0) as owed"
                    " from public.purchase_dues d"
                    " join public.transactions t on t.id = d.transaction_id and t.business_id = d.business_id"
                    " where d.business_id = :b and t.status = 'posted'"
                ),
                {"b": business_id, "start": start, "end": end},
            )
        ).one()
        profit_cash = today_profit_cash(
            today_summary,
            Decimal(credit_sales),
            Decimal(credit_received),
            purchases_unpaid=Decimal(dues.unpaid_today),
            purchase_payments=Decimal(dues.paid_today),
            payables=Decimal(dues.owed),
        )
    return MoneyDashboard(
        today=today_summary,
        recent=[TransactionOut(**_transaction_out(row, items[row.Transaction.id])) for row in rows],
        today_profit_cash=profit_cash,
    )


def today_profit_cash(
    today: Summary,
    credit_sales: Decimal,
    credit_received: Decimal,
    purchases_unpaid: Decimal = ZERO,
    purchase_payments: Decimal = ZERO,
    payables: Decimal = ZERO,
) -> TodayProfitCash:
    """Profit and cash for the owner's dashboard; formulas on TodayProfitCash."""
    if today.purchases is None or today.cost_of_goods_sold is None:
        return TodayProfitCash()  # staff: no cost, profit or purchases (D12)
    credit_sales = credit_sales.quantize(ZERO)
    credit_received = credit_received.quantize(ZERO)
    gross_profit = today.sales - today.cost_of_goods_sold
    cash_sales = today.sales - credit_sales
    cash_in = cash_sales + today.income + credit_received
    purchases_unpaid = purchases_unpaid.quantize(ZERO)
    purchase_payments = purchase_payments.quantize(ZERO)
    cash_out = today.purchases - purchases_unpaid + purchase_payments + today.expenses
    return TodayProfitCash(
        purchases=today.purchases,
        purchases_unpaid=purchases_unpaid,
        purchase_payments=purchase_payments,
        payables=payables.quantize(ZERO),
        cost_of_goods_sold=today.cost_of_goods_sold,
        gross_profit=gross_profit,
        operating_profit=gross_profit + today.income - today.expenses,
        unpriced_items=today.unpriced_sale_lines,
        cash_sales=cash_sales,
        credit_sales=credit_sales,
        credit_received=credit_received,
        cash_in=cash_in,
        cash_out=cash_out,
        net_cash=cash_in - cash_out,
    )


# ── purchases paid later ────────────────────────────────────────────


def payment_hash(transaction_id: uuid.UUID, data: PurchasePaymentIn) -> str:
    body = json.dumps({"t": str(transaction_id), **data.model_dump()}, default=_canonical, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


async def pay_purchase(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    transaction_id: uuid.UUID,
    data: PurchasePaymentIn,
    idempotency_key: uuid.UUID,
    via: CreatedVia = "manual",
) -> TransactionDetailOut:
    role = await get_role(db, user, business_id)
    require_owner(role)
    try:
        await db.scalar(
            text(
                "select public.record_purchase_payment(:b, :t, :amount, :method, :note, :via, :key, :hash)"
            ),
            {
                "b": business_id,
                "t": transaction_id,
                "amount": data.amount,
                "method": data.payment_method,
                "note": data.note,
                "via": via,
                "key": idempotency_key,
                "hash": payment_hash(transaction_id, data),
            },
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_detail(db, business_id, transaction_id, role)


async def list_payables(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> PayablesOut:
    """Posted purchases with money still to pay, oldest first. Owner only."""
    role = await get_role(db, user, business_id)
    require_owner(role)
    rows = (
        await db.execute(
            text(
                "select d.transaction_id,"
                " coalesce(sum(d.amount) filter (where d.kind = 'due'), 0) as unpaid,"
                " coalesce(sum(d.amount) filter (where d.kind = 'paid'), 0) as paid"
                " from public.purchase_dues d"
                " join public.transactions t on t.id = d.transaction_id and t.business_id = d.business_id"
                " where d.business_id = :b and t.status = 'posted'"
                " group by d.transaction_id"
                " having coalesce(sum(case when d.kind = 'due' then d.amount else -d.amount end), 0) > 0"
            ),
            {"b": business_id},
        )
    ).all()
    owed = {row.transaction_id: (Decimal(row.unpaid), Decimal(row.paid)) for row in rows}
    if not owed:
        return PayablesOut(total_owed=ZERO, items=[])
    tx_rows = (
        await db.execute(
            _transaction_query(business_id)
            .where(Transaction.id.in_(list(owed)))
            .order_by(Transaction.occurred_at, Transaction.id)
        )
    ).all()
    items = await _load_items(db, business_id, [row.Transaction.id for row in tx_rows])
    out: list[PayableOut] = []
    for row in tx_rows:
        base = _transaction_out(row, items[row.Transaction.id])
        unpaid, paid = owed[row.Transaction.id]
        out.append(
            PayableOut(
                transaction_id=row.Transaction.id,
                occurred_at=base["occurred_at"],
                occurred_bs=base["occurred_bs"],
                party_name=base["party_name"],
                description=base["description"],
                total_amount=base["total_amount"],
                unpaid_at_purchase=unpaid,
                paid_later=paid,
                still_owed=unpaid - paid,
            )
        )
    return PayablesOut(total_owed=sum((p.still_owed for p in out), ZERO), items=out)
