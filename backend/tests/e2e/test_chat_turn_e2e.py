"""A chat the gateway watched but did not carry: recorded, checked and, when asked for, kept."""

import json

import pytest

from tests.e2e.test_dlp_enforcement_e2e import _incidents, _rule, _sql

pytestmark = pytest.mark.e2e

URL = "/v1/guard/chat-turn"
CAPTURE = {"policy": {"payload_capture_sample_rate": 1.0}}
TURN = {"model": "claude-sonnet-4-5", "conversation_id": "c-1", "prompt": "reset a password", "reply": "Open settings."}


def _record(client, tenant, **fields):
	return client.post(URL, headers=tenant.headers, json={**TURN, **fields})


def _logs(tenant) -> list:
	return _sql("SELECT request_id, status_code, model, provider, cost_usd, request_metadata FROM request_logs WHERE org_id = :o", o=tenant.org_id)


def _saved(tenant) -> list[tuple]:
	return [(row.messages, row.output) for row in _sql("SELECT messages, output FROM request_payloads WHERE org_id = :o", o=tenant.org_id)]


def test_a_watched_turn_is_logged_as_a_plan_call_that_costs_nothing(e2e_client, make_tenant):
	tenant = make_tenant()

	response = _record(e2e_client, tenant)

	assert response.status_code == 200, response.text
	[log] = _logs(tenant)
	assert (log.status_code, log.model, log.provider, float(log.cost_usd)) == (200, "anthropic/claude-sonnet-4-5", "anthropic", 0.0)
	metadata = log.request_metadata
	assert (metadata["channel"], metadata["billing"], metadata["session_id"], metadata["tokens_estimated"]) == ("claude_web", "claude_plan", "c-1", True)
	assert str(log.request_id) == response.json()["request_id"]
	assert _saved(tenant) == []


def test_its_text_is_kept_when_the_organization_asked(e2e_client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)

	_record(e2e_client, tenant, prompt="write to ada@example.com")

	[(messages, reply)] = _saved(tenant)
	assert reply == "Open settings." and "ada@example.com" not in json.dumps(messages) and "write to" in messages[0]["content"]


def test_a_rule_it_broke_is_noted_and_nothing_is_said_to_be_stopped(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "block")

	assert _record(e2e_client, tenant, prompt="ship falcon").status_code == 200

	[incident] = _incidents(tenant)
	assert (incident.action_taken, incident.channel) == ("monitor", "claude_web")


def test_it_needs_a_gateway_key(e2e_client):
	assert e2e_client.post(URL, json=TURN).status_code == 401


@pytest.mark.parametrize("fields", [{"prompt": ""}, {"model": ""}, {"model": "x" * 101}, {"reply": "x" * 200_001}])
def test_an_unusable_turn_is_refused(e2e_client, make_tenant, fields):
	assert _record(e2e_client, make_tenant(), **fields).status_code == 422
