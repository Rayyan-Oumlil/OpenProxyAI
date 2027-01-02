"""Several assistants on one job: each step through the gateway, approvals between steps, one budget for the whole."""

import asyncio

import pytest

from app.services import jobs
from tests.e2e.conftest import admin_headers

pytestmark = pytest.mark.e2e


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


def _assistant(client, headers, name: str, model: str = "openai/gpt-4o-mini") -> str:
	body = {"name": name, "instructions": f"You are the {name}.", "model": model}
	made = client.post("/api/v1/assistants", headers=headers, json=body).json()["id"]
	assert client.post(f"/api/v1/assistants/{made}/publish", headers=headers, json={}).status_code == 200
	return made


def _start(client, headers, steps: list[dict], budget: float = 1.0, task: str = "Summarise the claim.") -> str:
	response = client.post("/api/v1/orchestrations", headers=headers, json={"task": task, "steps": steps, "budget_usd": budget})
	assert response.status_code == 202, response.text
	return response.json()["id"]


def _run(client, headers, run: str) -> dict:
	for _ in range(6):
		asyncio.run(jobs.run_due_jobs())
	return next(r for r in client.get("/api/v1/orchestrations", headers=headers).json() if r["id"] == run)


def test_a_step_that_needs_approval_waits(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	first, second = _assistant(client, headers, "reader"), _assistant(client, headers, "writer")
	run = _start(client, headers, [{"assistant_id": first}, {"assistant_id": second, "needs_approval": True}])
	waiting = _run(client, headers, run)
	assert waiting["state"] == "approval" and [s["state"] for s in waiting["steps"]] == ["done", "waiting"]
	assert waiting["steps"][0]["output"]

	assert client.post(f"/api/v1/orchestrations/{run}/approve", headers=headers).status_code == 200
	done = _run(client, headers, run)
	assert done["state"] == "done" and done["steps"][1]["output"] and done["spent_usd"] > 0
	assert client.post(f"/api/v1/orchestrations/{run}/approve", headers=headers).status_code == 409


def test_a_job_stops_at_its_budget(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	first, second = _assistant(client, headers, "reader"), _assistant(client, headers, "writer")
	stopped = _run(client, headers, _start(client, headers, [{"assistant_id": first}, {"assistant_id": second}], budget=0.000001))
	assert stopped["state"] == "over_budget" and [s["state"] for s in stopped["steps"]] == ["done", "waiting"]


def test_a_draft_or_foreign_assistant_cannot_be_a_step(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	theirs = _assistant(client, admin_headers(client, make_tenant()), "reader")
	response = client.post("/api/v1/orchestrations", headers=headers, json={"task": "x", "steps": [{"assistant_id": theirs}], "budget_usd": 1})
	assert response.status_code == 404


def test_a_step_runs_only_when_the_answer_before_it_says_so(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	first, second = _assistant(client, headers, "reader"), _assistant(client, headers, "writer")
	steps = [{"assistant_id": first}, {"assistant_id": second, "when": "no such words"}, {"assistant_id": second, "when": "CLAIM"}]
	done = _run(client, headers, _start(client, headers, steps))
	assert done["state"] == "done" and [s["state"] for s in done["steps"]] == ["done", "skipped", "done"]


def test_a_failing_step_is_retried_and_then_waits_as_an_exception(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	broken = _assistant(client, headers, "broken", model="openai/fail-500")
	run = _start(client, headers, [{"assistant_id": broken, "retries": 2}])

	failed = _run(client, headers, run)

	assert failed["state"] == "failed" and failed["steps"][0]["attempts"] == 3
	assert [r["id"] for r in client.get("/api/v1/orchestrations/exceptions", headers=headers).json()] == [run]
	again = client.post(f"/api/v1/orchestrations/{run}/retry", headers=headers)
	assert again.status_code == 200 and again.json()["state"] == "running" and again.json()["steps"][0]["attempts"] == 0
	assert _run(client, headers, run)["state"] == "failed"
	skipped = client.post(f"/api/v1/orchestrations/{run}/skip", headers=headers).json()
	assert skipped["state"] == "done" and skipped["steps"][0]["state"] == "skipped"
	assert client.post(f"/api/v1/orchestrations/{run}/retry", headers=headers).status_code == 409
	assert client.get("/api/v1/orchestrations/exceptions", headers=headers).json() == []


def test_a_coordinator_hands_the_step_to_one_of_the_assistants_it_may_use(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	lead, legal, finance = (_assistant(client, headers, name) for name in ("lead", "legal", "finance"))
	steps = [{"assistant_id": lead, "delegate_to": [legal, finance]}]

	done = _run(client, headers, _start(client, headers, steps, task="Check the invoice. [pick finance]"))

	assert done["state"] == "done" and done["steps"][0]["delegated_to"] == "finance"
	assert "Check the invoice" in done["steps"][0]["output"]


def test_a_coordinator_that_names_nobody_raises_an_exception(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	lead, legal = _assistant(client, headers, "lead"), _assistant(client, headers, "legal")

	failed = _run(client, headers, _start(client, headers, [{"assistant_id": lead, "delegate_to": [legal]}], task="x [pick nobody]"))

	assert failed["state"] == "failed" and "choose" in failed["error"]
