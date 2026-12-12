"""bookkeeping: transactions, transaction_items, idempotency_keys + RLS

Phase 4 (docs/01-database-schema.md §3 "Bookkeeping").

Integrity model:
  * `transactions` is the single money ledger (D14: expenses are rows with
    type = 'expense'). Totals are computed here from the items — never taken
    from the client.
  * Nobody inserts or updates these tables directly. record_transaction() and
    void_transaction() do all writes, each as one atomic unit: ledger row,
    items, stock movements, inventory cache and audit entry together.
  * A transaction is never edited or deleted. The only change allowed is
    posted → voided (D17), enforced by a trigger for every role; voiding
    books opposite 'void_reversal' stock movements.
  * Duplicate protection (§12): every create carries a client-generated
    Idempotency-Key. The same key + same request returns the original
    transaction; the same key with a different request is refused. Keys are
    kept for 48 hours.

Roles (Q4): staff record sales and expenses; purchases (which move stock and
reveal cost prices) and other income are owner-only, as is voiding. Staff
can't see purchase transactions at all (D12).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-13
"""

from collections.abc import Sequence

from alembic import op

from app.database.sql_script import split_sql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UPGRADE_SQL = r"""
-- ───────────────────────────── tables ─────────────────────────────

create table public.transactions (
    id             uuid primary key default gen_random_uuid(),
    business_id    uuid not null references public.businesses (id) on delete cascade,
    type           text not null check (type in ('sale', 'purchase', 'income', 'expense')),
    occurred_at    timestamptz not null default now(),
    total_amount   numeric(14, 2) not null check (total_amount >= 0),
    -- Income / expense only (see record_transaction for the per-type lists).
    category       text check (category in ('rent', 'salary', 'transport', 'utilities', 'supplies', 'repairs',
                                            'marketing', 'service', 'commission', 'interest', 'other')),
    payment_method text not null default 'cash' check (payment_method in ('cash', 'qr_wallet', 'bank', 'other')),
    party_name     text check (party_name is null or length(btrim(party_name)) between 1 and 120),
    note           text check (note is null or length(note) <= 300),
    status         text not null default 'posted' check (status in ('posted', 'voided')),
    voided_at      timestamptz,
    voided_by      uuid references public.users (id),
    void_reason    text check (void_reason is null or length(btrim(void_reason)) between 1 and 300),
    created_by     uuid not null references public.users (id),
    created_via    text not null default 'manual' check (created_via in ('manual', 'assistant_text', 'assistant_voice')),
    created_at     timestamptz not null default now(),
    updated_at     timestamptz not null default now(),
    unique (business_id, id),
    check ((type in ('income', 'expense')) = (category is not null)),
    check ((status = 'voided') = (voided_at is not null and voided_by is not null and void_reason is not null))
);
create index transactions_business_time_idx on public.transactions (business_id, occurred_at desc, id desc);
create index transactions_business_type_time_idx on public.transactions (business_id, type, occurred_at);

create table public.transaction_items (
    id                uuid primary key default gen_random_uuid(),
    -- Direct cascade from businesses (not only via transactions): deleting a
    -- business must remove its items in the same pass as its products, or
    -- the product FK below would block the delete.
    business_id       uuid not null references public.businesses (id) on delete cascade,
    transaction_id    uuid not null,
    line_no           smallint not null check (line_no between 1 and 100),
    -- NULL for a free-text line ("tea", "repair labour") — no stock effect.
    product_id        uuid,
    -- Snapshots: renaming a product or changing its price never rewrites history.
    product_name      text not null check (length(btrim(product_name)) between 1 and 120),
    unit              text not null
                      check (unit in ('pcs', 'kg', 'g', 'ltr', 'ml', 'packet', 'box', 'plate', 'service')),
    quantity          numeric(14, 3) not null check (quantity > 0),
    unit_price        numeric(14, 2) not null check (unit_price >= 0),
    line_total        numeric(14, 2) not null check (line_total >= 0),
    -- Purchase price at the time of a sale — cost of goods sold (D13).
    unit_cost_at_time numeric(14, 2) check (unit_cost_at_time >= 0),
    unique (transaction_id, line_no),
    foreign key (business_id, transaction_id) references public.transactions (business_id, id) on delete cascade,
    -- NO ACTION: a product that appears in a sale can't be deleted, only deactivated.
    foreign key (business_id, product_id) references public.products (business_id, id)
);
create index transaction_items_transaction_idx on public.transaction_items (business_id, transaction_id);
create index transaction_items_product_idx on public.transaction_items (business_id, product_id);

alter table public.stock_movements
    add constraint stock_movements_transaction_fkey
    foreign key (business_id, transaction_id) references public.transactions (business_id, id);
create index stock_movements_transaction_idx on public.stock_movements (business_id, transaction_id)
    where transaction_id is not null;

create table public.idempotency_keys (
    business_id    uuid not null references public.businesses (id) on delete cascade,
    created_by     uuid not null references public.users (id) on delete cascade,
    key            uuid not null,
    endpoint       text not null,
    request_hash   text not null,
    transaction_id uuid,
    created_at     timestamptz not null default now(),
    primary key (business_id, created_by, key),
    foreign key (business_id, transaction_id) references public.transactions (business_id, id) on delete cascade
);
create index idempotency_keys_created_idx on public.idempotency_keys (business_id, created_at);

create trigger transactions_set_updated_at before update on public.transactions
    for each row execute function public.set_updated_at();

-- ─────────────────────── append-only guarantees ─────────────────────

-- The only permitted change to a transaction: posted → voided, touching
-- nothing but the void columns.
create function public.guard_transaction_update() returns trigger
language plpgsql as $$
begin
    if old.status = 'posted' and new.status = 'voided'
       and (new.id, new.business_id, new.type, new.occurred_at, new.total_amount, new.category,
            new.payment_method, new.party_name, new.note, new.created_by, new.created_via, new.created_at)
           is not distinct from
           (old.id, old.business_id, old.type, old.occurred_at, old.total_amount, old.category,
            old.payment_method, old.party_name, old.note, old.created_by, old.created_via, old.created_at) then
        return new;
    end if;
    raise exception 'ledger_append_only';
end;
$$;

create trigger transactions_append_only before update on public.transactions
    for each row execute function public.guard_transaction_update();
create trigger transaction_items_append_only before update on public.transaction_items
    for each row execute function public.reject_ledger_change();

-- ───────────────────────────── writes ──────────────────────────────

-- Records one sale / purchase / income / expense. Returns its id.
-- p_items (sale, purchase): [{product_id?, name?, unit?, quantity, unit_price?}, …]
--   product line: name and unit come from the product; unit_price defaults to
--   its selling price (sale) or purchase price (purchase).
--   free-text line: name and unit_price required, unit defaults to 'pcs'.
-- p_amount, p_category: income / expense only.
-- Errors: not_authenticated, business_not_found, forbidden, product_not_found,
-- product_inactive, price_required, invalid_transaction, idempotency_conflict.
create function public.record_transaction(
    p_business_id uuid,
    p_type text,
    p_items jsonb,
    p_amount numeric,
    p_category text,
    p_payment_method text,
    p_party_name text,
    p_note text,
    p_occurred_at timestamptz,
    p_via text,
    p_idempotency_key uuid,
    p_request_hash text
) returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    existing public.idempotency_keys;
    created public.transactions;
    item jsonb;
    product public.products;
    line_count int := 0;
    qty numeric;
    price numeric;
    total numeric := 0;
    product_ids uuid[] := '{}';
    names text[] := '{}';
    units text[] := '{}';
    quantities numeric[] := '{}';
    prices numeric[] := '{}';
    line_totals numeric[] := '{}';
    costs numeric[] := '{}';
    tracked boolean[] := '{}';
    line record;
    new_quantity numeric;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if p_business_id is null or not public.is_member(p_business_id) then
        raise exception 'business_not_found';
    end if;
    if p_type is null or p_type not in ('sale', 'purchase', 'income', 'expense') then
        raise exception 'invalid_transaction';
    end if;
    -- Q4: staff record sales and expenses only.
    if p_type in ('purchase', 'income') and not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;
    if p_idempotency_key is null or p_request_hash is null then
        raise exception 'invalid_transaction';
    end if;

    -- ── duplicate protection ──
    delete from idempotency_keys
    where business_id = p_business_id and created_at < now() - interval '48 hours';

    -- A concurrent request with the same key waits here until the first
    -- commits, then takes the "already done" branch.
    insert into idempotency_keys (business_id, created_by, key, endpoint, request_hash)
    values (p_business_id, uid, p_idempotency_key, 'transactions', p_request_hash)
    on conflict do nothing;
    if not found then
        select * into existing from idempotency_keys
        where business_id = p_business_id and created_by = uid and key = p_idempotency_key;
        if existing.request_hash <> p_request_hash or existing.transaction_id is null then
            raise exception 'idempotency_conflict';
        end if;
        return existing.transaction_id;
    end if;

    -- ── validate ──
    if p_payment_method is null or p_payment_method not in ('cash', 'qr_wallet', 'bank', 'other')
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice')
       or (p_occurred_at is not null and p_occurred_at > now() + interval '10 minutes') then
        raise exception 'invalid_transaction';
    end if;

    if p_type in ('income', 'expense') then
        if (p_items is not null and jsonb_typeof(p_items) = 'array' and jsonb_array_length(p_items) > 0)
           or p_amount is null or p_amount <= 0 or p_amount <> round(p_amount, 2) or p_amount >= 1e12
           or p_category is null
           or (p_type = 'expense' and p_category not in
               ('rent', 'salary', 'transport', 'utilities', 'supplies', 'repairs', 'marketing', 'other'))
           or (p_type = 'income' and p_category not in ('service', 'commission', 'interest', 'other')) then
            raise exception 'invalid_transaction';
        end if;
        total := p_amount;
    else
        if p_amount is not null or p_category is not null
           or p_items is null or jsonb_typeof(p_items) <> 'array'
           or jsonb_array_length(p_items) not between 1 and 100 then
            raise exception 'invalid_transaction';
        end if;

        for item in select value from jsonb_array_elements(p_items) loop
            line_count := line_count + 1;
            if jsonb_typeof(item) <> 'object'
               or jsonb_typeof(item -> 'quantity') is distinct from 'string' and jsonb_typeof(item -> 'quantity') is distinct from 'number' then
                raise exception 'invalid_transaction';
            end if;
            qty := (item ->> 'quantity')::numeric;
            price := (item ->> 'unit_price')::numeric;
            if qty <= 0 or qty <> round(qty, 3) or qty >= 1e11
               or (price is not null and (price < 0 or price <> round(price, 2) or price >= 1e12)) then
                raise exception 'invalid_transaction';
            end if;

            if item ->> 'product_id' is not null then
                select * into product from products
                where id = (item ->> 'product_id')::uuid and business_id = p_business_id;
                if product.id is null then
                    raise exception 'product_not_found';
                end if;
                if not product.is_active then
                    raise exception 'product_inactive';
                end if;
                price := coalesce(price, case when p_type = 'sale' then product.selling_price else product.purchase_price end);
                product_ids := product_ids || product.id;
                names := names || product.name;
                units := units || product.unit;
                costs := costs || case when p_type = 'sale' then product.purchase_price else price end;
                tracked := tracked || product.track_stock;
            else
                if length(btrim(coalesce(item ->> 'name', ''))) not between 1 and 120
                   or coalesce(item ->> 'unit', 'pcs') not in
                      ('pcs', 'kg', 'g', 'ltr', 'ml', 'packet', 'box', 'plate', 'service') then
                    raise exception 'invalid_transaction';
                end if;
                product_ids := product_ids || null::uuid;
                names := names || btrim(item ->> 'name');
                units := units || coalesce(item ->> 'unit', 'pcs');
                costs := costs || case when p_type = 'purchase' then price else null end;
                tracked := tracked || false;
            end if;

            if price is null then
                raise exception 'price_required';
            end if;
            quantities := quantities || qty;
            prices := prices || price;
            line_totals := line_totals || round(qty * price, 2);
            total := total + round(qty * price, 2);
        end loop;

        if total >= 1e12 then
            raise exception 'invalid_transaction';
        end if;
    end if;

    -- ── write ──
    insert into transactions
        (business_id, type, occurred_at, total_amount, category, payment_method, party_name, note,
         created_by, created_via)
    values
        (p_business_id, p_type, coalesce(p_occurred_at, now()), total, p_category, p_payment_method,
         nullif(btrim(p_party_name), ''), nullif(btrim(p_note), ''), uid, p_via)
    returning * into created;

    if line_count > 0 then
        insert into transaction_items
            (business_id, transaction_id, line_no, product_id, product_name, unit, quantity, unit_price,
             line_total, unit_cost_at_time)
        select p_business_id, created.id, n, product_ids[n], names[n], units[n], quantities[n], prices[n],
               line_totals[n], costs[n]
        from generate_series(1, line_count) as n;

        -- Stock: lock inventory rows in product order so concurrent
        -- transactions can't deadlock, then append and update the cache.
        for line in
            select n from generate_series(1, line_count) as n
            where tracked[n]
            order by product_ids[n], n
        loop
            perform 1 from inventory where product_id = product_ids[line.n] for update;
            insert into stock_movements
                (business_id, product_id, quantity_delta, reason, unit_cost, transaction_id, created_by, created_via)
            values
                (p_business_id, product_ids[line.n],
                 case when p_type = 'sale' then -quantities[line.n] else quantities[line.n] end,
                 p_type, costs[line.n], created.id, uid, p_via);
            update inventory
            set quantity_on_hand = quantity_on_hand
                    + case when p_type = 'sale' then -quantities[line.n] else quantities[line.n] end,
                last_movement_at = now(),
                updated_at = now()
            where product_id = product_ids[line.n]
            returning quantity_on_hand into new_quantity;
        end loop;

        -- A purchase sets the product's purchase price to what was just paid,
        -- so later sales are costed at the latest price (D13).
        if p_type = 'purchase' then
            update products p
            set purchase_price = prices[n.n]
            from (select max(n) as n, product_ids[n] as product_id
                  from generate_series(1, line_count) as n
                  where product_ids[n] is not null
                  group by product_ids[n]) as n
            where p.id = n.product_id and p.business_id = p_business_id;
        end if;
    end if;

    update idempotency_keys set transaction_id = created.id
    where business_id = p_business_id and created_by = uid and key = p_idempotency_key;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after, channel)
    values (p_business_id, uid, 'create', 'transaction', created.id,
            to_jsonb(created) || jsonb_build_object('items', coalesce(
                (select jsonb_agg(to_jsonb(ti) order by ti.line_no) from transaction_items ti
                 where ti.business_id = p_business_id and ti.transaction_id = created.id), '[]'::jsonb)),
            p_via);

    return created.id;
end;
$$;

-- Voids a whole transaction (D17): reverses its stock movements and marks it
-- voided. Owner-only. Errors: transaction_not_found, forbidden,
-- already_voided, invalid_transaction.
create function public.void_transaction(p_transaction_id uuid, p_reason text, p_via text default 'manual')
returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    tx public.transactions;
    voided public.transactions;
    movement public.stock_movements;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;

    select * into tx from transactions where id = p_transaction_id for update;
    if tx.id is null or not public.is_member(tx.business_id)
       or (tx.type = 'purchase' and not public.is_owner(tx.business_id)) then
        raise exception 'transaction_not_found';
    end if;
    if not public.is_owner(tx.business_id) then
        raise exception 'forbidden';
    end if;
    if tx.status = 'voided' then
        raise exception 'already_voided';
    end if;
    if length(btrim(coalesce(p_reason, ''))) not between 1 and 300
       or p_via is null or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_transaction';
    end if;

    for movement in
        select * from stock_movements
        where business_id = tx.business_id and transaction_id = tx.id
        order by product_id, created_at
    loop
        perform 1 from inventory where product_id = movement.product_id for update;
        insert into stock_movements
            (business_id, product_id, quantity_delta, reason, unit_cost, note, transaction_id, created_by, created_via)
        values
            (tx.business_id, movement.product_id, -movement.quantity_delta, 'void_reversal', movement.unit_cost,
             left('Voided: ' || btrim(p_reason), 300), tx.id, uid, p_via);
        update inventory
        set quantity_on_hand = quantity_on_hand - movement.quantity_delta,
            last_movement_at = now(),
            updated_at = now()
        where product_id = movement.product_id;
    end loop;

    update transactions
    set status = 'voided', voided_at = now(), voided_by = uid, void_reason = btrim(p_reason)
    where id = tx.id
    returning * into voided;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after, channel)
    values (tx.business_id, uid, 'void', 'transaction', tx.id, to_jsonb(tx), to_jsonb(voided), p_via);

    return tx.id;
end;
$$;

-- ─────────────────────── row level security ────────────────────────

alter table public.transactions      enable row level security;
alter table public.transaction_items enable row level security;
alter table public.idempotency_keys  enable row level security;

-- D12: purchases reveal cost prices, so staff can't see them.
create policy transactions_select on public.transactions for select to authenticated
    using (public.is_member(business_id) and (type <> 'purchase' or public.is_owner(business_id)));

create policy transaction_items_select on public.transaction_items for select to authenticated
    using (public.is_member(business_id)
           and (public.is_owner(business_id)
                or exists (select 1 from public.transactions t
                           where t.business_id = transaction_items.business_id
                             and t.id = transaction_items.transaction_id
                             and t.type <> 'purchase')));

-- idempotency_keys: no policies — reachable only through record_transaction().

-- ───────────────────────────── grants ──────────────────────────────

revoke all on public.transactions, public.transaction_items, public.idempotency_keys from anon, authenticated;
grant select on public.transactions, public.transaction_items to authenticated;

revoke all on function public.guard_transaction_update(),
    public.record_transaction(uuid, text, jsonb, numeric, text, text, text, text, timestamptz, text, uuid, text),
    public.void_transaction(uuid, text, text)
    from public, anon;

grant execute on function
    public.record_transaction(uuid, text, jsonb, numeric, text, text, text, text, timestamptz, text, uuid, text),
    public.void_transaction(uuid, text, text)
    to authenticated;
"""

DOWNGRADE_SQL = r"""
drop function if exists public.void_transaction(uuid, text, text);
drop function if exists
    public.record_transaction(uuid, text, jsonb, numeric, text, text, text, text, timestamptz, text, uuid, text);
alter table public.stock_movements drop constraint if exists stock_movements_transaction_fkey;
drop index if exists public.stock_movements_transaction_idx;
drop table if exists public.idempotency_keys;
drop table if exists public.transaction_items;
drop table if exists public.transactions;
drop function if exists public.guard_transaction_update();
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
