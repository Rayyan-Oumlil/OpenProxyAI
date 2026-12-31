"""Saved questions, and the ones that run by themselves."""

import asyncio
import uuid

from sqlalchemy import text

from app.services import jobs, saved_queries  # noqa: F401  (registers the job handler)
from tests.e2e.conftest import _run, admin_headers

URL = "/api/v1/analytics/saved-queries"
SPEC = {"view": "requests", "select": [{"agg": "count", "as": "n"}]}


def _rows(sql: str, org_id: uuid.UUID) -> list[dict]:
	async def query(session):
		return [dict(row._mapping) for row in await session.execute(text(sql), {"o": org_id})]

	return _run(query)


def _jobs(org_id):
	return _rows("SELECT status, run_after, payload FROM jobs WHERE org_id = :o AND kind = 'saved_query' ORDER BY created_at", org_id)


def _make_due(org_id):
	async def update(session):
		await session.execute(text("UPDATE jobs SET run_after = '2000-01-01' WHERE org_id = :o"), {"o": org_id})
		await session.commit()

	_run(update)


def _work(org_id):
	async def scenario():
		while (claimed := await jobs.claim(org_id)) is not None:
			await jobs.run(claimed)

	asyncio.run(scenario())


def test_questions_are_saved_listed_and_deleted_per_organization(e2e_client, make_tenant):
	mine, theirs = make_tenant(), make_tenant()
	headers, other = admin_headers(e2e_client, mine), admin_headers(e2e_client, theirs)

	created = e2e_client.post(URL, json={"name": "Requests", "spec": SPEC}, headers=headers)
	assert created.status_code == 201, created.text
	query_id = created.json()["id"]

	assert [(q["name"], q["schedule"], q["last_run_at"]) for q in e2e_client.get(URL, headers=headers).json()] == [("Requests", "none", None)]
	assert e2e_client.get(URL, headers=other).json() == []
	assert e2e_client.delete(f"{URL}/{query_id}", headers=other).status_code == 404
	assert e2e_client.delete(f"{URL}/{query_id}", headers=headers).status_code == 204
	assert e2e_client.get(URL, headers=headers).json() == []
	assert _jobs(mine.org_id) == []


def test_a_question_the_builder_refuses_is_not_saved(e2e_client, make_tenant):
	headers = admin_headers(e2e_client, make_tenant())
	bad = {"view": "requests", "select": ["error_message"]}
	assert e2e_client.post(URL, json={"name": "x", "spec": bad}, headers=headers).status_code == 422
	assert e2e_client.get(URL, headers=headers).json() == []


def test_a_scheduled_question_runs_announces_and_plans_the_next(e2e_client, app_role_sessions, make_tenant):
	tenant = make_tenant(org_settings={"notifications": {"email": "ops@example.com"}})
	headers = admin_headers(e2e_client, tenant)
	e2e_client.post(URL, json={"name": "Daily count", "spec": SPEC, "schedule": "daily"}, headers=headers)
	[planned] = _jobs(tenant.org_id)
	assert planned["status"] == "queued"

	_make_due(tenant.org_id)
	_work(tenant.org_id)

	[first, following] = _jobs(tenant.org_id)
	assert (first["status"], following["status"]) == ("done", "queued")
	[saved] = e2e_client.get(URL, headers=headers).json()
	assert saved["last_run_at"] is not None
	[told] = _rows("SELECT payload FROM jobs WHERE org_id = :o AND kind = 'notify.email'", tenant.org_id)
	assert told["payload"]["data"]["title"] == "Daily count"


def test_a_deleted_question_stops_running(e2e_client, app_role_sessions, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	query_id = e2e_client.post(URL, json={"name": "Weekly", "spec": SPEC, "schedule": "weekly"}, headers=headers).json()["id"]
	e2e_client.delete(f"{URL}/{query_id}", headers=headers)

	_make_due(tenant.org_id)
	_work(tenant.org_id)

	assert [job["status"] for job in _jobs(tenant.org_id)] == ["done"]
