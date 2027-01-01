"""Replaying a rule over past traffic: what it would have matched, how much it could read, and nothing changed by asking."""

import asyncio
import json
import uuid

import pytest

from app.services import jobs
from tests.e2e.conftest import admin_headers
from tests.e2e.test_dlp_enforcement_e2e import _sql

pytestmark = pytest.mark.e2e

RULE = {"name": "Code names", "kind": "words", "config": {"words": ["falcon"]}, "applies_to": "prompts", "action": "block"}


def _request(tenant, prompt: str | None = None, answer: str = "ok", *, team: uuid.UUID | None = None, days_ago: int = 0) -> uuid.UUID:
	"""One past request; with a prompt, one whose text was also captured."""
	request_id = uuid.uuid4()
	_sql(
		"INSERT INTO request_decisions (id, org_id, request_id, team_id, channel, outcome, stage, detail, created_at) "
		"VALUES (gen_random_uuid(), :o, :r, :t, 'api', 'passed', 'response', '{}', (now() AT TIME ZONE 'utc') - make_interval(days => :d))",
		o=tenant.org_id, r=request_id, t=team, d=days_ago,
	)
	if prompt is not None:
		_sql(
			"INSERT INTO request_payloads (id, org_id, request_id, messages, output, created_at, expires_at) "
			"VALUES (gen_random_uuid(), :o, :r, CAST(:m AS jsonb), :a, (now() AT TIME ZONE 'utc') - make_interval(days => :d), now() + interval '30 days')",
			o=tenant.org_id, r=request_id, m=json.dumps([{"role": "user", "content": prompt}]), a=answer, d=days_ago,
		)
	return request_id


def _team(tenant, name: str) -> uuid.UUID:
	team_id = uuid.uuid4()
	_sql("INSERT INTO teams (id, org_id, name) VALUES (:i, :o, :n)", i=team_id, o=tenant.org_id, n=name)
	return team_id


def _replay(client, headers, **body) -> dict:
	response = client.post("/api/v1/dlp/replays", headers=headers, json={"rule": RULE, **body})
	assert response.status_code == 202, response.text
	asyncio.run(jobs.run_due_jobs())
	done = client.get(f"/api/v1/dlp/replays/{response.json()['id']}", headers=headers)
	assert done.status_code == 200, done.text
	return done.json()


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


def test_it_counts_matches_by_team_and_hides_what_matched(client, make_tenant):
	tenant = make_tenant()
	sales = _team(tenant, "Sales")
	_request(tenant, "ship falcon today", team=sales)
	_request(tenant, "falcon again")
	_request(tenant, "nothing here", team=sales)

	result = _replay(client, admin_headers(client, tenant))

	assert (result["state"], result["matched"]) == ("done", 2)
	assert sorted((row["team"], row["matched"]) for row in result["by_team"]) == [("No team", 1), ("Sales", 1)]
	assert len(result["excerpts"]) == 2
	assert all("[REDACTED]" in e and "falcon" not in e for e in result["excerpts"])


def test_replay_reports_how_much_it_could_read(client, make_tenant):
	tenant = make_tenant()
	_request(tenant, "ship falcon")
	_request(tenant)
	_request(tenant)
	_request(tenant, "ship falcon", days_ago=20)

	result = _replay(client, admin_headers(client, tenant))

	assert (result["eligible"], result["scanned"], result["matched"]) == (3, 1, 1)


def test_a_rule_that_reads_answers_reads_answers(client, make_tenant):
	tenant = make_tenant()
	_request(tenant, "falcon", "all good")
	_request(tenant, "hello", "it is falcon")

	result = _replay(client, admin_headers(client, tenant), rule={**RULE, "applies_to": "answers"})

	assert result["matched"] == 1


def test_replay_changes_no_request_log_or_incident(client, make_tenant):
	tenant = make_tenant()
	_request(tenant, "ship falcon")

	def counts() -> list[int]:
		return [_sql(f"SELECT count(*) FROM {table} WHERE org_id = :o", o=tenant.org_id)[0][0] for table in ("request_logs", "dlp_incidents", "request_decisions", "dlp_rules")]

	before = counts()
	_replay(client, admin_headers(client, tenant))

	assert counts() == before


def test_a_personal_data_rule_is_refused(client, make_tenant):
	tenant = make_tenant()
	rule = {**RULE, "kind": "builtin", "config": {"detector": "pii"}}

	response = client.post("/api/v1/dlp/replays", headers=admin_headers(client, tenant), json={"rule": rule})

	assert response.status_code == 422, response.text
	assert "monitor" in response.text


def test_replay_never_reads_another_org(client, make_tenant):
	owner, other = make_tenant(), make_tenant()
	_request(owner, "ship falcon")
	replay = _replay(client, admin_headers(client, owner))
	headers = admin_headers(client, other)

	assert client.get(f"/api/v1/dlp/replays/{replay['id']}", headers=headers).status_code == 404
	assert client.get("/api/v1/dlp/replays", headers=headers).json() == []
	assert _replay(client, headers)["matched"] == 0


def test_a_period_that_ends_before_it_starts_is_refused(client, make_tenant):
	tenant = make_tenant()

	response = client.post("/api/v1/dlp/replays", headers=admin_headers(client, tenant), json={"rule": RULE, "from": "2026-02-02T00:00:00", "to": "2026-02-01T00:00:00"})

	assert response.status_code == 422, response.text
