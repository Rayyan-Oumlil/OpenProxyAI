"""OpenAI chat completions made with the app's own API key, for the pass-through pipeline."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from fastapi import HTTPException

from app.schemas.chat import OwnKeyChatRequest
from app.services import caller_key, tool_rules
from app.services import messages_upstream as upstream
from app.services.passthrough import Dialect, serve
from app.services.policy_service import PolicyConfig, collect_strings, policy_service
from app.services.responses_stream import DEFAULT_BASE, PROVIDER, _provider_error, error_body, error_response

_ATTACHMENTS = ("image_url", "input_audio", "file")


def model_name(model: str) -> str:
	provider, _, name = model.rpartition("/")
	if provider not in ("", PROVIDER) or not name:
		raise HTTPException(status_code=400, detail="This route serves OpenAI models only")
	return name


def _parts(message: dict) -> list[dict]:
	content = message.get("content")
	return [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []


def _without_attachments(message: dict) -> dict:
	if not isinstance(message.get("content"), list):
		return message
	return {**message, "content": [part for part in _parts(message) if part.get("type") not in _ATTACHMENTS]}


def text_of(body: dict) -> str:
	parts: list[str] = []
	messages = [_without_attachments(message) for message in body.get("messages") or []]
	collect_strings([messages, *(body.get(key) for key in ("tools", "tool_choice", "response_format", "prediction", "metadata"))], parts)
	return "\n".join(parts)


def _unreadable(_request: Any, body: dict) -> bool:
	return any(part.get("type") in _ATTACHMENTS for message in body.get("messages") or [] for part in _parts(message))


async def _send_as_caller(body: dict, http_request: Any) -> Any:
	headers = {**caller_key.forwarded(PROVIDER, http_request.headers), "content-type": "application/json"}
	base = os.environ.get("OPENAI_API_BASE") or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE
	return await upstream.open_stream(httpx.AsyncClient(timeout=upstream.TIMEOUT), f"{base.rstrip('/')}/chat/completions", body, headers)


async def _no_stored_key(*_args: Any) -> Any:
	raise HTTPException(status_code=503, detail="This route sends calls on with the app's own key only.")


def _parse(raw: bytes) -> dict | None:
	data = b"".join(line[5:].strip() for line in raw.split(b"\n") if line.startswith(b"data:"))
	if data == b"[DONE]":
		return {"type": "done"}
	try:
		chunk = json.loads(data)
	except ValueError:
		return None
	return {**chunk, "type": "chunk"} if isinstance(chunk, dict) else None


def _data(payload: dict) -> bytes:
	return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


def _encode(event: dict) -> bytes:
	if event["type"] == "done":
		return b"data: [DONE]\n\n"
	return _data({key: value for key, value in event.items() if key != "type"})


def _usage(events: list[dict]) -> dict[str, int]:
	used = next((event["usage"] for event in reversed(events) if event.get("usage")), None) or {}
	cached = (used.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
	return {"prompt": used.get("prompt_tokens") or 0, "completion": used.get("completion_tokens") or 0, "cache_read": cached, "cache_write": 0}


def _deltas(events: list[dict]) -> list[tuple[int, dict]]:
	return [(choice.get("index", 0), choice.get("delta") or {}) for event in events for choice in event.get("choices") or []]


def _said_length(events: list[dict]) -> int:
	said = 0
	for _, delta in _deltas(events):
		said += len(delta.get("content") or "") + len(delta.get("refusal") or "")
		said += sum(len((call.get("function") or {}).get("arguments") or "") for call in delta.get("tool_calls") or [])
	return said


def _check(
	contents: dict[int, str], others: list[str], calls: list[tuple[str, str]], config: PolicyConfig, found: list[dict],
) -> tuple[dict[int, str], str | None]:
	"""(``choice -> replacement text``, why the answer must not be sent). Only a choice's message text can be rewritten."""
	entries, stopped_by = tool_rules.apply(calls, config.tool_rules)
	found.extend(entries)
	if stopped_by:
		return {}, f"{tool_rules.REASON}: {stopped_by}"
	replacements: dict[int, str] = {}
	unrewritable = [*others, *(arguments for _, arguments in calls)]
	for index, said in [*contents.items(), *((None, text) for text in unrewritable)]:
		if not said:
			continue
		decision = policy_service.evaluate_response(said, config)
		found.extend(decision.findings)
		if not decision.allowed:
			if config.enforcement_mode.lower().strip() == "enforce" or decision.enforced:
				return {}, decision.reason_code or "response_blocked"
		elif decision.redacted_text is not None:
			if index is None:
				return {}, "response_redaction_not_possible"
			replacements[index] = decision.redacted_text
	return replacements, None


