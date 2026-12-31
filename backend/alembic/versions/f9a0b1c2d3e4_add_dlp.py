"""data protection rules and incidents (org-scoped, row-level security)

Revision ID: f9a0b1c2d3e4
Revises: e8f9a0b1c2d3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "f9a0b1c2d3e4"
down_revision: Union[str, None] = "e8f9a0b1c2d3"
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


def _user(name: str) -> sa.Column:
	return sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def upgrade() -> None:
	op.create_table(
		"dlp_rules",
		*_id_and_org(),
		sa.Column("name", sa.String(120), nullable=False),
		sa.Column("kind", sa.String(20), nullable=False),
		sa.Column("config", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
		sa.Column("applies_to", sa.String(10), nullable=False, server_default="prompts"),
		sa.Column("action", sa.String(10), nullable=False, server_default="monitor"),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
		sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
		_user("created_by"),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	_isolate("dlp_rules")
	op.create_table(
		"dlp_incidents",
		*_id_and_org(),
		sa.Column("request_id", sa.Uuid(), nullable=False),
		sa.Column("rule_id", sa.String(100), nullable=False),
		sa.Column("rule_name", sa.String(120), nullable=False),
		sa.Column("rule_version", sa.Integer(), nullable=False),
		sa.Column("severity", sa.String(10), nullable=False),
		_user("user_id"),
		sa.Column("channel", sa.String(20), nullable=False),
		sa.Column("action_taken", sa.String(10), nullable=False),
		sa.Column("state", sa.String(20), nullable=False, server_default="open"),
		_user("assignee_id"),
		sa.Column("note", sa.Text(), nullable=True),
		sa.Column("excerpt_masked", sa.Text(), nullable=False, server_default=""),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("closed_at", sa.DateTime(), nullable=True),
	)
	_isolate("dlp_incidents")
	op.create_index("ix_dlp_incidents_org_created", "dlp_incidents", ["org_id", "created_at", "id"])


def downgrade() -> None:
	for table in ("dlp_incidents", "dlp_rules"):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
