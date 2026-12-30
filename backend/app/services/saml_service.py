"""SAML 2.0 sign-in, service-provider initiated. python3-saml (over xmlsec) does every XML and signature check.

What is added on top of it: an answer is accepted only for a request this service sent (the request id is kept in Redis
and used once), and an assertion is accepted only once.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, status
from onelogin.saml2.auth import OneLogin_Saml2_Auth
from onelogin.saml2.settings import OneLogin_Saml2_Settings
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.sso_connection import SSOConnection
from app.services import sso_service
from app.services.auth_service import create_access_token, create_refresh_token

logger = logging.getLogger(__name__)

_REQUEST_TTL = 600
_EMAIL_ATTRIBUTES = (
    "email", "mail", "urn:oid:0.9.2342.19200300.100.1.3",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
)


def _sp_url(connection_id, leaf: str) -> str:
    return f"{settings.APP_BASE_URL.rstrip('/')}/api/v1/auth/saml/{connection_id}/{leaf}"


def _settings(conn: SSOConnection) -> dict:
    return {
        "strict": True,
        "sp": {
            "entityId": _sp_url(conn.id, "metadata"),
            "assertionConsumerService": {"url": _sp_url(conn.id, "acs"), "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"},
            "NameIDFormat": "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress",
        },
        "idp": {
            "entityId": conn.idp_entity_id,
            "singleSignOnService": {"url": conn.idp_sso_url, "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"},
            "x509cert": conn.idp_x509_cert,
        },
        "security": {
            "wantAssertionsSigned": True, "rejectDeprecatedAlgorithm": True, "requestedAuthnContext": False,
            "wantAttributeStatement": False,  # many providers send only the NameID
        },
    }


def _request(conn: SSOConnection, post: dict | None = None) -> dict:
    """What the library believes it was asked. Built from APP_BASE_URL, never from request headers a client controls."""
    url = urlsplit(_sp_url(conn.id, "acs"))
    return {"https": "on" if url.scheme == "https" else "off", "http_host": url.netloc, "script_name": url.path, "post_data": post or {}, "get_data": {}}


async def load_connection(db: AsyncSession, connection_id) -> SSOConnection:
    conn = await db.scalar(
        select(SSOConnection).where(SSOConnection.id == connection_id, SSOConnection.protocol == "saml", SSOConnection.is_active.is_(True))
    )
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SSO connection not found")
    return conn


def metadata(conn: SSOConnection) -> bytes:
    parsed = OneLogin_Saml2_Settings(_settings(conn), sp_validation_only=True)
    xml = parsed.get_sp_metadata()
    errors = parsed.validate_metadata(xml)
    if errors:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Service provider metadata is invalid")
    return xml


async def login_url(redis: Redis, conn: SSOConnection) -> str:
    auth = OneLogin_Saml2_Auth(_request(conn), _settings(conn))
    relay = secrets.token_urlsafe(24)  # the binding allows 80 bytes
    url = auth.login(return_to=relay)
    await redis.setex(f"saml_request:{relay}", _REQUEST_TTL, json.dumps({"connection_id": str(conn.id), "request_id": auth.get_last_request_id()}))
    return url


def _refused(reason: str) -> HTTPException:
    logger.warning("SAML answer refused: %s", reason)
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="SSO authentication failed")


async def complete(db: AsyncSession, redis: Redis, conn: SSOConnection, saml_response: str, relay_state: str) -> tuple[str, str]:
    """Check the identity provider's answer and sign the user in. Returns (access_token, refresh_token)."""
    key = f"saml_request:{relay_state}"
    sent = await redis.get(key)
    if sent is None or not await redis.delete(key):  # one answer per request, also when two arrive together
        raise _refused("no request is waiting for this answer")
    sent = json.loads(sent)
    if sent["connection_id"] != str(conn.id):
        raise _refused("the request was sent for another connection")

    auth = OneLogin_Saml2_Auth(_request(conn, {"SAMLResponse": saml_response}), _settings(conn))
    try:
        await asyncio.to_thread(auth.process_response, request_id=sent["request_id"])
    except Exception as exc:  # the library raises on malformed XML as well as returning errors
        raise _refused(str(exc)) from exc
    if auth.get_errors() or not auth.is_authenticated():
        raise _refused(auth.get_last_error_reason() or ", ".join(auth.get_errors()))
    if auth.get_last_response_in_response_to() != sent["request_id"]:  # the library lets a missing InResponseTo pass
        raise _refused("the answer is not to the request we sent")

    valid_until = auth.get_last_assertion_not_on_or_after() or 0
    ttl = max(int(valid_until - time.time()) + 300, 3600)
    if not await redis.set(f"saml_assertion:{conn.id}:{auth.get_last_assertion_id()}", "1", nx=True, ex=ttl):
        raise _refused("this assertion was already used")

    subject = auth.get_nameid() or ""
    attributes = auth.get_attributes()
    email = next((attributes[name][0] for name in _EMAIL_ATTRIBUTES if attributes.get(name)), subject).strip().lower()
    if "@" not in email or len(email) > 255:
        raise _refused("no email address in the assertion")

    user = await sso_service._find_or_provision_user(db, conn, email, (subject or email)[:500])
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is deactivated")
    return create_access_token(str(user.id), str(user.org_id), user.role), create_refresh_token(str(user.id), str(user.org_id), user.role)
