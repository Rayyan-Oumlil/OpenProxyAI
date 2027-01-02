"""Calls an app makes with its own provider API key, where the provider's path cannot be shared with the gateway's own route."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import get_current_user_from_api_key, get_db, get_redis, get_request_id
from app.schemas.chat import OwnKeyChatRequest
from app.services import claude_plan
from app.services.chat_passthrough import serve_own_key_chat

router = APIRouter(prefix="/passthrough", tags=["Pass-through"])


async def _key_auth(
	request: Request,
	authorization: str | None = Header(default=None),
	x_openproxyai_key: str | None = Header(default=None),
	db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
):
	"""The gateway key in ``X-OpenProxyAI-Key``; ``Authorization`` is the app's own key, to send on."""
	if not (settings.ALLOW_CALLER_PROVIDER_KEYS and x_openproxyai_key and claude_plan.has_login(authorization)):
		raise HTTPException(status_code=401, detail="This route needs the gateway key in X-OpenProxyAI-Key and the app's own API key, and the server must allow it.")
	return await get_current_user_from_api_key(request, f"Bearer {x_openproxyai_key}", db, redis)


@router.post("/openai/v1/chat/completions")
async def openai_chat(
	request: OwnKeyChatRequest,
	http_request: Request,
	background_tasks: BackgroundTasks,
	auth=Depends(_key_auth),
	db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
	request_id: str = Depends(get_request_id),
):
	user, api_key = auth
	try:
		normalized = uuid.UUID(request_id)
	except (TypeError, ValueError):
		normalized = uuid.uuid4()
	return await serve_own_key_chat(
		request, db=db, redis=redis, user=user, api_key=api_key, request_id=normalized, background_tasks=background_tasks, http_request=http_request,
	)
