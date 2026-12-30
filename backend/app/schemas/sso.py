"""Pydantic schemas for SSO connection management."""

from __future__ import annotations

import uuid
from typing import Literal
from urllib.parse import urlsplit

from cryptography import x509
from pydantic import BaseModel, ConfigDict, Field, model_validator


class SSOConnectionCreateRequest(BaseModel):
    protocol: Literal["oidc", "saml"] = "oidc"
    provider_name: str
    issuer_url: str | None = None  # use str not HttpUrl so we can strip trailing slash
    client_id: str | None = None
    client_secret: str | None = None
    idp_entity_id: str | None = Field(default=None, max_length=500)
    idp_sso_url: str | None = Field(default=None, max_length=500)
    idp_x509_cert: str | None = Field(default=None, max_length=10_000)
    domain_hint: str | None = None

    @model_validator(mode="after")
    def _has_what_its_protocol_needs(self) -> "SSOConnectionCreateRequest":
        needed = ("idp_entity_id", "idp_sso_url", "idp_x509_cert") if self.protocol == "saml" else ("issuer_url", "client_id", "client_secret")
        missing = [name for name in needed if not getattr(self, name)]
        if missing:
            raise ValueError(f"a {self.protocol} connection needs {', '.join(missing)}")
        if self.protocol == "saml":
            url = urlsplit(self.idp_sso_url)
            if url.scheme != "https" or not url.hostname:
                raise ValueError("idp_sso_url must be an https URL")
            try:
                x509.load_pem_x509_certificate(self.idp_x509_cert.strip().encode())
            except ValueError as exc:
                raise ValueError("idp_x509_cert must be a PEM certificate") from exc
        return self


class SSOConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    provider_name: str
    protocol: str = "oidc"
    issuer_url: str | None
    client_id: str | None
    idp_entity_id: str | None = None
    idp_sso_url: str | None = None
    domain_hint: str | None
    is_active: bool
