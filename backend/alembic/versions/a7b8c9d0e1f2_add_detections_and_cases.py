"""detections and investigation cases (org-scoped, row-level security)

Revision ID: a7b8c9d0e1f2
Revises: f6b7c8d9e0a1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7b8c9d0e1f2"
down_revision: Union[str, None] = "f6b7c8d9e0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("cases", "case_events", "detections")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def upgrade() -> None:
	op.create_table(
		"cases",
		*_key(),
		sa.Column("title", sa.String(200), nullable=False),
		sa.Column("severity", sa.String(10), nullable=False),
		sa.Column("state", sa.String(15), nullable=False, server_default="investigating"),
		sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("opened_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("closed_at", sa.DateTime(), nullable=True),
	)
	op.create_index("ix_cases_org_opened", "cases", ["org_id", sa.text("opened_at DESC")])
	op.create_table(
		"case_events",
		*_key(),
		sa.Column("case_id", sa.Uuid(), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
		sa.Column("at", sa.DateTime(), nullable=False),
		sa.Column("actor", sa.String(255), nullable=False),
		sa.Column("text", sa.String(1000), nullable=False),
	)
	op.create_index("ix_case_events_case", "case_events", ["case_id", "at"])
	op.create_table(
		"detections",
		*_key(),
		sa.Column("kind", sa.String(20), nullable=False),
		sa.Column("severity", sa.String(10), nullable=False),
		sa.Column("subject_type", sa.String(10), nullable=False),
		sa.Column("subject_id", sa.Uuid(), nullable=False),
		sa.Column("subject_name", sa.String(255), nullable=False),
		sa.Column("evidence", postgresql.JSONB(), nullable=False),
		sa.Column("dedupe_key", sa.String(255), nullable=False),
		sa.Column("case_id", sa.Uuid(), sa.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False),
		sa.UniqueConstraint("org_id", "dedupe_key", name="uq_detections_org_dedupe"),
	)
	op.create_index("ix_detections_org_created", "detections", ["org_id", sa.text("created_at DESC")])
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
