"""automatic scoring policies (org-scoped, row-level security)

Revision ID: e5a6b7c8d9f0
Revises: d4f5a6b7c8e9
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e5a6b7c8d9f0"
down_revision: Union[str, None] = "d4f5a6b7c8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"scoring_policies",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("evaluator_id", sa.Uuid(), sa.ForeignKey("evaluators.id", ondelete="CASCADE"), nullable=False),
		sa.Column("sample_rate", sa.Numeric(5, 4), nullable=False),
		sa.Column("model", sa.String(200), nullable=True),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
		sa.Column("job_id", sa.Uuid(), nullable=True),
		sa.Column("scored", sa.Integer(), nullable=False, server_default=sa.text("0")),
		sa.Column("failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
		sa.Column("cursor_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("cursor_id", sa.Uuid(), nullable=False),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_scoring_policies_org_id", "scoring_policies", ["org_id"])
	op.execute("ALTER TABLE scoring_policies ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE scoring_policies FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON scoring_policies FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON scoring_policies TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON scoring_policies")
	op.drop_table("scoring_policies")
