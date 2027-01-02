"""The Anthropic Messages shape: what policy reads in a request, what the answer rules read in a reply, SSE and errors. Pure."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from fastapi.responses import JSONResponse

from app.services import tool_rules
from app.services.policy_service import PolicyConfig, collect_strings, policy_service

_ERROR_TYPES = {
	400: "invalid_request_error", 401: "authentication_error", 402: "billing_error", 403: "permission_error", 404: "not_found_error",
	413: "request_too_large", 429: "rate_limit_error", 446: "permission_error",
}


def error_body(status_code: int, message: str) -> dict[str, Any]:
	return {"type": "error", "error": {"type": _ERROR_TYPES.get(status_code, "api_error"), "message": message}}


def error_response(status_code: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
	return JSONResponse(status_code=status_code, content=error_body(status_code, message), headers={**(headers or {}), "X-OpenProxyAI-Gateway-Error": "true"})


def _readable(value: Any) -> Any:
	"""``value`` without inline files and the provider's opaque signatures: neither is text the model reads as words."""
	if isinstance(value, list):
		return [_readable(item) for item in value]
	if not isinstance(value, dict):
		return value
	kind = value.get("type")
	opaque = {"base64": "data", "thinking": "signature", "redacted_thinking": "data"}.get(kind) if isinstance(kind, str) else None
	return {key: _readable(item) for key, item in value.items() if key != opaque}


def has_unreadable(value: Any) -> bool:
	"""Whether the request carries a file or a link whose content the gateway does not read: an image, a document."""
	if isinstance(value, list):
		return any(has_unreadable(item) for item in value)
	if not isinstance(value, dict):
		return False
	if value.get("type") in ("image", "document") and (value.get("source") or {}).get("type") not in (None, "text", "content"):
		return True
	return any(has_unreadable(item) for item in value.values())


def text_of(request: dict[str, Any]) -> str:
	"""Every string the provider is sent, tool results and tool definitions included."""
	parts: list[str] = []
	collect_strings(_readable({key: item for key, item in request.items() if key not in ("model", "max_tokens", "stream")}), parts)
	return "\n".join(parts)


def read_by_model(request: dict[str, Any]) -> str:
	"""``text_of`` without ``metadata``: ids the client adds for the provider's bookkeeping, which look like an attack to the injection model."""
	return text_of({key: item for key, item in request.items() if key != "metadata"})


def sse(event: dict[str, Any]) -> bytes:
	return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n".encode()


def parse_event(raw: bytes) -> dict[str, Any] | None:
	data = b"".join(line[5:].strip() for line in raw.split(b"\n") if line.startswith(b"data:"))
	try:
		event = json.loads(data)
	except ValueError:
		return None
	return event if isinstance(event, dict) and isinstance(event.get("type"), str) else None


def usage_of(events: Iterable[dict[str, Any]]) -> dict[str, int]:
	"""The largest figure reported for each kind of token: later events repeat or raise the earlier ones."""
	usage: dict[str, int] = {}
	for event in events:
		reported = (event.get("message") or {}).get("usage") if event.get("type") == "message_start" else event.get("usage")
		for key, value in (reported or {}).items():
			if isinstance(value, int):
				usage[key] = max(usage.get(key, 0), value)
	return usage


_DELTA_FIELDS = {"text_delta": "text", "thinking_delta": "thinking", "input_json_delta": "partial_json"}


def blocks_of_stream(events: Iterable[dict[str, Any]]) -> dict[int, tuple[str, str]]:
	"""``index -> (block type, everything it says)`` for a streamed answer."""
	kinds: dict[int, str] = {}
	parts: dict[int, list[str]] = {}
	for event in events:
		if event["type"] == "content_block_start":
			block = event["content_block"]
			kinds[event["index"]] = block["type"]
			parts[event["index"]] = [str(block.get("text") or block.get("thinking") or "")]
		elif event["type"] == "content_block_delta":
			field = _DELTA_FIELDS.get(event["delta"].get("type"))
			if field:
				parts.setdefault(event["index"], []).append(event["delta"].get(field) or "")
				kinds.setdefault(event["index"], "text" if field == "text" else field)
	return {index: (kinds[index], "".join(pieces)) for index, pieces in parts.items()}


def blocks_of_body(body: dict[str, Any]) -> dict[int, tuple[str, str]]:
	def said(block: dict[str, Any]) -> str:
		if block["type"] == "text":
			return block.get("text") or ""
		if block["type"] == "thinking":
			return block.get("thinking") or ""
		return json.dumps(block["input"], ensure_ascii=False) if "input" in block else ""

	return {index: (block["type"], said(block)) for index, block in enumerate(body.get("content") or [])}


def calls_of_body(body: dict[str, Any]) -> list[tuple[str, str]]:
	return [(b["name"], json.dumps(b["input"], ensure_ascii=False)) for b in body.get("content") or [] if "name" in b and "input" in b]


def calls_of_stream(events: list[dict[str, Any]]) -> list[tuple[str, str]]:
	said = blocks_of_stream(events)
	return [
		(block["name"], said.get(event["index"], ("", ""))[1] or json.dumps(block.get("input") or {}))
		for event in events if event["type"] == "content_block_start" and "name" in (block := event["content_block"])
	]


def check_answer(
	blocks: dict[int, tuple[str, str]], calls: list[tuple[str, str]], config: PolicyConfig, found: list[dict],
) -> tuple[dict[int, str], str | None]:
	"""(text blocks to replace, the reason the answer must not be sent at all). Only plain text can be rewritten: something
	to hide in a tool call or in signed thinking stops the answer."""
	entries, stopped_by = tool_rules.apply(calls, config.tool_rules)
	found.extend(entries)
	if stopped_by:
		return {}, f"{tool_rules.REASON}: {stopped_by}"
	replacements: dict[int, str] = {}
	for index, (kind, said) in blocks.items():
		if not said:
			continue
		decision = policy_service.evaluate_response(said, config)
		found.extend(decision.findings)
		if not decision.allowed:
			if config.enforcement_mode.lower().strip() == "enforce" or decision.enforced:
				return {}, decision.reason_code or "response_blocked"
		elif decision.redacted_text is not None:
			if kind != "text":
				return {}, "response_redaction_not_possible"
			replacements[index] = decision.redacted_text
	return replacements, None


def rewrite_body(body: dict[str, Any], replacements: dict[int, str]) -> dict[str, Any]:
	if not replacements:
		return body
	content = [{**block, "text": replacements[index]} if index in replacements else block for index, block in enumerate(body["content"])]
	return {**body, "content": content}


def rewrite_stream(events: list[dict[str, Any]], replacements: dict[int, str]) -> list[dict[str, Any]]:
	"""Copies of ``events`` where each replaced block carries its whole new text in its first text delta."""
	pending = dict(replacements)

	def rewrite(event: dict[str, Any]) -> dict[str, Any]:
		index = event.get("index")
		if index not in replacements:
			return event
		if event["type"] == "content_block_start":
			return {**event, "content_block": {**event["content_block"], "text": ""}}
		if event["type"] == "content_block_delta" and event["delta"].get("type") == "text_delta":
			return {**event, "delta": {**event["delta"], "text": pending.pop(index, "")}}
		return event

	return [rewrite(event) for event in events]
