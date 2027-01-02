"""Connectors against the real schema: admin API, versions, RLS, the gateway, and the database connector on a real Postgres."""

from __future__ import annotations

import secrets
import uuid
from urllib.parse import unquote, urlparse

import httpx
import pytest
from sqlalchemy import select, text

from app.config import settings
from app.database import SystemSessionLocal, org_scoped_session
from app.main import app
from app.models.connector import Connector
from app.models.request_log import RequestLog
from app.services.integration_hub import database, http
from app.services.integration_hub.errors import ConnectorError
from tests.db_helpers import Api, remove_seeded_logs  # noqa: F401  (an autouse fixture)
from tests.fixtures.connector_documents import OPENAPI
from tests.test_agent_identity_db import bearer, issue, make_agent
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401  (shared DB test setup)

BASE = "/api/v1/connectors"
TOKEN = secrets.token_hex(12)


def orders(**over) -> dict:
	return {"name": "orders", "kind": "openapi", "document": OPENAPI, "auth": {"type": "bearer", "token": TOKEN}, **over}


@pytest.fixture
def remote(monkeypatch):
	"""A fake business system in place of the network."""
	seen: list[httpx.Request] = []

	def handler(request):
		seen.append(request)
		return httpx.Response(200, json={"rows": 2})

	async def resolve(host, port):
		return ["93.184.216.34"]

	monkeypatch.setattr(http, "TRANSPORT", httpx.MockTransport(handler))
	monkeypatch.setattr(http, "RESOLVER", resolve)
	monkeypatch.setattr("app.routes.connectors.address_refusal", lambda url: None)
	return seen


async def agent_key(api) -> dict[str, str]:
	created = (await api.http.post("/api/v1/api-keys", json={"name": "agent", "permissions": ["proxy:llm", "proxy:mcp"]})).json()
	return {"Authorization": f"Bearer {created['key']}"}


