"""devices, AI service sightings, app status and access rules (org-scoped, row-level security)

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, None] = "b8c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("devices", "app_sightings", "org_apps", "access_rules")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
	]


def _user() -> sa.Column:
	return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
	op.create_table(
		"devices",
		*_key(),
		_user(),
		sa.Column("channel", sa.String(20), nullable=False),
		sa.Column("version", sa.String(20), nullable=False),
		sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("last_seen_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_devices_org", "devices", ["org_id"])
	op.create_table(
		"app_sightings",
		*_key(),
		sa.Column("device_id", sa.Uuid(), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
		_user(),
		sa.Column("app", sa.String(40), nullable=False),
		sa.Column("account_kind", sa.String(10), nullable=False),
		sa.Column("day", sa.Date(), nullable=False),
		sa.Column("visits", sa.Integer(), nullable=False),
		sa.UniqueConstraint("device_id", "app", "account_kind", "day", name="uq_app_sightings_device_day"),
	)
	op.create_index("ix_app_sightings_org_day", "app_sightings", ["org_id", "day"])
	op.create_table(
		"org_apps",
		*_key(),
		sa.Column("app", sa.String(40), nullable=False),
		sa.Column("status", sa.String(15), nullable=False),
		sa.UniqueConstraint("org_id", "app", name="uq_org_apps_app"),
	)
	op.create_table(
		"access_rules",
		*_key(),
		sa.Column("position", sa.Integer(), nullable=False),
		sa.Column("app", sa.String(40), nullable=False),
		sa.Column("action", sa.String(10), nullable=False),
		sa.Column("note", sa.String(300), nullable=False, server_default=""),
	)
	op.create_index("ix_access_rules_org", "access_rules", ["org_id", "position"])
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
