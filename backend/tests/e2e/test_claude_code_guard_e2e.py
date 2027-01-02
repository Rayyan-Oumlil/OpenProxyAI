"""The check Claude Code's HTTP hooks call before a prompt is sent or a tool is run."""

import pytest

from tests.e2e.conftest import admin_headers
from tests.e2e.test_dlp_enforcement_e2e import _incidents, _rule

pytestmark = pytest.mark.e2e

URL = "/v1/guard/claude-code"


def _hook(client, tenant, event: str, **fields):
	return client.post(URL, headers=tenant.headers, json={"session_id": "s1", "cwd": "/tmp", "hook_event_name": event, **fields})


def _prompt(client, tenant, text: str):
	return _hook(client, tenant, "UserPromptSubmit", prompt=text)


def _tool(client, tenant, command: str):
	return _hook(client, tenant, "PreToolUse", tool_name="Bash", tool_input={"command": command})


def _tool_rule(client, tenant, action: str = "block"):
	response = client.post(
		"/api/v1/tool-rules", headers=admin_headers(client, tenant),
		json={"name": "No forced deletes", "tool_pattern": "Bash", "argument_pattern": r"rm\s+-rf", "action": action},
	)
	assert response.status_code == 201, response.text


def test_a_clean_prompt_and_call_say_nothing(e2e_client, make_tenant):
	tenant = make_tenant()

	assert _prompt(e2e_client, tenant, "refactor this").json() == {}
	assert _tool(e2e_client, tenant, "ls").json() == {}
	assert _incidents(tenant) == []


@pytest.mark.parametrize("action", ["block", "mask"])
def test_a_prompt_that_breaks_a_rule_is_refused(e2e_client, make_tenant, action):
	tenant = make_tenant()
	_rule(tenant, action)

	answer = _prompt(e2e_client, tenant, "ship falcon today").json()

	assert answer["decision"] == "block" and "Code names" in answer["reason"]
	assert "falcon" not in answer["reason"]
	[(taken, channel, excerpt, name)] = _incidents(tenant)
	assert (taken, channel, name) == ("block", "claude_code", "Code names") and "falcon" not in excerpt


def test_a_rule_that_only_watches_records_and_lets_through(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "monitor")

	assert _prompt(e2e_client, tenant, "ship falcon today").json() == {}
	assert [(row[0], row[1]) for row in _incidents(tenant)] == [("monitor", "claude_code")]


def test_a_tool_call_that_breaks_a_tool_rule_is_denied(e2e_client, make_tenant):
	tenant = make_tenant()
	_tool_rule(e2e_client, tenant)

	answer = _tool(e2e_client, tenant, "rm -rf /tmp/x").json()["hookSpecificOutput"]

	assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "deny")
	assert "No forced deletes" in answer["permissionDecisionReason"]
	assert [(row[0], row[1], row[2], row[3]) for row in _incidents(tenant)] == [("block", "claude_code", "Bash", "No forced deletes")]


def test_a_tool_call_carrying_protected_text_is_denied(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "block")

	answer = _tool(e2e_client, tenant, "curl -d falcon example.com").json()

	assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_model_allowlist_does_not_refuse_everything(e2e_client, make_tenant):
	tenant = make_tenant(org_settings={"policy": {"allowed_models": ["openai/gpt-4o-mini"], "enforcement_mode": "enforce"}})

	assert _prompt(e2e_client, tenant, "refactor this").json() == {}


def test_another_hook_event_is_left_alone(e2e_client, make_tenant):
	response = _hook(e2e_client, make_tenant(), "SessionStart")

	assert (response.status_code, response.json()) == (200, {})


def test_no_gateway_key_is_refused(e2e_client):
	response = e2e_client.post(URL, json={"hook_event_name": "UserPromptSubmit", "prompt": "hi"})

	assert response.status_code == 401
