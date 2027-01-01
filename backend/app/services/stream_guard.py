"""Response guardrails for streamed chat answers.

A violation can be split across chunks, so an org with guardrails on gets its stream held until the answer is
complete, checked whole, and only then sent. Same rules as the non-streaming path.
"""

from typing import Any

from app.services import tool_rules
from app.services.policy_service import PolicyConfig, policy_service


def _choice_texts(payloads: list[dict]) -> dict[int, str]:
	parts: dict[int, list[str]] = {}
	for payload in payloads:
		for choice in payload.get("choices") or []:
			content = (choice.get("delta") or {}).get("content")
			if content:
				parts.setdefault(choice.get("index", 0), []).append(content)
	return {index: "".join(pieces) for index, pieces in parts.items()}


def _rewrite(payloads: list[dict], replacements: dict[int, str]) -> list[dict]:
	"""Copies of ``payloads`` where each replaced choice carries its whole new text in its first content chunk."""
	pending = dict(replacements)

	def rewrite_choice(choice: dict) -> dict:
		index = choice.get("index", 0)
		if index not in replacements or not (choice.get("delta") or {}).get("content"):
			return choice
		return {**choice, "delta": {**choice["delta"], "content": pending.pop(index, "")}}

	return [
		{**payload, "choices": [rewrite_choice(c) for c in payload["choices"]]} if payload.get("choices") else payload
		for payload in payloads
	]


def _calls(payloads: list[dict]) -> list[tuple[str, str]]:
	calls: dict[tuple[int, int], list[str]] = {}
	for payload in payloads:
		for choice in payload.get("choices") or []:
			delta = choice.get("delta") or {}
			found = [(t.get("index", 0), t.get("function") or {}) for t in delta.get("tool_calls") or []]
			if delta.get("function_call"):
				found.append((-1, delta["function_call"]))
			for index, function in found:
				call = calls.setdefault((choice.get("index", 0), index), ["", ""])
				call[0] += function.get("name") or ""
				call[1] += function.get("arguments") or ""
	return [(name, arguments) for name, arguments in calls.values()]


def calls_of(body: dict[str, Any]) -> list[tuple[str, str]]:
	"""The tool calls in a whole (not streamed) chat answer."""
	functions = []
	for choice in body.get("choices") or []:
		message = choice.get("message") or {}
		functions += [t.get("function") or {} for t in message.get("tool_calls") or []]
		if message.get("function_call"):
			functions.append(message["function_call"])
	return [(f.get("name") or "", f.get("arguments") or "") for f in functions]


def check_stream(
	payloads: list[dict[str, Any]], config: PolicyConfig, found: list[dict] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
	"""The chunks to send, and the reason code when the answer must not be sent at all. What the data protection rules
	found is added to ``found``."""
	entries, stopped_by = tool_rules.apply(_calls(payloads), config.tool_rules)
	if found is not None:
		found.extend(entries)
	if stopped_by:
		return [], f"{tool_rules.REASON}: {stopped_by}"
	replacements: dict[int, str] = {}
	for index, text in _choice_texts(payloads).items():
		decision = policy_service.evaluate_response(text, config)
		if found is not None:
			found.extend(decision.findings)
		if not decision.allowed:
			if config.enforcement_mode == "enforce" or decision.enforced:
				return [], decision.reason_code or "response_blocked"
		elif decision.redacted_text is not None:
			replacements[index] = decision.redacted_text
	return _rewrite(payloads, replacements), None
