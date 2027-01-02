"""What Claude Code's HTTP hooks call: before a prompt is sent or a tool is run, and after a tool or a reply.

For a client whose model traffic cannot go through the gateway. The answer is in Claude Code's hook output shape: ``{}`` lets
it carry on, which is all that can be said after the fact. Only what a rule matched is recorded, as an incident with a masked
excerpt.
"""

from __future__ import annotations

import json
import logging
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
logger = logging.getLogger(__name__)

CHANNEL = "claude_code"
PER_MINUTE = 600
_BEFORE = ("UserPromptSubmit", "PreToolUse")
_AFTER = ("PostToolUse", "PostToolUseFailure", "Stop")


class HookEvent(BaseModel):
	"""The fields read from a hook's input. Claude Code sends more, which is ignored."""

	hook_event_name: str
	prompt: str = ""
	tool_name: str = ""
	tool_input: dict[str, Any] = {}
	tool_response: Any = None
	error: Any = None
	last_assistant_message: str | None = None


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


async def _review(event: HookEvent, config: PolicyConfig) -> list[dict[str, Any]]:
	"""Incident entries for what already happened. A reply is read by the rules for answers; what a tool returned, which the
	model reads next, by the rules for prompts."""
	if event.hook_event_name == "Stop":
		return policy_service.evaluate_response(event.last_assistant_message or "", config).findings
	strings: list[str] = []
	collect_strings([event.tool_response, event.error], strings)
	decision = await policy_service.evaluate_text_request("", "\n".join(strings), replace(config, allowed_models=[]), can_mask=False)
	return decision.findings


def _refusal(event_name: str, reason: str) -> dict[str, Any]:
	message = f"OpenProxyAI: {reason}"
	if event_name == "PreToolUse":
		return {"hookSpecificOutput": {"hookEventName": event_name, "permissionDecision": "deny", "permissionDecisionReason": message}}
	return {"decision": "block", "reason": message}


@router.post("/claude-code")
async def claude_code(event: HookEvent, auth: ProxyAuth, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> dict[str, Any]:
	user, key = auth
	after = event.hook_event_name in _AFTER
	if not after and event.hook_event_name not in _BEFORE:
		return {}
	bucket = f"hook:{key.id}"
	used = await redis.incr(bucket)
	if used == 1:
		await redis.expire(bucket, 60)
	if used > PER_MINUTE:
		raise HTTPException(status_code=429, detail="Too many hook checks")
	config = await policy_store.load(user.org_id, db, redis)
	reason: str | None = None
	try:
		if after:
			entries = await _review(event, config)
		else:
			entries, reason = await _check(event, config)
	except PolicyScanLimitExceeded:
		if not after:
			return _refusal(event.hook_event_name, "Too large to check completely")
		logger.warning("hook %s not checked, too large: org=%s key=%s", event.hook_event_name, user.org_id, key.id)
		return {}
	if entries:
		request_id = uuid.uuid4()
		db.add_all(
			DlpIncident(
				org_id=user.org_id, request_id=request_id, user_id=user.id, channel=CHANNEL, rule_id=entry["rule_id"][:100],
				rule_name=entry["rule"][:120], rule_version=entry["version"],
				# Nothing was stopped after the fact, whatever the rule says; the severity stays the rule's.
				action_taken="monitor" if after else entry["action"],
				severity=dlp_check.SEVERITY[entry["action"]], excerpt_masked=entry["excerpt"],
			)
			for entry in entries
		)
		await db.commit()
	return {} if reason is None else _refusal(event.hook_event_name, reason)
