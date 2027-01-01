"""reviewed knowledge items (org-scoped, row-level security)

Revision ID: f6b7c8d9e0a1
Revises: e5a6b7c8d9f0
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f6b7c8d9e0a1"
down_revision: Union[str, None] = "e5a6b7c8d9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"knowledge_items",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("request_id", sa.Uuid(), nullable=False),
		sa.Column("state", sa.String(10), nullable=False),
		sa.Column("question", sa.Text(), nullable=True),
		sa.Column("answer", sa.Text(), nullable=True),
		sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("decided_by_email", sa.String(255), nullable=False),
		sa.Column("decided_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.UniqueConstraint("org_id", "request_id", name="uq_knowledge_items_org_request"),
	)
	op.execute("ALTER TABLE knowledge_items ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE knowledge_items FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON knowledge_items FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge_items TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON knowledge_items")
	op.drop_table("knowledge_items")
