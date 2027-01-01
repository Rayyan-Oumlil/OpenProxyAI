"""question labels, user context, synthetic knowledge (org-scoped, row-level security)

Revision ID: 1a2b3c4d5e6f
Revises: 0f1a2b3c4d5e
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "1a2b3c4d5e6f"
down_revision: Union[str, None] = "0f1a2b3c4d5e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("question_labels", "user_contexts")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def upgrade() -> None:
	op.create_table(
		"question_labels",
		*_key(),
		sa.Column("request_id", sa.Uuid(), nullable=False),
		sa.Column("topic", sa.String(80), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "request_id", name="uq_question_labels_request"),
	)
	op.create_table(
		"user_contexts",
		*_key(),
		sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column("style", sa.Text(), nullable=False, server_default=""),
		sa.Column("tasks", sa.Text(), nullable=False, server_default=""),
		sa.Column("language", sa.String(60), nullable=False, server_default=""),
		sa.UniqueConstraint("org_id", "user_id", name="uq_user_contexts_user"),
	)
	op.add_column("knowledge_items", sa.Column("synthetic", sa.Boolean(), nullable=False, server_default=sa.text("false")))
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	op.drop_column("knowledge_items", "synthetic")
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
