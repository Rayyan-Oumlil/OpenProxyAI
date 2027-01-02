"""A chat turn the gateway watched but did not carry, such as one in a provider's own web app.

It has already happened, so nothing can be stopped: it is checked, logged as a plan call, and its text is kept if the
organization asked for that. What the sender reports is taken as it comes, under the sender's own gateway key.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import replace
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import ProxyAuth, get_db, get_redis
from app.models.dlp import DlpIncident
from app.services import dlp_check
from app.services.audit_logger import log_request
from app.services.classification_service import classify_text
from app.services.passthrough import estimate_input_tokens
from app.services.payload_capture import capture_payload, should_capture
from app.services.policy_service import PolicyConfig, PolicyScanLimitExceeded, policy_service, policy_store

router = APIRouter(prefix="/v1/guard", tags=["Guard"])
logger = logging.getLogger(__name__)

CHANNEL = "claude_web"
PROVIDER = "anthropic"
PER_MINUTE = 600
MAX_TEXT = 200_000


class ChatTurn(BaseModel):
	model: str = Field(min_length=1, max_length=100)
	prompt: str = Field(min_length=1, max_length=MAX_TEXT)
	reply: str = Field(max_length=MAX_TEXT)
	conversation_id: str = Field(default="", max_length=64)


async def _check(turn: ChatTurn, config: PolicyConfig) -> tuple[dict, list[dict]]:
	"""(what the request log says about policy, the rules matched)."""
	try:
		decision = await policy_service.evaluate_text_request("", turn.prompt, replace(config, allowed_models=[]), can_mask=False)
		found = decision.findings + policy_service.evaluate_response(turn.reply, config).findings
	except PolicyScanLimitExceeded:
		logger.warning("chat turn not checked, too large")
		return {}, []
	if not decision.allowed:  # it was already sent: flagged, never shown as blocked
		decision = replace(decision, allowed=True, action="log_only")
	# The logger records an incident for each match listed here; they are written below instead, as matches nothing was done about.
	return {"policy": {key: value for key, value in decision.as_metadata()["policy"].items() if key != "dlp"}}, found


@router.post("/chat-turn")
async def chat_turn(
	turn: ChatTurn, auth: ProxyAuth, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> dict[str, str]:
	user, key = auth
	bucket = f"turn:{key.id}"
	used = await redis.incr(bucket)
	if used == 1:
		await redis.expire(bucket, 60)
	if used > PER_MINUTE:
		raise HTTPException(status_code=429, detail="Too many chat turns")

	config = await policy_store.load(user.org_id, db, redis)
	policy, found = await _check(turn, config)
	classification = await classify_text(f"{turn.prompt}\n{turn.reply}", config, None)
	request_id = uuid.uuid4()
	if found:
		db.add_all(
			DlpIncident(
				org_id=user.org_id, request_id=request_id, user_id=user.id, channel=CHANNEL, rule_id=entry["rule_id"][:100],
				rule_name=entry["rule"][:120], rule_version=entry["version"], action_taken="monitor",
				severity=dlp_check.SEVERITY[entry["action"]], excerpt_masked=entry["excerpt"],
			)
			for entry in found
		)
		await db.commit()
	metadata = {**policy, "channel": CHANNEL, "billing": "claude_plan", "tokens_estimated": True, "data_class": classification.as_metadata()}
	if turn.conversation_id:
		metadata["session_id"] = turn.conversation_id
	background_tasks.add_task(
		log_request, redis=redis, request_id=request_id, org_id=user.org_id, user_id=user.id, api_key_id=key.id,
		model=f"{PROVIDER}/{turn.model}", provider=PROVIDER, prompt_tokens=estimate_input_tokens(turn.prompt),
		completion_tokens=estimate_input_tokens(turn.reply), cost_usd=Decimal("0"), latency_ms=0, ttft_ms=None, status_code=200,
		request_metadata=metadata,
	)
	if turn.reply and should_capture(
		sample_rate=config.payload_capture_sample_rate, data_class=classification.data_class, ceiling=settings.PAYLOAD_CAPTURE_MAX_DATA_CLASS,
	):
		background_tasks.add_task(capture_payload, user.org_id, request_id, [{"role": "user", "content": turn.prompt}], turn.reply)
	return {"request_id": str(request_id)}
