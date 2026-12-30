"""SCIM groups: mark the teams an identity provider manages

Revision ID: b9c0d1e2f3a4
Revises: v7w8x9y0z1a2
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b9c0d1e2f3a4"
down_revision: Union[str, None] = "v7w8x9y0z1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("teams", sa.Column("scim_state", sa.String(10), nullable=True))
    op.add_column("teams", sa.Column("external_id", sa.String(255), nullable=True))
    op.create_index("uq_teams_org_external_id", "teams", ["org_id", "external_id"], unique=True, postgresql_where=sa.text("external_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("uq_teams_org_external_id", table_name="teams")
    op.drop_column("teams", "external_id")
    op.drop_column("teams", "scim_state")
