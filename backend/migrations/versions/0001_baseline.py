"""baseline: shared helpers used by every table

Creates set_updated_at(), the trigger function that keeps updated_at current
(docs/01-database-schema.md §1). gen_random_uuid() is built into Postgres 13+,
so no extension is needed for UUID primary keys.

Revision ID: 0001
Revises:
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        create or replace function public.set_updated_at()
        returns trigger
        language plpgsql
        as $$
        begin
          new.updated_at = now();
          return new;
        end;
        $$;
        """
    )


def downgrade() -> None:
    op.execute("drop function if exists public.set_updated_at();")
