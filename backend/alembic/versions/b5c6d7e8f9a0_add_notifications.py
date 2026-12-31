"""notifications already announced (org-scoped, row-level security)

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5c6d7e8f9a0"
down_revision: Union[str, None] = "a4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"notifications",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("dedupe_key", sa.String(200), nullable=False),
		sa.Column("event", sa.String(100), nullable=False),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "dedupe_key", name="uq_notifications_org_key"),
	)
	op.execute("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE notifications FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON notifications FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT ON notifications TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON notifications")
	op.drop_table("notifications")
