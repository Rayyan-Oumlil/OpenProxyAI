"""What a Claude call saves when the organization keeps prompts: what the person typed last, and the words of the reply.

A coding agent sends the whole history on every call, with the files it read and notes of its own inside it. None of that
is kept: it repeats on every call, and it is where other people's data and secrets are most likely to be.
"""

from __future__ import annotations

import re
from typing import Any

from app.services import messages_shape as shape

_AGENT_NOTE = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
_ATTACHMENTS = {"image": "[image]", "document": "[document]"}


def _typed(content: Any) -> str:
	blocks = [{"type": "text", "text": content}] if isinstance(content, str) else [b for b in content or [] if isinstance(b, dict)]
	if any(block.get("type") == "tool_result" for block in blocks):
		return ""  # the agent answering a tool call, whatever text it puts beside the result
	words = [kept for block in blocks if block.get("type") == "text" and (kept := _AGENT_NOTE.sub("", block.get("text") or "").strip())]
	return "\n".join(words + [_ATTACHMENTS[block["type"]] for block in blocks if block.get("type") in _ATTACHMENTS])


def prompt(request: dict[str, Any]) -> str:
	sent = (_typed(m.get("content")) for m in reversed(request.get("messages") or []) if m.get("role") == "user")
	return next((text for text in sent if text), "")


def _reply(blocks: dict[int, tuple[str, str]], calls: list[tuple[str, str]]) -> str:
	"""The words, then the names of the tools called: a reply with no words still says what it did."""
	words = [said for _, (kind, said) in sorted(blocks.items()) if kind == "text" and said]
	used = [f"[used {', '.join(name for name, _arguments in calls)}]"] if calls else []
	return "\n".join(words + used)


def reply_of_stream(events: list[dict[str, Any]]) -> str:
	return _reply(shape.blocks_of_stream(events), shape.calls_of_stream(events))


def reply_of_body(body: dict[str, Any]) -> str:
	return _reply(shape.blocks_of_body(body), shape.calls_of_body(body))
