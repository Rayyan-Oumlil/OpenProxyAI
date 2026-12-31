"""alert rules and their firings (org-scoped, row-level security)

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "e8f9a0b1c2d3"
down_revision: Union[str, None] = "d7e8f9a0b1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def _isolate(table: str) -> None:
	op.create_index(f"ix_{table}_org_id", table, ["org_id"])
	op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
	op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def _id_and_org() -> tuple[sa.Column, sa.Column]:
	return (
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	)


def upgrade() -> None:
	op.create_table(
		"alert_rules",
		*_id_and_org(),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("metric", sa.String(20), nullable=False),
		sa.Column("comparison", sa.String(20), nullable=False, server_default="above"),
		sa.Column("threshold", sa.Numeric(14, 4), nullable=False),
		sa.Column("window_minutes", sa.Integer(), nullable=False),
		sa.Column("weekdays_only", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column("filter", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
		sa.Column("last_checked_at", sa.DateTime(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	_isolate("alert_rules")
	op.create_table(
		"alert_firings",
		*_id_and_org(),
		sa.Column("rule_id", sa.Uuid(), sa.ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False),
		sa.Column("started_at", sa.DateTime(), nullable=False),
		sa.Column("ended_at", sa.DateTime(), nullable=True),
		sa.Column("value", sa.Numeric(14, 4), nullable=False),
	)
	_isolate("alert_firings")
	op.create_index("uq_alert_firings_open", "alert_firings", ["rule_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))


def downgrade() -> None:
	for table in ("alert_firings", "alert_rules"):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
