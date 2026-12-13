"""PAN bills: bill_sequences, bills, bill_items + sale discounts

Phase 5 (docs/01-database-schema.md "PAN bills"; decisions D19–D22 in
docs/05-open-questions.md).

Integrity model:
  * Every bill belongs to a posted sale, so bills and the books always agree.
    A bill copies the sale's lines, discount and total; the seller details are
    copied from the business at issue, so later profile edits never change an
    old bill.
  * Bill numbers are gapless per business per Nepali fiscal year
    (Shrawan–Ashadh), e.g. 2083/84-000001. The counter row in bill_sequences
    is locked and incremented in the same database transaction that inserts
    the bill: a failure rolls both back, so numbers never skip or repeat. A
    Postgres SEQUENCE can't do this (it skips on rollback).
  * The fiscal year and bill date come from the database clock in Nepal time,
    never from the client. bs_fiscal_years holds the fiscal-year boundaries,
    generated from the same BS table as app/core/bs_calendar.py.
  * Bills are immutable. The only change is issued → cancelled, with a
    reason (owner only). Voiding a sale cancels its bill in the same step. A
    cancelled bill keeps its number; the sale can then be billed again under
    a new number.
  * Q15: the only bill-level charge is a discount, and it lives on the sale
    (transactions.discount_amount) so sales and profit include it. No VAT.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13
"""

import importlib.util
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

from alembic import op

