"""jobs across several assistants (org-scoped, row-level security)

Revision ID: 0f1a2b3c4d5e
Revises: e1f2a3b4c5d6
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0f1a2b3c4d5e"
down_revision: Union[str, None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"orchestrations",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("task", sa.Text(), nullable=False),
		sa.Column("steps", postgresql.JSONB(), nullable=False),
		sa.Column("state", sa.String(20), nullable=False),
		sa.Column("budget_usd", sa.Numeric(12, 6), nullable=False),
		sa.Column("spent_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
		sa.Column("error", sa.String(500), nullable=True),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_orchestrations_org_id", "orchestrations", ["org_id"])
	op.execute("ALTER TABLE orchestrations ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE orchestrations FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON orchestrations FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON orchestrations TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON orchestrations")
	op.drop_table("orchestrations")
