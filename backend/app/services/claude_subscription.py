"""Answer ``anthropic/*`` chat calls with the owner's Claude subscription, for the owner's own testing.

Only active when both CLAUDE_CODE_OAUTH_TOKEN and REGISTER_ALLOWED_EMAILS are set: a subscription must
never serve accounts other than the owner's.
"""

import tempfile
from collections.abc import AsyncIterator
from typing import Any

import litellm
from fastapi import HTTPException
from litellm.types.llms.openai import ResponseAPIUsage

from app.config import settings


def enabled() -> bool:
	return bool(settings.CLAUDE_CODE_OAUTH_TOKEN and settings.REGISTER_ALLOWED_EMAILS)


def _text(content: Any) -> str:
	if isinstance(content, str):
		return content
	if isinstance(content, list) and all(part.get("type") == "text" for part in content):
		return "\n".join(part["text"] for part in content)
	raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection takes text only"})


async def _ask(model: str, messages: list[dict]) -> tuple[str, dict[str, int]]:
	from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

	system = "\n\n".join(_text(m["content"]) for m in messages if m["role"] in ("system", "developer"))
	turns = [f"{m['role']}: {_text(m['content'])}" for m in messages if m["role"] not in ("system", "developer")]
	prompt = turns[0].split(": ", 1)[1] if len(turns) == 1 else "Continue this conversation.\n\n" + "\n\n".join(turns)
	# Request text reaches this call: no tools, and no settings or MCP servers from the machine
	options = ClaudeAgentOptions(
		model=model, system_prompt=system or None, tools=[], strict_mcp_config=True, setting_sources=[],
		permission_mode="dontAsk", max_turns=1, cwd=tempfile.gettempdir(),
	)
	async for event in query(prompt=prompt, options=options):
		if isinstance(event, ResultMessage):
			if event.is_error or not event.result:
				raise HTTPException(status_code=502, detail={"error": "provider_error", "detail": f"Claude: {event.subtype}"})
			if not event.usage:
				raise HTTPException(status_code=502, detail={"error": "provider_error", "detail": "Claude reported no token usage"})
			return event.result, event.usage
	raise HTTPException(status_code=502, detail={"error": "provider_error", "detail": "Claude returned no reply"})


def _usage(used: dict[str, int]) -> litellm.Usage:
	# Claude counts cached input apart from input_tokens; the gateway has one prompt figure
	prompt = sum(used.get(key) or 0 for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
	completion = used.get("output_tokens") or 0
	return litellm.Usage(prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion)


async def _with_usage(stream: Any, usage: litellm.Usage) -> AsyncIterator[Any]:
	async for chunk in stream:
		if getattr(chunk, "usage", None):
			chunk.usage = usage
		yield chunk


def with_subscription(call):
	"""Wrap ``litellm.acompletion``; litellm's mock_response builds the normal (or streamed) response shape."""

	async def acompletion(**kwargs: Any) -> Any:
		provider, _, model = str(kwargs.get("model", "")).partition("/")
		if not (enabled() and provider == "anthropic"):
			return await call(**kwargs)
		if kwargs.get("tools") or kwargs.get("functions"):
			raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection has no tool calling"})
		reply, used = await _ask(model, kwargs["messages"])
		response = await litellm.acompletion(**{**kwargs, "mock_response": reply})
		if kwargs.get("stream"):
			return _with_usage(response, _usage(used))
		response.usage = _usage(used)
		return response

	return acompletion


def _turns(request: dict[str, Any]) -> list[dict]:
	"""A Responses API request as chat messages. Only plain text turns can be carried over."""
	given = request["input"]
	items = [{"role": "user", "content": given}] if isinstance(given, str) else given
	turns = []
	for item in items:
		if not isinstance(item, dict) or item.get("type", "message") != "message":
			raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection takes text messages only"})
		content = item["content"]
		if isinstance(content, list):
			content = [{**part, "type": "text"} if part.get("type") in ("input_text", "output_text") else part for part in content]
		turns.append({"role": item["role"], "content": _text(content)})
	if request.get("instructions"):
		return [{"role": "system", "content": request["instructions"]}, *turns]
	return turns


def responses_with_subscription(call):
	"""The same as ``with_subscription``, for ``litellm.aresponses``."""

	async def aresponses(**kwargs: Any) -> Any:
		provider, _, model = str(kwargs.get("model", "")).partition("/")
		if not (enabled() and provider == "anthropic"):
			return await call(**kwargs)
		if kwargs.get("tools") or kwargs.get("stream") or kwargs.get("previous_response_id"):
			raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection has no tools, streaming or stored responses here"})
		reply, used = await _ask(model, _turns(kwargs))
		response = await litellm.aresponses(**{**kwargs, "mock_response": reply})
		usage = _usage(used)
		response.usage = ResponseAPIUsage(input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens, total_tokens=usage.total_tokens)
		return response

	return aresponses
