"""Data protection rules that the browser extension also checks.

Revision ID: 6b1c2d3e4f5a
Revises: 8d2f0b5e3c71
"""

import sqlalchemy as sa
from alembic import op

revision = "6b1c2d3e4f5a"
down_revision = "8d2f0b5e3c71"
branch_labels = None
depends_on = None


def upgrade() -> None:
	op.add_column("dlp_rules", sa.Column("in_browser", sa.Boolean(), nullable=False, server_default=sa.text("false")))


def downgrade() -> None:
	op.drop_column("dlp_rules", "in_browser")
