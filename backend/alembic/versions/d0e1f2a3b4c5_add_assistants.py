"""assistants, their versions and document chunks (org-scoped, row-level security)

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("assistants", "assistant_versions", "assistant_chunks")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def _assistant() -> sa.Column:
	return sa.Column("assistant_id", sa.Uuid(), sa.ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
	op.create_table(
		"assistants",
		*_key(),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("instructions", sa.Text(), nullable=False),
		sa.Column("model", sa.String(200), nullable=False),
		sa.Column("team_ids", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
		sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
		sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_assistants_org", "assistants", ["org_id"])
	op.create_table(
		"assistant_versions",
		*_key(),
		_assistant(),
		sa.Column("version", sa.Integer(), nullable=False),
		sa.Column("snapshot", postgresql.JSONB(), nullable=False),
		sa.Column("note", sa.String(300), nullable=False, server_default=""),
		sa.Column("published_by", sa.String(255), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("assistant_id", "version", name="uq_assistant_versions_number"),
	)
	op.create_table(
		"assistant_chunks",
		*_key(),
		_assistant(),
		sa.Column("document", sa.String(200), nullable=False),
		sa.Column("position", sa.Integer(), nullable=False),
		sa.Column("text", sa.Text(), nullable=False),
	)
	op.execute("CREATE INDEX ix_assistant_chunks_search ON assistant_chunks USING gin (to_tsvector('simple', text))")
	op.create_index("ix_assistant_chunks_assistant", "assistant_chunks", ["assistant_id"])
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