def _check_stream(events: list[dict], config: PolicyConfig, found: list[dict]) -> tuple[dict, str | None]:
	contents: dict[int, str] = {}
	refusals: dict[int, str] = {}
	calls: dict[tuple[int, int], tuple[str, str]] = {}
	for index, delta in _deltas(events):
		contents[index] = contents.get(index, "") + (delta.get("content") or "")
		refusals[index] = refusals.get(index, "") + (delta.get("refusal") or "")
		for call in delta.get("tool_calls") or []:
			function, where = call.get("function") or {}, (index, call.get("index", 0))
			name, arguments = calls.get(where, ("", ""))
			calls[where] = (name + (function.get("name") or ""), arguments + (function.get("arguments") or ""))
	return _check(contents, list(refusals.values()), list(calls.values()), config, found)


def _rewrite_stream(events: list[dict], replacements: dict) -> list[dict]:
	"""The first piece of a replaced answer carries the whole new text, and the later ones nothing."""
	pending = dict(replacements)

	def choice_of(choice: dict) -> dict:
		index, delta = choice.get("index", 0), choice.get("delta") or {}
		if index not in replacements or not delta.get("content"):
			return choice
		return {**choice, "delta": {**delta, "content": pending.pop(index, "")}, "logprobs": None}

	if not replacements:
		return events
	return [{**event, "choices": [choice_of(c) for c in event["choices"]]} if event.get("choices") else event for event in events]


def _answer_body(body: dict, config: PolicyConfig, found: list[dict]) -> tuple[dict, str | None]:
	choices = body.get("choices") or []
	messages = [(choice.get("index", 0), choice.get("message") or {}) for choice in choices]
	calls = [
		((call.get("function") or {}).get("name") or "", (call.get("function") or {}).get("arguments") or "")
		for _, message in messages for call in message.get("tool_calls") or []
	]
	contents = {index: message["content"] for index, message in messages if isinstance(message.get("content"), str)}
	replacements, blocked = _check(contents, [message.get("refusal") or "" for _, message in messages], calls, config, found)
	if not replacements:
		return body, blocked

	def choice_of(choice: dict) -> dict:
		index = choice.get("index", 0)
		if index not in replacements:
			return choice
		return {**choice, "message": {**choice["message"], "content": replacements[index]}, "logprobs": None}

	return {**body, "choices": [choice_of(choice) for choice in choices]}, blocked


CHAT = Dialect(
	name="chat",
	provider=PROVIDER,
	text_of=text_of,
	unreadable=_unreadable,
	send=_no_stored_key,
	send_as_caller=_send_as_caller,
	parse=_parse,
	encode=_encode,
	usage_of=_usage,
	said_length=_said_length,
	check=_check_stream,
	rewrite=_rewrite_stream,
	answer_body=_answer_body,
	is_last=lambda event: event["type"] == "done",
	error_response=error_response,
	stream_error=lambda status_code, message: _data(error_body(status_code, message)),
	provider_error=_provider_error,
	key_missing="This route sends calls on with the app's own key only.",
)


async def serve_own_key_chat(request: OwnKeyChatRequest, **context: Any):
	return await serve(CHAT, request, model_name, max_output=request.max_completion_tokens or request.max_tokens, own_key=True, **context)
