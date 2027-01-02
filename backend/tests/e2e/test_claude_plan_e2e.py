"""Claude Code signed in to a Claude plan: the gateway checks and logs the request, then sends it on with the caller's own login."""

import pytest

from app.config import settings
from tests.e2e.conftest import fetch_request_logs, upstream_calls
from tests.e2e.test_dlp_enforcement_e2e import _rule, _sql

pytestmark = pytest.mark.e2e

MODEL = "claude-sonnet-4-5"
LOGIN = "Bearer sk-ant-oat01-the-callers-own-login"


@pytest.fixture
def tenant(make_tenant, monkeypatch):
	made = make_tenant(provider="anthropic")
	monkeypatch.setattr(settings, "CLAUDE_PLAN_EMAILS", f"someone@else.example, {made.admin_email.upper()}")
	return made


def _headers(tenant, **more):
	return {"X-OpenProxyAI-Key": tenant.api_key, "Authorization": LOGIN, "anthropic-version": "2023-06-01", **more}


def _send(client, tenant, content="hello", *, model=MODEL, headers=None, **extra):
	return client.post(
		"/v1/messages", headers=headers or _headers(tenant),
		json={"model": model, "max_tokens": 100, "messages": [{"role": "user", "content": content}], **extra},
	)


def _new_calls(upstream, before: int) -> list[dict]:
	return upstream_calls(upstream)[before:]


def test_the_callers_login_is_sent_on_and_no_stored_key(e2e_client, tenant, upstream):
	response = _send(e2e_client, tenant, headers=_headers(tenant, **{
		"anthropic-beta": "context-management-2025-06-27", "user-agent": "claude-cli/2.1.0", "x-app": "cli",
		"cookie": "session=secret", "x-forwarded-for": "10.0.0.1",
	}))

	assert response.status_code == 200, response.text
	call = upstream_calls(upstream)[-1]
	sent = call["headers"]
	assert sent["authorization"] == LOGIN
	assert (sent["anthropic-beta"], sent["user-agent"], sent["x-app"]) == ("context-management-2025-06-27", "claude-cli/2.1.0", "cli")
	assert not {"x-api-key", "cookie", "x-forwarded-for", "x-openproxyai-key"} & set(sent)
	assert tenant.api_key not in str(sent)


def test_a_plan_request_is_logged_at_no_cost(e2e_client, tenant):
	assert _send(e2e_client, tenant).status_code == 200

	[log] = fetch_request_logs(tenant.org_id)
	assert (log["status_code"], log["model"], log["prompt_tokens"], log["completion_tokens"]) == (200, f"anthropic/{MODEL}", 1300, 50)
	assert float(log["cost_usd"]) == 0
	[(stored,)] = _sql("SELECT request_metadata::text FROM request_logs WHERE org_id = :o", o=tenant.org_id)
	assert '"billing": "claude_plan"' in stored and "sk-ant-oat" not in stored


def test_a_stream_is_passed_through_at_no_cost(e2e_client, tenant):
	response = _send(e2e_client, tenant, stream=True)

	assert response.status_code == 200, response.text
	assert "message_stop" in response.text
	assert float(response.headers.get("x-openproxyai-cost-usd", 0)) == 0


def test_rules_still_apply(e2e_client, tenant, upstream):
	_rule(tenant, "block")
	before = len(upstream_calls(upstream))

	response = _send(e2e_client, tenant, "ship falcon today")

	assert response.status_code == 446, response.text
	assert _new_calls(upstream, before) == []


def test_an_account_not_on_the_list_is_refused(e2e_client, make_tenant, upstream, monkeypatch):
	stranger = make_tenant(provider="anthropic")
	monkeypatch.setattr(settings, "CLAUDE_PLAN_EMAILS", "someone@else.example")
	before = len(upstream_calls(upstream))

	response = _send(e2e_client, stranger)

	assert response.status_code == 403, response.text
	assert _new_calls(upstream, before) == []


@pytest.mark.parametrize("login", [None, "Bearer opai_not_a_login", "Basic abc"])
def test_a_gateway_key_without_a_login_is_never_served_from_a_stored_key(e2e_client, tenant, upstream, login):
	headers = {"X-OpenProxyAI-Key": tenant.api_key, **({"Authorization": login} if login else {})}
	before = len(upstream_calls(upstream))

	response = _send(e2e_client, tenant, headers=headers)

	assert response.status_code == 401, response.text
	assert _new_calls(upstream, before) == []


def test_the_providers_refusal_and_limit_headers_come_through(e2e_client, tenant):
	response = _send(e2e_client, tenant, model="claude-limited")

	assert response.status_code == 429, response.text
	assert response.json()["error"]["message"] == "plan limit reached"
	assert (response.headers["retry-after"], response.headers["anthropic-ratelimit-unified-status"]) == ("7", "rejected")


def test_count_tokens_takes_the_same_headers(e2e_client, tenant):
	response = e2e_client.post("/v1/messages/count_tokens", headers=_headers(tenant), json={"model": MODEL, "messages": [{"role": "user", "content": "hello there"}]})

	assert response.status_code == 200, response.text
	assert response.json()["input_tokens"] > 0
