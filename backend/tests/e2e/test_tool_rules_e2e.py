"""Tool rules on real requests: a refused tool call never reaches the client, on any route."""

import pytest

from tests.e2e.conftest import admin_headers
from tests.e2e.test_dlp_enforcement_e2e import _incidents, _incidents_after_stream

pytestmark = pytest.mark.e2e

RULE = {"name": "No forced deletes", "tool_pattern": "Bash", "argument_pattern": r"rm\s+-rf", "action": "block"}


def _add(client, tenant, **changes):
	response = client.post("/api/v1/tool-rules", headers=admin_headers(client, tenant), json={**RULE, **changes})
	assert response.status_code == 201, response.text
	return response.json()


def _message(client, tenant, said: str, stream: bool = False):
	return client.post(
		"/v1/messages", headers={"x-api-key": tenant.api_key},
		json={"model": "claude-sonnet-4-5", "max_tokens": 50, "stream": stream, "messages": [{"role": "user", "content": said}]},
	)


@pytest.mark.parametrize("stream", [False, True])
def test_a_tool_call_that_breaks_a_rule_never_reaches_the_client(e2e_client, make_tenant, stream):
	tenant = make_tenant(provider="anthropic")
	_add(e2e_client, tenant)

	response = _message(e2e_client, tenant, "[tool] rm -rf /tmp/x", stream)

	assert "toolu_1" not in response.text and "rm -rf" not in response.text, response.text
	assert "No forced deletes" in response.text
	recorded = _incidents_after_stream(tenant) if stream else _incidents(tenant)
	assert [(row[0], row[2], row[3]) for row in recorded] == [("block", "Bash", "No forced deletes")]


def test_a_harmless_call_goes_through(e2e_client, make_tenant):
	tenant = make_tenant(provider="anthropic")
	_add(e2e_client, tenant)

	response = _message(e2e_client, tenant, "[tool] ls", stream=True)

	assert "toolu_1" in response.text
	assert _incidents(tenant) == []


def test_a_disabled_rule_does_nothing_and_a_deleted_one_is_gone(e2e_client, make_tenant):
	tenant = make_tenant(provider="anthropic")
	rule = _add(e2e_client, tenant)
	headers = admin_headers(e2e_client, tenant)

	changed = e2e_client.patch(f"/api/v1/tool-rules/{rule['id']}", headers=headers, json={"enabled": False})

	assert changed.status_code == 200, changed.text
	assert "toolu_1" in _message(e2e_client, tenant, "[tool] rm -rf /").text
	assert e2e_client.delete(f"/api/v1/tool-rules/{rule['id']}", headers=headers).status_code == 204
	assert e2e_client.get("/api/v1/tool-rules", headers=headers).json() == []


def test_another_org_sees_no_rule_and_cannot_change_it(e2e_client, make_tenant):
	owner, other = make_tenant(), make_tenant()
	rule = _add(e2e_client, owner)
	headers = admin_headers(e2e_client, other)

	assert e2e_client.get("/api/v1/tool-rules", headers=headers).json() == []
	assert e2e_client.patch(f"/api/v1/tool-rules/{rule['id']}", headers=headers, json={"enabled": False}).status_code == 404


def test_a_pattern_that_cannot_compile_is_refused(e2e_client, make_tenant):
	tenant = make_tenant()

	response = e2e_client.post("/api/v1/tool-rules", headers=admin_headers(e2e_client, tenant), json={**RULE, "argument_pattern": "("})

	assert response.status_code == 422, response.text


@pytest.mark.parametrize("stream", [False, True])
def test_the_chat_route_applies_the_rules_too(e2e_client, make_tenant, stream):
	tenant = make_tenant()
	_add(e2e_client, tenant, tool_pattern="run_shell")

	response = e2e_client.post(
		"/v1/chat/completions", headers=tenant.headers,
		json={"model": "openai/tool-call", "stream": stream, "messages": [{"role": "user", "content": "go"}]},
	)

	assert "call_1" not in response.text, response.text
	assert "No forced deletes" in response.text or "tool_call_blocked" in response.text


def test_the_responses_route_applies_the_rules_too(e2e_client, make_tenant):
	tenant = make_tenant()
	_add(e2e_client, tenant, tool_pattern="run_shell")

	response = e2e_client.post("/v1/responses", headers=tenant.headers, json={"model": "openai/tool-call", "input": "go"})

	assert response.status_code == 446, response.text
	assert "call_1" not in response.text
