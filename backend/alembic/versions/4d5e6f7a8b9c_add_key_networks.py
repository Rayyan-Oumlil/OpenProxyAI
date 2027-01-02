"""networks each API key calls from

Revision ID: 4d5e6f7a8b9c
Revises: 3c4d5e6f7a8b
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "4d5e6f7a8b9c"
down_revision: Union[str, None] = "3c4d5e6f7a8b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"key_networks",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("api_key_id", sa.Uuid(), sa.ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=False),
		sa.Column("network", sa.String(50), nullable=False),
		sa.Column("first_seen", sa.DateTime(), nullable=False),
		sa.Column("last_seen", sa.DateTime(), nullable=False),
		sa.UniqueConstraint("org_id", "api_key_id", "network", name="uq_key_networks_seen"),
	)
	op.execute("ALTER TABLE key_networks ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE key_networks FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON key_networks FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON key_networks TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON key_networks")
	op.drop_table("key_networks")
