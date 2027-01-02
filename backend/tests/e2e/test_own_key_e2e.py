"""An app calling with its own provider API key: the gateway checks and records the call, then sends it on with that key."""

import json

import pytest

from app.config import settings
from tests.e2e.conftest import fetch_request_logs, upstream_calls
from tests.e2e.test_dlp_enforcement_e2e import _rule, _sql

pytestmark = pytest.mark.e2e

MODEL = "claude-sonnet-4-5"
CHAT_MODEL = "gpt-4o-mini"
OWN = "sk-ant-api03-the-apps-own-key"
OWN_OPENAI = "sk-proj-the-apps-own-key"
CHAT_PATH = "/passthrough/openai/v1/chat/completions"


@pytest.fixture(autouse=True)
def allowed(monkeypatch):
	monkeypatch.setattr(settings, "ALLOW_CALLER_PROVIDER_KEYS", True)


@pytest.fixture
def tenant(make_tenant):
	return make_tenant(provider="anthropic")


def _messages(client, tenant, content="hello", *, headers=None, **extra):
	return client.post(
		"/v1/messages", headers=headers or {"X-OpenProxyAI-Key": tenant.api_key, "x-api-key": OWN, "anthropic-version": "2023-06-01"},
		json={"model": MODEL, "max_tokens": 100, "messages": [{"role": "user", "content": content}], **extra},
	)


def _chat(client, tenant, content="hello", *, headers=None, model=CHAT_MODEL, **extra):
	return client.post(
		CHAT_PATH, headers=headers or {"X-OpenProxyAI-Key": tenant.api_key, "Authorization": f"Bearer {OWN_OPENAI}"},
		json={"model": model, "messages": [{"role": "user", "content": content}], **extra},
	)


def _stored(tenant) -> str:
	[(stored,)] = _sql("SELECT request_metadata::text FROM request_logs WHERE org_id = :o", o=tenant.org_id)
	return stored


def test_an_apps_own_anthropic_key_is_sent_on_and_the_call_is_recorded(e2e_client, tenant, upstream):
	response = _messages(e2e_client, tenant)

	assert response.status_code == 200, response.text
	sent = upstream_calls(upstream)[-1]["headers"]
	assert sent["x-api-key"] == OWN
	assert not {"authorization", "x-openproxyai-key", "cookie"} & set(sent)
	[log] = fetch_request_logs(tenant.org_id)
	assert (log["status_code"], log["model"], log["prompt_tokens"], log["completion_tokens"]) == (200, f"anthropic/{MODEL}", 1300, 50)
	assert float(log["cost_usd"]) == pytest.approx(0.0021, abs=1e-6)
	assert '"billing": "own_key"' in _stored(tenant) and OWN not in _stored(tenant)


def test_own_keys_are_refused_unless_the_operator_allows_them(e2e_client, tenant, upstream, monkeypatch):
	monkeypatch.setattr(settings, "ALLOW_CALLER_PROVIDER_KEYS", False)
	before = len(upstream_calls(upstream))

	statuses = (_messages(e2e_client, tenant).status_code, _chat(e2e_client, tenant).status_code)

	assert statuses == (401, 401)
	assert len(upstream_calls(upstream)) == before


def test_a_gateway_key_is_never_sent_on_as_a_provider_key(e2e_client, tenant, upstream):
	before = len(upstream_calls(upstream))

	anthropic = _messages(e2e_client, tenant, headers={"X-OpenProxyAI-Key": tenant.api_key, "x-api-key": tenant.api_key})
	openai = _chat(e2e_client, tenant, headers={"X-OpenProxyAI-Key": tenant.api_key, "Authorization": f"Bearer {tenant.api_key}"})

	assert (anthropic.status_code, openai.status_code) == (401, 401)
	assert len(upstream_calls(upstream)) == before


def test_rules_apply_to_an_apps_own_key(e2e_client, tenant, upstream):
	_rule(tenant, "block")
	before = len(upstream_calls(upstream))

	anthropic = _messages(e2e_client, tenant, "ship falcon today")
	openai = _chat(e2e_client, tenant, "ship falcon today")

	assert (anthropic.status_code, openai.status_code) == (446, 446), (anthropic.text, openai.text)
	assert openai.json()["error"]["type"] == "policy_violation"
	assert len(upstream_calls(upstream)) == before


