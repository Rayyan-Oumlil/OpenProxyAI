"""vectors and readers on knowledge passages

Revision ID: 3c1a7e5b9d20
Revises: 1a2b3c4d5e6f
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "3c1a7e5b9d20"
down_revision: Union[str, None] = "1a2b3c4d5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
	# No fixed size: it depends on the model, which the row names. Search is exact, within one assistant's passages.
	op.add_column("assistant_chunks", sa.Column("embedding", Vector(), nullable=True))
	op.add_column("assistant_chunks", sa.Column("embedding_model", sa.String(200), nullable=True))
	op.add_column("assistant_chunks", sa.Column("team_ids", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))


def downgrade() -> None:
	for column in ("team_ids", "embedding_model", "embedding"):
		op.drop_column("assistant_chunks", column)
