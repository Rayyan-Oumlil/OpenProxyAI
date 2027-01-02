"""Durable background jobs: enqueue in the caller's transaction, run later, on any API process.

A worker claims a job with ``FOR UPDATE SKIP LOCKED`` and holds a lease. If it dies, the lease ends and another worker takes the
job, up to ``MAX_ATTEMPTS`` runs in all. A job can therefore run more than once: a handler with effects outside the database
must be safe to repeat. What a handler writes through ``db`` is committed together with "done", and dropped if the lease was lost.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.models.job import Job
from app.models.organization import Organization

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=5)
HANDLER_TIMEOUT = timedelta(minutes=4)  # shorter than the lease, so a slow run is stopped before a second one can start
RETRY_DELAY = timedelta(minutes=1)  # times the number of runs so far
MAX_PER_ORG_PER_PASS = 10  # one busy organization must not starve the others

Handler = Callable[[AsyncSession, uuid.UUID, dict], Awaitable[None]]
HANDLERS: dict[str, Handler] = {}


@dataclass(frozen=True)
class Claim:
	id: uuid.UUID
	org_id: uuid.UUID
	kind: str
	payload: dict
	attempts: int  # which run this is; it also proves the claim is still the newest one


def handler(kind: str) -> Callable[[Handler], Handler]:
	def register(run_it: Handler) -> Handler:
		if kind in HANDLERS:
			raise ValueError(f"a handler for {kind!r} is already registered")
		HANDLERS[kind] = run_it
		return run_it

	return register


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)  # the columns are naive UTC


async def enqueue(db: AsyncSession, org_id: uuid.UUID, kind: str, payload: dict, run_after: datetime | None = None) -> uuid.UUID:
	"""Add a job to ``db``, which must be scoped to ``org_id``. It exists once the caller commits."""
	if run_after is not None and run_after.tzinfo is not None:
		run_after = run_after.astimezone(UTC).replace(tzinfo=None)
	job = Job(id=uuid.uuid4(), org_id=org_id, kind=kind, payload=payload, run_after=run_after or _now())
	db.add(job)
	await db.flush()
	return job.id


async def claim(org_id: uuid.UUID) -> Claim | None:
	"""Take the next job that is due for ``org_id``, or None. Jobs of a kind this process does not know are left alone."""
	now = _now()
	expired = and_(Job.status == "running", Job.lease_until < now)
	async with database.org_scoped_session(org_id) as db:
		await db.execute(
			update(Job).where(Job.org_id == org_id, expired, Job.attempts >= MAX_ATTEMPTS)
			.values(status="failed", error="lease_expired", finished_at=now)
		)
		job = await db.scalar(
			select(Job)
			.where(Job.org_id == org_id, Job.kind.in_(HANDLERS), or_(and_(Job.status == "queued", Job.run_after <= now), expired))
			.order_by(Job.run_after, Job.created_at)
			.limit(1)
			.with_for_update(skip_locked=True)
		)
		if job is None:
			await db.commit()
			return None
		job.status, job.attempts, job.lease_until = "running", job.attempts + 1, now + LEASE
		found = Claim(job.id, org_id, job.kind, dict(job.payload), job.attempts)
		await db.commit()
	return found


def _still_mine(claimed: Claim):
	return update(Job).where(Job.id == claimed.id, Job.org_id == claimed.org_id, Job.status == "running", Job.attempts == claimed.attempts)


async def run(claimed: Claim) -> None:
	try:
		async with database.org_scoped_session(claimed.org_id) as db:
			async with asyncio.timeout(HANDLER_TIMEOUT.total_seconds()):
				await HANDLERS[claimed.kind](db, claimed.org_id, claimed.payload)
			done = await db.execute(_still_mine(claimed).values(status="done", error=None, finished_at=_now()))
			if done.rowcount:
				await db.commit()
			else:
				await db.rollback()
				logger.warning("job %s (%s) finished after its lease was taken over; its writes are dropped", claimed.id, claimed.kind)
	except Exception as exc:
		logger.exception("job %s (%s) failed on run %d", claimed.id, claimed.kind, claimed.attempts)
		now = _now()
		values = {"error": type(exc).__name__[:100]}
		if claimed.attempts >= MAX_ATTEMPTS:
			values |= {"status": "failed", "finished_at": now}
		else:
			values |= {"status": "queued", "run_after": now + RETRY_DELAY * claimed.attempts}
		async with database.org_scoped_session(claimed.org_id) as db:
			await db.execute(_still_mine(claimed).values(**values))
			await db.commit()


async def _orgs_with_due_jobs() -> list[uuid.UUID]:
	now = _now()
	due = or_(and_(Job.status == "queued", Job.run_after <= now), and_(Job.status == "running", Job.lease_until < now))
	async with database.AsyncSessionLocal() as db:
		await db.execute(text("SELECT set_config('app.job_scheduler', 'on', true)"))
		found = await db.scalars(
			select(Job.org_id).join(Organization, Organization.id == Job.org_id)
			.where(Organization.is_active.is_(True), Job.kind.in_(HANDLERS), due).distinct()
		)
		return list(found.all())


async def run_due_jobs() -> None:
	"""One pass over the organizations that have work. Their jobs are claimed one organization at a time, under row-level security."""
	if not HANDLERS:
		return
	for org_id in await _orgs_with_due_jobs():
		try:
			for _ in range(MAX_PER_ORG_PER_PASS):
				claimed = await claim(org_id)
				if claimed is None:
					break
				await run(claimed)
		except Exception:
			logger.exception("could not run the jobs of organization %s", org_id)
