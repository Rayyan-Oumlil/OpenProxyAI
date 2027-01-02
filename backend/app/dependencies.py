"""Shared FastAPI dependencies — get_db, get_redis, get_current_user."""

import time
from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, set_session_org_id
from app.models.api_key import ApiKey
from app.models.user import User
from app.services import key_networks
from app.services.pii_detection import own_addresses
from app.services.principal import Principal, current_principal
from app.services.auth_service import validate_api_key, verify_access_token
from app.utils.logging import request_id_ctx

http_bearer = HTTPBearer(auto_error=False)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async DB session, auto-close after request."""
    async with AsyncSessionLocal() as session:
        yield session


async def get_redis(request: Request) -> Redis:
    """Return the app-level Redis connection pool."""
    return request.app.state.redis


async def get_current_user_from_jwt(
    credentials: HTTPAuthorizationCredentials | None = Depends(http_bearer),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> User:
    """Authenticate a management API request using bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")

    token = credentials.credentials
    payload = await verify_access_token(token, redis=redis)

    sub = payload.get("sub")
    org_id_raw = payload.get("org_id")
    if not sub or not org_id_raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    try:
        org_uuid = UUID(str(org_id_raw))
        sub_uuid = UUID(str(sub))
    except (ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    await set_session_org_id(db, org_uuid)
    user = await db.scalar(select(User).where(User.id == sub_uuid, User.org_id == org_uuid))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return user


# The only places a short-lived credential works. Anything that could outlive it (batches, files, enrolment) is not here.
_CREDENTIAL_PATHS = ("/v1/chat/completions", "/v1/messages", "/v1/embeddings", "/v1/rerank", "/v1/images", "/v1/audio",
    "/v1/responses", "/v1/moderations", "/v1/models", "/v1/mcp")


async def get_current_user_from_api_key(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> tuple[User, ApiKey]:
    """Authenticate proxy request using bearer API key format."""
    began = time.perf_counter()
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")

    parts = authorization.split(" ", maxsplit=1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    credential = parts[1].strip()
    if not credential.startswith("opai_"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    exchanging = request.url.path == "/v1/agent-credentials"
    key_model = await validate_api_key(db=db, redis=redis, api_key=credential, exchanging=exchanging)
    scope = key_model.scope
    if scope is not None:
        path = request.url.path
        if not any(path == p or path.startswith(p + "/") for p in _CREDENTIAL_PATHS):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="A short-lived credential cannot be used here.")
        if not path.startswith("/v1/mcp") and path != "/v1/models" and "proxy:llm" not in key_model.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This credential cannot call models.")
    current_principal.set(Principal(key_model.user_id, key_model.id, scope))
    if key_model.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    own_addresses.set(frozenset({key_model.user.email.lower()}))
    await key_networks.seen(redis, key_model.org_id, key_model.id, get_real_ip(request))
    # For the request trace: when authentication ran, so the waterfall can start with it.
    request.state.auth_span = (began, time.perf_counter())
    return key_model.user, key_model


CurrentUser = Annotated[User, Depends(get_current_user_from_jwt)]
ProxyAuth = Annotated[tuple[User, ApiKey], Depends(get_current_user_from_api_key)]


async def get_request_id() -> str:
    """Expose request id generated by middleware for route-level dependencies."""
    return request_id_ctx.get()


def get_real_ip(request: Request) -> str:
    """Client IP; uses X-Forwarded-For only when TRUSTED_PROXY=true (H03)."""
    from app.config import settings

    if settings.TRUSTED_PROXY:
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
