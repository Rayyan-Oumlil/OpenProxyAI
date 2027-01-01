"""rules over the tool calls a model asks for (org-scoped, row-level security)

Revision ID: a1c2e3f4b5d6
Revises: f9a0b1c2d3e4
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1c2e3f4b5d6"
down_revision: Union[str, None] = "f9a0b1c2d3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"tool_rules",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("tool_pattern", sa.String(200), nullable=False),
		sa.Column("argument_pattern", sa.String(500), nullable=False, server_default=""),
		sa.Column("action", sa.String(10), nullable=False, server_default="monitor"),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
		sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_tool_rules_org_id", "tool_rules", ["org_id"])
	op.execute("ALTER TABLE tool_rules ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE tool_rules FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON tool_rules FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON tool_rules TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON tool_rules")
	op.drop_table("tool_rules")
