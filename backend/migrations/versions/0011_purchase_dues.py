"""purchase dues: a purchase paid in part (or later), and later payments

A shop often brings stock home and pays the supplier part now, the rest later.
No supplier book: each purchase simply remembers what was left to pay, and
later payments are recorded against that purchase.

Integrity model (same rules as the other ledgers):
  * `purchase_dues` is append-only. Kind 'due' is what was left unpaid when
    the purchase was recorded (at most one per purchase, amount computed from
    the purchase total in the database). Kind 'paid' is a later payment.
    What is still owed is always computed: due − posted payments.
  * Nobody inserts or updates directly: record_purchase_due() and
    record_purchase_payment() do the writes, with an audit entry each.
  * A payment can't be more than is still owed; the purchase row is locked
    while checking, so two payments at the same moment can't both pass.
  * A voided purchase owes nothing (reads only count posted purchases).
  * Later payments carry an Idempotency-Key like transactions do.

Roles: purchases are owner-only, so is everything here (D12).

Revision ID: 0011
Revises: 0010
"""

from alembic import op

from app.database.sql_script import split_sql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


UPGRADE_SQL = r"""
create table public.purchase_dues (
    id             uuid primary key default gen_random_uuid(),
    business_id    uuid not null references public.businesses (id) on delete cascade,
    transaction_id uuid not null,
    kind           text not null check (kind in ('due', 'paid')),
    amount         numeric(14, 2) not null check (amount > 0 and amount < 1e12),
    occurred_at    timestamptz not null default now(),
    -- How a later payment was made ('paid' only).
    payment_method text check (payment_method in ('cash', 'qr_wallet', 'bank', 'other')),
    note           text check (note is null or length(note) <= 300),
    created_by     uuid not null references public.users (id),
    created_via    text not null default 'manual' check (created_via in ('manual', 'assistant_text', 'assistant_voice')),
    created_at     timestamptz not null default now(),
    unique (business_id, id),
    foreign key (business_id, transaction_id) references public.transactions (business_id, id) on delete cascade,
    check ((kind = 'paid') = (payment_method is not null))
);
create unique index purchase_dues_one_due_idx on public.purchase_dues (transaction_id) where kind = 'due';
create index purchase_dues_transaction_idx on public.purchase_dues (business_id, transaction_id);
create index purchase_dues_time_idx on public.purchase_dues (business_id, occurred_at);

alter table public.idempotency_keys add column purchase_due_id uuid;
alter table public.idempotency_keys add constraint idempotency_keys_purchase_due_fkey
    foreign key (business_id, purchase_due_id) references public.purchase_dues (business_id, id) on delete cascade;

create trigger purchase_dues_append_only before update on public.purchase_dues
    for each row execute function public.reject_ledger_change();

-- Records what was left unpaid on a purchase: total − p_amount_paid.
-- Returns the entry id, or null when it was paid in full. Calling again for
-- the same purchase with the same amount returns the same entry.
-- Errors: not_authenticated, business_not_found, forbidden,
-- transaction_not_found, invalid_payment, paid_exceeds_total, idempotency_conflict.
create function public.record_purchase_due(
    p_business_id uuid, p_transaction_id uuid, p_amount_paid numeric, p_via text
) returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    tx public.transactions;
    v_due numeric;
    existing public.purchase_dues;
    created public.purchase_dues;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if p_business_id is null or not public.is_member(p_business_id) then
        raise exception 'business_not_found';
    end if;
    if not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;
    select * into tx from transactions
    where id = p_transaction_id and business_id = p_business_id
    for update;
    if tx.id is null then
        raise exception 'transaction_not_found';
    end if;
    if tx.type <> 'purchase' or tx.status <> 'posted' or p_amount_paid is null or p_amount_paid < 0
       or p_amount_paid <> round(p_amount_paid, 2)
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_payment';
    end if;
    if p_amount_paid > tx.total_amount then
        raise exception 'paid_exceeds_total';
    end if;
    v_due := tx.total_amount - p_amount_paid;

    select * into existing from purchase_dues where transaction_id = tx.id and kind = 'due';
    if existing.id is not null then
        if existing.amount <> v_due then
            raise exception 'idempotency_conflict';
        end if;
        return existing.id;
    end if;
    if v_due = 0 then
        return null;
    end if;

    insert into purchase_dues (business_id, transaction_id, kind, amount, occurred_at, created_by, created_via)
    values (p_business_id, tx.id, 'due', v_due, tx.occurred_at, uid, p_via)
    returning * into created;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after, channel)
    values (p_business_id, uid, 'create', 'purchase_due', created.id, to_jsonb(created), p_via);
    return created.id;
end;
$$;

-- Records a later payment on a purchase. Returns the entry id.
-- Errors: not_authenticated, business_not_found, forbidden,
-- transaction_not_found, invalid_payment, nothing_due, exceeds_due,
-- idempotency_conflict.
create function public.record_purchase_payment(
    p_business_id uuid,
    p_transaction_id uuid,
    p_amount numeric,
    p_payment_method text,
    p_note text,
    p_via text,
    p_idempotency_key uuid,
    p_request_hash text
) returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    tx public.transactions;
    existing public.idempotency_keys;
    owed numeric;
    created public.purchase_dues;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if p_business_id is null or not public.is_member(p_business_id) then
        raise exception 'business_not_found';
    end if;
    if not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;
    -- Locked: the balance check below sees every earlier payment.
    select * into tx from transactions
    where id = p_transaction_id and business_id = p_business_id
    for update;
    if tx.id is null or tx.type <> 'purchase' then
        raise exception 'transaction_not_found';
    end if;
    if p_amount is null or p_amount <= 0 or p_amount <> round(p_amount, 2) or p_amount >= 1e12
       or p_payment_method is null or p_payment_method not in ('cash', 'qr_wallet', 'bank', 'other')
       or length(coalesce(p_note, '')) > 300
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice')
       or p_idempotency_key is null or p_request_hash is null then
        raise exception 'invalid_payment';
    end if;

    delete from idempotency_keys
    where business_id = p_business_id and created_at < now() - interval '48 hours';
    insert into idempotency_keys (business_id, created_by, key, endpoint, request_hash)
    values (p_business_id, uid, p_idempotency_key, 'purchase_payments', p_request_hash)
    on conflict do nothing;
    if not found then
        select * into existing from idempotency_keys
        where business_id = p_business_id and created_by = uid and key = p_idempotency_key;
        if existing.endpoint <> 'purchase_payments' or existing.request_hash <> p_request_hash
           or existing.purchase_due_id is null then
            raise exception 'idempotency_conflict';
        end if;
        return existing.purchase_due_id;
    end if;

    if tx.status <> 'posted' then
        raise exception 'nothing_due';
    end if;
    select coalesce(sum(case when kind = 'due' then amount else -amount end), 0) into owed
    from purchase_dues where business_id = p_business_id and transaction_id = tx.id;
    if owed <= 0 then
        raise exception 'nothing_due';
    end if;
    if p_amount > owed then
        raise exception 'exceeds_due';
    end if;

    insert into purchase_dues
        (business_id, transaction_id, kind, amount, payment_method, note, created_by, created_via)
    values
        (p_business_id, tx.id, 'paid', p_amount, p_payment_method, nullif(btrim(p_note), ''), uid, p_via)
    returning * into created;

    update idempotency_keys set purchase_due_id = created.id
    where business_id = p_business_id and created_by = uid and key = p_idempotency_key;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after, channel)
    values (p_business_id, uid, 'create', 'purchase_payment', created.id, to_jsonb(created), p_via);
    return created.id;
end;
$$;

alter table public.purchase_dues enable row level security;
create policy purchase_dues_select on public.purchase_dues for select to authenticated
    using (public.is_owner(business_id));

revoke all on public.purchase_dues from anon, authenticated;
grant select on public.purchase_dues to authenticated;

revoke all on function
    public.record_purchase_due(uuid, uuid, numeric, text),
    public.record_purchase_payment(uuid, uuid, numeric, text, text, text, uuid, text)
    from public, anon;
grant execute on function
    public.record_purchase_due(uuid, uuid, numeric, text),
    public.record_purchase_payment(uuid, uuid, numeric, text, text, text, uuid, text)
    to authenticated;
"""

DOWNGRADE_SQL = r"""
drop function if exists public.record_purchase_payment(uuid, uuid, numeric, text, text, text, uuid, text);
drop function if exists public.record_purchase_due(uuid, uuid, numeric, text);
alter table public.idempotency_keys drop constraint if exists idempotency_keys_purchase_due_fkey;
alter table public.idempotency_keys drop column if exists purchase_due_id;
drop table if exists public.purchase_dues;
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
