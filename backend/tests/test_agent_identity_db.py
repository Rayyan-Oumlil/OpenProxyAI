"""Agent credentials, attribute rules in the gateway, and the policy file, against the real schema."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import yaml
from sqlalchemy import text

from app.database import SystemSessionLocal
from app.main import app
from tests.db_helpers import Api, remove_seeded_logs  # noqa: F401  (an autouse fixture)
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401  (shared DB test setup)

MODEL = "openai/gpt-4o-mini"
RULES = "/api/v1/attribute-rules"
FILE = "/api/v1/policy-file"
CHAT = {"model": MODEL, "messages": [{"role": "user", "content": "hello"}]}


def bearer(token):
	return {"Authorization": f"Bearer {token}"}


async def make_agent(api, monkeypatch, permissions=("proxy:llm", "proxy:mcp"), **limits):
	monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
	key = (await api.http.post("/api/v1/api-keys", json={"name": f"bot-{uuid.uuid4().hex[:6]}", "permissions": list(permissions)})).json()
	made = await api.http.post("/api/v1/agents", json={"name": "Bot", "api_key_id": key["id"], "limits": limits})
	assert made.status_code == 201, made.text
	return key["key"], made.json()["id"]


async def issue(api, key, **body):
	return await api.http.post("/v1/agent-credentials", headers=bearer(key), json=body)


async def test_a_credential_works_until_it_expires_or_is_revoked(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, agent = await make_agent(api, monkeypatch)
		made = await issue(api, key, ttl_seconds=600)
		assert made.status_code == 201, made.text
		token = made.json()["token"]
		assert token.startswith("opai_agt_")
		assert (await api.http.get("/v1/models", headers=bearer(token))).status_code == 200

		[listed] = (await api.http.get(f"/api/v1/agents/{agent}/credentials")).json()
		assert listed["active"] and "token" not in listed
		assert (await api.http.delete(f"/api/v1/agents/{agent}/credentials/{listed['id']}")).status_code == 204
		assert (await api.http.get("/v1/models", headers=bearer(token))).status_code == 401

		token = (await issue(api, key)).json()["token"]
		async with SystemSessionLocal() as session:
			await session.execute(
				text("UPDATE agent_credentials SET expires_at = :then WHERE org_id = :o"),
				{"then": datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1), "o": tenants.a},
			)
			await session.commit()
		assert (await api.http.get("/v1/models", headers=bearer(token))).status_code == 401


async def test_a_credential_cannot_mint_another_reach_batches_or_outlive_a_paused_agent(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, agent = await make_agent(api, monkeypatch)
		token = (await issue(api, key)).json()["token"]
		assert (await issue(api, token)).status_code == 403
		assert (await api.http.get("/v1/batches", headers=bearer(token))).status_code == 403
		assert (await api.http.post(f"/api/v1/agents/{agent}/pause")).status_code == 200
		assert (await api.http.get("/v1/models", headers=bearer(token))).status_code == 403


@pytest.mark.parametrize("body", [
	{"ttl_seconds": 30}, {"ttl_seconds": 7200}, {"permissions": ["proxy:admin"]}, {"permissions": []},
])
async def test_a_credential_can_only_narrow(tenants, monkeypatch, body):
	async with Api(tenants.a, tenants.user_a) as api:
		key, _ = await make_agent(api, monkeypatch, permissions=("proxy:llm",))
		assert (await issue(api, key, **body)).status_code == 422


async def test_only_an_agents_key_gets_credentials(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
		key = (await api.http.post("/api/v1/api-keys", json={"name": "plain"})).json()["key"]
		assert (await issue(api, key)).status_code == 403


async def test_an_agent_can_be_held_to_short_lived_credentials(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, agent = await make_agent(api, monkeypatch, short_lived_only=True)
		assert (await api.http.get("/v1/models", headers=bearer(key))).status_code == 403
		token = (await issue(api, key)).json()["token"]
		assert (await api.http.get("/v1/models", headers=bearer(token))).status_code == 200
		assert (await api.http.patch(f"/api/v1/agents/{agent}", json={"limits": {}})).status_code == 200
		assert (await api.http.get("/v1/models", headers=bearer(key))).status_code == 200


async def test_a_credential_scoped_to_other_models_is_refused_the_rest(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, _ = await make_agent(api, monkeypatch)
		token = (await issue(api, key, models=["anthropic/*"])).json()["token"]
		refused = await api.http.post("/v1/chat/completions", headers=bearer(token), json=CHAT)
	assert refused.status_code == 446 and "credential_scope" in refused.text, refused.text


async def test_a_credential_without_llm_permission_cannot_call_a_model(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, _ = await make_agent(api, monkeypatch)
		token = (await issue(api, key, permissions=["proxy:mcp"])).json()["token"]
		assert (await api.http.post("/v1/chat/completions", headers=bearer(token), json=CHAT)).status_code == 403


async def test_an_attribute_rule_blocks_in_the_gateway_whatever_the_enforcement_mode(tenants, monkeypatch):
	async with Api(tenants.a, tenants.user_a) as api:
		key, agent = await make_agent(api, monkeypatch)
		saved = await api.http.put(RULES, json={"rules": [{"id": "no-bots", "effect": "block", "agents": [agent], "models": ["openai/*"]}]})
		assert saved.status_code == 200, saved.text
		refused = await api.http.post("/v1/chat/completions", headers=bearer(key), json=CHAT)
		assert refused.status_code == 446 and "attribute_rule" in refused.text, refused.text
		assert (await api.http.get(RULES)).json()["rules"][0]["id"] == "no-bots"
		# The ordinary policy screen must not drop them.
		assert (await api.http.patch("/api/v1/organizations/current/policy", json={"enforcement_mode": "log_only"})).status_code == 200
		assert len((await api.http.get(RULES)).json()["rules"]) == 1


async def test_members_cannot_write_rules_or_the_policy_file(tenants):
	async with Api(tenants.a, tenants.user_a, role="member") as api:
		assert (await api.http.put(RULES, json={"rules": []})).status_code == 403
		assert (await api.http.get(FILE)).status_code == 403


async def test_the_policy_file_round_trips_and_keeps_a_version_of_each_change(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		first = (await api.http.get(FILE)).json()["document"]
		loaded = yaml.safe_load(first)
		assert loaded["version"] == 1 and loaded["policy"]["enforcement_mode"] and loaded["attribute_rules"] == []

		loaded["policy"]["enforcement_mode"] = "enforce"
		loaded["attribute_rules"] = [{"id": "night", "effect": "log", "roles": ["member"]}]
		changed = yaml.safe_dump(loaded)
		preview = (await api.http.post(f"{FILE}/preview", json={"document": changed})).json()
		assert {c["field"] for c in preview["changes"]} == {"enforcement_mode", "attribute_rules"}
		assert (await api.http.get(FILE)).json()["document"] == first, "a preview changes nothing"

		applied = await api.http.post(f"{FILE}/apply", json={"document": changed, "note": "turn it on"})
		assert applied.status_code == 200, applied.text
		versions = (await api.http.get(f"{FILE}/versions")).json()
		assert [v["number"] for v in versions["versions"]] == [2, 1] and versions["current_matches_latest"]

		back = (await api.http.get(f"{FILE}/versions/1")).json()["document"]
		assert (await api.http.post(f"{FILE}/apply", json={"document": back})).status_code == 200
		assert (await api.http.get(FILE)).json()["document"] == first


@pytest.mark.parametrize("document", [
	"version: 2\npolicy: {}\n",
	"version: 1\npolicy: {enforcment_mode: off}\n",
	"version: 1\npolicy: {enforcement_mode: sometimes}\n",
	"version: 1\npolicy: {}\nattribute_rules: [{id: x, effect: allow}]\n",
	"version: 1\npolicy: &p {}\nother: *p\n",
	"version: 1\npolicy: {wasm_plugins: []}\n",
	"- just\n- a list\n",
])
async def test_a_file_that_is_not_understood_changes_nothing(tenants, document):
	async with Api(tenants.a, tenants.user_a) as api:
		response = await api.http.post(f"{FILE}/apply", json={"document": document})
		assert response.status_code == 422, response.text
		assert (await api.http.get(f"{FILE}/versions")).json()["versions"] == []
