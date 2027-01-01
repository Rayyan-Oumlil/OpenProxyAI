"""inventory fields on asset reviews, and the risk register (org-scoped, row-level security)

Revision ID: 7c1e9a4d2b60
Revises: 4d5e6f7a8b9c
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7c1e9a4d2b60"
down_revision: Union[str, None] = "4d5e6f7a8b9c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.add_column("asset_reviews", sa.Column("purpose", sa.String(500), nullable=False, server_default=""))
	op.add_column("asset_reviews", sa.Column("risk_rating", sa.String(10)))
	op.add_column("asset_reviews", sa.Column("validation_state", sa.String(30), nullable=False, server_default="not_validated"))
	op.add_column("asset_reviews", sa.Column("validated_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")))
	op.add_column("asset_reviews", sa.Column("validated_at", sa.DateTime()))
	op.alter_column("asset_reviews", "review_by", existing_type=sa.Date(), nullable=True)

	op.create_table(
		"risks",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
		sa.Column("title", sa.String(200), nullable=False),
		sa.Column("description", sa.String(2000), nullable=False, server_default=""),
		sa.Column("likelihood", sa.Integer(), nullable=False),
		sa.Column("impact", sa.Integer(), nullable=False),
		sa.Column("status", sa.String(10), nullable=False, server_default="open"),
		sa.Column("treatment", sa.String(10), nullable=False, server_default="mitigate"),
		sa.Column("mitigation", sa.String(2000), nullable=False, server_default=""),
		sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
		sa.Column("review_by", sa.Date()),
		sa.Column("links", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
		sa.CheckConstraint("likelihood BETWEEN 1 AND 5 AND impact BETWEEN 1 AND 5", name="ck_risks_score"),
	)
	op.execute("ALTER TABLE risks ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE risks FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON risks FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON risks TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON risks")
	op.drop_table("risks")
	op.execute("DELETE FROM asset_reviews WHERE review_by IS NULL")
	op.alter_column("asset_reviews", "review_by", existing_type=sa.Date(), nullable=False)
	for column in ("validated_at", "validated_by", "validation_state", "risk_rating", "purpose"):
		op.drop_column("asset_reviews", column)
