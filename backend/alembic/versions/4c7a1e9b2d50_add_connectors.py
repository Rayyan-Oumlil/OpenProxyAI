"""integration hub connectors and their versions (org-scoped, row-level security)

Revision ID: 4c7a1e9b2d50
Revises: 1a2b3c4d5e6f
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "4c7a1e9b2d50"
down_revision: Union[str, None] = "1a2b3c4d5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_TABLES = ("connectors", "connector_versions")


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
	]


def upgrade() -> None:
	op.create_table(
		"connectors",
		*_key(),
		sa.Column("name", sa.String(40), nullable=False),
		sa.Column("kind", sa.String(10), nullable=False),
		sa.Column("base_url", sa.Text(), nullable=False),
		sa.Column("auth_type", sa.String(10), nullable=False, server_default="none"),
		sa.Column("secret_encrypted", sa.Text(), nullable=True),
		sa.Column("config", sa.JSON(), nullable=False),
		sa.Column("enabled_tools", sa.JSON(), nullable=False),
		sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
		sa.Column("scan_mode", sa.String(10), nullable=False, server_default="log"),
		sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
		sa.Column("template", sa.String(40), nullable=True),
		sa.Column("health_status", sa.String(10), nullable=False, server_default="untested"),
		sa.Column("health_detail", sa.Text(), nullable=True),
		sa.Column("health_checked_at", sa.DateTime(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "name", name="uq_connectors_org_name"),
		sa.CheckConstraint("kind IN ('openapi', 'soap', 'database')", name="ck_connectors_kind"),
	)
	op.create_table(
		"connector_versions",
		*_key(),
		sa.Column("connector_id", sa.Uuid(), sa.ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("version", sa.Integer(), nullable=False),
		sa.Column("operations", sa.JSON(), nullable=False),
		sa.Column("skipped", sa.JSON(), nullable=False),
		sa.Column("created_by", sa.Uuid(), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("connector_id", "version", name="uq_connector_versions_number"),
	)
	for table in _TABLES:
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")


def downgrade() -> None:
	for table in reversed(_TABLES):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
