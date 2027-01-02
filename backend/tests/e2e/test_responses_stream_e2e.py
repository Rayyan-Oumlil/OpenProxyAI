"""Streaming on /v1/responses, as Codex uses it: admitted, checked, priced and logged like any other request."""

import json
import time

import pytest

from tests.e2e.conftest import admin_headers, fetch_request_logs, upstream_calls
from tests.e2e.test_dlp_enforcement_e2e import _incidents_after_stream, _rule

pytestmark = pytest.mark.e2e

MODEL = "gpt-4o-mini"
SHELL = {"type": "function", "name": "exec_command", "description": "Run a command", "parameters": {"type": "object"}, "strict": False}


def _codex(said: str, **extra) -> dict:
	"""The shape Codex sends."""
	return {
		"model": MODEL, "stream": True, "store": False, "include": ["reasoning.encrypted_content"], "reasoning": {"summary": "auto"},
		"prompt_cache_key": "01a2-task", "client_metadata": {"turn_id": "01a2d10a"}, "tool_choice": "auto", "parallel_tool_calls": True,
		"input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": said}]}],
		"tools": [SHELL, {"type": "namespace", "name": "goals", "description": "goals", "tools": [{**SHELL, "name": "set_goal"}]}], **extra,
	}


def _send(client, tenant, body: dict, headers: dict | None = None):
	return client.post("/v1/responses", headers={**tenant.headers, **(headers or {})}, json=body)


def _events(response) -> list[dict]:
	return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def _logged(tenant) -> list[dict]:
	"""A stream's row is written just after its last byte."""
	deadline = time.monotonic() + 5
	while not (rows := fetch_request_logs(tenant.org_id)) and time.monotonic() < deadline:
		time.sleep(0.05)
	return rows


def _said(events: list[dict]) -> str:
	return "".join(e["delta"] for e in events if e["type"] == "response.output_text.delta")


def test_a_stream_is_passed_through_billed_and_logged(e2e_client, make_tenant, upstream):
	tenant = make_tenant()

	response = _send(e2e_client, tenant, _codex("hello"))

	assert response.status_code == 200, response.text
	events = _events(response)
	assert (events[0]["type"], events[-1]["type"], _said(events)) == ("response.created", "response.completed", "echo: hello")
	[log] = _logged(tenant)
	assert (log["status_code"], log["model"], log["prompt_tokens"], log["completion_tokens"]) == (200, f"openai/{MODEL}", 1200, 50)
	# 200 input at $0.15, 1000 cached at $0.075, 50 output at $0.60, per million
	assert float(log["cost_usd"]) == pytest.approx(0.000135, abs=1e-6)
	sent = upstream_calls(upstream)[-1]["body"]
	assert "client_metadata" not in sent
	assert (sent["model"], sent["stream"], sent["store"], sent["include"]) == (MODEL, True, False, ["reasoning.encrypted_content"])


def test_a_codex_session_groups_its_requests(e2e_client, make_tenant):
	tenant = make_tenant()
	assert _send(e2e_client, tenant, _codex("hello"), {"session-id": "01a2-codex"}).status_code == 200
	assert _logged(tenant)

	page = e2e_client.get("/api/v1/analytics/logs?session_id=01a2-codex", headers=admin_headers(e2e_client, tenant))

	assert len(page.json()["items"]) == 1, page.text


def test_a_provider_run_tool_is_refused(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	before = len(upstream_calls(upstream))
	nested = {"type": "namespace", "name": "x", "description": "x", "tools": [{"type": "web_search"}]}

	for tool in ({"type": "web_search"}, nested):
		response = _send(e2e_client, tenant, _codex("hello", tools=[tool]))
		assert response.status_code == 422, response.text

	assert len(upstream_calls(upstream)) == before


def test_policy_still_applies(e2e_client, make_tenant, upstream):
	tenant = make_tenant(org_settings={"policy": {"enforcement_mode": "enforce", "blocked_keywords": ["falcon"]}})
	before = len(upstream_calls(upstream))

	response = _send(e2e_client, tenant, _codex("ship falcon"))

	assert response.status_code == 446, response.text
	assert response.json()["error"]["message"]
	assert len(upstream_calls(upstream)) == before


def test_masking_leaves_encrypted_reasoning_alone(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	_rule(tenant, "mask")
	body = _codex("ship falcon")
	body["input"].insert(0, {"type": "reasoning", "id": "rs_1", "summary": [], "content": None, "encrypted_content": "falcon"})

	assert _send(e2e_client, tenant, body).status_code == 200

	sent = upstream_calls(upstream)[-1]["body"]["input"]
	assert sent[0]["encrypted_content"] == "falcon"
	assert sent[1]["content"][0]["text"] == "ship [REDACTED]"


def test_an_answer_is_masked_everywhere_it_appears(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "mask", "answers", "echo")

	response = _send(e2e_client, tenant, _codex("hello"))

	assert _said(_events(response)) == "[REDACTED]: hello"
	assert "echo:" not in response.text


def test_a_blocked_tool_call_never_reaches_codex(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	rule = {"name": "No forced deletes", "tool_pattern": "exec_command", "argument_pattern": r"rm\s+-rf", "action": "block"}
	assert e2e_client.post("/api/v1/tool-rules", headers=headers, json=rule).status_code == 201

	response = _send(e2e_client, tenant, _codex("[tool] rm -rf /tmp/x"))

	assert "call_1" not in response.text and "rm -rf" not in response.text, response.text
	last = _events(response)[-1]
	assert (last["type"], last["response"]["error"]["code"]) == ("response.failed", "invalid_prompt")
	assert "No forced deletes" in last["response"]["error"]["message"]
	assert [(row[0], row[3]) for row in _incidents_after_stream(tenant)] == [("block", "No forced deletes")]


def test_a_budget_that_is_spent_refuses_the_stream(e2e_client, make_tenant, upstream):
	tenant = make_tenant(org_budget_monthly_usd="0.00")
	before = len(upstream_calls(upstream))

	assert _send(e2e_client, tenant, _codex("hello")).status_code == 429
	assert len(upstream_calls(upstream)) == before


def test_a_long_session_is_not_refused_for_its_length(e2e_client, make_tenant):
	tenant = make_tenant()
	body = _codex("hello")
	body["input"] = [{"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "step"}]}] * 900 + body["input"]

	assert _send(e2e_client, tenant, body).status_code == 200
	assert _send(e2e_client, tenant, {**body, "stream": False, "include": None, "reasoning": None, "prompt_cache_key": None, "client_metadata": None, "tools": None}).status_code == 422


@pytest.mark.parametrize("said", ["[cut] hello", "[cut][tool] rm -rf /tmp/x"])
def test_an_answer_cut_short_is_not_released_unchecked(e2e_client, make_tenant, said):
	tenant = make_tenant()
	_rule(tenant, "mask", "answers", "nothing-matches-this")

	response = _send(e2e_client, tenant, _codex(said))

	assert "echo:" not in response.text and "rm -rf" not in response.text, response.text
	assert _events(response)[-1]["type"] == "response.failed"


def test_a_stream_without_usage_still_charges_for_its_input(e2e_client, make_tenant):
	tenant = make_tenant()

	assert _send(e2e_client, tenant, _codex("[cut] " + "word " * 400)).status_code == 200

	[log] = _logged(tenant)
	assert log["prompt_tokens"] > 400 and float(log["cost_usd"]) > 0, log
