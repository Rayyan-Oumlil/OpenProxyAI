"""An assistant calls Integration Hub tools: reads run, writes wait for an administrator, and every call is governed."""

import asyncio
import json

import httpx
import pytest

from app.services import jobs
from app.services.integration_hub import http
from tests.e2e.conftest import admin_headers, fetch_request_logs, upstream_calls
from tests.fixtures.connector_documents import OPENAPI

pytestmark = pytest.mark.e2e

READ, WRITE = "orders__listOrders", "orders__createOrder"


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


@pytest.fixture
def remote(monkeypatch):
	"""A fake business system in place of the network."""
	seen: list[httpx.Request] = []

	def handler(request):
		seen.append(request)
		return httpx.Response(200, json={"orders": ["A-1"]})

	async def resolve(host, port):
		return ["93.184.216.34"]

	monkeypatch.setattr(http, "TRANSPORT", httpx.MockTransport(handler))
	monkeypatch.setattr(http, "RESOLVER", resolve)
	monkeypatch.setattr("app.routes.connectors.address_refusal", lambda url: None)
	return seen


def _connector(client, headers) -> None:
	made = client.post("/api/v1/connectors", headers=headers, json={"name": "orders", "kind": "openapi", "document": OPENAPI})
	assert made.status_code == 201, made.text
	on = [READ.split("__")[1], WRITE.split("__")[1]]
	assert client.patch(f"/api/v1/connectors/{made.json()['id']}", headers=headers, json={"enabled_tools": on}).status_code == 200


def _assistant(client, headers, tools: list[dict], name: str = "clerk") -> str:
	body = {"name": name, "instructions": "You handle orders.", "model": "openai/gpt-4o-mini", "tools": tools}
	made = client.post("/api/v1/assistants", headers=headers, json=body)
	assert made.status_code == 201, made.text
	assert client.post(f"/api/v1/assistants/{made.json()['id']}/publish", headers=headers, json={}).status_code == 200
	return made.json()["id"]


def _ask(client, headers, assistant: str, text: str) -> dict:
	response = client.post(f"/api/v1/assistants/{assistant}/chat", headers=headers, json={"messages": [{"role": "user", "content": text}]})
	assert response.status_code == 200, response.text
	return response.json()


def test_a_read_runs_and_its_result_reaches_the_answer(client, make_tenant, remote, upstream):
	tenant = make_tenant()
	headers = admin_headers(client, tenant)
	_connector(client, headers)
	assistant = _assistant(client, headers, [{"name": READ}])

	reply = _ask(client, headers, assistant, f"[call {READ} {{}}]")

	assert reply["pending"] is None and reply["tools_used"] == [READ]
	assert "A-1" in reply["answer"] and len(remote) == 1
	assert [t["function"]["name"] for t in upstream_calls(upstream)[0]["body"]["tools"]] == [READ]
	assert any(row["model"] == READ and row["status_code"] == 200 for row in fetch_request_logs(tenant.org_id))


def test_a_write_waits_for_an_administrator_and_runs_once(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	_connector(client, headers)
	assistant = _assistant(client, headers, [{"name": WRITE}])

	reply = _ask(client, headers, assistant, f'[call {WRITE} {{"body": {{"sku": "X"}}}}]')

	assert reply["pending"]["tool"] == WRITE and remote == []
	waiting = client.get("/api/v1/assistant-actions", headers=headers).json()
	assert [(a["id"], a["status"]) for a in waiting] == [(reply["pending"]["id"], "pending")]

	decided = client.post(f"/api/v1/assistant-actions/{waiting[0]['id']}/approve", headers=headers)
	assert decided.status_code == 200, decided.text
	assert decided.json()["status"] == "done" and "A-1" in decided.json()["answer"]
	assert len(remote) == 1 and json.loads(remote[0].content) == {"sku": "X"}
	assert client.post(f"/api/v1/assistant-actions/{waiting[0]['id']}/approve", headers=headers).status_code == 409
	assert len(remote) == 1


def test_a_rejected_write_is_never_run(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	_connector(client, headers)
	assistant = _assistant(client, headers, [{"name": WRITE}])
	pending = _ask(client, headers, assistant, f'[call {WRITE} {{"body": {{"sku": "X"}}}}]')["pending"]

	decided = client.post(f"/api/v1/assistant-actions/{pending['id']}/reject", headers=headers).json()

	assert decided["status"] == "rejected" and "declined" in decided["answer"] and remote == []


def test_a_tool_the_assistant_was_not_given_is_refused(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	_connector(client, headers)
	assistant = _assistant(client, headers, [{"name": READ}])

	reply = _ask(client, headers, assistant, f'[call {WRITE} {{"body": {{}}}}]')

	assert reply["pending"] is None and reply["tools_used"] == [] and remote == []


def test_only_tools_the_organization_has_can_be_given(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	theirs = admin_headers(client, make_tenant())
	_connector(client, theirs)
	body = {"name": "clerk", "instructions": "x", "model": "openai/gpt-4o-mini", "tools": [{"name": READ}]}

	assert client.post("/api/v1/assistants", headers=headers, json=body).status_code == 404


def test_a_job_waits_while_a_step_asks_to_write(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	_connector(client, headers)
	assistant = _assistant(client, headers, [{"name": WRITE}])
	task = f'[call {WRITE} {{"body": {{"sku": "Y"}}}}]'
	run = client.post("/api/v1/orchestrations", headers=headers, json={"task": task, "steps": [{"assistant_id": assistant}], "budget_usd": 1}).json()["id"]
	asyncio.run(jobs.run_due_jobs())

	def current() -> dict:
		return next(r for r in client.get("/api/v1/orchestrations", headers=headers).json() if r["id"] == run)

	assert current()["state"] == "action" and remote == []
	assert client.post(f"/api/v1/orchestrations/{run}/approve", headers=headers).status_code == 409
	action = client.get("/api/v1/assistant-actions", headers=headers).json()[0]["id"]
	assert client.post(f"/api/v1/assistant-actions/{action}/approve", headers=headers).status_code == 200
	asyncio.run(jobs.run_due_jobs())

	done = current()
	assert done["state"] == "done" and "A-1" in done["steps"][0]["output"] and len(remote) == 1


def test_the_builder_is_told_which_tools_there_are(client, make_tenant, remote):
	headers = admin_headers(client, make_tenant())
	_connector(client, headers)

	tools = {t["name"]: t["reads_only"] for t in client.get("/api/v1/assistants/tools", headers=headers).json()}

	assert tools == {READ: True, WRITE: False}
