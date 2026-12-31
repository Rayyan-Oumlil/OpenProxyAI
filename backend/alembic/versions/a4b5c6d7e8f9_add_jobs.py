"""durable background jobs (org-scoped, row-level security)

Revision ID: a4b5c6d7e8f9
Revises: f3a4b5c6d7e8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "a4b5c6d7e8f9"
down_revision: Union[str, None] = "f3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"jobs",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("kind", sa.String(100), nullable=False),
		sa.Column("payload", JSONB, nullable=False, server_default="{}"),
		sa.Column("status", sa.String(10), nullable=False, server_default="queued"),
		sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
		sa.Column("run_after", sa.DateTime(), nullable=False),
		sa.Column("lease_until", sa.DateTime(), nullable=True),
		sa.Column("error", sa.String(100), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("finished_at", sa.DateTime(), nullable=True),
		sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="ck_jobs_status"),
	)
	op.create_index("ix_jobs_org_status_run_after", "jobs", ["org_id", "status", "run_after"])
	op.execute("ALTER TABLE jobs ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE jobs FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON jobs FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE ON jobs TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON jobs")
	op.drop_table("jobs")
