"""weekly red team runs

Revision ID: 3c4d5e6f7a8b
Revises: 2b3c4d5e6f7a
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "3c4d5e6f7a8b"
down_revision: Union[str, None] = "2b3c4d5e6f7a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
	op.add_column("redteam_suites", sa.Column("schedule", JSONB(), nullable=True))


def downgrade() -> None:
	op.drop_column("redteam_suites", "schedule")
