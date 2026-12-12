"""identity & tenancy: users, businesses, business_members, audit_log + RLS

Phase 2 (docs/01-database-schema.md §3 "Identity & tenancy", §4 RLS).

Security model in short:
  * Every table has Row Level Security ON. Policies use is_member() / is_owner().
  * The backend runs each request as Postgres role `authenticated` with the
    caller's verified JWT claims set, so auth.uid() is the real user and these
    policies apply to backend queries too (app/database/session.py).
  * Writes that must cross the RLS boundary atomically (creating a business,
    adding staff) go through SECURITY DEFINER functions that check auth.uid()
    and role themselves. There are no INSERT policies for those tables.
  * `anon` gets nothing.

Decisions applied: Owner + Staff roles (Q4); one business per user (Q5),
enforced in create_business() / add_staff_member() and easy to lift later.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

from app.database.sql_script import split_sql

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UPGRADE_SQL = r"""
-- ───────────────────────────── tables ─────────────────────────────

create table public.users (
    id                 uuid primary key references auth.users (id) on delete cascade,
    email              text,
    full_name          text check (full_name is null or length(btrim(full_name)) between 1 and 120),
    phone              text check (phone is null or phone ~ '^\+?[0-9]{7,15}$'),
    preferred_language text not null default 'ne' check (preferred_language in ('ne', 'en')),
    created_at         timestamptz not null default now(),
    updated_at         timestamptz not null default now()
);
create index users_email_lower_idx on public.users (lower(email));

create table public.businesses (
    id                          uuid primary key default gen_random_uuid(),
    name                        text not null check (length(btrim(name)) between 1 and 120),
    name_ne                     text check (name_ne is null or length(btrim(name_ne)) between 1 and 120),
    -- Nullable at sign-up so onboarding stays short; required before issuing PAN bills (Phase 5).
    pan_number                  text check (pan_number is null or pan_number ~ '^[0-9]{9}$'),
    address                     text check (address is null or length(address) <= 300),
    phone                       text check (phone is null or phone ~ '^\+?[0-9]{7,15}$'),
    business_type               text not null default 'other'
                                check (business_type in ('kirana', 'grocery', 'restaurant', 'hotel', 'service', 'other')),
    default_low_stock_threshold numeric(14, 3) not null default 5 check (default_low_stock_threshold >= 0),
    created_by                  uuid not null references public.users (id),
    created_at                  timestamptz not null default now(),
    updated_at                  timestamptz not null default now()
);

create table public.business_members (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references public.businesses (id) on delete cascade,
    user_id     uuid not null references public.users (id) on delete cascade,
    role        text not null check (role in ('owner', 'staff')),
    is_active   boolean not null default true,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    unique (business_id, user_id)
);
create index business_members_user_idx on public.business_members (user_id) where is_active;
-- Exactly one owner per business.
create unique index business_members_one_owner_idx on public.business_members (business_id) where role = 'owner';

-- Append-only trail of important changes (§9, §12). Never updated or deleted by the app.
create table public.audit_log (
    id            uuid primary key default gen_random_uuid(),
    business_id   uuid not null references public.businesses (id) on delete cascade,
    actor_user_id uuid references public.users (id) on delete set null,
    action        text not null,
    entity_type   text not null,
    entity_id     uuid,
    before        jsonb,
    after         jsonb,
    channel       text not null default 'manual' check (channel in ('manual', 'assistant_text', 'assistant_voice', 'system')),
    created_at    timestamptz not null default now()
);
create index audit_log_business_created_idx on public.audit_log (business_id, created_at desc);

create trigger users_set_updated_at before update on public.users
    for each row execute function public.set_updated_at();
create trigger businesses_set_updated_at before update on public.businesses
    for each row execute function public.set_updated_at();
create trigger business_members_set_updated_at before update on public.business_members
    for each row execute function public.set_updated_at();

-- ──────────────────────── membership helpers ───────────────────────
-- SECURITY DEFINER so policies on business_members can call them without
-- recursing into their own RLS.

create function public.is_member(bid uuid) returns boolean
language sql stable security definer set search_path = public as $$
    select exists (
        select 1 from public.business_members
        where business_id = bid and user_id = auth.uid() and is_active
    );
$$;

create function public.is_owner(bid uuid) returns boolean
language sql stable security definer set search_path = public as $$
    select exists (
        select 1 from public.business_members
        where business_id = bid and user_id = auth.uid() and is_active and role = 'owner'
    );
$$;

-- True when `other` is an active member of a business the caller belongs to
-- (lets an owner see staff names and emails, and nothing beyond that).
create function public.shares_business(other uuid) returns boolean
language sql stable security definer set search_path = public as $$
    select exists (
        select 1
        from public.business_members me
        join public.business_members them on them.business_id = me.business_id
        where me.user_id = auth.uid() and me.is_active
          and them.user_id = other
    );
$$;

-- ─────────────────────── profile on sign-up ────────────────────────
-- Supabase creates auth.users rows; mirror each into public.users.
-- Google sign-in puts the display name in raw_user_meta_data.full_name / .name.

