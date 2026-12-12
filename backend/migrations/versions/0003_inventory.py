"""inventory: product_categories, products, inventory, stock_movements + RLS

Phase 3 (docs/01-database-schema.md §3 "Inventory").

Integrity model:
  * Every row carries business_id. Child rows reference their parent with a
    composite (business_id, id) foreign key, so a product can never point at
    another business's category, and stock can never be booked against
    another business's product — even by a buggy query.
  * `inventory.quantity_on_hand` is a cache of SUM(stock_movements.quantity_delta).
    Nobody can write either table directly. The only way to change stock is
    record_stock_movement() / set_stock_count(), which lock the inventory row,
    append the movement and update the cache in one statement sequence.
  * stock_movements is append-only: no UPDATE/DELETE grants, plus a trigger
    that refuses UPDATE for every role.
  * A product with stock history cannot be deleted (FK); the API
    deactivates it instead.

Decisions applied: Q6 fixed unit list, no conversion; Q7 stock may go below
zero (the UI warns first); Q4/Q18 catalogue and stock changes are owner-only —
staff can view stock.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

from app.database.sql_script import split_sql

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UPGRADE_SQL = r"""
-- ───────────────────────────── tables ─────────────────────────────

create table public.product_categories (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references public.businesses (id) on delete cascade,
    name        text not null check (length(btrim(name)) between 1 and 60),
    name_ne     text check (name_ne is null or length(btrim(name_ne)) between 1 and 60),
    sort_order  integer not null default 0,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    unique (business_id, id)
);
create unique index product_categories_name_idx on public.product_categories (business_id, lower(btrim(name)));

create table public.products (
    id                  uuid primary key default gen_random_uuid(),
    business_id         uuid not null references public.businesses (id) on delete cascade,
    category_id         uuid,
    name                text not null check (length(btrim(name)) between 1 and 120),
    name_ne             text check (name_ne is null or length(btrim(name_ne)) between 1 and 120),
    -- Spoken / colloquial names ("Coke", "कोक") — the assistant matches on these.
    aliases             text[] not null default '{}' check (cardinality(aliases) <= 20),
    unit                text not null default 'pcs'
                        check (unit in ('pcs', 'kg', 'g', 'ltr', 'ml', 'packet', 'box', 'plate', 'service')),
    selling_price       numeric(14, 2) check (selling_price >= 0),
    purchase_price      numeric(14, 2) check (purchase_price >= 0),
    -- NULL → business default_low_stock_threshold.
    low_stock_threshold numeric(14, 3) check (low_stock_threshold >= 0),
    track_stock         boolean not null default true,
    is_active           boolean not null default true,
    created_by          uuid not null default auth.uid() references public.users (id),
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now(),
    unique (business_id, id),
    foreign key (business_id, category_id)
        references public.product_categories (business_id, id) on delete set null (category_id)
);
-- Two active products can't share a name (the assistant must be able to tell
-- them apart); a deactivated product frees its name.
create unique index products_active_name_idx on public.products (business_id, lower(btrim(name))) where is_active;
create index products_business_idx on public.products (business_id, is_active);
create index products_category_idx on public.products (business_id, category_id);

create table public.inventory (
    product_id       uuid primary key,
    business_id      uuid not null,
    quantity_on_hand numeric(14, 3) not null default 0,
    last_movement_at timestamptz,
    updated_at       timestamptz not null default now(),
    foreign key (business_id, product_id) references public.products (business_id, id) on delete cascade
);
create index inventory_business_idx on public.inventory (business_id);

create table public.stock_movements (
    id             uuid primary key default gen_random_uuid(),
    business_id    uuid not null references public.businesses (id) on delete cascade,
    product_id     uuid not null,
    quantity_delta numeric(14, 3) not null check (quantity_delta <> 0),
    reason         text not null
                   check (reason in ('opening', 'purchase', 'sale', 'adjustment', 'damage', 'return', 'void_reversal')),
    unit_cost      numeric(14, 2) check (unit_cost >= 0),
    note           text check (note is null or length(note) <= 300),
    -- Linked to transactions (Phase 4); the FK is added with that table.
    transaction_id uuid,
    created_by     uuid not null references public.users (id),
    created_via    text not null default 'manual' check (created_via in ('manual', 'assistant_text', 'assistant_voice')),
    created_at     timestamptz not null default now(),
    -- NO ACTION: a product with history can't be deleted, only deactivated.
    -- (Deleting a whole business still works: its movements cascade from
    -- businesses in the same statement.)
    foreign key (business_id, product_id) references public.products (business_id, id)
);
create index stock_movements_product_idx on public.stock_movements (business_id, product_id, created_at desc);

