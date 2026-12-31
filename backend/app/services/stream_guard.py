"""Response guardrails for streamed chat answers.

A violation can be split across chunks, so an org with guardrails on gets its stream held until the answer is
complete, checked whole, and only then sent. Same rules as the non-streaming path.
"""

from typing import Any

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


def check_stream(
	payloads: list[dict[str, Any]], config: PolicyConfig, found: list[dict] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
	"""The chunks to send, and the reason code when the answer must not be sent at all. What the data protection rules
	found is added to ``found``."""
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
