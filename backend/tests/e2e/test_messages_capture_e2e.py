"""Claude calls are saved like chat calls: only when the organization asked, masked first, and only what was typed and said."""

import json

import pytest

from app.config import settings
from tests.e2e.conftest import admin_headers
from tests.e2e.test_dlp_enforcement_e2e import _rule, _sql

pytestmark = pytest.mark.e2e

CAPTURE = {"policy": {"payload_capture_sample_rate": 1.0}}
CARD = "4111 1111 1111 1111"


@pytest.fixture
def capturing(make_tenant):
	return make_tenant(provider="anthropic", org_settings=CAPTURE)


def _send(client, tenant, messages, *, stream=False):
	if isinstance(messages, str):
		messages = [{"role": "user", "content": messages}]
	response = client.post(
		"/v1/messages", headers={"x-api-key": tenant.api_key, "anthropic-version": "2023-06-01"},
		json={"model": "claude-sonnet-4-5", "max_tokens": 100, "stream": stream, "messages": messages},
	)
	assert response.status_code == 200, response.text
	return response


def _saved(tenant) -> list[tuple]:
	return [(row.messages, row.output) for row in _sql("SELECT messages, output FROM request_payloads WHERE org_id = :o", o=tenant.org_id)]


@pytest.mark.parametrize("stream", [False, True])
def test_what_was_typed_and_the_reply_are_saved_and_can_be_read_back(e2e_client, capturing, stream):
	response = _send(e2e_client, capturing, "reset a password", stream=stream)

	assert _saved(capturing) == [([{"role": "user", "content": "reset a password"}], "echo: reset a password")]
	found = e2e_client.get(f"/api/v1/investigate/{response.headers['X-OpenProxyAI-Request-Id']}", headers=admin_headers(e2e_client, capturing))
	assert found.json()["answer"] == "echo: reset a password"


def test_history_files_and_agent_notes_are_not_saved(e2e_client, capturing):
	_send(e2e_client, capturing, [
		{"role": "user", "content": [{"type": "text", "text": "<system-reminder>house rules</system-reminder>"}, {"type": "text", "text": "read the file"}]},
		{"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"path": "notes"}}]},
		{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "the file says hunter2"}]},
	])

	[(messages, output)] = _saved(capturing)
	assert messages == [{"role": "user", "content": "read the file"}]
	assert "hunter2" not in json.dumps([messages, output]) and "house rules" not in json.dumps([messages, output])


def test_nothing_is_saved_unless_the_organization_asked(e2e_client, make_tenant):
	tenant = make_tenant(provider="anthropic")

	_send(e2e_client, tenant, "reset a password")
	_send(e2e_client, tenant, "reset a password", stream=True)

	assert _saved(tenant) == []


def test_an_email_is_masked_before_it_is_saved(e2e_client, capturing):
	_send(e2e_client, capturing, "write to ada@example.com")

	[saved] = _saved(capturing)
	assert "ada@example.com" not in json.dumps(saved) and "write to" in saved[0][0]["content"]


def test_a_confidential_call_is_saved_only_when_the_operator_raised_the_limit(e2e_client, capturing, monkeypatch):
	_send(e2e_client, capturing, f"my card is {CARD}")
	assert _saved(capturing) == []

	monkeypatch.setattr(settings, "PAYLOAD_CAPTURE_MAX_DATA_CLASS", "confidential")
	_send(e2e_client, capturing, f"my card is {CARD}")

	[saved] = _saved(capturing)
	assert CARD not in json.dumps(saved)


@pytest.mark.parametrize("stream", [False, True])
def test_the_saved_reply_is_the_masked_one_the_caller_got(e2e_client, capturing, stream):
	_rule(capturing, "mask", "answers", "echo")

	_send(e2e_client, capturing, "hello", stream=stream)

	assert [output for _, output in _saved(capturing)] == ["[REDACTED]: hello"]


@pytest.mark.parametrize("stream", [False, True])
def test_a_blocked_answer_is_not_saved(e2e_client, capturing, stream):
	_rule(capturing, "block", "answers", "echo")

	e2e_client.post(
		"/v1/messages", headers={"x-api-key": capturing.api_key},
		json={"model": "claude-sonnet-4-5", "max_tokens": 100, "stream": stream, "messages": [{"role": "user", "content": "hello"}]},
	)

	assert _saved(capturing) == []
