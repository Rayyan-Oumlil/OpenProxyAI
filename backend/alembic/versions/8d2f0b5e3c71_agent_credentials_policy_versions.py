"""short-lived agent credentials and policy file versions (org-scoped, row-level security)

Revision ID: 8d2f0b5e3c71
Revises: 7c1e9a4d2b60
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "8d2f0b5e3c71"
down_revision: Union[str, None] = "7c1e9a4d2b60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def _key() -> list[sa.Column]:
	return [
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
	]


def _list(name: str) -> sa.Column:
	return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))


def upgrade() -> None:
	op.add_column("api_keys", sa.Column("exchange_only", sa.Boolean(), nullable=False, server_default=sa.text("false")))
	op.create_table(
		"agent_credentials",
		*_key(),
		sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
		sa.Column("token_prefix", sa.String(20), nullable=False),
		_list("permissions"),
		_list("tools"),
		_list("models"),
		sa.Column("expires_at", sa.DateTime(), nullable=False),
		sa.Column("revoked_at", sa.DateTime()),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_table(
		"policy_versions",
		*_key(),
		sa.Column("number", sa.Integer(), nullable=False),
		sa.Column("document", sa.Text(), nullable=False),
		sa.Column("note", sa.String(300), nullable=False, server_default=""),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "number", name="uq_policy_versions_number"),
	)
	# A version is a record of what applied: the app may add one, never rewrite it.
	for table, rights in (("agent_credentials", "SELECT, INSERT, UPDATE, DELETE"), ("policy_versions", "SELECT, INSERT")):
		op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
		op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
		op.execute(f"CREATE POLICY rls_org_isolation ON {table} FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
		op.execute(f"REVOKE ALL ON {table} FROM app_user")
		op.execute(f"GRANT {rights} ON {table} TO app_user")


def downgrade() -> None:
	for table in ("policy_versions", "agent_credentials"):
		op.execute(f"DROP POLICY IF EXISTS rls_org_isolation ON {table}")
		op.drop_table(table)
	op.drop_column("api_keys", "exchange_only")
