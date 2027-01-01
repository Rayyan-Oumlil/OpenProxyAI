"""discovered files and guard events (org-scoped, row-level security)

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, None] = "d0e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("discovered_files", "guard_events")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def upgrade() -> None:
	op.create_table(
		"discovered_files",
		*_key(),
		sa.Column("name", sa.String(200), nullable=False),
		sa.Column("source", sa.String(20), nullable=False, server_default="upload"),
		sa.Column("sensitive_types", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
		sa.Column("risk", sa.String(10), nullable=False),
		sa.Column("digest", sa.String(64), nullable=False),
		sa.Column("scanned_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "digest", name="uq_discovered_files_digest"),
	)
	op.create_index("ix_discovered_files_org_id", "discovered_files", ["org_id"])
	op.create_table(
		"guard_events",
		*_key(),
		sa.Column("api_key_id", sa.Uuid(), sa.ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True),
		sa.Column("chunk_id", sa.String(200), nullable=False),
		sa.Column("reason", sa.String(30), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_guard_events_org_created", "guard_events", ["org_id", "created_at"])
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
