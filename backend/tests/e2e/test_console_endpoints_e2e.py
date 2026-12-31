"""The small endpoints the console screens read. Each one shows only the caller's organization."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers


def _log(tenant, *, status: int = 200, latency_ms: int = 100, cost: str = "0.5", team_id=None, age_days: int = 0, request_id=None) -> uuid.UUID:
	request_id = request_id or uuid.uuid4()

	async def insert(session):
		await session.execute(
			text(
				"INSERT INTO request_logs (request_id, org_id, user_id, api_key_id, provider_key_id, model, provider, status_code, latency_ms, cost_usd, request_metadata, created_at) "
				"SELECT :rid, k.org_id, k.user_id, k.id, (SELECT id FROM llm_provider_keys p WHERE p.org_id = k.org_id LIMIT 1), 'openai/gpt-4o-mini', 'openai', :status, :latency, "
				"CAST(:cost AS numeric), CAST(:meta AS jsonb), :at FROM api_keys k WHERE k.org_id = :org LIMIT 1"
			),
			{
				"rid": request_id, "org": tenant.org_id, "status": status, "latency": latency_ms, "cost": cost,
				"meta": f'{{"team_id": "{team_id}"}}' if team_id else "{}",
				"at": datetime.now(UTC).replace(tzinfo=None) - timedelta(days=age_days),
			},
		)
		await session.commit()

	_run(insert)
	return request_id


def test_setup_progress_follows_what_the_org_has_done(e2e_client, make_tenant):
	fresh, used = make_tenant(provider_keys=()), make_tenant()
	_log(used)

	before = e2e_client.get("/api/v1/setup/progress", headers=admin_headers(e2e_client, fresh)).json()
	after = e2e_client.get("/api/v1/setup/progress", headers=admin_headers(e2e_client, used)).json()

	assert before == {"has_provider_key": False, "has_api_key": True, "has_request": False}
	assert after == {"has_provider_key": True, "has_api_key": True, "has_request": True}


def test_keys_show_their_last_30_days(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	_log(tenant, latency_ms=100)
	_log(tenant, latency_ms=100, status=502, cost="0")
	_log(tenant, age_days=45)
	_log(other)
	headers = admin_headers(e2e_client, tenant)

	[key] = e2e_client.get("/api/v1/api-keys", headers=headers).json()
	[provider_key] = e2e_client.get("/api/v1/provider-keys", headers=headers).json()

	assert (key["requests_30d"], key["spend_30d"], key["p99_ms_30d"], key["error_rate_30d"]) == (2, 0.5, 100, 0.5)
	assert (provider_key["requests_30d"], provider_key["spend_30d"]) == (2, 0.5)


def test_a_key_that_served_nothing_has_no_latency_or_error_rate(e2e_client, make_tenant):
	[key] = e2e_client.get("/api/v1/api-keys", headers=admin_headers(e2e_client, make_tenant())).json()
	assert (key["requests_30d"], key["spend_30d"], key["p99_ms_30d"], key["error_rate_30d"]) == (0, 0, None, None)


def test_teams_show_their_spend(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	team_id = e2e_client.post("/api/v1/teams", json={"name": "Risk"}, headers=headers).json()["id"]
	_log(tenant, team_id=team_id, cost="1.25")
	_log(tenant)

	[team] = e2e_client.get("/api/v1/teams", headers=headers).json()

	assert (team["requests_30d"], team["spend_30d"]) == (1, 1.25)


def test_the_audit_log_can_be_searched(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers, other_headers = admin_headers(e2e_client, tenant), admin_headers(e2e_client, other)
	e2e_client.post("/api/v1/teams", json={"name": "Risk"}, headers=headers)
	e2e_client.post("/api/v1/teams", json={"name": "Risk"}, headers=other_headers)
	url = "/api/v1/admin/audit-log"

	assert e2e_client.get(url, params={"q": "TEAM"}, headers=headers).json()["total"] == 1
	assert e2e_client.get(url, params={"q": tenant.admin_email}, headers=headers).json()["total"] == 1
	assert e2e_client.get(url, params={"q": other.admin_email}, headers=headers).json()["total"] == 0
	assert e2e_client.get(url, params={"q": "%"}, headers=headers).json()["total"] == 0


def test_scores_can_be_searched_and_show_the_captured_question(e2e_client, make_tenant):
	tenant = make_tenant()
	asked = _log(tenant)

	async def insert(session):
		for name, comment, rid in (("helpful", "wrong claim number", asked), ("helpful", None, uuid.uuid4())):
			await session.execute(
				text("INSERT INTO request_scores (request_id, org_id, score_name, value, comment) VALUES (:r, :o, :n, 1, :c)"),
				{"r": rid, "o": tenant.org_id, "n": name, "c": comment},
			)
		await session.execute(
			text(
				"INSERT INTO request_payloads (request_id, org_id, messages, output, expires_at) "
				"VALUES (:r, :o, CAST(:m AS jsonb), 'x', now() + interval '1 day')"
			),
			{"r": asked, "o": tenant.org_id, "m": '[{"role": "system", "content": "s"}, {"role": "user", "content": "Where is my claim?"}]'},
		)
		await session.commit()

	_run(insert)
	headers = admin_headers(e2e_client, tenant)

	[found] = e2e_client.get("/api/v1/scores", params={"q": "claim NUMBER"}, headers=headers).json()
	everything = e2e_client.get("/api/v1/scores", headers=headers).json()

	assert found["question"] == "Where is my claim?"
	assert sorted(str(score["question"]) for score in everything) == ["None", "Where is my claim?"]


def test_a_webhook_can_be_tried_once_without_being_retried_later(e2e_client, make_tenant, monkeypatch):
	async def refuse(url, payload, secret):
		return "failed", 500

	monkeypatch.setattr("app.routes.organizations._deliver", refuse)
	tenant = make_tenant(org_settings={"webhooks": {"enabled": True, "url": "https://hooks.example.com/x", "events": []}})
	headers = admin_headers(e2e_client, tenant)

	response = e2e_client.post("/api/v1/organizations/current/webhooks/test", headers=headers)
	[delivery] = e2e_client.get("/api/v1/organizations/current/webhooks/deliveries", headers=headers).json()["items"]

	assert response.json() == {"status": "failed", "http_status": 500}
	assert (delivery["event_type"], delivery["attempt_count"]) == ("webhook.test", 3)


def test_trying_a_webhook_that_is_not_set_up_is_refused(e2e_client, make_tenant):
	headers = admin_headers(e2e_client, make_tenant())
	assert e2e_client.post("/api/v1/organizations/current/webhooks/test", headers=headers).status_code == 400


def test_retention_is_the_plans(e2e_client, make_tenant):
	headers = admin_headers(e2e_client, make_tenant())
	assert e2e_client.get("/api/v1/organizations/current/retention", headers=headers).json() == {
		"request_log_days": 7, "stored_prompt_days": 7, "idle_conversation_days": 7,
	}
