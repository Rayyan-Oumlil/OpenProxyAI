"""Streaming on /v1/responses, the way Codex uses the Responses API, for the pass-through pipeline."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from app.schemas.modalities import ResponsesRequest
from app.services import messages_upstream as upstream
from app.services import tool_rules
from app.services.messages_shape import sse
from app.services.modalities import _responses_check
from app.services.passthrough import Dialect, serve
from app.services.policy_service import PolicyConfig, collect_strings, policy_service
from app.services.provider_client import ProviderEndpoint, guarded_http_client

PROVIDER = "openai"
DEFAULT_BASE = "https://api.openai.com/v1"
INCOMPLETE = "response_incomplete"


def model_name(model: str) -> str:
	provider, _, name = model.rpartition("/")
	if provider not in ("", PROVIDER) or not name:
		raise HTTPException(status_code=400, detail="Streamed responses serve OpenAI and OpenAI-compatible models only")
	return name


def _without_encrypted(value: Any) -> Any:
	if isinstance(value, list):
		return [_without_encrypted(item) for item in value]
	if isinstance(value, dict):
		return {key: _without_encrypted(item) for key, item in value.items() if key != "encrypted_content"}
	return value


def text_of(body: dict) -> str:
	parts: list[str] = []
	collect_strings([_without_encrypted(body.get(key)) for key in ("input", "instructions", "tools", "tool_choice", "text", "metadata")], parts)
	return "\n".join(parts)


async def _send(api_key: str, endpoint: ProviderEndpoint | None, body: dict, _http_request: Any) -> Any:
	sent = {key: value for key, value in body.items() if key != "client_metadata"}  # the client's own bookkeeping
	sent["store"] = bool(sent.get("store"))  # the provider's default is to keep the response
	headers = {"authorization": f"Bearer {api_key}", "content-type": "application/json"}
	if endpoint is None:
		base = os.environ.get("OPENAI_API_BASE") or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE
		client = httpx.AsyncClient(timeout=upstream.TIMEOUT)
	else:  # a custom endpoint is only ever reached through the connection guard
		base = endpoint.api_base
		client = guarded_http_client(internal=endpoint.is_internal, timeout=upstream.TIMEOUT)
	return await upstream.open_stream(client, f"{base.rstrip('/')}/responses", sent, headers)


def _usage(events: list[dict]) -> dict[str, int]:
	used = next((e["response"].get("usage") for e in reversed(events) if e["type"] in ("response.completed", "response.incomplete")), None) or {}
	cached = (used.get("input_tokens_details") or {}).get("cached_tokens") or 0
	return {"prompt": used.get("input_tokens") or 0, "completion": used.get("output_tokens") or 0, "cache_read": cached, "cache_write": 0}


def _said_length(events: list[dict]) -> int:
	return sum(len(e["delta"]) for e in events if e["type"].endswith(".delta") and isinstance(e.get("delta"), str))


def _items(events: list[dict]) -> list[tuple[int, dict]]:
	return [(e.get("output_index", 0), e["item"]) for e in events if e["type"] == "response.output_item.done"]


def _call_of(item: dict) -> tuple[str, str] | None:
	kind = item.get("type")
	if kind == "function_call":
		return item.get("name") or "", item.get("arguments") or ""
	if kind == "custom_tool_call":
		return item.get("name") or "", item.get("input") or ""
	if kind == "local_shell_call":
		return "local_shell", json.dumps(item.get("action") or {})
	return None


def check(events: list[dict], config: PolicyConfig, found: list[dict]) -> tuple[dict, str | None]:
	"""(``(output, part) -> (said, replacement)``, why the answer must not be sent). Only message text can be rewritten."""
	items = _items(events)
	if {e["output_index"] for e in events if "output_index" in e} - {index for index, _ in items}:
		return {}, INCOMPLETE  # what is checked is the finished items: a part with none has not been read
	entries, stopped_by = tool_rules.apply([call for _, item in items if (call := _call_of(item))], config.tool_rules)
	found.extend(entries)
	if stopped_by:
		return {}, f"{tool_rules.REASON}: {stopped_by}"
	texts: list[tuple[tuple[int, int] | None, str]] = []
	for output_index, item in items:
		if item.get("type") == "message":
			texts += [((output_index, n), part.get("text") or part.get("refusal") or "") for n, part in enumerate(item.get("content") or [])]
		else:
			call = _call_of(item)
			said = [call[1]] if call else [part.get("text") or "" for part in item.get("summary") or []]
			texts += [(None, text) for text in said]
	replacements: dict[tuple[int, int], tuple[str, str]] = {}
	for where, said in texts:
		if not said:
			continue
		decision = policy_service.evaluate_response(said, config)
		found.extend(decision.findings)
		if not decision.allowed:
			if config.enforcement_mode.lower().strip() == "enforce" or decision.enforced:
				return {}, decision.reason_code or "response_blocked"
		elif decision.redacted_text is not None:
			if where is None:
				return {}, "response_redaction_not_possible"
			replacements[where] = (said, decision.redacted_text)
	return replacements, None


def _swap(value: Any, replaced: dict[str, str]) -> Any:
	if isinstance(value, str):
		return replaced.get(value, value)
	if isinstance(value, list):
		return [_swap(item, replaced) for item in value]
	if isinstance(value, dict):
		return {key: _swap(item, replaced) for key, item in value.items()}
	return value


def rewrite(events: list[dict], replacements: dict) -> list[dict]:
	"""The first delta of a replaced part carries its whole new text; every later copy of the old text is swapped."""
	replaced = dict(replacements.values())
	pending = {where: new for where, (_, new) in replacements.items()}

	def one(event: dict) -> dict:
		where = (event.get("output_index", 0), event.get("content_index", 0))
		if event["type"].endswith(".delta") and "content_index" in event and where in replacements:
			return {**event, "delta": pending.pop(where, "")}
		return _swap(event, replaced)

	return [one(event) for event in events] if replaced else events


def error_body(status_code: int, message: str) -> dict:
	code = "rate_limit_exceeded" if status_code == 429 else "policy_violation" if status_code == 446 else "gateway_error"
	return {"error": {"message": message, "type": code, "code": code}}


def error_response(status_code: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
	return JSONResponse(status_code=status_code, content=error_body(status_code, message), headers={**(headers or {}), "X-OpenProxyAI-Gateway-Error": "true"})


def _stream_error(status_code: int, message: str) -> bytes:
	# Codex sends a failed turn again unless the code says the request itself is at fault.
	code = "invalid_prompt" if status_code == 446 and INCOMPLETE not in message else "server_error"
	return sse({"type": "response.failed", "response": {"id": "resp_gateway", "object": "response", "status": "failed", "error": {"code": code, "message": message}}})


def _provider_error(exc: upstream.UpstreamError) -> dict:
	return exc.body if isinstance(exc.body, dict) and "error" in exc.body else error_body(exc.status_code, str(exc))


RESPONSES_STREAM = Dialect(
	name="responses",
	provider=PROVIDER,
	text_of=text_of,
	unreadable=lambda request, _body: request.has_uninspectable_input(),
	send=_send,
	usage_of=_usage,
	said_length=_said_length,
	check=check,
	rewrite=rewrite,
	is_last=lambda event: event["type"] in ("response.completed", "response.incomplete", "response.failed"),
	error_response=error_response,
	stream_error=_stream_error,
	provider_error=_provider_error,
	key_missing="Streamed responses need an OpenAI or OpenAI-compatible provider key.",
)


async def serve_responses_stream(request: ResponsesRequest, **context: Any):
	return await serve(RESPONSES_STREAM, request, model_name, check=_responses_check, max_output=request.max_output_tokens, **context)
