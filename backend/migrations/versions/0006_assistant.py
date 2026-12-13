"""AI assistant: assistant_conversations, assistant_messages, pending_actions

Phase 6 (docs/03-ai-assistant.md; docs/01-database-schema.md "AI assistant").

Integrity model:
  * The model never writes. A write tool only stores a *proposal* in
    pending_actions: the validated arguments plus the preview the user sees.
    Confirm executes exactly that stored payload; the client sends only the
    action id, so nothing can be changed between preview and commit.
  * A proposal can only move pending → confirmed / cancelled / expired, once.
    Its arguments and preview can never change (trigger, every role).
  * Everything is private to the user who chatted, inside a business they
    still belong to (RLS). Composite foreign keys keep a message or proposal
    in the same business and user as its conversation.
  * The transcript (user text, tool calls and results, replies) is kept for
    context, debugging and evaluating Nepali understanding. No audio (Q17).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""

from collections.abc import Sequence

from alembic import op

from app.database.sql_script import split_sql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOOL_NAMES = (
    "'record_sale', 'record_purchase', 'record_expense', 'record_income', 'adjust_stock', 'add_product'"
)

UPGRADE_SQL = (
    r"""
create table public.assistant_conversations (
    id              uuid primary key default gen_random_uuid(),
    business_id     uuid not null references public.businesses (id) on delete cascade,
    user_id         uuid not null references public.users (id) on delete cascade,
    started_at      timestamptz not null default now(),
    last_message_at timestamptz not null default now(),
    unique (id, business_id, user_id)
);
create index assistant_conversations_user_idx
    on public.assistant_conversations (business_id, user_id, last_message_at desc);

create table public.assistant_messages (
    id              uuid primary key default gen_random_uuid(),
    seq             bigint generated always as identity,
    conversation_id uuid not null,
    business_id     uuid not null,
    user_id         uuid not null,
    role            text not null check (role in ('user', 'assistant', 'tool')),
    content         text check (char_length(content) <= 4000),
    input_mode      text not null default 'text' check (input_mode in ('text', 'voice')),
    tool_name       text check (char_length(tool_name) <= 60),
    tool_args       jsonb,
    tool_result     jsonb,
    -- The reply quoted a figure no tool returned, so it was replaced (anti-hallucination guard).
    guarded         boolean not null default false,
    latency_ms      integer,
    token_usage     jsonb,
    created_at      timestamptz not null default clock_timestamp(),
    foreign key (conversation_id, business_id, user_id)
        references public.assistant_conversations (id, business_id, user_id) on delete cascade
);
create index assistant_messages_conversation_idx on public.assistant_messages (conversation_id, seq);
-- The daily message cap counts user turns per business per day.
create index assistant_messages_daily_idx on public.assistant_messages (business_id, created_at)
    where role = 'user';

create table public.pending_actions (
    id              uuid primary key default gen_random_uuid(),
    conversation_id uuid not null,
    business_id     uuid not null,
    user_id         uuid not null,
    tool_name       text not null check (tool_name in ("""
    + TOOL_NAMES
    + r""")),
    validated_args  jsonb not null,
    preview         jsonb not null,
    status          text not null default 'pending'
                    check (status in ('pending', 'confirmed', 'cancelled', 'expired')),
    expires_at      timestamptz not null default now() + interval '10 minutes',
    created_at      timestamptz not null default now(),
    decided_at      timestamptz,
    -- What confirming created: a transaction or a product.
    result_type     text check (result_type in ('transaction', 'product')),
    result_id       uuid,
    check ((status = 'pending') = (decided_at is null)),
    check ((status = 'confirmed') = (result_id is not null)),
    foreign key (conversation_id, business_id, user_id)
        references public.assistant_conversations (id, business_id, user_id) on delete cascade
);
create index pending_actions_conversation_idx on public.pending_actions (conversation_id, created_at desc);
-- At most one live proposal per conversation (a correction replaces it).
create unique index pending_actions_one_live_idx on public.pending_actions (conversation_id)
    where status = 'pending';

-- A proposal is decided once, and what was proposed never changes.
create function public.guard_pending_action_update() returns trigger
language plpgsql set search_path = public as $$
begin
    if old.status <> 'pending'
       or new.status = 'pending'
       or (to_jsonb(new) - array['status', 'decided_at', 'result_type', 'result_id'])
          is distinct from (to_jsonb(old) - array['status', 'decided_at', 'result_type', 'result_id'])
    then
        raise exception 'action_already_decided';
    end if;
    return new;
end;
$$;
create trigger pending_actions_guard_update before update on public.pending_actions
    for each row execute function public.guard_pending_action_update();

-- The transcript can't be edited. (No delete grant either; deleting the whole
-- business still cascades.)
create trigger assistant_messages_append_only before update on public.assistant_messages
    for each row execute function public.reject_ledger_change();

-- The daily cap (Q19) is per business, but RLS shows each user only their own
-- messages; this counts the whole business's user turns since Nepal midnight.
create function public.assistant_messages_today(p_business_id uuid) returns integer
language sql stable security definer set search_path = public as $$
    select case when public.is_member(p_business_id) then (
        select count(*)::integer from public.assistant_messages
        where business_id = p_business_id and role = 'user'
          and created_at >= (date_trunc('day', now() at time zone 'Asia/Kathmandu') at time zone 'Asia/Kathmandu')
    ) else 0 end;
$$;

-- ───────────────────────────── RLS ───────────────────────

alter table public.assistant_conversations enable row level security;
alter table public.assistant_messages enable row level security;
alter table public.pending_actions enable row level security;

create policy assistant_conversations_own on public.assistant_conversations for all to authenticated
    using (user_id = auth.uid() and public.is_member(business_id))
    with check (user_id = auth.uid() and public.is_member(business_id));
create policy assistant_messages_own on public.assistant_messages for all to authenticated
    using (user_id = auth.uid() and public.is_member(business_id))
    with check (user_id = auth.uid() and public.is_member(business_id));
create policy pending_actions_own on public.pending_actions for all to authenticated
    using (user_id = auth.uid() and public.is_member(business_id))
    with check (user_id = auth.uid() and public.is_member(business_id));

-- ───────────────────────────── grants ────────────────────

revoke all on public.assistant_conversations, public.assistant_messages, public.pending_actions
    from anon, authenticated;
grant select, insert on public.assistant_conversations, public.assistant_messages, public.pending_actions
    to authenticated;
grant update (last_message_at) on public.assistant_conversations to authenticated;
grant update (status, decided_at, result_type, result_id) on public.pending_actions to authenticated;
revoke all on function public.guard_pending_action_update(), public.assistant_messages_today(uuid)
    from public, anon;
grant execute on function public.assistant_messages_today(uuid) to authenticated;
"""
)

DOWNGRADE_SQL = r"""
drop function if exists public.assistant_messages_today(uuid);
drop table if exists public.pending_actions;
drop table if exists public.assistant_messages;
drop table if exists public.assistant_conversations;
drop function if exists public.guard_pending_action_update();
"""


def upgrade() -> None:
    for statement in split_sql(UPGRADE_SQL):
        op.execute(statement)


def downgrade() -> None:
    for statement in split_sql(DOWNGRADE_SQL):
        op.execute(statement)
