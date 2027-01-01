"""POST /v1/messages and /v1/messages/count_tokens, for clients that speak the Anthropic Messages API (Claude Code among them)."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_from_api_key, get_db, get_redis, get_request_id
from app.schemas.messages import MessagesRequest
from app.services import messages_shape as shape
from app.services.messages_pipeline import serve_messages
from app.services.passthrough import estimate_input_tokens

router = APIRouter(tags=["Proxy"])


async def _key_auth(
	request: Request,
	authorization: str | None = Header(default=None),
	x_api_key: str | None = Header(default=None),
	db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
):
	"""A gateway key, sent the Anthropic way (``x-api-key``) or as a bearer token."""
	return await get_current_user_from_api_key(request, authorization or (f"Bearer {x_api_key}" if x_api_key else None), db, redis)


@router.post("/v1/messages")
async def messages(
	request: MessagesRequest,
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
	return await serve_messages(
		request, db=db, redis=redis, user=user, api_key=api_key, request_id=normalized, background_tasks=background_tasks, http_request=http_request,
	)


@router.post("/v1/messages/count_tokens")
async def count_tokens(request: dict, auth=Depends(_key_auth)):
	"""An estimate made here, so nothing is sent to the provider and nothing needs checking."""
	return {"input_tokens": estimate_input_tokens(shape.text_of(request))}