create trigger product_categories_set_updated_at before update on public.product_categories
    for each row execute function public.set_updated_at();
create trigger products_set_updated_at before update on public.products
    for each row execute function public.set_updated_at();

-- ───────────────────── stock: cache + append-only ───────────────────

-- Every product gets its inventory row at creation (quantity 0).
create function public.create_inventory_row() returns trigger
language plpgsql security definer set search_path = public as $$
begin
    insert into inventory (product_id, business_id) values (new.id, new.business_id);
    return new;
end;
$$;

create trigger products_create_inventory after insert on public.products
    for each row execute function public.create_inventory_row();

create function public.reject_ledger_change() returns trigger
language plpgsql as $$
begin
    raise exception 'ledger_append_only';
end;
$$;

-- Rows are never edited — corrections are new, opposite movements. App roles
-- also have no DELETE grant; only removing the whole business removes them.
create trigger stock_movements_append_only before update on public.stock_movements
    for each row execute function public.reject_ledger_change();

-- The one place stock changes. Errors use stable messages the API maps:
--   not_authenticated → 401, forbidden → 403, product_not_found → 404,
--   product_inactive / stock_not_tracked → 409, invalid_movement → 422.
-- Returns the new quantity on hand.
create function public.record_stock_movement(
    p_product_id uuid,
    p_delta numeric,
    p_reason text,
    p_unit_cost numeric default null,
    p_note text default null,
    p_via text default 'manual'
) returns numeric
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    product public.products;
    new_quantity numeric;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;

    select * into product from products where id = p_product_id;
    -- Not found and not a member look the same: never confirm another
    -- business's product exists.
    if product.id is null or not public.is_member(product.business_id) then
        raise exception 'product_not_found';
    end if;
    -- Q4/Q18: manual stock changes are owner-only. ('sale' movements come
    -- from bookkeeping functions in Phase 4, which staff may call.)
    if not public.is_owner(product.business_id) then
        raise exception 'forbidden';
    end if;
    if not product.is_active then
        raise exception 'product_inactive';
    end if;
    if not product.track_stock then
        raise exception 'stock_not_tracked';
    end if;

    -- Manual reasons and the sign each allows. 'sale' and 'void_reversal'
    -- are reserved for bookkeeping.
    if p_delta is null or p_delta = 0 or p_delta <> round(p_delta, 3)
       or p_reason is null
       or p_reason not in ('opening', 'purchase', 'return', 'damage', 'adjustment')
       or (p_reason in ('opening', 'purchase', 'return') and p_delta < 0)
       or (p_reason = 'damage' and p_delta > 0)
       or (p_unit_cost is not null and (p_unit_cost < 0 or p_unit_cost <> round(p_unit_cost, 2)))
       or p_via not in ('manual', 'assistant_text', 'assistant_voice') then
        raise exception 'invalid_movement';
    end if;

    -- Lock the cache row first so concurrent movements on one product
    -- serialise, then append and update together.
    perform 1 from inventory where product_id = product.id for update;

    insert into stock_movements
        (business_id, product_id, quantity_delta, reason, unit_cost, note, created_by, created_via)
    values
        (product.business_id, product.id, p_delta, p_reason, p_unit_cost, nullif(btrim(p_note), ''), uid, p_via);

    update inventory
    set quantity_on_hand = quantity_on_hand + p_delta,
        last_movement_at = now(),
        updated_at = now()
    where product_id = product.id
    returning quantity_on_hand into new_quantity;

    return new_quantity;
end;
$$;

