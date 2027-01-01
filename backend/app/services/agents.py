"""What is asked of an agent's tool call, after the gateway's own rules have let it through.

A paused agent never gets this far: pausing suspends its key, which is refused at sign-in on every route.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatchcase
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent, AgentAction, Approval
from app.models.api_key import ApiKey
from app.services import dlp_engine, pii_detection
from app.services.notify import notify

APPROVAL_LIFETIME = timedelta(hours=1)
PREVIEW_CHARS = 600
_SECRETS = dlp_engine.Rule(id="preview", name="preview", kind="builtin", config={"detector": "secrets"}, action="mask", applies_to="prompts")


def now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)  # the columns are naive UTC


def day_start() -> datetime:
	return now().replace(hour=0, minute=0, second=0, microsecond=0)


def _preview(arguments: Any) -> str:
	"""Enough for a person to know what they are approving, with personal data and secrets taken out."""
	text = pii_detection.redact(json.dumps(arguments, ensure_ascii=False, sort_keys=True))
	normalized, findings = dlp_engine.scan(text, [_SECRETS], "prompts")
	return (dlp_engine.mask(normalized, findings) if findings else text)[:PREVIEW_CHARS]


async def set_paused(db: AsyncSession, agent: Agent, paused: bool) -> None:
	agent.status = "paused" if paused else "active"
	await db.execute(update(ApiKey).where(ApiKey.id == agent.api_key_id, ApiKey.org_id == agent.org_id).values(suspended=paused))


async def set_exchange_only(db: AsyncSession, agent: Agent, only: bool) -> None:
	await db.execute(update(ApiKey).where(ApiKey.id == agent.api_key_id, ApiKey.org_id == agent.org_id).values(exchange_only=only))


async def _looping(redis: Redis, agent: Agent, tool: str, args_hash: str) -> bool:
	loop = agent.limits.get("loop")
	if not loop:
		return False
	key = f"agent:loop:{agent.id}:{hashlib.sha256(tool.encode()).hexdigest()[:16]}:{args_hash}"
	async with redis.pipeline(transaction=True) as pipe:
		pipe.set(key, 0, ex=loop["seconds"], nx=True)
		pipe.incr(key)
		_, count = await pipe.execute()
	return count >= loop["repeats"]


async def _approval(db: AsyncSession, agent: Agent, user_id: uuid.UUID, tool: str, args_hash: str, arguments: Any) -> uuid.UUID | None:
	"""None when an approval was there and is now used up; otherwise the one to wait on."""
	live = (Approval.agent_id == agent.id, Approval.tool == tool, Approval.args_hash == args_hash, Approval.expires_at > now())
	used = await db.execute(update(Approval).where(*live, Approval.state == "approved").values(state="used").returning(Approval.id))
	if used.first() is not None:
		return None
	waiting = await db.scalar(select(Approval.id).where(*live, Approval.state == "pending"))
	if waiting is not None:
		return waiting
	row = Approval(
		id=uuid.uuid4(), org_id=agent.org_id, agent_id=agent.id, tool=tool[:200], args_hash=args_hash, preview=_preview(arguments),
		requested_by=agent.owner_id or user_id, state="pending", expires_at=now() + APPROVAL_LIFETIME,
	)
	db.add(row)
	return row.id


async def check_tool_call(
	db: AsyncSession, redis: Redis, org_id: uuid.UUID, api_key_id: uuid.UUID, user_id: uuid.UUID, tool: str, arguments: Any,
) -> dict[str, Any] | None:
	"""Record the call of an agent, and say why it may not run now: ``{"message", "data"}``, or None. Commits."""
	# Locked until the commit below: calls arriving together must not share one place under the limit, or one approval.
	agent = await db.scalar(select(Agent).where(Agent.api_key_id == api_key_id, Agent.org_id == org_id).with_for_update())
	if agent is None:
		return None
	args_hash = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()
	outcome, refusal = "allowed", None

	def refuse(kind: str, reason: str, message: str, **data: Any) -> tuple[str, dict]:
		return kind, {"message": message, "data": {"reason_code": reason, **data}}

	limit = agent.limits.get("actions_per_day")
	if await _looping(redis, agent, tool, args_hash):
		await set_paused(db, agent, True)
		await notify(
			db, org_id, "agent.loop_stopped",
			{"title": f"Agent {agent.name} was paused", "text": f"It kept calling {tool} with the same arguments.", "agent_id": str(agent.id)},
			f"agent-loop:{agent.id}:{now():%Y%m%d%H%M}",
		)
		outcome, refusal = refuse("loop", "agent_loop_stopped", f"Agent {agent.name} repeated the same call and was paused")
	elif limit is not None and await db.scalar(
		select(func.count()).select_from(AgentAction).where(
			AgentAction.agent_id == agent.id, AgentAction.outcome == "allowed", AgentAction.created_at >= day_start(),
		)
	) >= limit:
		outcome, refusal = refuse("limit", "agent_daily_limit", f"Agent {agent.name} has used its {limit} actions for today")
	elif any(fnmatchcase(tool, pattern) for pattern in agent.limits.get("sign_off") or []):
		approval_id = await _approval(db, agent, user_id, tool, args_hash, arguments)
		if approval_id is not None:
			outcome, refusal = refuse(
				"waiting", "approval_required", f"{tool} needs a person's approval. Call it again once approved.", approval_id=str(approval_id),
			)
	db.add(AgentAction(id=uuid.uuid4(), org_id=org_id, agent_id=agent.id, tool=tool[:200], args_hash=args_hash, outcome=outcome, created_at=now()))
	await db.commit()
	return refusal
