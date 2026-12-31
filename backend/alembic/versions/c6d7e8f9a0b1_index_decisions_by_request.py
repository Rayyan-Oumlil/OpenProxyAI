"""find a request's decision

Revision ID: c6d7e8f9a0b1
Revises: b5c6d7e8f9a0
"""

from typing import Sequence, Union

from alembic import op

revision: str = "c6d7e8f9a0b1"
down_revision: Union[str, None] = "b5c6d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
	op.create_index("ix_request_decisions_org_request", "request_decisions", ["org_id", "request_id"])


def downgrade() -> None:
	op.drop_index("ix_request_decisions_org_request", "request_decisions")
