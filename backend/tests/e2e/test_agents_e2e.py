"""Agents: an API key with a name, that can be paused, limited, made to wait for a person, and stopped when it loops."""

import json
import uuid

import pytest

from tests.e2e.conftest import admin_headers, upstream_calls
from tests.e2e.test_dlp_enforcement_e2e import _sql

pytestmark = pytest.mark.e2e


@pytest.fixture
def ran(monkeypatch) -> list[dict]:
	"""Calls that reached the tool server."""
	from app.routes import mcp

	calls: list[dict] = []

	async def upstream(_url, _auth, _method, params):
		calls.append(params)
		return {"content": [{"type": "text", "text": "done"}]}

	monkeypatch.setattr(mcp, "call_upstream", upstream)
	return calls


def _agent(client, tenant, **limits) -> tuple[dict, dict]:
	"""(the agent, the admin's headers)."""
	headers = admin_headers(client, tenant)
	_sql("UPDATE api_keys SET permissions = CAST(:p AS jsonb) WHERE org_id = :o", p=json.dumps(["proxy:llm", "proxy:mcp"]), o=tenant.org_id)
	_sql(
		"INSERT INTO mcp_servers (id, org_id, name, url, is_active, pin_mode, scan_mode) VALUES (gen_random_uuid(), :o, 'github', 'https://tools.example.com/mcp', true, 'off', 'off')",
		o=tenant.org_id,
	)
	[key] = client.get("/api/v1/api-keys", headers=headers).json()
	body = {"name": "support-bot", "purpose": "Answer tickets", "api_key_id": key["id"], "limits": limits}
	response = client.post("/api/v1/agents", headers=headers, json=body)
	assert response.status_code == 201, response.text
	return response.json(), headers


def _call(client, tenant, tool: str = "github__deploy", **arguments) -> dict:
	body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
	return client.post("/v1/mcp", headers=tenant.headers, json=body)