create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
    insert into public.users (id, email, full_name)
    values (
        new.id,
        new.email,
        nullif(btrim(left(coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name', ''), 120)), '')
    );
    return new;
end;
$$;

create trigger on_auth_user_created after insert on auth.users
    for each row execute function public.handle_new_user();

-- ───────────────────────── write functions ─────────────────────────
-- Errors use stable messages the API maps to HTTP codes:
--   not_authenticated → 401, forbidden → 403, user_not_found → 404,
--   already_member / cannot_change_owner → 409.

create function public.create_business(
    p_name text,
    p_name_ne text,
    p_pan_number text,
    p_address text,
    p_phone text,
    p_business_type text
) returns public.businesses
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    created public.businesses;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    -- Q5: one business per user in the MVP.
    if exists (select 1 from business_members where user_id = uid and is_active) then
        raise exception 'already_member';
    end if;

    insert into businesses (name, name_ne, pan_number, address, phone, business_type, created_by)
    values (p_name, p_name_ne, p_pan_number, p_address, p_phone, coalesce(p_business_type, 'other'), uid)
    returning * into created;

    insert into business_members (business_id, user_id, role) values (created.id, uid, 'owner');

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after)
    values (created.id, uid, 'create', 'business', created.id, to_jsonb(created));

    return created;
end;
$$;

create function public.add_staff_member(p_business_id uuid, p_email text)
returns public.business_members
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    target uuid;
    member public.business_members;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;

    -- Staff must already have signed up; we never reveal anything about
    -- accounts beyond "not found".
    select id into target from users where lower(email) = lower(btrim(p_email));
    if target is null then
        raise exception 'user_not_found';
    end if;
    if exists (
        select 1 from business_members
        where user_id = target and is_active and business_id <> p_business_id
    ) or exists (
        select 1 from business_members
        where user_id = target and business_id = p_business_id and role = 'owner'
    ) then
        raise exception 'already_member';
    end if;

    insert into business_members (business_id, user_id, role)
    values (p_business_id, target, 'staff')
    on conflict (business_id, user_id) do update set is_active = true
    returning * into member;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after)
    values (p_business_id, uid, 'add_member', 'business_member', member.id, to_jsonb(member));

    return member;
end;
$$;

create function public.set_member_active(p_business_id uuid, p_user_id uuid, p_active boolean)
returns public.business_members
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    before_row public.business_members;
    member public.business_members;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;

    select * into before_row from business_members
    where business_id = p_business_id and user_id = p_user_id
    for update;
    if before_row.id is null then
        raise exception 'user_not_found';
    end if;
    if before_row.role = 'owner' then
        raise exception 'cannot_change_owner';
    end if;
    if p_active and exists (
        select 1 from business_members
        where user_id = p_user_id and is_active and business_id <> p_business_id
    ) then
        raise exception 'already_member';
    end if;

    update business_members set is_active = p_active
    where id = before_row.id
    returning * into member;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after)
    values (p_business_id, uid,
            case when p_active then 'reactivate_member' else 'deactivate_member' end,
            'business_member', member.id, to_jsonb(before_row), to_jsonb(member));

    return member;
end;
$$;

-- ─────────────────────── row level security ────────────────────────

alter table public.users            enable row level security;
alter table public.businesses       enable row level security;
alter table public.business_members enable row level security;
alter table public.audit_log        enable row level security;

create policy users_select on public.users for select to authenticated
    using (id = auth.uid() or public.shares_business(id));
create policy users_update_self on public.users for update to authenticated
    using (id = auth.uid()) with check (id = auth.uid());

create policy businesses_select on public.businesses for select to authenticated
    using (public.is_member(id));
create policy businesses_update_owner on public.businesses for update to authenticated
    using (public.is_owner(id)) with check (public.is_owner(id));

create policy business_members_select on public.business_members for select to authenticated
    using (public.is_member(business_id));

create policy audit_log_select_owner on public.audit_log for select to authenticated
    using (public.is_owner(business_id));
create policy audit_log_insert_member on public.audit_log for insert to authenticated
    with check (public.is_member(business_id) and actor_user_id = auth.uid());

-- ───────────────────────────── grants ──────────────────────────────
-- Supabase grants new public tables to anon/authenticated by default.
-- Replace that with exactly what the policies above are meant to allow.

revoke all on public.users, public.businesses, public.business_members, public.audit_log from anon, authenticated;

grant select on public.users to authenticated;
grant update (full_name, phone, preferred_language) on public.users to authenticated;

grant select on public.businesses to authenticated;
grant update (name, name_ne, pan_number, address, phone, business_type, default_low_stock_threshold)
    on public.businesses to authenticated;

grant select on public.business_members to authenticated;
grant select, insert on public.audit_log to authenticated;

revoke all on function public.is_member(uuid), public.is_owner(uuid), public.shares_business(uuid),
    public.create_business(text, text, text, text, text, text),
    public.add_staff_member(uuid, text),
    public.set_member_active(uuid, uuid, boolean),
    public.handle_new_user()
    from public, anon;

grant execute on function public.is_member(uuid), public.is_owner(uuid), public.shares_business(uuid),
    public.create_business(text, text, text, text, text, text),
    public.add_staff_member(uuid, text),
    public.set_member_active(uuid, uuid, boolean)
    to authenticated;
"""

DOWNGRADE_SQL = r"""
drop trigger if exists on_auth_user_created on auth.users;
drop function if exists public.set_member_active(uuid, uuid, boolean);
drop function if exists public.add_staff_member(uuid, text);
drop function if exists public.create_business(text, text, text, text, text, text);
drop function if exists public.handle_new_user();
drop table if exists public.audit_log;
drop table if exists public.business_members;
drop table if exists public.businesses;
drop table if exists public.users;
drop function if exists public.shares_business(uuid);
drop function if exists public.is_owner(uuid);
drop function if exists public.is_member(uuid);
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
