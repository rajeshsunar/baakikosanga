"""Assistant: customer credit.

The assistant can now prepare credit given to a customer and payments a
customer made (credit sales already go through record_sale). Confirming one
of those creates a credit entry, so a confirmed action can now point at a
customer.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

OLD_TOOLS = "'record_sale', 'record_purchase', 'record_expense', 'record_income', 'adjust_stock', 'add_product'"
NEW_TOOLS = OLD_TOOLS + ", 'record_credit_given', 'record_credit_payment'"


def _constraints(tools: str, results: str) -> None:
    op.execute("alter table public.pending_actions drop constraint pending_actions_tool_name_check")
    op.execute(
        f"alter table public.pending_actions add constraint pending_actions_tool_name_check "
        f"check (tool_name in ({tools}))"
    )
    op.execute("alter table public.pending_actions drop constraint pending_actions_result_type_check")
    op.execute(
        f"alter table public.pending_actions add constraint pending_actions_result_type_check "
        f"check (result_type in ({results}))"
    )


def upgrade() -> None:
    _constraints(NEW_TOOLS, "'transaction', 'product', 'customer'")


def downgrade() -> None:
    # The credit entries themselves stay; only the assistant's proposals for them go.
    op.execute(
        "delete from public.pending_actions where tool_name in ('record_credit_given', 'record_credit_payment')"
    )
    _constraints(OLD_TOOLS, "'transaction', 'product'")
