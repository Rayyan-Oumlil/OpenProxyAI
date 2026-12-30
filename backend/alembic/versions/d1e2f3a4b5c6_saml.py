"""SAML connections next to OIDC

Revision ID: d1e2f3a4b5c6
Revises: c0d1e2f3a4b5
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, None] = "c0d1e2f3a4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OIDC = ("issuer_url", "client_id", "client_secret_encrypted")


def upgrade() -> None:
    op.add_column("sso_connections", sa.Column("protocol", sa.String(8), nullable=False, server_default="oidc"))
    op.add_column("sso_connections", sa.Column("idp_entity_id", sa.String(500), nullable=True))
    op.add_column("sso_connections", sa.Column("idp_sso_url", sa.String(500), nullable=True))
    op.add_column("sso_connections", sa.Column("idp_x509_cert", sa.Text(), nullable=True))
    for column in _OIDC:
        op.alter_column("sso_connections", column, nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM sso_connections WHERE protocol = 'saml'")
    for column in _OIDC:
        op.alter_column("sso_connections", column, nullable=False)
    for column in ("idp_x509_cert", "idp_sso_url", "idp_entity_id", "protocol"):
        op.drop_column("sso_connections", column)
