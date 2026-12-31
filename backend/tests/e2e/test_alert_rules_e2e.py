"""Alert rules: fire once, resolve by themselves, and stay inside one organization."""

import asyncio
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.services import alert_rules
from tests.e2e.conftest import _run, admin_headers

pytestmark = pytest.mark.e2e

URL = "/api/v1/alert-rules"
NOW = datetime(2026, 3, 4, 12, 0)  # a Wednesday
ERRORS = {"name": "Provider errors", "metric": "error_rate", "comparison": "above", "threshold": 0.1, "window_minutes": 5}


def _sql(statement: str, **params) -> list:
	async def query(session):
		result = await session.execute(text(statement), params)
		rows = result.all() if result.returns_rows else []
		await session.commit()
		return rows

	return _run(query)


def _request(org_id: uuid.UUID, at: datetime, status: int = 200, cost: str = "0") -> None:
	_sql(
		"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, latency_ms, cost_usd, created_at) "
		"SELECT gen_random_uuid(), :o, id, 'openai/gpt-4o-mini', 'openai', :s, 100, CAST(:c AS numeric), :at FROM users WHERE org_id = :o LIMIT 1",
		o=org_id, s=status, c=cost, at=at,
	)


def _firings(org_id) -> list:
	return _sql("SELECT ended_at IS NULL FROM alert_firings WHERE org_id = :o ORDER BY started_at", o=org_id)


def _check(org_id, at: datetime = NOW) -> None:
	asyncio.run(alert_rules.check(org_id, at))


def test_a_rule_fires_after_its_window_and_resolves(e2e_client, app_role_sessions, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assert e2e_client.post(URL, json=ERRORS, headers=headers).status_code == 201
	assert [r["state"] for r in e2e_client.get(URL, headers=headers).json()["rules"]] == ["new"]
	_request(tenant.org_id, NOW - timedelta(minutes=2), status=502)

	_check(tenant.org_id)
	found = e2e_client.get(URL, headers=headers).json()
	assert [r["state"] for r in found["rules"]] == ["firing"]
	assert found["headline"] == "1 alert is firing: Provider errors."

	_check(tenant.org_id, NOW + timedelta(minutes=10))  # the failure has left the window
	assert [row[0] for row in _firings(tenant.org_id)] == [False]
	assert e2e_client.get(URL, headers=headers).json()["headline"] == "No alert is firing."


def test_it_does_not_refire_while_firing(e2e_client, app_role_sessions, make_tenant):
	tenant = make_tenant(org_settings={"notifications": {"email": "ops@example.com"}})
	e2e_client.post(URL, json=ERRORS, headers=admin_headers(e2e_client, tenant))
	_request(tenant.org_id, NOW - timedelta(minutes=1), status=500)

	_check(tenant.org_id)
	_check(tenant.org_id, NOW + timedelta(minutes=1))

	assert len(_firings(tenant.org_id)) == 1
	assert len(_sql("SELECT id FROM jobs WHERE org_id = :o AND kind = 'notify.email'", o=tenant.org_id)) == 1


@pytest.mark.parametrize(("rule", "traffic", "fires"), [
	({"metric": "request_count", "comparison": "below", "threshold": 1}, [], True),
	({"metric": "request_count", "comparison": "below", "threshold": 1}, [(1, "0")], False),
	({"metric": "spend", "comparison": "times_previous", "threshold": 2}, [(1, "4"), (90, "1")], True),
	({"metric": "spend", "comparison": "times_previous", "threshold": 2}, [(1, "4")], False),  # nothing to compare with
	({"metric": "p95_ms", "comparison": "above", "threshold": 50}, [(1, "0")], True),
	({"metric": "blocked_count", "comparison": "above", "threshold": 0}, [(1, "0")], False),
])
def test_each_metric_and_comparison(e2e_client, app_role_sessions, make_tenant, rule, traffic, fires):
	tenant = make_tenant()
	response = e2e_client.post(URL, json={"name": "r", "window_minutes": 60, **rule}, headers=admin_headers(e2e_client, tenant))
	assert response.status_code == 201, response.text
	for minutes_ago, cost in traffic:
		_request(tenant.org_id, NOW - timedelta(minutes=minutes_ago), cost=cost)

	_check(tenant.org_id)

	assert bool(_firings(tenant.org_id)) is fires


def test_a_weekday_rule_is_quiet_at_the_weekend(e2e_client, app_role_sessions, make_tenant):
	tenant = make_tenant()
	e2e_client.post(
		URL, json={"name": "No traffic", "metric": "request_count", "comparison": "below", "threshold": 1, "window_minutes": 30, "weekdays_only": True},
		headers=admin_headers(e2e_client, tenant),
	)

	_check(tenant.org_id, datetime(2026, 3, 7, 12))  # a Saturday

	assert _firings(tenant.org_id) == []


def test_a_rule_is_changed_and_deleted_only_in_its_organization(e2e_client, make_tenant):
	mine, theirs = make_tenant(), make_tenant()
	headers, other = admin_headers(e2e_client, mine), admin_headers(e2e_client, theirs)
	rule_id = e2e_client.post(URL, json=ERRORS, headers=headers).json()["id"]

	assert e2e_client.get(URL, headers=other).json()["rules"] == []
	assert e2e_client.patch(f"{URL}/{rule_id}", json={"enabled": False}, headers=other).status_code == 404
	assert e2e_client.patch(f"{URL}/{rule_id}", json={"enabled": False}, headers=headers).json()["enabled"] is False
	assert e2e_client.delete(f"{URL}/{rule_id}", headers=other).status_code == 404
	assert e2e_client.delete(f"{URL}/{rule_id}", headers=headers).status_code == 204
	assert e2e_client.post(URL, json={**ERRORS, "metric": "sql"}, headers=headers).status_code == 422
