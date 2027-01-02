"""POST /v1/messages: Anthropic's shape, for the pass-through pipeline."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.schemas.messages import MessagesRequest
from app.services import caller_key, claude_plan
from app.services import messages_transcript as transcript
from app.services import messages_shape as shape
from app.services import messages_upstream as upstream
from app.services.passthrough import Dialect, Transcript, serve
from app.services.policy_service import PolicyConfig

PROVIDER = "anthropic"


def model_name(model: str) -> str:
	"""Coding agents send the bare model name; ``anthropic/name`` is accepted too. Anything else is a 400."""
	provider, _, name = model.rpartition("/")
	if provider not in ("", PROVIDER) or not name:
		raise HTTPException(status_code=400, detail="The Messages route serves Anthropic models only")
	return name


async def _send(api_key: str, _endpoint: Any, body: dict, http_request: Any) -> Any:
	headers = http_request.headers
	return await upstream.send(api_key, body, headers.get("anthropic-version"), headers.get("anthropic-beta"), http_request.url.query)


async def _send_as_caller(body: dict, http_request: Any) -> Any:
	headers = http_request.headers
	sent = caller_key.forwarded(PROVIDER, headers) if getattr(http_request.state, "own_key", False) else claude_plan.forwarded(headers)
	return await upstream.send_as_caller(sent, body, http_request.url.query)


def _usage(events: list[dict]) -> dict[str, int]:
	"""Anthropic counts cached input apart from ``input_tokens``; the gateway has one prompt figure."""
	used = shape.usage_of(events)
	written, read = used.get("cache_creation_input_tokens", 0), used.get("cache_read_input_tokens", 0)
	return {"prompt": used.get("input_tokens", 0) + written + read, "completion": used.get("output_tokens", 0), "cache_write": written, "cache_read": read}


def _answer_body(body: dict, config: PolicyConfig, found: list[dict]) -> tuple[dict, str | None]:
	replacements, blocked = shape.check_answer(shape.blocks_of_body(body), shape.calls_of_body(body), config, found)
	return shape.rewrite_body(body, replacements), blocked


def _provider_error(exc: upstream.UpstreamError) -> dict:
	return exc.body if isinstance(exc.body, dict) and exc.body.get("type") == "error" else shape.error_body(exc.status_code, str(exc))


MESSAGES = Dialect(
	name="messages",
	provider=PROVIDER,
	text_of=shape.text_of,
	injection_text_of=shape.read_by_model,
	unreadable=lambda _request, body: shape.has_unreadable(body),
	send=_send,
	send_as_caller=_send_as_caller,
	usage_of=_usage,
	said_length=lambda events: sum(len(text) for _, text in shape.blocks_of_stream(events).values()),
	check=lambda events, config, found: shape.check_answer(shape.blocks_of_stream(events), shape.calls_of_stream(events), config, found),
	rewrite=shape.rewrite_stream,
	is_last=lambda event: event["type"] == "message_stop",
	error_response=shape.error_response,
	stream_error=lambda status_code, message: shape.sse(shape.error_body(status_code, message)),
	provider_error=_provider_error,
	key_missing="The Messages route needs an Anthropic API key. To use a Claude plan, send the gateway key in X-OpenProxyAI-Key.",
	answer_body=_answer_body,
	transcript=Transcript(transcript.prompt, transcript.reply_of_stream, transcript.reply_of_body),
)


async def serve_messages(request: MessagesRequest, **context: Any):
	if (request.model_extra or {}).get("mcp_servers"):
		return shape.error_response(400, "mcp_servers is not allowed: connect tools through the gateway's MCP endpoint")
	return await serve(MESSAGES, request, model_name, max_output=request.max_tokens, **context)
