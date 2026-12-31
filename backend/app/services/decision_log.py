"""One record per request of what the gateway decided: outcome, the stage that decided it, and a reason code.

Only fixed codes go in. Error messages and policy detail strings can quote the request, so they are read to classify it and
never copied.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.request_decision import RequestDecision
from app.services import org_budget
from app.services.policy_service import POLICY_BLOCK_STATUS


@dataclass(frozen=True)
class Decision:
	org_id: uuid.UUID
	request_id: uuid.UUID
	user_id: uuid.UUID | None
	api_key_id: uuid.UUID | None
	team_id: uuid.UUID | None
	channel: str  # api | console
	outcome: str  # passed | flagged | stopped | failed | recovered
	stage: str  # policy | routing | rate_limit | budget | provider | response
	rule_id: str | None = None
	reason_code: str | None = None
	data_class: str | None = None
	detail: dict = field(default_factory=dict)


_FAILURES = {499: ("response", "client_disconnected"), 502: ("provider", "provider_error"), 504: ("provider", "provider_timeout")}


def _served(metadata: dict, policy: dict) -> tuple[str, str, str | None]:
	if metadata.get("response_blocked"):
		return "stopped", "response", str(metadata["response_blocked"])
	if policy.get("action") == "log_only":
		return "flagged", "policy", policy.get("reason_code")
	if metadata.get("fallback_count") or metadata.get("fallback_model_used"):
		return "recovered", "provider", None
	return "passed", "response", None


def _refused(error: str, metadata: dict, policy: dict) -> tuple[str, str, str | None]:
	routing = metadata.get("routing") or {}
	if "response_policy_violation" in error:
		return "stopped", "response", "response_policy_violation"
	if policy.get("allowed") is False or policy.get("action") == "block":
		return "stopped", "policy", policy.get("reason_code")
	if routing.get("mode") == "enforce" and routing.get("model") is None:
		return "stopped", "routing", "no_authorized_model"
	code = error.removeprefix("policy_blocked:") if error.startswith("policy_blocked:") else None
	return "stopped", "policy", code


def _classify(status_code: int, error: str, metadata: dict, policy: dict) -> tuple[str, str, str | None]:
	if status_code < 400:
		return _served(metadata, policy)
	if status_code == POLICY_BLOCK_STATUS:
		return _refused(error, metadata, policy)
	if status_code == 429:
		refused_by_runner = {org_budget.REFUSAL: "org_budget_monthly_usd", org_budget.PERSON_REFUSAL: "user_budget_monthly_usd"}
		limit = refused_by_runner.get(error, error.removeprefix("rate_limited:"))
		return "stopped", "budget" if "budget" in limit else "rate_limit", limit if limit.replace("_", "").isalnum() else None
	if status_code == 402:
		return "stopped", "budget", "budget_exceeded"
	if status_code == 503 and "no_provider_key" in error:
		return "failed", "routing", "no_provider_key"
	if status_code in _FAILURES:
		return "failed", *_FAILURES[status_code]
	if status_code < 500:
		return "failed", "policy", "invalid_request"
	return "failed", "provider", "provider_error"


def decide(
	*, org_id: uuid.UUID, request_id: uuid.UUID, user_id: uuid.UUID | None, api_key_id: uuid.UUID | None, team_id: uuid.UUID | None,
	status_code: int, error_message: str | None, metadata: dict,
) -> Decision:
	policy = metadata.get("policy") or {}
	outcome, stage, reason_code = _classify(status_code, error_message or "", metadata, policy)
	rules = policy.get("triggered_rules") or []
	detail = {"status_code": status_code}
	if rules:
		detail["triggered_rules"] = list(rules)
	if metadata.get("fallback_count"):
		detail["fallback_count"] = metadata["fallback_count"]
	return Decision(
		org_id=org_id, request_id=request_id, user_id=user_id, api_key_id=api_key_id, team_id=team_id,
		channel="api" if api_key_id is not None or metadata.get("source") == "batch" else "console",
		outcome=outcome, stage=stage, reason_code=reason_code[:100] if reason_code else None,
		rule_id=str(rules[0])[:100] if rules else None,
		data_class=(metadata.get("data_class") or {}).get("class"), detail=detail,
	)


async def record(db: AsyncSession, decision: Decision) -> None:
	"""Add the record to ``db``, which must already be scoped to the decision's organization; the caller commits."""
	db.add(RequestDecision(**asdict(decision)))