from app.core import bs_calendar
from app.database.sql_script import split_sql

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _load_v4_sql() -> str:
    """Migration 0004's SQL: this migration patches three of its functions,
    and the downgrade restores them exactly."""
    path = Path(__file__).with_name("0004_bookkeeping.py")
    spec = importlib.util.spec_from_file_location("_bks_migration_0004", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.UPGRADE_SQL


_V4 = _load_v4_sql()


def _function(sql: str, name: str) -> str:
    """One `create function public.<name>(…) … $$;` block from a script."""
    start = sql.index(f"create function public.{name}(")
    end = sql.index("\n$$;", start) + len("\n$$;")
    return sql[start:end]


def _patch(source: str, replacements: list[tuple[str, str]]) -> str:
    for old, new in replacements:
        assert source.count(old) == 1, f"patch target not unique: {old[:60]!r}"
        source = source.replace(old, new)
    return source


OLD_RECORD = _function(_V4, "record_transaction")
OLD_VOID = _function(_V4, "void_transaction")
OLD_GUARD = _function(_V4, "guard_transaction_update")

RECORD_SIGNATURE_OLD = "uuid, text, jsonb, numeric, text, text, text, text, timestamptz, text, uuid, text"
RECORD_SIGNATURE = RECORD_SIGNATURE_OLD + ", numeric"

# A sale can carry a discount; total = Σ line totals − discount.
NEW_RECORD = _patch(
    OLD_RECORD,
    [
        ("    p_request_hash text\n) returns uuid", "    p_request_hash text,\n    p_discount numeric default 0\n) returns uuid"),
        (
            "    -- ── write ──\n",
            """    -- Q15: a discount on a sale, never more than the sale itself.
    if coalesce(p_discount, 0) <> 0 then
        if p_type <> 'sale' or p_discount < 0 or p_discount <> round(p_discount, 2) or p_discount > total then
            raise exception 'invalid_transaction';
        end if;
        total := total - p_discount;
    end if;

    -- ── write ──
""",
        ),
        (
            "        (business_id, type, occurred_at, total_amount, category,",
            "        (business_id, type, occurred_at, total_amount, discount_amount, category,",
        ),
        (
            "        (p_business_id, p_type, coalesce(p_occurred_at, now()), total, p_category,",
            "        (p_business_id, p_type, coalesce(p_occurred_at, now()), total, coalesce(p_discount, 0), p_category,",
        ),
    ],
)

# Voiding a sale also cancels its bill.
NEW_VOID = _patch(
    OLD_VOID,
    [
        (
            "    movement public.stock_movements;\nbegin",
            "    movement public.stock_movements;\n    old_bill public.bills;\n    cancelled_bill public.bills;\nbegin",
        ),
        (
            "    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)\n"
            "    values (tx.business_id, uid, 'void', 'transaction', tx.id, to_jsonb(tx), to_jsonb(voided), p_via);\n",
            """    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
    values (tx.business_id, uid, 'void', 'transaction', tx.id, to_jsonb(tx), to_jsonb(voided), p_via);

    -- A voided sale can't keep a valid bill.
    select * into old_bill from bills
    where business_id = tx.business_id and transaction_id = tx.id and status = 'issued'
    for update;
    if old_bill.id is not null then
        update bills
        set status = 'cancelled', cancelled_at = now(), cancelled_by = uid,
            cancel_reason = left('Sale voided: ' || btrim(p_reason), 300)
        where id = old_bill.id
        returning * into cancelled_bill;
        insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
        values (tx.business_id, uid, 'cancel', 'bill', old_bill.id, to_jsonb(old_bill), to_jsonb(cancelled_bill), p_via);
    end if;
""",
        ),
    ],
)

NEW_GUARD = _patch(
    OLD_GUARD,
    [
        ("new.total_amount, new.category", "new.total_amount, new.discount_amount, new.category"),
        ("old.total_amount, old.category", "old.total_amount, old.discount_amount, old.category"),
    ],
)


def _fiscal_years() -> str:
    """VALUES rows for bs_fiscal_years: Shrawan 1 to the day before the next
    Shrawan 1, clipped to the calendar the app supports."""
    rows = []
    for year in range(bs_calendar.FIRST_YEAR - 1, bs_calendar.LAST_YEAR + 1):
        starts = bs_calendar.FIRST_AD if year < bs_calendar.FIRST_YEAR else bs_calendar.to_ad(year, 4, 1)
        ends = (
            bs_calendar.to_ad(year + 1, 4, 1) - timedelta(days=1)
            if year + 1 <= bs_calendar.LAST_YEAR
            else bs_calendar.LAST_AD
        )
        rows.append(f"('{year}/{(year + 1) % 100:02d}', date '{starts}', date '{ends}')")
    return ",\n    ".join(rows)


UPGRADE_SQL = (
    r"""
-- ─────────────────────── sale discount (Q15) ───────────────────────

alter table public.transactions
    add column discount_amount numeric(14, 2) not null default 0 check (discount_amount >= 0),
    add constraint transactions_discount_sale_only check (type = 'sale' or discount_amount = 0);

drop function public.record_transaction("""
    + RECORD_SIGNATURE_OLD
    + """);
"""
    + NEW_RECORD
    + "\n\n"
    + NEW_GUARD.replace("create function", "create or replace function", 1)
    + r"""

-- ───────────────────────── fiscal years ─────────────────────────

create table public.bs_fiscal_years (
    fiscal_year text primary key check (fiscal_year ~ '^[0-9]{4}/[0-9]{2}$'),
    starts_on   date not null unique,
    ends_on     date not null unique,
    check (ends_on >= starts_on)
);
insert into public.bs_fiscal_years (fiscal_year, starts_on, ends_on) values
    """
    + _fiscal_years()
    + r""";

-- ───────────────────────────── tables ───────────────────────

create table public.bill_sequences (
    business_id uuid not null references public.businesses (id) on delete cascade,
    fiscal_year text not null references public.bs_fiscal_years (fiscal_year),
    last_number integer not null default 0 check (last_number >= 0),
    primary key (business_id, fiscal_year)
);

create table public.bills (
    id               uuid primary key default gen_random_uuid(),
    business_id      uuid not null references public.businesses (id) on delete cascade,
    transaction_id   uuid not null,
    fiscal_year      text not null references public.bs_fiscal_years (fiscal_year),
    sequence_no      integer not null check (sequence_no >= 1),
    bill_number      text not null,
    bill_date        date not null,
    issued_at        timestamptz not null default now(),
    issued_by        uuid not null references public.users (id),
    -- Seller snapshot, copied from the business at issue.
    seller_name      text not null,
    seller_name_ne   text,
    seller_pan       text not null check (seller_pan ~ '^[0-9]{9}$'),
    seller_address   text,
    seller_phone     text,
    -- Buyer: all optional ("customer information where applicable").
    customer_name    text check (customer_name is null or length(btrim(customer_name)) between 1 and 120),
    customer_pan     text check (customer_pan is null or customer_pan ~ '^[0-9]{9}$'),
    customer_address text check (customer_address is null or length(btrim(customer_address)) between 1 and 300),
    customer_phone   text check (customer_phone is null or customer_phone ~ '^\+?[0-9]{7,15}$'),
    payment_method   text not null check (payment_method in ('cash', 'qr_wallet', 'bank', 'other')),
    -- No VAT anywhere (brief §4).
    subtotal         numeric(14, 2) not null check (subtotal >= 0),
    discount_amount  numeric(14, 2) not null default 0 check (discount_amount >= 0),
    total_amount     numeric(14, 2) not null check (total_amount >= 0),
    status           text not null default 'issued' check (status in ('issued', 'cancelled')),
    cancelled_at     timestamptz,
    cancelled_by     uuid references public.users (id),
    cancel_reason    text check (cancel_reason is null or length(btrim(cancel_reason)) between 1 and 300),
    created_via      text not null default 'manual' check (created_via in ('manual', 'assistant_text', 'assistant_voice')),
    unique (business_id, id),
    unique (business_id, fiscal_year, sequence_no),
    unique (business_id, bill_number),
    foreign key (business_id, transaction_id) references public.transactions (business_id, id) on delete cascade,
    check (total_amount = subtotal - discount_amount),
    check ((status = 'cancelled') = (cancelled_at is not null and cancelled_by is not null and cancel_reason is not null))
);
-- One valid bill per sale; a cancelled one doesn't count.
create unique index bills_one_issued_per_sale_idx on public.bills (transaction_id) where status = 'issued';
create index bills_business_issued_idx on public.bills (business_id, issued_at desc, id desc);

create table public.bill_items (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references public.businesses (id) on delete cascade,
    bill_id     uuid not null,
    line_no     smallint not null check (line_no between 1 and 100),
    product_id  uuid,
    description text not null check (length(btrim(description)) between 1 and 120),
    unit        text not null check (unit in ('pcs', 'kg', 'g', 'ltr', 'ml', 'packet', 'box', 'plate', 'service')),
    quantity    numeric(14, 3) not null check (quantity > 0),
    unit_price  numeric(14, 2) not null check (unit_price >= 0),
    line_total  numeric(14, 2) not null check (line_total >= 0),
    unique (bill_id, line_no),
    foreign key (business_id, bill_id) references public.bills (business_id, id) on delete cascade,
    foreign key (business_id, product_id) references public.products (business_id, id)
);
create index bill_items_bill_idx on public.bill_items (business_id, bill_id);
create index bill_items_product_idx on public.bill_items (business_id, product_id);

-- ─────────────────────── immutability ─────────────────────

-- The only permitted change to a bill: issued → cancelled.
create function public.guard_bill_update() returns trigger
language plpgsql as $$
declare
    cancel_columns text[] := array['status', 'cancelled_at', 'cancelled_by', 'cancel_reason'];
begin
    if old.status = 'issued' and new.status = 'cancelled'
       and (to_jsonb(new) - cancel_columns) = (to_jsonb(old) - cancel_columns) then
        return new;
    end if;
    raise exception 'ledger_append_only';
end;
$$;

create trigger bills_append_only before update on public.bills
    for each row execute function public.guard_bill_update();
create trigger bill_items_append_only before update on public.bill_items
    for each row execute function public.reject_ledger_change();

-- ───────────────────────────── writes ──────────────────────

-- Issues a PAN bill for a posted sale. Returns its id.
-- Errors: not_authenticated, transaction_not_found, invalid_bill,
-- transaction_voided, already_billed, pan_required, calendar_out_of_range.
create function public.create_bill(
    p_transaction_id uuid,
    p_customer_name text,
    p_customer_pan text,
    p_customer_address text,
    p_customer_phone text,
    p_via text default 'manual'
) returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    tx public.transactions;
    biz public.businesses;
    fy public.bs_fiscal_years;
    today date := (now() at time zone 'Asia/Kathmandu')::date;
    next_number integer;
    items_total numeric;
    created public.bills;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;

    -- Locks the sale: a concurrent void, or a second bill for it, waits here.
    select * into tx from transactions where id = p_transaction_id for update;
    if tx.id is null or not public.is_member(tx.business_id)
       or (tx.type = 'purchase' and not public.is_owner(tx.business_id)) then
        raise exception 'transaction_not_found';
    end if;
    if tx.type <> 'sale' then
        raise exception 'invalid_bill';
    end if;
    if tx.status <> 'posted' then
        raise exception 'transaction_voided';
    end if;
    if exists (select 1 from bills
               where business_id = tx.business_id and transaction_id = tx.id and status = 'issued') then
        raise exception 'already_billed';
    end if;
    if (p_customer_name is not null and length(btrim(p_customer_name)) > 120)
       or (p_customer_pan is not null and p_customer_pan !~ '^[0-9]{9}$')
       or (p_customer_address is not null and length(btrim(p_customer_address)) > 300)
       or (p_customer_phone is not null and p_customer_phone !~ '^\+?[0-9]{7,15}$')
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_bill';
    end if;

    select * into biz from businesses where id = tx.business_id;
    if biz.pan_number is null then
        raise exception 'pan_required';
    end if;

    select * into fy from bs_fiscal_years where today between starts_on and ends_on;
    if fy.fiscal_year is null then
        raise exception 'calendar_out_of_range';
    end if;

    -- Gapless numbering: the counter row stays locked until this transaction
    -- commits; a rollback undoes the increment together with the bill.
    insert into bill_sequences (business_id, fiscal_year) values (tx.business_id, fy.fiscal_year)
    on conflict do nothing;
    update bill_sequences set last_number = last_number + 1
    where business_id = tx.business_id and fiscal_year = fy.fiscal_year
    returning last_number into next_number;

    select coalesce(sum(line_total), 0) into items_total
    from transaction_items where business_id = tx.business_id and transaction_id = tx.id;

    insert into bills
        (business_id, transaction_id, fiscal_year, sequence_no, bill_number, bill_date, issued_by,
         seller_name, seller_name_ne, seller_pan, seller_address, seller_phone,
         customer_name, customer_pan, customer_address, customer_phone, payment_method,
         subtotal, discount_amount, total_amount, created_via)
    values
        (tx.business_id, tx.id, fy.fiscal_year, next_number,
         fy.fiscal_year || '-' || lpad(next_number::text, 6, '0'), today, uid,
         biz.name, biz.name_ne, biz.pan_number, biz.address, biz.phone,
         coalesce(nullif(btrim(p_customer_name), ''), tx.party_name), p_customer_pan,
         nullif(btrim(p_customer_address), ''), p_customer_phone, tx.payment_method,
         items_total, tx.discount_amount, tx.total_amount, p_via)
    returning * into created;

    insert into bill_items
        (business_id, bill_id, line_no, product_id, description, unit, quantity, unit_price, line_total)
    select tx.business_id, created.id, line_no, product_id, product_name, unit, quantity, unit_price, line_total
    from transaction_items
    where business_id = tx.business_id and transaction_id = tx.id;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after, channel)
    values (tx.business_id, uid, 'create', 'bill', created.id, to_jsonb(created), p_via);

    return created.id;
end;
$$;

-- Cancels a bill, keeping its number. Owner only.
-- Errors: not_authenticated, bill_not_found, forbidden, already_cancelled, invalid_bill.
create function public.cancel_bill(p_bill_id uuid, p_reason text, p_via text default 'manual')
returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    bill public.bills;
    cancelled public.bills;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    select * into bill from bills where id = p_bill_id for update;
    if bill.id is null or not public.is_member(bill.business_id) then
        raise exception 'bill_not_found';
    end if;
    if not public.is_owner(bill.business_id) then
        raise exception 'forbidden';
    end if;
    if bill.status = 'cancelled' then
        raise exception 'already_cancelled';
    end if;
    if length(btrim(coalesce(p_reason, ''))) not between 1 and 300
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_bill';
    end if;

    update bills
    set status = 'cancelled', cancelled_at = now(), cancelled_by = uid, cancel_reason = btrim(p_reason)
    where id = bill.id
    returning * into cancelled;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
    values (bill.business_id, uid, 'cancel', 'bill', bill.id, to_jsonb(bill), to_jsonb(cancelled), p_via);
    return bill.id;
end;
$$;

"""
    + NEW_VOID.replace("create function", "create or replace function", 1)
    + r"""

-- ─────────────────────── row level security ──────────────────────

alter table public.bs_fiscal_years enable row level security;
alter table public.bill_sequences  enable row level security;
alter table public.bills           enable row level security;
alter table public.bill_items      enable row level security;

create policy bs_fiscal_years_select on public.bs_fiscal_years for select to authenticated using (true);
-- Bills are for sales, which staff can see too.
create policy bills_select on public.bills for select to authenticated
    using (public.is_member(business_id));
create policy bill_items_select on public.bill_items for select to authenticated
    using (public.is_member(business_id));
-- bill_sequences: no policies — reachable only through create_bill().

-- ───────────────────────────── grants ────────────────────

revoke all on public.bs_fiscal_years, public.bill_sequences, public.bills, public.bill_items
    from anon, authenticated;
grant select on public.bs_fiscal_years, public.bills, public.bill_items to authenticated;

revoke all on function public.guard_bill_update(),
    public.record_transaction("""
    + RECORD_SIGNATURE
    + r"""),
    public.create_bill(uuid, text, text, text, text, text),
    public.cancel_bill(uuid, text, text)
    from public, anon;

grant execute on function
    public.record_transaction("""
    + RECORD_SIGNATURE
    + r"""),
    public.create_bill(uuid, text, text, text, text, text),
    public.cancel_bill(uuid, text, text)
    to authenticated;
"""
)

DOWNGRADE_SQL = (
    r"""
drop function if exists public.cancel_bill(uuid, text, text);
drop function if exists public.create_bill(uuid, text, text, text, text, text);
drop function if exists public.record_transaction("""
    + RECORD_SIGNATURE
    + """);
"""
    + OLD_RECORD
    + "\n\n"
    + OLD_VOID.replace("create function", "create or replace function", 1)
    + "\n\n"
    + OLD_GUARD.replace("create function", "create or replace function", 1)
    + r"""

revoke all on function public.record_transaction("""
    + RECORD_SIGNATURE_OLD
    + r""") from public, anon;
grant execute on function public.record_transaction("""
    + RECORD_SIGNATURE_OLD
    + r""") to authenticated;

drop table if exists public.bill_items;
drop table if exists public.bills;
drop table if exists public.bill_sequences;
drop table if exists public.bs_fiscal_years;
drop function if exists public.guard_bill_update();
alter table public.transactions
    drop constraint if exists transactions_discount_sale_only,
    drop column if exists discount_amount;
"""
)


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
