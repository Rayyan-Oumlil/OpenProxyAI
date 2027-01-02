"""Module gating of the console's management APIs against the real schema, and what it must never touch."""

from __future__ import annotations

import base64
import json

import pytest
from fastapi import routing
from sqlalchemy import text

from app.config import settings
from app.database import SystemSessionLocal
from app.dependencies import get_current_user_from_api_key, get_current_user_from_jwt
from app.main import app
from tests.db_helpers import Api, remove_seeded_logs  # noqa: F401  (an autouse fixture)
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401  (shared DB test setup)

GATED = {
	"/api/v1/dependency-map": "observability",
	"/api/v1/analytics/query": "governance",
	"/api/v1/analytics/saved-queries": "governance",
	"/api/v1/overview/governance": "governance",
	"/api/v1/policy-plugins": "dlp",
	"/api/v1/alert-rules": "observability",
	"/api/v1/dlp": "dlp",
	"/api/v1/tool-rules": "dlp",
	"/api/v1/redteam/runs/{run_id}/results/{result_id}/rule": ("assurance", "dlp"),  # it writes a data protection rule
	"/api/v1/redteam": "assurance",
	"/api/v1/scoring-policies": "conversation_intelligence",
	"/api/v1/review-queue": "conversation_intelligence",
	"/api/v1/knowledge": "knowledge_foundry",
	"/api/v1/agents": "observability",
	"/api/v1/approvals": "observability",
	"/api/v1/scores": "conversation_intelligence",
	"/api/v1/evaluators": "conversation_intelligence",
	"/api/v1/datasets": "knowledge_foundry",
	"/api/v1/eval-runs": "assurance",
	"/api/v1/prompt-templates": "assurance",
	"/api/v1/experiments": "assurance",
	"/api/v1/detections": "aidr",
	"/api/v1/cases": "aidr",
	"/api/v1/posture": "governance",
	"/api/v1/governance": "governance",
	"/api/v1/shadow": "governance",
	"/api/v1/access-rules": "governance",
	"/api/v1/assistants": "ai_factory",
	"/api/v1/assistant-actions": "ai_factory",
	"/api/v1/connectors": "ai_factory",
	"/api/v1/sources": "knowledge_foundry",
	"/api/v1/orchestrations": "ai_factory",
	"/api/v1/investigate": "assurance",
	"/api/v1/intelligence": "conversation_intelligence",
}


@pytest.fixture
def enforced(monkeypatch):
	monkeypatch.setattr(settings, "MODULES_ENFORCED", True)


async def grant(org_id, *keys):
	async with SystemSessionLocal() as session:
		await session.execute(
			text("UPDATE organizations SET extra_modules = CAST(:m AS jsonb) WHERE id = :o"), {"m": json.dumps(keys), "o": org_id}
		)
		await session.commit()


def calls(dependant):
	for child in dependant.dependencies:
		yield child.call
		yield from calls(child)


def test_exactly_the_module_routers_are_gated_and_none_of_them_takes_an_api_key():
	gated = {}
	# FastAPI 0.13x+ keeps included routers nested; older versions flatten them into app.routes.
	routes = routing.iter_route_contexts(app.routes) if hasattr(routing, "iter_route_contexts") else app.routes
	for route in routes:
		if getattr(route, "dependant", None) is None:
			continue
		keys = {call.module_key for call in calls(route.dependant) if hasattr(call, "module_key")}
		if not keys:
			continue
		dependencies = set(calls(route.dependant))
		assert get_current_user_from_jwt in dependencies and get_current_user_from_api_key not in dependencies, route.path
		prefix = next((p for p in GATED if route.path == p or route.path.startswith(p + "/")), route.path)
		gated[prefix] = gated.get(prefix, set()) | keys
	assert gated == {prefix: set(key) if isinstance(key, tuple) else {key} for prefix, key in GATED.items()}


async def test_a_module_the_plan_lacks_is_a_402_naming_it(tenants, enforced):
	async with Api(tenants.a, tenants.user_a) as api:
		response = await api.http.get("/api/v1/datasets")
		assert response.status_code == 402, response.text
		assert response.json()["detail"] == {"error": "module_not_enabled", "module": "knowledge_foundry"}


async def test_nothing_is_refused_when_modules_are_not_enforced(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		assert (await api.http.get("/api/v1/datasets")).status_code == 200


async def test_an_extra_module_granted_to_the_org_opens_it(tenants, enforced):
	await grant(tenants.a, "knowledge_foundry")
	async with Api(tenants.a, tenants.user_a) as api:
		assert (await api.http.get("/api/v1/datasets")).status_code == 200
		assert "knowledge_foundry" in (await api.http.get("/api/v1/organizations/current")).json()["modules"]


async def test_the_base_gateway_is_never_gated(tenants, enforced):
	async with Api(tenants.a, tenants.user_a) as api:
		assert (await api.http.get("/api/v1/analytics/logs")).status_code == 200


async def test_a_plugin_keeps_blocking_gateway_requests_after_the_org_loses_dlp(tenants, monkeypatch):
	pytest.importorskip("wasmtime")
	from app.services import policy_plugins
	from tests.test_wasm_runtime import BLOCK_X

	policy_plugins.forget()
	async with Api(tenants.a, tenants.user_a) as api:
		monkeypatch.setattr(app.state, "redis", api.redis, raising=False)
		uploaded = await api.http.post("/api/v1/policy-plugins", json={"name": "no-x", "module_b64": base64.b64encode(BLOCK_X).decode()})
		assert uploaded.status_code == 201, uploaded.text
		assert (await api.http.patch("/api/v1/organizations/current/policy", json={"enforcement_mode": "enforce"})).status_code == 200
		key = (await api.http.post("/api/v1/api-keys", json={"name": "gate"})).json()

		monkeypatch.setattr(settings, "MODULES_ENFORCED", True)
		assert (await api.http.get("/api/v1/policy-plugins")).status_code == 402
		blocked = await api.http.post(
			"/v1/chat/completions",
			headers={"Authorization": f"Bearer {key['key']}"},
			json={"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": "an X"}]},
		)
	policy_plugins.forget()
	assert blocked.status_code == 446 and "wasm_plugin:no-x" in blocked.text, blocked.text
