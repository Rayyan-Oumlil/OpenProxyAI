"""assistant tools and approvals, memory, checks and staging (org-scoped, row-level security)

Revision ID: 5d8e1f2a3b4c
Revises: 4c7a1e9b2d50
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "5d8e1f2a3b4c"
down_revision: Union[str, None] = "4c7a1e9b2d50"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("assistant_actions", "assistant_memories", "assistant_checks")
_COLUMNS = ("tools", "memory", "release_checks", "test_cases", "staged_version")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("assistant_id", sa.Uuid(), sa.ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True),
	]


def _created() -> sa.Column:
	return sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()"))


def _user() -> sa.Column:
	return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
	empty_list = sa.text("'[]'::jsonb")
	op.add_column("assistants", sa.Column("tools", postgresql.JSONB(), nullable=False, server_default=empty_list))
	op.add_column("assistants", sa.Column("memory", sa.Boolean(), nullable=False, server_default=sa.text("false")))
	op.add_column("assistants", sa.Column("release_checks", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
	op.add_column("assistants", sa.Column("test_cases", postgresql.JSONB(), nullable=False, server_default=empty_list))
	op.add_column("assistants", sa.Column("staged_version", sa.Integer(), nullable=True))
	op.create_table(
		"assistant_actions",
		*_key(),
		_user(),
		sa.Column("tool", sa.String(200), nullable=False),
		sa.Column("call_id", sa.String(200), nullable=False),
		sa.Column("arguments", sa.JSON(), nullable=False),
		sa.Column("messages", sa.JSON(), nullable=False),
		sa.Column("snapshot", sa.JSON(), nullable=False),
		sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
		sa.Column("answer", sa.Text(), nullable=True),
		sa.Column("decided_by", sa.String(255), nullable=True),
		sa.Column("decided_at", sa.DateTime(), nullable=True),
		sa.Column("orchestration_id", sa.Uuid(), sa.ForeignKey("orchestrations.id", ondelete="CASCADE"), nullable=True),
		_created(),
		sa.CheckConstraint("status IN ('pending', 'running', 'done', 'rejected', 'failed')", name="ck_assistant_actions_status"),
	)
	op.create_table("assistant_memories", *_key(), _user(), sa.Column("text", sa.Text(), nullable=False), _created())
	op.create_table(
		"assistant_checks",
		*_key(),
		sa.Column("version", sa.Integer(), nullable=False),
		sa.Column("scores", sa.JSON(), nullable=False),
		sa.Column("cases", sa.JSON(), nullable=False),
		sa.Column("passed", sa.Boolean(), nullable=False),
		sa.Column("created_by", sa.String(255), nullable=False),
		_created(),
	)
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
	for column in reversed(_COLUMNS):
		op.drop_column("assistants", column)
