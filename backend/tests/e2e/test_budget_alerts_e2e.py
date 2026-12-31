"""A budget announces 80% and 100% once each month."""

import asyncio

import pytest
from sqlalchemy import text

from app.services import budget_alerts
from tests.e2e.conftest import _run

pytestmark = pytest.mark.e2e


def _spend(org_id, cost: str) -> None:
	async def insert(session):
		await session.execute(
			text(
				"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, cost_usd) "
				"SELECT gen_random_uuid(), :o, id, 'openai/gpt-4o-mini', 'openai', 200, CAST(:c AS numeric) FROM users WHERE org_id = :o LIMIT 1"
			),
			{"o": org_id, "c": cost},
		)
		await session.commit()

	_run(insert)


def _announced(org_id) -> list[str]:
	async def query(session):
		rows = await session.execute(text("SELECT dedupe_key FROM notifications WHERE org_id = :o ORDER BY dedupe_key"), {"o": org_id})
		return [row[0].split(":", 3)[0] + ":" + row[0].rsplit(":", 1)[1] for row in rows]

	return _run(query)


def _check(org_id) -> None:
	asyncio.run(budget_alerts.check(org_id))


def test_each_threshold_alerts_once(app_role_sessions, make_tenant):
	tenant = make_tenant(org_budget_monthly_usd="10")
	_spend(tenant.org_id, "7")
	_check(tenant.org_id)
	assert _announced(tenant.org_id) == []

	_spend(tenant.org_id, "1.5")
	_check(tenant.org_id)
	_check(tenant.org_id)
	assert _announced(tenant.org_id) == ["budget:80"]

	_spend(tenant.org_id, "5")
	_check(tenant.org_id)
	_check(tenant.org_id)
	assert _announced(tenant.org_id) == ["budget:100", "budget:80"]


def test_a_new_month_alerts_again(app_role_sessions, make_tenant, monkeypatch):
	tenant = make_tenant(org_budget_monthly_usd="1")
	_spend(tenant.org_id, "2")

	for month in ("2026-03", "2026-03", "2026-04"):
		monkeypatch.setattr(budget_alerts, "_period", lambda month=month: month)
		_check(tenant.org_id)

	assert _announced(tenant.org_id) == ["budget:100", "budget:100"]


def test_no_budget_or_a_budget_of_zero_says_nothing(app_role_sessions, make_tenant):
	for tenant in (make_tenant(), make_tenant(org_budget_monthly_usd="0")):
		_check(tenant.org_id)
		assert _announced(tenant.org_id) == []
