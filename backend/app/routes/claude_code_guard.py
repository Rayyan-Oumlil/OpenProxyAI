"""The check Claude Code's HTTP hooks call before a prompt is sent or a tool is run.

For a client whose model traffic cannot go through the gateway. The answer is in Claude Code's hook output shape: ``{}`` lets
it carry on. Only what a rule matched is recorded, as an incident with a masked excerpt.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import ProxyAuth, get_db, get_redis
from app.models.dlp import DlpIncident
from app.services import dlp_check, tool_rules
from app.services.policy_service import PolicyConfig, PolicyScanLimitExceeded, collect_strings, policy_service, policy_store

router = APIRouter(prefix="/v1/guard", tags=["Guard"])

CHANNEL = "claude_code"
PER_MINUTE = 600
_EVENTS = ("UserPromptSubmit", "PreToolUse")


class HookEvent(BaseModel):
	"""The fields read from a hook's input. Claude Code sends more, which is ignored."""

	hook_event_name: str
	prompt: str = ""
	tool_name: str = ""
	tool_input: dict[str, Any] = {}


async def _check(event: HookEvent, config: PolicyConfig) -> tuple[list[dict[str, Any]], str | None]:
	"""(incident entries, why it is refused)."""
	entries: list[dict[str, Any]] = []
	stopped_by: str | None = None
	text = event.prompt
	if event.hook_event_name == "PreToolUse":
		entries, stopped_by = tool_rules.apply([(event.tool_name, json.dumps(event.tool_input, ensure_ascii=False))], config.tool_rules)
		strings: list[str] = []
		collect_strings(event.tool_input, strings)
		text = "\n".join(strings)
	# A hook names no model, so the allowlist cannot apply, and it cannot rewrite, so a mask rule refuses.
	decision = await policy_service.evaluate_text_request("", text, replace(config, allowed_models=[]), can_mask=False)
	found = [{**entry, "action": "block"} if entry["action"] == "mask" else entry for entry in decision.findings]
	if stopped_by:
		return entries + found, f"Tool rule: {stopped_by}"
	return entries + found, None if decision.allowed else (decision.detail or decision.reason_code)


def _refusal(event_name: str, reason: str) -> dict[str, Any]:
	message = f"OpenProxyAI: {reason}"
	if event_name == "PreToolUse":
		return {"hookSpecificOutput": {"hookEventName": event_name, "permissionDecision": "deny", "permissionDecisionReason": message}}
	return {"decision": "block", "reason": message}


@router.post("/claude-code")
async def claude_code(event: HookEvent, auth: ProxyAuth, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> dict[str, Any]:
	user, key = auth
	if event.hook_event_name not in _EVENTS:
		return {}
	bucket = f"hook:{key.id}"
	used = await redis.incr(bucket)
	if used == 1:
		await redis.expire(bucket, 60)
	if used > PER_MINUTE:
		raise HTTPException(status_code=429, detail="Too many hook checks")
	config = await policy_store.load(user.org_id, db, redis)
	try:
		entries, reason = await _check(event, config)
	except PolicyScanLimitExceeded:
		return _refusal(event.hook_event_name, "Too large to check completely")
	if entries:
		request_id = uuid.uuid4()
		db.add_all(
			DlpIncident(
				org_id=user.org_id, request_id=request_id, user_id=user.id, channel=CHANNEL, rule_id=entry["rule_id"][:100],
				rule_name=entry["rule"][:120], rule_version=entry["version"], action_taken=entry["action"],
				severity=dlp_check.SEVERITY[entry["action"]], excerpt_masked=entry["excerpt"],
			)
			for entry in entries
		)
		await db.commit()
	return {} if reason is None else _refusal(event.hook_event_name, reason)
