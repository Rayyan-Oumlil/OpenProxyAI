"""request decision records (org-scoped, row-level security)

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_MATCH = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"


def upgrade() -> None:
	op.create_table(
		"request_decisions",
		sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
		sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
		sa.Column("request_id", sa.Uuid(), nullable=False),
		sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
		sa.Column("api_key_id", sa.Uuid(), sa.ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True),
		sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
		sa.Column("channel", sa.String(20), nullable=False),
		sa.Column("outcome", sa.String(20), nullable=False),
		sa.Column("stage", sa.String(20), nullable=False),
		sa.Column("rule_id", sa.String(100), nullable=True),
		sa.Column("reason_code", sa.String(100), nullable=True),
		sa.Column("data_class", sa.String(20), nullable=True),
		sa.Column("detail", JSONB, nullable=False, server_default="{}"),
		sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_request_decisions_org_created", "request_decisions", ["org_id", sa.text("created_at DESC")])
	op.create_index("ix_request_decisions_org_outcome_created", "request_decisions", ["org_id", "outcome", sa.text("created_at DESC")])
	op.execute("ALTER TABLE request_decisions ENABLE ROW LEVEL SECURITY")
	op.execute("ALTER TABLE request_decisions FORCE ROW LEVEL SECURITY")
	op.execute(f"CREATE POLICY rls_org_isolation ON request_decisions FOR ALL USING ({_ORG_MATCH}) WITH CHECK ({_ORG_MATCH})")
	op.execute("GRANT SELECT, INSERT ON request_decisions TO app_user")


def downgrade() -> None:
	op.execute("DROP POLICY IF EXISTS rls_org_isolation ON request_decisions")
	op.drop_table("request_decisions")
