"""Assistant: several prepared records at once.

One message can now prepare several records ("400 for snacks and 5000 for the
table"), so a conversation may have more than one pending action. A new
message that prepares records still cancels the unconfirmed ones from earlier
messages (in the service), so a correction can't leave both versions open.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("drop index if exists public.pending_actions_one_live_idx")
    op.execute(
        "create index pending_actions_live_idx on public.pending_actions (conversation_id) "
        "where status = 'pending'"
    )


def downgrade() -> None:
    op.execute("drop index if exists public.pending_actions_live_idx")
    # Keep only the newest pending action per conversation before restoring the rule.
    op.execute(
        """
        update public.pending_actions p set status = 'cancelled', decided_at = now()
        where p.status = 'pending' and exists (
            select 1 from public.pending_actions q
            where q.conversation_id = p.conversation_id and q.status = 'pending'
              and (q.created_at, q.id) > (p.created_at, p.id))
        """
    )
    op.execute(
        "create unique index pending_actions_one_live_idx on public.pending_actions (conversation_id) "
        "where status = 'pending'"
    )
