"""agents, what they did, and approvals (org-scoped, row-level security)

Revision ID: d4f5a6b7c8e9
Revises: c3e4f5a6b7d8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "d4f5a6b7c8e9"
down_revision: Union[str, None] = "c3e4f5a6b7d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("agents", "agent_actions", "approvals")


def _common() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	]


def _person(name: str) -> sa.Column:
	return sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _agent() -> sa.Column:
	return sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
	op.add_column("api_keys", sa.Column("suspended", sa.Boolean(), nullable=False, server_default=sa.false()))
	op.create_table(
		"agents", *_common(), _person("owner_id"),
		sa.Column("name", sa.String(100), nullable=False),
		sa.Column("purpose", sa.String(500), nullable=False, server_default=""),
		sa.Column("privilege", sa.String(200), nullable=False, server_default=""),
		sa.Column("api_key_id", sa.Uuid(), sa.ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=False, unique=True),
		sa.Column("status", sa.String(10), nullable=False, server_default="active"),
		sa.Column("limits", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
	)
	op.create_table(
		"agent_actions", *_common(), _agent(),
		sa.Column("tool", sa.String(200), nullable=False),
		sa.Column("args_hash", sa.String(64), nullable=False),
		sa.Column("outcome", sa.String(10), nullable=False),
	)
	op.create_table(
		"approvals", *_common(), _agent(), _person("requested_by"), _person("decided_by"),
		sa.Column("tool", sa.String(200), nullable=False),
		sa.Column("args_hash", sa.String(64), nullable=False),
		sa.Column("preview", sa.String(600), nullable=False, server_default=""),
		sa.Column("state", sa.String(10), nullable=False, server_default="pending"),
		sa.Column("expires_at", sa.DateTime(), nullable=False),
	)
	op.create_index("ix_agent_actions_agent_id", "agent_actions", ["agent_id", "created_at"])
	op.create_index("ix_approvals_asked", "approvals", ["agent_id", "tool", "args_hash"])
	for table in _TABLES:
		op.create_index(f"ix_{table}_org_id", table, ["org_id"])
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
	op.drop_column("api_keys", "suspended")
