"""Turn what the rules found into what happens to a request or an answer, and into the incidents to record.

Entries go into the request's policy metadata (``policy.dlp``); the request log writer turns each into an incident.
They carry a masked excerpt and never the matched value.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.models.dlp import DlpIncident
from app.services import dlp_engine, pii_detection
from app.services.dlp_engine import Finding, Rule

SEVERITY = {"block": "high", "mask": "medium", "warn": "medium", "monitor": "low"}

POLICY_CHECKS = {"pii_detection": "Personal data (policy)", "blocked_keyword": "Blocked keyword", "prompt_injection": "Prompt injection"}


def entries(text: str, findings: Sequence[Finding]) -> list[dict[str, Any]]:
	"""One entry for each rule that matched, however often it did."""
	first: dict[str, Finding] = {}
	for finding in findings:
		first.setdefault(finding.rule_id, finding)
	return [
		{
			"rule_id": f.rule_id, "rule": f.rule_name, "version": f.version, "action": f.action, "label": f.label,
			"excerpt": dlp_engine.excerpt(text, findings, f) if f.label not in ("timed_out", "not_checked") else "",
		}
		for f in first.values()
	]


def policy_entries(text: str, triggered: Sequence[str], keywords: Sequence[str], blocked: bool) -> list[dict[str, Any]]:
	"""Entries for the policy's own checks. Their excerpt hides personal data, secrets and the blocked words."""
	checks = [name for name in triggered if name in POLICY_CHECKS]
	if not checks:
		return []
	rules = [Rule(id="pii", name="pii", kind="builtin", config={"detector": "pii"}, action="block")]
	if any(k.strip() for k in keywords):
		rules.append(Rule(id="words", name="words", kind="words", config={"words": list(keywords)}, action="block"))
	normalized, findings = dlp_engine.scan(text, rules, "prompts")
	excerpt = dlp_engine.excerpt(normalized, findings, findings[0]) if findings else pii_detection.REDACTION
	return [
		{"rule_id": name, "rule": POLICY_CHECKS[name], "version": 0, "action": "block" if blocked else "monitor", "label": name, "excerpt": excerpt}
		for name in checks
	]


def incident_of(decision: Any, entry: dict[str, Any]) -> DlpIncident:
	"""The incident for one entry of a recorded request (``decision`` is a decision_log.Decision)."""
	return DlpIncident(
		org_id=decision.org_id, request_id=decision.request_id, user_id=decision.user_id, channel=decision.channel,
		rule_id=entry["rule_id"][:100], rule_name=entry["rule"][:120], rule_version=entry["version"],
		action_taken=entry["action"], severity=SEVERITY[entry["action"]], excerpt_masked=entry["excerpt"],
	)
