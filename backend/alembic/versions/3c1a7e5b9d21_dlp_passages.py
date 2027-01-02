"""vectors of protected passages, for reworded-text matching (org-scoped, row-level security)

Revision ID: 3c1a7e5b9d21
Revises: 3c1a7e5b9d20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "3c1a7e5b9d21"
down_revision: Union[str, None] = "3c1a7e5b9d20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	# Vectors only: the protected text is not kept.
	op.create_table(
		"dlp_passages",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("rule_id", sa.Uuid(), sa.ForeignKey("dlp_rules.id", ondelete="CASCADE"), nullable=False),
		sa.Column("document", sa.String(200), nullable=False),
		sa.Column("embedding", Vector(), nullable=False),
		sa.Column("embedding_model", sa.String(200), nullable=False),
	)
	op.create_index("ix_dlp_passages_rule", "dlp_passages", ["rule_id"])
	op.execute("ALTER TABLE dlp_passages ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE dlp_passages FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON dlp_passages FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON dlp_passages TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON dlp_passages")
	op.drop_table("dlp_passages")
