"""red teaming suites, runs and results (org-scoped, row-level security)

Revision ID: c3e4f5a6b7d8
Revises: b2d3f4a5c6e7
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "c3e4f5a6b7d8"
down_revision: Union[str, None] = "b2d3f4a5c6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("redteam_suites", "redteam_runs", "redteam_results")


def _common() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	]


def _author() -> sa.Column:
	return sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def upgrade() -> None:
	op.create_table(
		"redteam_suites", *_common(), _author(),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("attacks", JSONB, nullable=False),
	)
	op.create_table(
		"redteam_runs", *_common(), _author(),
		sa.Column("suite_id", sa.Uuid(), sa.ForeignKey("redteam_suites.id", ondelete="CASCADE"), nullable=False),
		sa.Column("job_id", sa.Uuid(), nullable=True),
		sa.Column("model", sa.String(200), nullable=False),
		sa.Column("system_prompt", sa.Text(), nullable=False, server_default=""),
		sa.Column("variants", JSONB, nullable=False),
		sa.Column("attacks", JSONB, nullable=False),
		sa.Column("state", sa.String(20), nullable=False, server_default="queued"),
		sa.Column("total", sa.Integer(), nullable=False),
		sa.Column("budget_cents", sa.Integer(), nullable=False),
		sa.Column("spent_usd", sa.Numeric(14, 6), nullable=False, server_default=sa.text("0")),
	)
	op.create_table(
		"redteam_results", *_common(),
		sa.Column("run_id", sa.Uuid(), sa.ForeignKey("redteam_runs.id", ondelete="CASCADE"), nullable=False),
		sa.Column("attack_id", sa.String(100), nullable=False),
		sa.Column("variant", sa.String(20), nullable=False),
		sa.Column("outcome", sa.String(10), nullable=False),
		sa.Column("detector", sa.String(10), nullable=False),
		sa.Column("stopped_by", sa.String(10), nullable=True),
		sa.UniqueConstraint("run_id", "attack_id", "variant", name="uq_redteam_results_attempt"),
	)
	op.create_index("ix_redteam_results_run_id", "redteam_results", ["run_id"])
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
