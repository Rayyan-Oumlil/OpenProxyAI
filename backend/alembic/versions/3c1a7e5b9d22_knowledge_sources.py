"""knowledge sources, their documents, and assistants that answer from them (org-scoped, row-level security)

Revision ID: 3c1a7e5b9d22
Revises: 3c1a7e5b9d21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3c1a7e5b9d22"
down_revision: Union[str, None] = "3c1a7e5b9d21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("knowledge_sources", "source_documents")
_EMPTY = sa.text("'[]'::jsonb")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def upgrade() -> None:
	op.create_table(
		"knowledge_sources",
		*_key(),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("kind", sa.String(20), nullable=False),
		sa.Column("config", postgresql.JSONB(), nullable=False),
		sa.Column("secret_encrypted", sa.Text(), nullable=True),
		sa.Column("team_ids", postgresql.JSONB(), nullable=False, server_default=_EMPTY),
		sa.Column("status", sa.String(10), nullable=False, server_default="new"),
		sa.Column("error", sa.String(500), nullable=True),
		sa.Column("synced_at", sa.DateTime(), nullable=True),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_knowledge_sources_org", "knowledge_sources", ["org_id"])
	op.create_table(
		"source_documents",
		*_key(),
		sa.Column("source_id", sa.Uuid(), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
		sa.Column("external_id", sa.Text(), nullable=False),
		sa.Column("name", sa.String(200), nullable=False),
		sa.Column("revision", sa.String(200), nullable=True),
		sa.Column("digest", sa.String(64), nullable=True),
		sa.Column("status", sa.String(10), nullable=False),
		sa.Column("reason", sa.String(300), nullable=False, server_default=""),
		sa.Column("risk", sa.String(10), nullable=False, server_default="low"),
		sa.Column("sensitive_types", postgresql.JSONB(), nullable=False, server_default=_EMPTY),
		sa.Column("sketch", postgresql.JSONB(), nullable=False, server_default=_EMPTY),
		sa.Column("duplicate_of", sa.Uuid(), sa.ForeignKey("source_documents.id", ondelete="SET NULL"), nullable=True),
		sa.Column("team_ids", postgresql.JSONB(), nullable=True),
		sa.Column("chars", sa.Integer(), nullable=False, server_default="0"),
		sa.Column("synced_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("source_id", "external_id", name="uq_source_documents_item"),
	)
	op.create_index("ix_source_documents_source", "source_documents", ["source_id"])
	# A passage belongs to one assistant's upload or to one source document.
	op.alter_column("assistant_chunks", "assistant_id", nullable=True)
	op.add_column(
		"assistant_chunks",
		sa.Column("source_document_id", sa.Uuid(), sa.ForeignKey("source_documents.id", ondelete="CASCADE"), nullable=True),
	)
	op.create_index("ix_assistant_chunks_source_document", "assistant_chunks", ["source_document_id"])
	op.create_check_constraint("ck_assistant_chunks_one_owner", "assistant_chunks", "num_nonnulls(assistant_id, source_document_id) = 1")
	op.add_column("assistants", sa.Column("source_ids", postgresql.JSONB(), nullable=False, server_default=_EMPTY))
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	op.drop_column("assistants", "source_ids")
	op.execute("DELETE FROM assistant_chunks WHERE assistant_id IS NULL")
	op.drop_constraint("ck_assistant_chunks_one_owner", "assistant_chunks")
	op.drop_column("assistant_chunks", "source_document_id")
	op.alter_column("assistant_chunks", "assistant_id", nullable=False)
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