-- Stock count: "I counted 12" → books the difference as an adjustment.
-- Computed under the row lock so a concurrent movement can't be lost.
create function public.set_stock_count(p_product_id uuid, p_counted numeric, p_note text default null)
returns numeric
language plpgsql security definer set search_path = public as $$
declare
    current_quantity numeric;
begin
    if p_counted is null or p_counted < 0 or p_counted <> round(p_counted, 3) then
        raise exception 'invalid_movement';
    end if;

    select i.quantity_on_hand into current_quantity
    from inventory i join products p on p.id = i.product_id
    where i.product_id = p_product_id and public.is_member(p.business_id)
    for update of i;

    if current_quantity is null then
        raise exception 'product_not_found';
    end if;
    if current_quantity = p_counted then
        -- Still apply the same permission checks, without a zero movement.
        perform 1 from products where id = p_product_id and public.is_owner(business_id);
        if not found then
            raise exception 'forbidden';
        end if;
        return current_quantity;
    end if;

    return public.record_stock_movement(
        p_product_id, p_counted - current_quantity, 'adjustment', null, coalesce(p_note, 'Stock count'));
end;
$$;

-- ─────────────────────── row level security ────────────────────────

alter table public.product_categories enable row level security;
alter table public.products           enable row level security;
alter table public.inventory          enable row level security;
alter table public.stock_movements    enable row level security;

create policy product_categories_select on public.product_categories for select to authenticated
    using (public.is_member(business_id));
create policy product_categories_insert_owner on public.product_categories for insert to authenticated
    with check (public.is_owner(business_id));
create policy product_categories_update_owner on public.product_categories for update to authenticated
    using (public.is_owner(business_id)) with check (public.is_owner(business_id));
create policy product_categories_delete_owner on public.product_categories for delete to authenticated
    using (public.is_owner(business_id));

create policy products_select on public.products for select to authenticated
    using (public.is_member(business_id));
create policy products_insert_owner on public.products for insert to authenticated
    with check (public.is_owner(business_id) and created_by = auth.uid());
create policy products_update_owner on public.products for update to authenticated
    using (public.is_owner(business_id)) with check (public.is_owner(business_id));
create policy products_delete_owner on public.products for delete to authenticated
    using (public.is_owner(business_id));

create policy inventory_select on public.inventory for select to authenticated
    using (public.is_member(business_id));

create policy stock_movements_select on public.stock_movements for select to authenticated
    using (public.is_member(business_id));

-- ───────────────────────────── grants ──────────────────────────────

revoke all on public.product_categories, public.products, public.inventory, public.stock_movements
    from anon, authenticated;

grant select, delete on public.product_categories to authenticated;
grant insert (business_id, name, name_ne, sort_order) on public.product_categories to authenticated;
grant update (name, name_ne, sort_order) on public.product_categories to authenticated;

grant select, delete on public.products to authenticated;
grant insert (business_id, category_id, name, name_ne, aliases, unit, selling_price, purchase_price,
              low_stock_threshold, track_stock)
    on public.products to authenticated;
grant update (category_id, name, name_ne, aliases, unit, selling_price, purchase_price,
              low_stock_threshold, track_stock, is_active)
    on public.products to authenticated;

-- Read-only: stock changes only through the functions below.
grant select on public.inventory, public.stock_movements to authenticated;

revoke all on function public.create_inventory_row(), public.reject_ledger_change(),
    public.record_stock_movement(uuid, numeric, text, numeric, text, text),
    public.set_stock_count(uuid, numeric, text)
    from public, anon;

grant execute on function public.record_stock_movement(uuid, numeric, text, numeric, text, text),
    public.set_stock_count(uuid, numeric, text)
    to authenticated;
"""

DOWNGRADE_SQL = r"""
drop function if exists public.set_stock_count(uuid, numeric, text);
drop function if exists public.record_stock_movement(uuid, numeric, text, numeric, text, text);
drop table if exists public.stock_movements;
drop table if exists public.inventory;
drop table if exists public.products;
drop table if exists public.product_categories;
drop function if exists public.reject_ledger_change();
drop function if exists public.create_inventory_row();
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