async def rpc(api, headers, method, params=None) -> dict:
	response = await api.http.post("/v1/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
	return response.json()


async def test_an_imported_file_becomes_governed_tools_with_writes_off(tenants, remote, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
		created = await api.http.post(BASE, json=orders())
		assert created.status_code == 201, created.text
		body = created.json()
		assert TOKEN not in created.text and body["has_secret"] is True and body["health_status"] == "untested"
		assert {t["name"] for t in body["tools"] if t["enabled"]} == {"listOrders", "get_orders_id"}
		assert body["skipped"][0]["operation"] == "POST /upload"

		headers = await agent_key(api)
		listed = (await rpc(api, headers, "tools/list"))["result"]
		assert {t["name"] for t in listed["tools"]} == {"orders__listOrders", "orders__get_orders_id"}
		assert "_meta" not in listed
		called = await rpc(api, headers, "tools/call", {"name": "orders__listOrders", "arguments": {"status": "open"}})
		assert called["result"]["isError"] is False and remote[0].headers["authorization"] == f"Bearer {TOKEN}"
		off = await rpc(api, headers, "tools/call", {"name": "orders__delete_order", "arguments": {"id": "1"}})
		assert "error" in off or off["result"]["isError"] is True
		assert len(remote) == 1
		prompts = await rpc(api, headers, "prompts/list")
		assert prompts["result"] == {"prompts": []}

		async with org_scoped_session(tenants.a) as db:
			rows = (await db.scalars(select(RequestLog).where(RequestLog.org_id == tenants.a))).all()
		assert {r.model for r in rows} >= {"orders__listOrders"} and all(TOKEN not in str(r.request_metadata) for r in rows)


async def test_disabling_a_connector_removes_its_tools(tenants, remote, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
		made = (await api.http.post(BASE, json=orders())).json()
		assert (await api.http.patch(f"{BASE}/{made['id']}", json={"is_active": False})).json()["is_active"] is False
		assert (await rpc(api, await agent_key(api), "tools/list"))["result"]["tools"] == []


async def test_a_new_version_keeps_choices_and_never_turns_a_write_on(tenants, remote):
	async with Api(tenants.a, tenants.user_a) as api:
		made = (await api.http.post(BASE, json=orders())).json()
		chosen = await api.http.patch(f"{BASE}/{made['id']}", json={"enabled_tools": ["listOrders", "createOrder", "get_orders_id"]})
		assert chosen.status_code == 200, chosen.text
		assert (await api.http.patch(f"{BASE}/{made['id']}", json={"enabled_tools": ["nope"]})).status_code == 422

		changed = OPENAPI.replace("operationId: createOrder", "operationId: createOrder2").replace(
			"    get:\n      operationId: listOrders", "    put:\n      operationId: listOrders"
		)
		newer = await api.http.post(f"{BASE}/{made['id']}/versions", json={"document": changed})
		assert newer.status_code == 201, newer.text
		assert newer.json()["current_version"] == 2
		assert {t["name"] for t in newer.json()["tools"] if t["enabled"]} == {"get_orders_id"}  # listOrders now writes

		back = await api.http.post(f"{BASE}/{made['id']}/versions/1/activate")
		assert back.json()["current_version"] == 1 and {v["version"] for v in back.json()["versions"]} == {1, 2}
		assert (await api.http.post(f"{BASE}/{made['id']}/versions/9/activate")).status_code == 404


async def test_moving_a_connector_to_another_address_needs_the_credential_again(tenants, remote):
	async with Api(tenants.a, tenants.user_a) as api:
		made = (await api.http.post(BASE, json=orders())).json()
		moved = await api.http.patch(f"{BASE}/{made['id']}", json={"base_url": "https://attacker.example"})
		assert moved.status_code == 422
		again = await api.http.patch(
			f"{BASE}/{made['id']}", json={"base_url": "https://new.example.com", "auth": {"type": "bearer", "token": TOKEN}}
		)
		assert again.status_code == 200 and again.json()["health_status"] == "untested"


async def test_health_only_says_ok_when_a_credentialed_check_succeeded(tenants, remote, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		made = (await api.http.post(BASE, json=orders())).json()
		checked = (await api.http.post(f"{BASE}/{made['id']}/check")).json()
		assert checked["health_status"] == "reachable" and "not verified" in checked["health_detail"]
		await api.http.patch(f"{BASE}/{made['id']}", json={"health_path": "/me"})
		assert (await api.http.post(f"{BASE}/{made['id']}/check")).json()["health_status"] == "ok"
		monkeypatch.setattr(http, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(401)))
		failed = (await api.http.post(f"{BASE}/{made['id']}/check")).json()
		assert failed["health_status"] == "failed" and "401" in failed["health_detail"]


async def test_names_are_shared_with_mcp_servers_and_writes_are_admin_only(tenants, remote, monkeypatch):
	monkeypatch.setattr("app.routes.mcp_servers._url_refusal", lambda url: None)
	async with Api(tenants.a, tenants.user_a) as api:
		assert (await api.http.post("/api/v1/mcp-servers", json={"name": "orders", "url": "https://x.example/mcp"})).status_code == 201
		assert (await api.http.post(BASE, json=orders())).status_code == 409
		made = (await api.http.post(BASE, json=orders(name="orders-2"))).json()
		assert (await api.http.post("/api/v1/mcp-servers", json={"name": "orders-2", "url": "https://x.example/mcp"})).status_code == 409
	async with Api(tenants.a, tenants.user_a, role="developer") as api:
		assert (await api.http.get(BASE)).status_code == 200
		assert (await api.http.post(BASE, json=orders(name="no"))).status_code == 403
		assert (await api.http.post(f"{BASE}/{made['id']}/check")).status_code == 403
		assert (await api.http.delete(f"{BASE}/{made['id']}")).status_code == 403


async def test_a_malformed_file_is_a_422_not_a_crash(tenants, remote):
	async with Api(tenants.a, tenants.user_a) as api:
		for document in ('{"openapi": "3.0.0", "paths": {"/a": {"get": {"parameters": 5}}}}',
		                 '{"openapi": "3.0.0", "paths": {"/a": {"post": {"requestBody": {"content": {"application/json": 5}}}}}}'):
			assert (await api.http.post(BASE, json=orders(document=document))).status_code == 422, document


async def test_private_addresses_are_refused_at_registration(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		for url in ("https://127.0.0.1", "https://169.254.169.254", "https://10.1.2.3", "http://example.com"):
			refused = await api.http.post(BASE, json=orders(base_url=url))
			assert refused.status_code == 400, url
		db_refused = await api.http.post(BASE, json={
			"name": "inside", "kind": "database",
			"database": {"host": "127.0.0.1", "database": "d", "user": "u", "password": TOKEN, "tables": ["orders"]},
		})
		assert db_refused.status_code == 400


async def test_another_organization_cannot_see_or_change_a_connector(tenants, remote):
	async with Api(tenants.a, tenants.user_a) as api:
		made = (await api.http.post(BASE, json=orders())).json()
	async with org_scoped_session(tenants.b) as db:
		assert (await db.scalars(select(Connector))).all() == []
	async with Api(tenants.b, tenants.user_a) as api:
		assert (await api.http.get(f"{BASE}/{made['id']}")).status_code == 404


async def test_a_template_is_labelled_and_untested(tenants, remote):
	async with Api(tenants.a, tenants.user_a) as api:
		catalog = (await api.http.get(f"{BASE}/templates")).json()
		assert all(entry["tested_on_real_system"] is False for entry in catalog)
		refused = await api.http.post(BASE, json={"name": "snow", "kind": "openapi", "template": "servicenow"})
		assert refused.status_code == 422  # the customer gives the address
		made = await api.http.post(BASE, json={"name": "snow", "kind": "openapi", "template": "servicenow", "base_url": "https://dev.example.com"})
		assert made.status_code == 201, made.text
		assert made.json()["template"] == "servicenow" and made.json()["health_status"] == "untested"


@pytest.fixture
async def business_table(monkeypatch):
	"""A table in the test database, a second one that is not allowed, and the connector pointed at the same server."""
	monkeypatch.setattr(settings, "ALLOW_INTERNAL_CONNECTORS", True)
	name = f"biz_{uuid.uuid4().hex[:8]}"
	async with SystemSessionLocal() as db:
		await db.execute(text(f"CREATE TABLE {name} (id integer primary key, who text)"))
		await db.execute(text(f"CREATE TABLE {name}_secret (id integer)"))
		await db.execute(text(f"INSERT INTO {name} VALUES (1, 'a'), (2, 'b')"))
		await db.commit()
	url = urlparse(settings.DATABASE_URL.replace("+asyncpg", ""))
	yield name, {
		"host": url.hostname, "port": url.port or 5432, "database": url.path.lstrip("/"), "user": unquote(url.username),
		"password": unquote(url.password), "sslmode": "disable", "tables": [name],
	}
	async with SystemSessionLocal() as db:
		await db.execute(text(f"DROP TABLE {name}, {name}_secret"))
		await db.commit()


async def test_database_connector_reads_only_the_allowed_table(tenants, business_table, monkeypatch):
	table, connection = business_table
	async with Api(tenants.a, tenants.user_a) as api:
		monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
		made = await api.http.post(BASE, json={"name": "biz", "kind": "database", "database": connection})
		assert made.status_code == 201, made.text
		assert connection["password"] not in made.text and made.json()["health_status"] == "untested"
		checked = (await api.http.post(f"{BASE}/{made.json()['id']}/check")).json()
		assert checked["health_status"] == "ok", checked
		assert "can also write" in checked["health_detail"]  # the test role owns the table

		headers = await agent_key(api)
		assert [t["name"] for t in (await rpc(api, headers, "tools/list"))["result"]["tools"]] == [f"biz__query_{table}"]
		result = await rpc(api, headers, "tools/call", {
			"name": f"biz__query_{table}", "arguments": {"where": [{"column": "id", "op": "gt", "value": 1}]},
		})
		assert '"who": "b"' in result["result"]["content"][0]["text"] and '"a"' not in result["result"]["content"][0]["text"]
		other = await rpc(api, headers, "tools/call", {"name": f"biz__query_{table}_secret", "arguments": {}})
		assert "error" in other or other["result"]["isError"] is True


async def test_the_database_itself_refuses_writes(business_table):
	table, connection = business_table
	options = database.Connection.from_settings(connection, connection["password"])
	async with database.connect(options) as conn:
		with pytest.raises(Exception, match="read-only"):
			await conn.execute(f"INSERT INTO {table} VALUES (3, 'c')")
	async with database.connect(options) as conn:
		with pytest.raises(Exception, match="read-only"):
			await conn.execute(f"DELETE FROM {table}")


async def test_internal_databases_are_refused_unless_the_operator_allows_them(business_table, monkeypatch):
	_, connection = business_table
	monkeypatch.setattr(settings, "ALLOW_INTERNAL_CONNECTORS", False)
	with pytest.raises(ConnectorError, match="address"):
		async with database.connect(database.Connection.from_settings(connection, connection["password"])):
			pass


@pytest.mark.parametrize("limit", ["attribute_rule", "credential_scope"])
async def test_agent_rules_and_credential_scope_hold_for_connector_tools(tenants, remote, monkeypatch, limit):
	async with Api(tenants.a, tenants.user_a) as api:
		key, agent = await make_agent(api, monkeypatch)
		assert (await api.http.post(BASE, json=orders())).status_code == 201
		headers, narrowed = bearer(key), {}
		if limit == "attribute_rule":
			rule = {"id": "no-orders", "effect": "block", "agents": [agent], "tools": ["orders__get_*"]}
			assert (await api.http.put("/api/v1/attribute-rules", json={"rules": [rule]})).status_code == 200
		else:
			narrowed = {"tools": ["orders__listOrders"]}
			headers = bearer((await issue(api, key, **narrowed)).json()["token"])

		listed = (await rpc(api, headers, "tools/list"))["result"]["tools"]
		assert {t["name"] for t in listed} == {"orders__listOrders"}
		refused = await rpc(api, headers, "tools/call", {"name": "orders__get_orders_id", "arguments": {"id": "1"}})
		assert refused["error"]["data"]["reason_code"] == limit, refused
		assert remote == []
		allowed = await rpc(api, headers, "tools/call", {"name": "orders__listOrders", "arguments": {}})
		assert allowed["result"]["isError"] is False and len(remote) == 1
