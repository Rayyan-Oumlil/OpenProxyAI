"""What one logged request says the gateway decided."""

import uuid

import pytest

from app.services import audit_logger
from app.services.decision_log import decide


def _decide(status_code=200, error=None, metadata=None, api_key_id=uuid.uuid4()):
	return decide(
		org_id=uuid.uuid4(), request_id=uuid.uuid4(), user_id=uuid.uuid4(), api_key_id=api_key_id, team_id=None,
		status_code=status_code, error_message=error, metadata=metadata or {},
	)


@pytest.mark.parametrize(
	("status_code", "error", "metadata", "expected"),
	[
		(200, None, {}, ("passed", "response", None)),
		(200, None, {"policy": {"action": "log_only", "reason_code": "pii_detected"}}, ("flagged", "policy", "pii_detected")),
		(200, None, {"policy": {"action": "allow"}, "fallback_count": 1}, ("recovered", "provider", None)),
		(200, None, {"fallback_model_used": "openai/gpt-4o-mini"}, ("recovered", "provider", None)),
		(200, None, {"response_blocked": "response_keyword_blocked"}, ("stopped", "response", "response_keyword_blocked")),
		(446, "policy_blocked:blocked_keyword", {"policy": {"action": "block", "allowed": False, "reason_code": "blocked_keyword"}}, ("stopped", "policy", "blocked_keyword")),
		(446, "policy_blocked:no_authorized_model", {"routing": {"mode": "enforce", "model": None}}, ("stopped", "routing", "no_authorized_model")),
		(446, "{'error': {'message': 'response_pii_detected', 'code': 'response_policy_violation'}}", {}, ("stopped", "response", "response_policy_violation")),
		(429, "rate_limited:org_budget_monthly_usd", {}, ("stopped", "budget", "org_budget_monthly_usd")),
		(429, "rate_limited:rpm", {}, ("stopped", "rate_limit", "rpm")),
		(402, "{'error': 'budget_exceeded'}", {}, ("stopped", "budget", "budget_exceeded")),
		(499, "client_disconnected", {}, ("failed", "response", "client_disconnected")),
		(503, "{'error': 'no_provider_key'}", {}, ("failed", "routing", "no_provider_key")),
		(502, "upstream said: the secret prompt", {}, ("failed", "provider", "provider_error")),
		(504, "timed out", {}, ("failed", "provider", "provider_timeout")),
		(400, "{'error': 'invalid_model'}", {}, ("failed", "policy", "invalid_request")),
	],
)
def test_outcome_stage_and_reason(status_code, error, metadata, expected):
	decision = _decide(status_code, error, metadata)
	assert (decision.outcome, decision.stage, decision.reason_code) == expected


def test_free_text_is_never_copied():
	secret = "4111 1111 1111 1111"
	decision = _decide(502, f"provider rejected: {secret}", {"policy": {"action": "allow", "detail": secret}})
	assert secret not in str(decision)


def test_a_request_without_an_api_key_came_from_the_console():
	assert _decide(api_key_id=None).channel == "console"
	assert _decide().channel == "api"


def test_a_batch_line_is_api_traffic():
	assert _decide(api_key_id=None, metadata={"source": "batch"}).channel == "api"


def test_the_rule_and_data_class_are_kept():
	decision = _decide(metadata={"policy": {"action": "log_only", "reason_code": "pii_detected", "triggered_rules": ["pii_detection"]}, "data_class": {"class": "restricted"}})
	assert (decision.rule_id, decision.data_class) == ("pii_detection", "restricted")


async def test_a_failed_write_is_logged_and_does_not_raise(monkeypatch, caplog):
	def broken(org_id):
		raise RuntimeError("database is down")

	monkeypatch.setattr(audit_logger, "org_scoped_session", broken)

	await audit_logger._record_decision(
		org_id=uuid.uuid4(), request_id=uuid.uuid4(), user_id=None, api_key_id=None, team_id=None,
		status_code=200, error_message=None, metadata={},
	)

	assert "could not record the decision" in caplog.text
