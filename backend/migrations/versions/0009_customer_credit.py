"""customer credit (udhaaro / बाँकी): customers, credit_entries + RLS

Integrity model (same rules as the money ledger in 0004):
  * `credit_entries` is an append-only ledger per customer. 'given' adds to
    what the customer owes; 'received' is a payment that reduces it. A
    customer's balance is always computed from the posted entries, never
    stored, so it can't drift.
  * Nobody inserts or updates these tables directly: record_credit_entry()
    and void_credit_entry() do all writes, with an audit entry each.
  * An entry is never edited or deleted. The only change is posted → voided
    (owner only), enforced by a trigger for every role.
  * A sale can be made on credit (payment_method 'credit'). Its 'given'
    entry is linked to the sale and copies the sale's total from the
    database, never from the client. Voiding the sale voids that entry in
    the same step; the entry itself can't be voided on its own.
  * A payment can't be more than the customer owes (typo guard: 5000 for
    500). The customer row is locked while checking, so two payments at the
    same moment can't both pass.
  * Standalone entries carry an Idempotency-Key like transactions do.

Roles: owner and staff both keep the credit book (the helper at the counter
gives udhaaro too). Voiding is owner-only.

Revision ID: 0009
Revises: 0008
"""

import importlib.util
from pathlib import Path

from alembic import op

