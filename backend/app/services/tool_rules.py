"""Rules over the tool calls a model asks for: which tool, and what it is to be run with. Pure.

The gateway can refuse to hand a call back to an agent. It cannot stop what the agent runs without asking a model.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any

import regex

from app.services.dlp_engine import PATTERN_TIMEOUT_SECONDS

REASON = "tool_call_blocked"


@dataclass(frozen=True)
class ToolRule:
	id: str
	name: str
	tool_pattern: str
	argument_pattern: str = ""  # empty: any arguments
	action: str = "monitor"  # monitor | block
	version: int = 1


def _strings(value: Any) -> list[str]:
	if isinstance(value, str):
		return [value]
	if isinstance(value, dict):
		return [s for pair in value.items() for part in pair for s in _strings(part)]
	if isinstance(value, list):
		return [s for item in value for s in _strings(item)]
	return []


def _matches(rule: ToolRule, name: str, arguments: str) -> bool:
	if not fnmatchcase(name, rule.tool_pattern):
		return False
	if not rule.argument_pattern:
		return True
	try:
		decoded = json.loads(arguments)
	except (ValueError, RecursionError):
		decoded = None
	candidates = [arguments] if decoded is None else [*_strings(decoded), json.dumps(decoded, ensure_ascii=False)]
	try:
		return any(regex.search(rule.argument_pattern, text, timeout=PATTERN_TIMEOUT_SECONDS) for text in candidates)
	except TimeoutError:
		return True  # a call that could not be checked is not known to be harmless


def apply(calls: Sequence[tuple[str, str]], rules: Sequence[ToolRule]) -> tuple[list[dict[str, Any]], str | None]:
	"""(incident entries, the name of the rule that stops the answer). ``calls`` are (tool name, arguments as JSON text).
	The excerpt is the tool's name only: arguments hold file contents and commands."""
	entries: dict[str, dict[str, Any]] = {}
	blocked: str | None = None
	for name, arguments in calls:
		for rule in rules:
			if _matches(rule, name, arguments):
				entries.setdefault(rule.id, {
					"rule_id": rule.id, "rule": rule.name, "version": rule.version, "action": rule.action, "label": "tool_call",
					"excerpt": name[:200],
				})
				if rule.action == "block":
					blocked = blocked or rule.name
	return list(entries.values()), blocked
