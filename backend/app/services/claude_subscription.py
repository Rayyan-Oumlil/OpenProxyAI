"""Answer ``anthropic/*`` chat calls with the owner's Claude subscription, for the owner's own testing.

Only active when both CLAUDE_CODE_OAUTH_TOKEN and REGISTER_ALLOWED_EMAILS are set: a subscription must
never serve accounts other than the owner's.
"""

import tempfile
from typing import Any

import litellm
from fastapi import HTTPException

from app.config import settings


def enabled() -> bool:
	return bool(settings.CLAUDE_CODE_OAUTH_TOKEN and settings.REGISTER_ALLOWED_EMAILS)


def _text(content: Any) -> str:
	if isinstance(content, str):
		return content
	if isinstance(content, list) and all(part.get("type") == "text" for part in content):
		return "\n".join(part["text"] for part in content)
	raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection takes text only"})


async def _ask(model: str, messages: list[dict]) -> str:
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
			return event.result
	raise HTTPException(status_code=502, detail={"error": "provider_error", "detail": "Claude returned no reply"})


def with_subscription(call):
	"""Wrap ``litellm.acompletion``; litellm's mock_response builds the normal (or streamed) response shape."""

	async def acompletion(**kwargs: Any) -> Any:
		provider, _, model = str(kwargs.get("model", "")).partition("/")
		if not (enabled() and provider == "anthropic"):
			return await call(**kwargs)
		if kwargs.get("tools") or kwargs.get("functions"):
			raise HTTPException(status_code=400, detail={"error": "unsupported", "detail": "The subscription connection has no tool calling"})
		reply = await _ask(model, kwargs["messages"])
		return await litellm.acompletion(**{**kwargs, "mock_response": reply})

	return acompletion
