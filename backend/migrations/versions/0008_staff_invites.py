"""Staff invites: add staff by email before they have signed up.

An owner can now add any email as staff. If that email already has an
account it joins at once (as before). If not, a pending invite is kept; the
first time that person signs in with a confirmed email and has no business
yet, claim_staff_invite() makes them staff of the inviting business.

Only a confirmed email can claim an invite, so nobody can take someone else's
invite by signing up with their address and never confirming it.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

from app.database.sql_script import split_sql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
create table public.staff_invites (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references public.businesses (id) on delete cascade,
    email       text not null check (email = lower(btrim(email)) and length(email) between 3 and 254),
    invited_by  uuid references public.users (id) on delete set null,
    created_at  timestamptz not null default now(),
    unique (business_id, email)
);
create index staff_invites_email_idx on public.staff_invites (email);

alter table public.staff_invites enable row level security;
create policy staff_invites_select_owner on public.staff_invites for select to authenticated
    using (public.is_owner(business_id));
create policy staff_invites_delete_owner on public.staff_invites for delete to authenticated
    using (public.is_owner(business_id));
revoke all on public.staff_invites from anon, authenticated;
grant select, delete on public.staff_invites to authenticated;

-- Same signature as before. Returns the new membership, or NULL when the
-- email has no account yet and an invite was kept instead.
create or replace function public.add_staff_member(p_business_id uuid, p_email text)
returns public.business_members
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    clean_email text := lower(btrim(p_email));
    target uuid;
    member public.business_members;
    invite public.staff_invites;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if not public.is_owner(p_business_id) then
        raise exception 'forbidden';
    end if;

    select id into target from users where lower(email) = clean_email;
    if target is null then
        insert into staff_invites (business_id, email, invited_by)
        values (p_business_id, clean_email, uid)
        on conflict (business_id, email) do nothing
        returning * into invite;
        if invite.id is not null then
            insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, after)
            values (p_business_id, uid, 'invite_staff', 'staff_invite', invite.id, to_jsonb(invite));
        end if;
        return null;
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

-- Called when a signed-in user has no business yet. Joins the oldest invite
-- for their confirmed email; returns that business id, or NULL.
create function public.claim_staff_invite() returns uuid
language plpgsql security definer set search_path = public as $$
declare
    uid uuid := auth.uid();
    user_email text;
    invite public.staff_invites;
    member public.business_members;
begin
    if uid is null then
        raise exception 'not_authenticated';
    end if;
    if exists (select 1 from business_members where user_id = uid and is_active) then
        return null;
    end if;

    select lower(btrim(email)) into user_email
    from auth.users where id = uid and email_confirmed_at is not null;
    if user_email is null then
        return null;
    end if;

    select * into invite from staff_invites
    where email = user_email
    order by created_at, id
    limit 1
    for update;
    if invite.id is null then
        return null;
    end if;

    insert into business_members (business_id, user_id, role)
    values (invite.business_id, uid, 'staff')
    on conflict (business_id, user_id) do update set is_active = true
    returning * into member;
    delete from staff_invites where id = invite.id;

    insert into audit_log (business_id, actor_user_id, action, entity_type, entity_id, before, after)
    values (invite.business_id, uid, 'join_by_invite', 'business_member', member.id, to_jsonb(invite), to_jsonb(member));

    return invite.business_id;
end;
$$;

revoke all on function public.claim_staff_invite() from public, anon;
grant execute on function public.claim_staff_invite() to authenticated;
"""

DOWNGRADE_SQL = r"""
drop function if exists public.claim_staff_invite();

create or replace function public.add_staff_member(p_business_id uuid, p_email text)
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

drop table if exists public.staff_invites;
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