def _chat(client, tenant):
	return client.post("/v1/chat/completions", headers=tenant.headers, json={"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]})


def _second_admin(client, tenant) -> dict:
	from app.utils.crypto import hash_password

	email = f"{uuid.uuid4().hex[:10]}@e2e.example.com"
	_sql(
		"INSERT INTO users (id, org_id, email, password_hash, role, is_active) VALUES (gen_random_uuid(), :o, :e, :p, 'admin', true)",
		o=tenant.org_id, e=email, p=hash_password("Second-admin-1!pass"),
	)
	response = client.post("/api/v1/auth/login", json={"email": email, "password": "Second-admin-1!pass"})
	assert response.status_code == 200, response.text
	return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_a_paused_agent_cannot_call_a_tool_or_a_model(e2e_client, make_tenant, upstream, ran):
	tenant = make_tenant()
	agent, headers = _agent(e2e_client, tenant)
	assert _chat(e2e_client, tenant).status_code == 200 and "result" in _call(e2e_client, tenant).json()

	assert e2e_client.post(f"/api/v1/agents/{agent['id']}/pause", headers=headers).status_code == 200

	before = len(upstream_calls(upstream))
	assert (_chat(e2e_client, tenant).status_code, _call(e2e_client, tenant).status_code) == (403, 403)
	messages = e2e_client.post("/v1/messages", headers=tenant.headers, json={"model": "claude-sonnet-4-5", "max_tokens": 5, "messages": [{"role": "user", "content": "x"}]})
	assert messages.status_code == 403, messages.text
	assert (len(upstream_calls(upstream)), len(ran)) == (before, 1)

	assert e2e_client.post(f"/api/v1/agents/{agent['id']}/resume", headers=headers).status_code == 200
	assert _chat(e2e_client, tenant).status_code == 200


def test_a_tool_that_needs_sign_off_runs_once_after_approval(e2e_client, make_tenant, ran):
	tenant = make_tenant()
	_, headers = _agent(e2e_client, tenant, sign_off=["github__deploy*"])
	other = _second_admin(e2e_client, tenant)

	waiting = _call(e2e_client, tenant, env="prod", note="ssn 123-45-6789").json()["error"]
	assert waiting["data"]["reason_code"] == "approval_required" and not ran
	again = _call(e2e_client, tenant, env="prod", note="ssn 123-45-6789").json()["error"]
	assert again["data"]["approval_id"] == waiting["data"]["approval_id"], "one wait per thing asked"
	[pending] = e2e_client.get("/api/v1/approvals", headers=other).json()
	assert "prod" in pending["preview"] and "123-45-6789" not in pending["preview"]

	decided = e2e_client.post(f"/api/v1/approvals/{pending['id']}/decide", headers=other, json={"approve": True})
	assert decided.status_code == 200, decided.text

	assert "result" in _call(e2e_client, tenant, env="prod", note="ssn 123-45-6789").json()
	assert "error" in _call(e2e_client, tenant, env="prod", note="ssn 123-45-6789").json(), "single use"
	assert len(ran) == 1


def test_an_approval_is_for_these_arguments_and_expires(e2e_client, make_tenant, ran):
	tenant = make_tenant()
	_, headers = _agent(e2e_client, tenant, sign_off=["github__deploy"])
	other = _second_admin(e2e_client, tenant)
	first = _call(e2e_client, tenant, env="staging").json()["error"]["data"]["approval_id"]
	assert e2e_client.post(f"/api/v1/approvals/{first}/decide", headers=other, json={"approve": True}).status_code == 200

	assert "error" in _call(e2e_client, tenant, env="prod").json()
	_sql("UPDATE approvals SET expires_at = (now() AT TIME ZONE 'utc') - interval '1 minute' WHERE org_id = :o", o=tenant.org_id)
	assert "error" in _call(e2e_client, tenant, env="staging").json()
	assert e2e_client.post(f"/api/v1/approvals/{first}/decide", headers=other, json={"approve": True}).status_code == 409
	assert not ran


def test_nobody_approves_their_own_request(e2e_client, make_tenant, ran):
	tenant = make_tenant()
	_, headers = _agent(e2e_client, tenant, sign_off=["github__deploy"])
	approval = _call(e2e_client, tenant).json()["error"]["data"]["approval_id"]

	response = e2e_client.post(f"/api/v1/approvals/{approval}/decide", headers=headers, json={"approve": True})

	assert response.status_code == 403, response.text


def test_the_loop_stop_counts_across_workers(e2e_client, make_tenant, ran):
	"""The count lives in Redis, not in the process that happens to serve the call."""
	tenant = make_tenant()
	agent, headers = _agent(e2e_client, tenant, loop={"repeats": 3, "seconds": 60})

	answers = [_call(e2e_client, tenant, env="prod").json() for _ in range(3)]

	assert [("result" in a) for a in answers] == [True, True, False]
	assert answers[2]["error"]["data"]["reason_code"] == "agent_loop_stopped"
	assert _call(e2e_client, tenant, env="prod").status_code == 403
	[seen] = e2e_client.get("/api/v1/agents", headers=headers).json()["agents"]
	assert (seen["state"], len(ran)) == ("paused", 2)


def test_the_daily_limit_and_the_summary(e2e_client, make_tenant, ran):
	tenant = make_tenant()
	_, headers = _agent(e2e_client, tenant, actions_per_day=2)

	answers = [_call(e2e_client, tenant, n=n).json() for n in range(3)]

	assert answers[2]["error"]["data"]["reason_code"] == "agent_daily_limit"
	summary = e2e_client.get("/api/v1/agents", headers=headers).json()
	assert (summary["actions_today"], summary["waiting_approval"], summary["loops_stopped"]) == (2, 0, 0)
	[seen] = summary["agents"]
	assert (seen["name"], seen["state"], seen["actions_today"]) == ("support-bot", "new", 2)


def test_calls_arriving_together_keep_the_limit(e2e_client, make_tenant, ran):
	from concurrent.futures import ThreadPoolExecutor

	tenant = make_tenant()
	_agent(e2e_client, tenant, actions_per_day=1)

	with ThreadPoolExecutor(max_workers=4) as pool:
		answers = list(pool.map(lambda n: _call(e2e_client, tenant, n=n).json(), range(4)))

	assert (sum("result" in a for a in answers), len(ran)) == (1, 1), answers


def test_an_agent_is_made_only_from_the_organizations_own_key(e2e_client, make_tenant):
	mine, theirs = make_tenant(), make_tenant()
	headers = admin_headers(e2e_client, mine)
	[foreign] = e2e_client.get("/api/v1/api-keys", headers=admin_headers(e2e_client, theirs)).json()

	response = e2e_client.post("/api/v1/agents", headers=headers, json={"name": "x", "api_key_id": foreign["id"]})

	assert response.status_code == 404, response.text
