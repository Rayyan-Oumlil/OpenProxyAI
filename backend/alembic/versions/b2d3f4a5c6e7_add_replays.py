"""rules replayed over past traffic (org-scoped, row-level security)

Revision ID: b2d3f4a5c6e7
Revises: a1c2e3f4b5d6
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "b2d3f4a5c6e7"
down_revision: Union[str, None] = "a1c2e3f4b5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def _count(name: str) -> sa.Column:
	return sa.Column(name, sa.Integer(), nullable=False, server_default=sa.text("0"))


def upgrade() -> None:
	op.create_table(
		"replays",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("job_id", sa.Uuid(), nullable=True),
		sa.Column("rule", JSONB, nullable=False),
		sa.Column("period_start", sa.DateTime(), nullable=False),
		sa.Column("period_end", sa.DateTime(), nullable=False),
		sa.Column("state", sa.String(20), nullable=False, server_default="queued"),
		_count("eligible"),
		_count("scanned"),
		_count("matched"),
		sa.Column("by_team", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
		sa.Column("samples", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
		sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_replays_org_id", "replays", ["org_id"])
	op.execute("ALTER TABLE replays ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE replays FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON replays FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON replays TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON replays")
	op.drop_table("replays")
