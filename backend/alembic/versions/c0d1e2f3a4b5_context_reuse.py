"""context reuse inside a project space

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c0d1e2f3a4b5"
down_revision: Union[str, None] = "b9c0d1e2f3a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("spaces", sa.Column("reuse_context", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("conversation_context_packages", sa.Column("reused_conversation_ids", postgresql.JSONB(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("conversation_context_packages", "reused_conversation_ids")
    op.drop_column("spaces", "reuse_context")