def test_a_chat_call_reaches_openai_as_sent_and_is_recorded(e2e_client, tenant, upstream):
	extra = {"tools": [{"type": "function", "function": {"name": "look_up", "parameters": {"type": "object"}}}], "a_newer_field": {"x": 1}}

	response = _chat(e2e_client, tenant, headers={
		"X-OpenProxyAI-Key": tenant.api_key, "Authorization": f"Bearer {OWN_OPENAI}", "openai-organization": "org-abc", "cookie": "session=secret",
	}, **extra)

	assert response.status_code == 200, response.text
	assert response.json()["choices"][0]["message"]["content"] == "echo: hello"
	call = upstream_calls(upstream)[-1]
	assert call["body"] == {"model": CHAT_MODEL, "messages": [{"role": "user", "content": "hello"}], **extra}
	assert (call["authorization"], call["headers"]["openai-organization"]) == (f"Bearer {OWN_OPENAI}", "org-abc")
	assert not {"x-openproxyai-key", "cookie"} & set(call["headers"])
	[log] = fetch_request_logs(tenant.org_id)
	assert (log["status_code"], log["model"], log["prompt_tokens"], log["completion_tokens"]) == (200, f"openai/{CHAT_MODEL}", 10, 5)
	assert float(log["cost_usd"]) > 0
	assert '"billing": "own_key"' in _stored(tenant) and OWN_OPENAI not in _stored(tenant)


def test_a_chat_stream_is_passed_through_and_recorded(e2e_client, tenant):
	response = _chat(e2e_client, tenant, stream=True, stream_options={"include_usage": True})

	assert response.status_code == 200, response.text
	lines = [line for line in response.text.splitlines() if line]
	assert lines[-1] == "data: [DONE]" and all(line.startswith("data: ") for line in lines)
	said = "".join(c["delta"].get("content", "") for line in lines[:-1] for c in json.loads(line[6:])["choices"])
	assert said == "echo: hello"
	[log] = fetch_request_logs(tenant.org_id)
	assert (log["status_code"], log["prompt_tokens"], log["completion_tokens"]) == (200, 10, 5)


def test_a_chat_stream_without_usage_is_still_counted(e2e_client, tenant):
	assert _chat(e2e_client, tenant, "a fairly long question about nothing in particular", stream=True).status_code == 200

	[log] = fetch_request_logs(tenant.org_id)
	assert log["status_code"] == 200 and log["prompt_tokens"] > 0 and log["completion_tokens"] > 0


@pytest.mark.parametrize("stream", [False, True])
def test_a_chat_answer_a_rule_blocks_is_not_delivered(e2e_client, tenant, stream):
	_rule(tenant, "block", applies_to="answers")

	response = _chat(e2e_client, tenant, "say falcon", stream=stream)

	assert "echo:" not in response.text
	assert "answer was blocked" in response.text.lower()


def test_the_providers_refusal_of_a_chat_call_is_passed_back(e2e_client, tenant):
	response = _chat(e2e_client, tenant, model="fail-429")

	assert response.status_code == 429
	assert response.json()["error"]["message"] == "rate limited"


def test_an_own_key_is_refused_where_calls_must_go_through_the_organizations_keys(e2e_client, make_tenant, upstream):
	tenant = make_tenant(provider="anthropic", org_settings={"policy": {"routing_mode": "enforce"}})
	before = len(upstream_calls(upstream))

	anthropic = _messages(e2e_client, tenant)
	openai = _chat(e2e_client, tenant)

	assert (anthropic.status_code, openai.status_code) == (403, 403), (anthropic.text, openai.text)
	assert "own keys" in openai.json()["error"]["message"]
	assert len(upstream_calls(upstream)) == before


def test_a_masking_rule_rewrites_a_chat_call_before_it_leaves(e2e_client, tenant, upstream):
	_rule(tenant, "mask")

	assert _chat(e2e_client, tenant, "ship falcon today").status_code == 200

	assert "falcon" not in json.dumps(upstream_calls(upstream)[-1]["body"])
