"""The home, governance, logs and performance screens: numbers equal what was seeded, one organization at a time."""

import time
import uuid
from datetime import datetime

from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers

CHAT = "/v1/chat/completions"
POLICY = {"policy": {"enforcement_mode": "enforce", "blocked_keywords": ["forbidden-word"], "pii_detection_enabled": False}}


def _send(client, tenant, content: str = "ping", model: str = "openai/gpt-4o-mini"):
	return client.post(CHAT, json={"model": model, "messages": [{"role": "user", "content": content}]}, headers=tenant.headers)


def _wait(org_id: uuid.UUID, count: int) -> None:
	async def query(session):
		return (await session.execute(text("SELECT count(*) FROM request_decisions WHERE org_id = :o"), {"o": org_id})).scalar()

	deadline = time.monotonic() + 5
	while _run(query) < count and time.monotonic() < deadline:
		time.sleep(0.05)


def _traffic(client, make_tenant, **tenant_args):
	"""Two requests served and one stopped, plus another organization's request that must never show."""
	tenant, other = make_tenant(org_settings=POLICY, **tenant_args), make_tenant()
	assert [_send(client, tenant, c).status_code for c in ("one", "two", "a forbidden-word")] == [200, 200, 446]
	assert _send(client, other).status_code == 200
	_wait(tenant.org_id, 3)
	return tenant


def _seed_log(org_id: uuid.UUID, at: datetime, *, status: int = 200, latency_ms: int = 100, cost: str = "0") -> None:
	async def insert(session):
		await session.execute(
			text(
				"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, latency_ms, cost_usd, created_at) "
				"SELECT gen_random_uuid(), :org, id, 'openai/gpt-4o-mini', 'openai', :s, :l, CAST(:c AS numeric), :at FROM users WHERE org_id = :org LIMIT 1"
			),
			{"org": org_id, "s": status, "l": latency_ms, "c": cost, "at": at},
		)
		await session.commit()

	_run(insert)


def test_home_counts_requests_by_what_was_decided(e2e_client, make_tenant):
	tenant = _traffic(e2e_client, make_tenant)

	home = e2e_client.get("/api/v1/overview/home", headers=admin_headers(e2e_client, tenant)).json()

	assert home["outcomes"] == {"passed": 2, "flagged": 0, "stopped": 1, "failed": 0, "recovered": 0}
	assert home["total"] == 3
	states = {p["key"]: p["state"] for p in home["protections"]}
	assert states == {
		"personal_data": "off", "prompt_injection": "off", "blocked_keywords": "blocking",
		"answer_redaction": "off", "allowed_models": "off", "company_budget": "off",
	}


def test_governance_compares_cost_per_request_with_the_period_before(e2e_client, make_tenant):
	tenant = make_tenant(org_budget_monthly_usd="10")
	_seed_log(tenant.org_id, datetime(2026, 3, 1, 12), cost="1")
	_seed_log(tenant.org_id, datetime(2026, 3, 2, 12), cost="2")
	_seed_log(tenant.org_id, datetime(2026, 3, 2, 13), cost="4")

	found = e2e_client.get(
		"/api/v1/overview/governance", params={"from": "2026-03-02", "to": "2026-03-02"}, headers=admin_headers(e2e_client, tenant),
	).json()

	assert (found["spend_usd"], found["active_people"], found["active_api_keys"], found["models_in_use"]) == (6, 1, 0, 1)
	assert (found["cost_per_request_usd"], found["cost_per_request_change"]) == (3, 2)  # 3 against 1 the day before
	assert found["budget_monthly_usd"] == 10


def test_logs_filter_by_outcome_and_search(e2e_client, make_tenant):
	tenant = _traffic(e2e_client, make_tenant)
	headers = admin_headers(e2e_client, tenant)

	def logs(**params):
		return e2e_client.get("/api/v1/analytics/logs", params=params, headers=headers).json()

	everything = logs()
	assert everything["total"] == 3
	assert everything["avg_latency_ms"] >= 0 and everything["p95_latency_ms"] >= 0
	assert {row["user_email"] for row in everything["items"]} == {tenant.admin_email}
	assert [row["status_code"] for row in logs(outcome="stopped")["items"]] == [446]
	assert logs(outcome="passed")["total"] == 2
	assert logs(q="blocked_keyword")["total"] == 1
	assert logs(q="%")["total"] == 0


def test_logs_follow_a_cursor(e2e_client, make_tenant):
	tenant = make_tenant()
	for hour in range(5):
		_seed_log(tenant.org_id, datetime(2026, 3, 1, hour))
	headers = admin_headers(e2e_client, tenant)

	seen, cursor = [], None
	while True:
		params = {"page_size": 2, **({"cursor": cursor} if cursor else {})}
		page = e2e_client.get("/api/v1/analytics/logs", params=params, headers=headers).json()
		seen += [row["created_at"] for row in page["items"]]
		cursor = page["next_cursor"]
		assert page["total"] == 5
		if cursor is None:
			break

	assert seen == sorted(seen, reverse=True) and len(set(seen)) == 5


def test_a_log_shows_the_steps_that_led_to_its_outcome(e2e_client, make_tenant):
	tenant = _traffic(e2e_client, make_tenant)
	headers = admin_headers(e2e_client, tenant)
	[row] = e2e_client.get("/api/v1/analytics/logs", params={"outcome": "stopped"}, headers=headers).json()["items"]

	detail = e2e_client.get(f"/api/v1/analytics/logs/{row['id']}", headers=headers).json()

	assert (detail["outcome"], detail["decided_by"], detail["reason_code"]) == ("stopped", "policy", "blocked_keyword")
	steps = {step["stage"]: step["status"] for step in detail["steps"]}
	assert steps["policy"] == "stopped"
	assert "upstream" not in steps
	assert all(step["ms"] >= 0 for step in detail["steps"])


def test_performance_by_hour_day_and_provider(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	_seed_log(tenant.org_id, datetime(2026, 3, 1, 9), latency_ms=100)
	_seed_log(tenant.org_id, datetime(2026, 3, 2, 9), latency_ms=300, status=502)
	_seed_log(tenant.org_id, datetime(2026, 3, 2, 15), latency_ms=200)
	_seed_log(other.org_id, datetime(2026, 3, 2, 9))

	found = e2e_client.get(
		"/api/v1/analytics/performance", params={"from": "2026-03-01", "to": "2026-03-04"}, headers=admin_headers(e2e_client, tenant),
	).json()

	assert (found["by_hour"][9], found["by_hour"][15], sum(found["by_hour"])) == (2, 1, 3)
	assert [p["value"] for p in found["latency_ms"]] == [100, 250, 0, 0]
	assert [p["value"] for p in found["failures"]] == [0, 1, 0, 0]
	[provider] = found["providers"]
	assert (provider["provider"], provider["requests"], provider["failed"], provider["avg_latency_ms"]) == ("openai", 3, 1, 200)