from app.database.sql_script import split_sql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _load_v5():
    """Migration 0005's module: this migration patches two of its functions,
    and the downgrade restores them exactly."""
    path = Path(__file__).with_name("0005_bills.py")
    spec = importlib.util.spec_from_file_location("_bks_migration_0005", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_V5 = _load_v5()
_patch = _V5._patch
RECORD_SIGNATURE = _V5.RECORD_SIGNATURE

OLD_METHODS = "('cash', 'qr_wallet', 'bank', 'other')"
NEW_METHODS = "('cash', 'qr_wallet', 'bank', 'other', 'credit')"

OLD_RECORD = _V5.NEW_RECORD.replace("create function", "create or replace function", 1)
OLD_VOID = _V5.NEW_VOID.replace("create function", "create or replace function", 1)

# A sale may be on credit; purchases, income and expenses may not.
NEW_RECORD = _patch(
    OLD_RECORD,
    [
        (
            f"    if p_payment_method is null or p_payment_method not in {OLD_METHODS}\n",
            f"    if p_payment_method is null or p_payment_method not in {NEW_METHODS}\n"
            "       or (p_payment_method = 'credit' and p_type <> 'sale')\n",
        ),
    ],
)

# Voiding a credit sale voids the credit it created.
NEW_VOID = _patch(
    OLD_VOID,
    [
        (
            "    old_bill public.bills;\n",
            "    old_bill public.bills;\n    old_credit public.credit_entries;\n    voided_credit public.credit_entries;\n",
        ),
        (
            "    -- A voided sale can't keep a valid bill.\n",
            """    -- A voided credit sale no longer adds to what the customer owes.
    for old_credit in
        select * from credit_entries
        where business_id = tx.business_id and transaction_id = tx.id and status = 'posted'
        for update
    loop
        update credit_entries
        set status = 'voided', voided_at = now(), voided_by = uid,
            void_reason = left('Sale voided: ' || btrim(p_reason), 300)
        where id = old_credit.id
        returning * into voided_credit;
        insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
        values (tx.business_id, uid, 'void', 'credit_entry', old_credit.id, to_jsonb(old_credit),
                to_jsonb(voided_credit), p_via);
    end loop;

    -- A voided sale can't keep a valid bill.
""",
        ),
    ],
)

UPGRADE_SQL = (
    r"""
-- ───────────────────── 'credit' payment method ─────────────────────

alter table public.transactions drop constraint transactions_payment_method_check;
alter table public.transactions add constraint transactions_payment_method_check
    check (payment_method in ('cash', 'qr_wallet', 'bank', 'other', 'credit'));
alter table public.transactions add constraint transactions_credit_sale_only
    check (payment_method <> 'credit' or type = 'sale');
alter table public.bills drop constraint bills_payment_method_check;
alter table public.bills add constraint bills_payment_method_check
    check (payment_method in ('cash', 'qr_wallet', 'bank', 'other', 'credit'));

-- ───────────────────────────── tables ─────────────────────────────

create table public.customers (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references public.businesses (id) on delete cascade,
    name        text not null check (name = btrim(name) and length(name) between 1 and 120),
    phone       text check (phone is null or phone ~ '^[0-9]{10}$'),
    address     text check (address is null or length(btrim(address)) between 1 and 300),
    note        text check (note is null or length(note) <= 300),
    created_by  uuid not null references public.users (id),
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    unique (business_id, id)
);
create unique index customers_name_idx on public.customers (business_id, lower(name));

create trigger customers_set_updated_at before update on public.customers
    for each row execute function public.set_updated_at();

create table public.credit_entries (
    id             uuid primary key default gen_random_uuid(),
    business_id    uuid not null references public.businesses (id) on delete cascade,
    customer_id    uuid not null,
    kind           text not null check (kind in ('given', 'received')),
    amount         numeric(14, 2) not null check (amount > 0 and amount < 1e12),
    occurred_at    timestamptz not null default now(),
    -- How a payment came in ('received' only).
    payment_method text check (payment_method in ('cash', 'qr_wallet', 'bank', 'other')),
    note           text check (note is null or length(note) <= 300),
    -- The credit sale this came from ('given' only).
    transaction_id uuid,
    status         text not null default 'posted' check (status in ('posted', 'voided')),
    voided_at      timestamptz,
    voided_by      uuid references public.users (id),
    void_reason    text check (void_reason is null or length(btrim(void_reason)) between 1 and 300),
    created_by     uuid not null references public.users (id),
    created_via    text not null default 'manual' check (created_via in ('manual', 'assistant_text', 'assistant_voice')),
    created_at     timestamptz not null default now(),
    unique (business_id, id),
    -- NO ACTION: a customer with entries can't be deleted.
    foreign key (business_id, customer_id) references public.customers (business_id, id),
    foreign key (business_id, transaction_id) references public.transactions (business_id, id),
    check ((kind = 'received') = (payment_method is not null)),
    check (kind = 'given' or transaction_id is null),
    check ((status = 'voided') = (voided_at is not null and voided_by is not null and void_reason is not null))
);
create index credit_entries_customer_idx on public.credit_entries (business_id, customer_id, occurred_at desc, id desc);
create unique index credit_entries_transaction_idx on public.credit_entries (transaction_id)
    where transaction_id is not null;

-- Standalone entries reuse the duplicate protection of 0004.
alter table public.idempotency_keys add column credit_entry_id uuid;
alter table public.idempotency_keys add constraint idempotency_keys_credit_entry_fkey
    foreign key (business_id, credit_entry_id) references public.credit_entries (business_id, id) on delete cascade;

-- ─────────────────────── append-only guarantees ─────────────────────

create function public.guard_credit_entry_update() returns trigger
language plpgsql as $$
begin
    if old.status = 'posted' and new.status = 'voided'
       and (new.id, new.business_id, new.customer_id, new.kind, new.amount, new.occurred_at, new.payment_method,
            new.note, new.transaction_id, new.created_by, new.created_via, new.created_at)
           is not distinct from
           (old.id, old.business_id, old.customer_id, old.kind, old.amount, old.occurred_at, old.payment_method,
            old.note, old.transaction_id, old.created_by, old.created_via, old.created_at) then
        return new;
    end if;
    raise exception 'ledger_append_only';
end;
$$;

create trigger credit_entries_append_only before update on public.credit_entries
    for each row execute function public.guard_credit_entry_update();

-- ───────────────────────────── writes ──────────────────────────────

-- Adds a customer. Members. Errors: not_authenticated, business_not_found,
-- invalid_customer, duplicate customer name (customers_name_idx).
create function public.create_customer(
    p_business_id uuid, p_name text, p_phone text, p_address text, p_note text
) returns public.customers
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    created public.customers;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if p_business_id is null or not public.is_member(p_business_id) then
        raise exception 'business_not_found';
    end if;
    if length(btrim(coalesce(p_name, ''))) not between 1 and 120 then
        raise exception 'invalid_customer';
    end if;

    insert into customers (business_id, name, phone, address, note, created_by)
    values (p_business_id, btrim(p_name), nullif(btrim(p_phone), ''), nullif(btrim(p_address), ''),
            nullif(btrim(p_note), ''), uid)
    returning * into created;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after)
    values (p_business_id, uid, 'create', 'customer', created.id, to_jsonb(created));
    return created;
end;
$$;

-- Changes a customer's details (never their entries). Members.
create function public.update_customer(
    p_customer_id uuid, p_name text, p_phone text, p_address text, p_note text
) returns public.customers
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    old_row public.customers;
    new_row public.customers;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    select * into old_row from customers where id = p_customer_id for update;
    if old_row.id is null or not public.is_member(old_row.business_id) then
        raise exception 'customer_not_found';
    end if;
    if length(btrim(coalesce(p_name, ''))) not between 1 and 120 then
        raise exception 'invalid_customer';
    end if;

    update customers
    set name = btrim(p_name), phone = nullif(btrim(p_phone), ''), address = nullif(btrim(p_address), ''),
        note = nullif(btrim(p_note), '')
    where id = old_row.id
    returning * into new_row;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after)
    values (old_row.business_id, uid, 'update', 'customer', old_row.id, to_jsonb(old_row), to_jsonb(new_row));
    return new_row;
end;
$$;

-- Records credit given or a payment received. Returns the entry id.
--   Linked to a credit sale (p_transaction_id): kind 'given'; amount and date
--   come from the sale; calling again for the same sale returns the same entry.
--   Standalone: needs an amount, and an idempotency key + request hash.
-- Errors: not_authenticated, business_not_found, customer_not_found,
-- transaction_not_found, invalid_credit, exceeds_balance, idempotency_conflict.
create function public.record_credit_entry(
    p_business_id uuid,
    p_customer_id uuid,
    p_kind text,
    p_amount numeric,
    p_payment_method text,
    p_note text,
    p_occurred_at timestamptz,
    p_transaction_id uuid,
    p_via text,
    p_idempotency_key uuid,
    p_request_hash text
) returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    customer public.customers;
    tx public.transactions;
    existing public.idempotency_keys;
    existing_id uuid;
    v_amount numeric := p_amount;
    happened timestamptz := coalesce(p_occurred_at, now());
    owed numeric;
    created public.credit_entries;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if p_business_id is null or not public.is_member(p_business_id) then
        raise exception 'business_not_found';
    end if;
    -- Locked: balance checks below see every earlier payment.
    select * into customer from customers
    where id = p_customer_id and business_id = p_business_id
    for update;
    if customer.id is null then
        raise exception 'customer_not_found';
    end if;
    if p_kind is null or p_kind not in ('given', 'received')
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice')
       or (p_kind = 'received') <> (p_payment_method is not null)
       or (p_payment_method is not null and p_payment_method not in ('cash', 'qr_wallet', 'bank', 'other'))
       or (p_occurred_at is not null and p_occurred_at > now() + interval '10 minutes')
       or length(coalesce(p_note, '')) > 300 then
        raise exception 'invalid_credit';
    end if;

    if p_transaction_id is not null then
        select * into tx from transactions where id = p_transaction_id and business_id = p_business_id;
        if tx.id is null then
            raise exception 'transaction_not_found';
        end if;
        if p_kind <> 'given' or p_amount is not null or tx.type <> 'sale' or tx.payment_method <> 'credit'
           or tx.status <> 'posted' then
            raise exception 'invalid_credit';
        end if;
        select id into existing_id from credit_entries where transaction_id = tx.id;
        if existing_id is not null then
            return existing_id;
        end if;
        v_amount := tx.total_amount;
        happened := tx.occurred_at;
        if v_amount <= 0 then
            raise exception 'invalid_credit';
        end if;
    else
        if v_amount is null or v_amount <= 0 or v_amount <> round(v_amount, 2) or v_amount >= 1e12
           or p_idempotency_key is null or p_request_hash is null then
            raise exception 'invalid_credit';
        end if;

        delete from idempotency_keys
        where business_id = p_business_id and created_at < now() - interval '48 hours';
        insert into idempotency_keys (business_id, created_by, key, endpoint, request_hash)
        values (p_business_id, uid, p_idempotency_key, 'credit_entries', p_request_hash)
        on conflict do nothing;
        if not found then
            select * into existing from idempotency_keys
            where business_id = p_business_id and created_by = uid and key = p_idempotency_key;
            if existing.endpoint <> 'credit_entries' or existing.request_hash <> p_request_hash
               or existing.credit_entry_id is null then
                raise exception 'idempotency_conflict';
            end if;
            return existing.credit_entry_id;
        end if;

        if p_kind = 'received' then
            select coalesce(sum(case when kind = 'given' then e.amount else -e.amount end), 0) into owed
            from credit_entries e
            where e.business_id = p_business_id and e.customer_id = customer.id and e.status = 'posted';
            if v_amount > owed then
                raise exception 'exceeds_balance';
            end if;
        end if;
    end if;

    insert into credit_entries
        (business_id, customer_id, kind, amount, occurred_at, payment_method, note, transaction_id,
         created_by, created_via)
    values
        (p_business_id, customer.id, p_kind, v_amount, happened, p_payment_method, nullif(btrim(p_note), ''),
         p_transaction_id, uid, p_via)
    returning * into created;

    if p_transaction_id is null then
        update idempotency_keys set credit_entry_id = created.id
        where business_id = p_business_id and created_by = uid and key = p_idempotency_key;
    end if;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after, channel)
    values (p_business_id, uid, 'create', 'credit_entry', created.id, to_jsonb(created), p_via);
    return created.id;
end;
$$;

-- Voids a standalone entry. Owner only; an entry from a credit sale is voided
-- by voiding the sale. Errors: credit_entry_not_found, forbidden,
-- already_voided, void_the_sale, invalid_credit.
create function public.void_credit_entry(p_entry_id uuid, p_reason text, p_via text default 'manual')
returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    entry public.credit_entries;
    voided public.credit_entries;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    select * into entry from credit_entries where id = p_entry_id for update;
    if entry.id is null or not public.is_member(entry.business_id) then
        raise exception 'credit_entry_not_found';
    end if;
    if not public.is_owner(entry.business_id) then
        raise exception 'forbidden';
    end if;
    if entry.status = 'voided' then
        raise exception 'already_voided';
    end if;
    if entry.transaction_id is not null then
        raise exception 'void_the_sale';
    end if;
    if length(btrim(coalesce(p_reason, ''))) not between 1 and 300
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_credit';
    end if;

    update credit_entries
    set status = 'voided', voided_at = now(), voided_by = uid, void_reason = btrim(p_reason)
    where id = entry.id
    returning * into voided;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
    values (entry.business_id, uid, 'void', 'credit_entry', entry.id, to_jsonb(entry), to_jsonb(voided), p_via);
    return entry.id;
end;
$$;

"""
    + NEW_RECORD
    + "\n\n"
    + NEW_VOID
    + r"""

-- ─────────────────────── row level security ──────────────────────

alter table public.customers      enable row level security;
alter table public.credit_entries enable row level security;

create policy customers_select on public.customers for select to authenticated
    using (public.is_member(business_id));
create policy credit_entries_select on public.credit_entries for select to authenticated
    using (public.is_member(business_id));

-- ───────────────────────────── grants ────────────────────

revoke all on public.customers, public.credit_entries from anon, authenticated;
grant select on public.customers, public.credit_entries to authenticated;

revoke all on function public.guard_credit_entry_update(),
    public.create_customer(uuid, text, text, text, text),
    public.update_customer(uuid, text, text, text, text),
    public.record_credit_entry(uuid, uuid, text, numeric, text, text, timestamptz, uuid, text, uuid, text),
    public.void_credit_entry(uuid, text, text)
    from public, anon;

grant execute on function
    public.create_customer(uuid, text, text, text, text),
    public.update_customer(uuid, text, text, text, text),
    public.record_credit_entry(uuid, uuid, text, numeric, text, text, timestamptz, uuid, text, uuid, text),
    public.void_credit_entry(uuid, text, text)
    to authenticated;
"""
)

DOWNGRADE_SQL = (
    OLD_RECORD
    + "\n\n"
    + OLD_VOID
    + r"""

drop function if exists public.void_credit_entry(uuid, text, text);
drop function if exists public.record_credit_entry(uuid, uuid, text, numeric, text, text, timestamptz, uuid, text, uuid, text);
drop function if exists public.update_customer(uuid, text, text, text, text);
drop function if exists public.create_customer(uuid, text, text, text, text);

alter table public.idempotency_keys drop constraint if exists idempotency_keys_credit_entry_fkey;
alter table public.idempotency_keys drop column if exists credit_entry_id;
drop table if exists public.credit_entries;
drop function if exists public.guard_credit_entry_update();
drop table if exists public.customers;

-- Credit sales become 'other' so the narrower checks hold again.
alter table public.transactions drop constraint if exists transactions_credit_sale_only;
alter table public.transactions drop constraint transactions_payment_method_check;
alter table public.bills drop constraint bills_payment_method_check;
alter table public.transactions disable trigger transactions_append_only;
update public.transactions set payment_method = 'other' where payment_method = 'credit';
alter table public.transactions enable trigger transactions_append_only;
alter table public.bills disable trigger user;
update public.bills set payment_method = 'other' where payment_method = 'credit';
alter table public.bills enable trigger user;
alter table public.transactions add constraint transactions_payment_method_check
    check (payment_method in ('cash', 'qr_wallet', 'bank', 'other'));
alter table public.bills add constraint bills_payment_method_check
    check (payment_method in ('cash', 'qr_wallet', 'bank', 'other'));
"""
)


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
