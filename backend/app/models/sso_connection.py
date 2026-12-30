"""SSO connection model: a generic OIDC or SAML 2.0 identity provider of one org."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SSOConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sso_connections"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    provider_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )  # "auth0", "okta" etc. (display only)
    protocol: Mapped[str] = mapped_column(String(8), server_default="oidc", nullable=False)  # "oidc" or "saml"
    # OIDC
    issuer_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    client_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_secret_encrypted: Mapped[str | None] = mapped_column(String, nullable=True)
    # SAML: the certificate is public, it only verifies signatures
    idp_entity_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    idp_sso_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    idp_x509_cert: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain_hint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False
    )

    def __repr__(self) -> str:
        return f"<SSOConnection provider={self.provider_name!r} org={self.org_id}>"
