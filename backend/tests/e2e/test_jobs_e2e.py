"""Durable jobs against real Postgres, connected as the app role so row-level security applies."""

import asyncio
import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text

from app import database
from app.services import jobs
from tests.e2e.conftest import _run


@pytest.fixture
def worker(app_role_sessions, monkeypatch) -> Callable[[Coroutine[Any, Any, Any]], Any]:
	"""Start with no handler registered."""
	monkeypatch.setattr(jobs, "HANDLERS", {})
	return asyncio.run


async def _enqueue(org_id: uuid.UUID, kind: str = "t", **fields) -> uuid.UUID:
	async with database.org_scoped_session(org_id) as db:
		job_id = await jobs.enqueue(db, org_id, kind, fields.pop("payload", {}), **fields)
		await db.commit()
	return job_id


def _rows(org_id: uuid.UUID) -> list[dict]:
	async def query(session):
		rows = await session.execute(text("SELECT * FROM jobs WHERE org_id = :o ORDER BY created_at"), {"o": org_id})
		return [dict(row._mapping) for row in rows]

	return _run(query)


def _expire_leases(org_id: uuid.UUID) -> None:
	async def update(session):
		await session.execute(text("UPDATE jobs SET lease_until = :past WHERE org_id = :o"), {"past": datetime(2000, 1, 1), "o": org_id})
		await session.commit()

	_run(update)


def test_two_workers_never_run_one_job(make_tenant, worker):
	tenant = make_tenant()
	ran: list[int] = []

	@jobs.handler("t")
	async def record(db, org_id, payload):
		await asyncio.sleep(0.02)
		ran.append(payload["n"])

	async def scenario():
		for n in range(6):
			await _enqueue(tenant.org_id, payload={"n": n})
		await asyncio.gather(jobs.run_due_jobs(), jobs.run_due_jobs())

	worker(scenario())

	assert sorted(ran) == list(range(6))
	assert [row["status"] for row in _rows(tenant.org_id)] == ["done"] * 6


def test_a_job_another_worker_is_claiming_is_skipped_not_waited_for(make_tenant, worker):
	tenant = make_tenant()
	jobs.handler("t")(lambda db, org_id, payload: None)

	async def scenario():
		job_id = await _enqueue(tenant.org_id)
		async with database.org_scoped_session(tenant.org_id) as holder:
			await holder.execute(text("SELECT id FROM jobs WHERE id = :i FOR UPDATE"), {"i": job_id})
			return await asyncio.wait_for(jobs.claim(tenant.org_id), timeout=5)

	assert worker(scenario()) is None


def test_an_expired_lease_is_retried_up_to_three_times(make_tenant, worker):
	tenant = make_tenant()
	jobs.handler("t")(lambda db, org_id, payload: None)
	worker(_enqueue(tenant.org_id))

	attempts = []
	for _ in range(3):
		attempts.append(worker(jobs.claim(tenant.org_id)).attempts)  # claimed, then the worker dies
		assert worker(jobs.claim(tenant.org_id)) is None  # the lease still holds
		_expire_leases(tenant.org_id)

	assert attempts == [1, 2, 3]
	assert worker(jobs.claim(tenant.org_id)) is None
	[row] = _rows(tenant.org_id)
	assert (row["status"], row["error"]) == ("failed", "lease_expired")
	assert row["finished_at"] is not None


def test_a_failing_job_waits_then_fails_for_good_and_keeps_no_message(make_tenant, worker):
	tenant = make_tenant()

	@jobs.handler("t")
	async def explode(db, org_id, payload):
		raise ValueError("secret text from a document")

	async def make_due():
		async with database.org_scoped_session(tenant.org_id) as db:
			await db.execute(text("UPDATE jobs SET run_after = '2000-01-01'"))
			await db.commit()

	worker(_enqueue(tenant.org_id))
	worker(jobs.run_due_jobs())
	[row] = _rows(tenant.org_id)
	assert (row["status"], row["attempts"], row["error"]) == ("queued", 1, "ValueError")
	assert row["run_after"] > datetime.now(UTC).replace(tzinfo=None)

	for _ in range(2):
		worker(make_due())
		worker(jobs.run_due_jobs())

	[row] = _rows(tenant.org_id)
	assert (row["status"], row["attempts"], row["error"]) == ("failed", 3, "ValueError")


def test_a_hung_handler_is_stopped_before_its_lease_ends(make_tenant, worker, monkeypatch):
	tenant = make_tenant()
	monkeypatch.setattr(jobs, "HANDLER_TIMEOUT", timedelta(seconds=0.05))

	@jobs.handler("t")
	async def hang(db, org_id, payload):
		await asyncio.sleep(10)

	worker(_enqueue(tenant.org_id))
	worker(jobs.run_due_jobs())

	[row] = _rows(tenant.org_id)
	assert (row["status"], row["error"]) == ("queued", "TimeoutError")


def test_a_worker_that_lost_its_lease_changes_nothing(make_tenant, worker):
	tenant = make_tenant()

	@jobs.handler("t")
	async def add_follow_up(db, org_id, payload):
		await jobs.enqueue(db, org_id, "follow-up", {})

	worker(_enqueue(tenant.org_id))
	stale = worker(jobs.claim(tenant.org_id))
	_expire_leases(tenant.org_id)
	worker(jobs.claim(tenant.org_id))

	worker(jobs.run(stale))

	[row] = _rows(tenant.org_id)
	assert (row["status"], row["attempts"]) == ("running", 2)


def test_a_job_is_not_run_early_nor_by_a_process_that_does_not_know_its_kind(make_tenant, worker):
	tenant = make_tenant()
	jobs.handler("t")(lambda db, org_id, payload: None)

	async def scenario():
		await _enqueue(tenant.org_id, run_after=datetime.now(UTC) + timedelta(hours=1))
		await _enqueue(tenant.org_id, kind="from-a-newer-release")
		return await jobs.claim(tenant.org_id)

	assert worker(scenario()) is None


def test_a_pass_visits_only_organizations_with_a_job_that_is_due(make_tenant, worker, monkeypatch):
	busy, later, idle = make_tenant(), make_tenant(), make_tenant()
	visited: list[uuid.UUID] = []
	real_claim = jobs.claim

	async def claim(org_id):
		visited.append(org_id)
		return await real_claim(org_id)

	monkeypatch.setattr(jobs, "claim", claim)
	kind = f"due-{uuid.uuid4().hex[:8]}"
	jobs.handler(kind)(lambda db, org_id, payload: asyncio.sleep(0))

	async def scenario():
		await _enqueue(busy.org_id, kind)
		await _enqueue(later.org_id, kind, run_after=datetime.now(UTC) + timedelta(hours=1))
		await jobs.run_due_jobs()

	worker(scenario())

	assert set(visited) == {busy.org_id}
	assert [row["status"] for row in _rows(busy.org_id)] == ["done"]
	assert idle.org_id not in visited
