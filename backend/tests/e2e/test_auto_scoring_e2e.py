"""Automatic scoring: a sample of captured requests is graded by an evaluator, and the grading is paid for like any call."""

import asyncio
import time
import uuid

import pytest
from sqlalchemy import text

from app.services import auto_scoring, jobs
from tests.e2e.conftest import _run, admin_headers, fetch_request_logs, upstream_calls

pytestmark = pytest.mark.e2e

CAPTURE = {"policy": {"payload_capture_sample_rate": 1.0}}
JUDGE = {"name": "helpful", "type": "llm_judge", "config": {"model": "openai/gpt-4o-mini", "criteria": "Helps the person."}}


@pytest.fixture(autouse=True)
def _jobs_run_as_the_app_role(app_role_sessions) -> None:
	"""Each pass of the job runner has its own event loop, and row-level security must apply to it."""


def _rows(org_id, sql: str) -> list:
	async def query(session):
		return [dict(r._mapping) for r in await session.execute(text(sql), {"o": org_id})]

	return _run(query)


def _scores(org_id) -> list[dict]:
	return _rows(org_id, "SELECT score_name, value, source FROM request_scores WHERE org_id = :o")


def _ask(client, tenant, content: str, count: int = 1) -> None:
	before = len(_rows(tenant.org_id, "SELECT id FROM request_payloads WHERE org_id = :o"))
	for _ in range(count):
		body = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}]}
		assert client.post("/v1/chat/completions", headers=tenant.headers, json=body).status_code == 200
	for _ in range(100):  # capture is written after the answer
		if len(_rows(tenant.org_id, "SELECT id FROM request_payloads WHERE org_id = :o")) >= before + count:
			return
		time.sleep(0.05)
	raise AssertionError("the requests were not captured")


def _policy(client, headers, evaluator: dict = JUDGE, **body) -> dict:
	made = client.post("/api/v1/evaluators", headers=headers, json=evaluator)
	assert made.status_code == 201, made.text
	response = client.post("/api/v1/scoring-policies", headers=headers, json={"evaluator_id": made.json()["id"], "sample_rate": 1.0, **body})
	assert response.status_code == 201, response.text
	return response.json()


def _score_now(monkeypatch) -> None:
	monkeypatch.setattr(auto_scoring, "SETTLE_SECONDS", 0)
	asyncio.run(auto_scoring.enqueue_due())
	for _ in range(5):
		asyncio.run(jobs.run_due_jobs())


def test_captured_requests_are_scored_once_and_the_judge_is_billed(e2e_client, make_tenant, monkeypatch):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	_policy(e2e_client, headers)
	_ask(e2e_client, tenant, "[judge-score=5] how do I reset it?", count=7)  # more than one job's worth

	_score_now(monkeypatch)
	_score_now(monkeypatch)

	assert _scores(tenant.org_id) == [{"score_name": "helpful", "value": 1, "source": "judge"}] * 7
	assert len(fetch_request_logs(tenant.org_id)) == 14
	[policy] = e2e_client.get("/api/v1/scoring-policies", headers=headers).json()
	assert (policy["scored"], policy["failed"]) == (7, 0)


def test_requests_made_before_the_policy_are_left_alone(e2e_client, make_tenant, monkeypatch):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	_ask(e2e_client, tenant, "[judge-score=5] earlier")
	_policy(e2e_client, headers)

	_score_now(monkeypatch)

	assert _scores(tenant.org_id) == []


def test_sampling_respects_the_rate_and_the_budget(e2e_client, make_tenant, monkeypatch, upstream):
	assert auto_scoring.sampled(uuid.UUID(int=1), uuid.UUID(int=2), 1.0)
	policy_id = uuid.uuid4()
	picked = sum(auto_scoring.sampled(policy_id, uuid.uuid4(), 0.2) for _ in range(2000))
	assert 300 < picked < 500

	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	_policy(e2e_client, headers)
	_ask(e2e_client, tenant, "[judge-score=5] hello")
	async def spent_out(session):
		await session.execute(text("UPDATE organizations SET budget_monthly_usd = 0.000001 WHERE id = :o"), {"o": tenant.org_id})
		await session.commit()

	_run(spent_out)
	before = len(upstream_calls(upstream))

	_score_now(monkeypatch)

	assert _scores(tenant.org_id) == [] and len(upstream_calls(upstream)) == before


def test_a_regex_evaluator_scores_without_a_model_and_a_paused_policy_does_nothing(e2e_client, make_tenant, monkeypatch):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	policy = _policy(e2e_client, headers, {"name": "echoes", "type": "regex", "config": {"pattern": "^echo"}})
	assert e2e_client.patch(f"/api/v1/scoring-policies/{policy['id']}", headers=headers, json={"enabled": False}).status_code == 200
	_ask(e2e_client, tenant, "hi")
	_score_now(monkeypatch)
	assert _scores(tenant.org_id) == []

	assert e2e_client.patch(f"/api/v1/scoring-policies/{policy['id']}", headers=headers, json={"enabled": True}).status_code == 200
	_score_now(monkeypatch)
	assert [s["score_name"] for s in _scores(tenant.org_id)] == ["echoes"]
	assert len(fetch_request_logs(tenant.org_id)) == 1


def test_an_exact_evaluator_and_another_orgs_evaluator_are_refused(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers, theirs = admin_headers(e2e_client, tenant), admin_headers(e2e_client, other)
	exact = e2e_client.post("/api/v1/evaluators", headers=headers, json={"name": "same", "type": "exact", "config": {}}).json()["id"]
	foreign = e2e_client.post("/api/v1/evaluators", headers=theirs, json=JUDGE).json()["id"]

	def create(evaluator_id: str) -> int:
		return e2e_client.post("/api/v1/scoring-policies", headers=headers, json={"evaluator_id": evaluator_id, "sample_rate": 0.5}).status_code

	assert (create(exact), create(foreign)) == (422, 404)
