"""Grading a sample of captured requests as they come in.

Only captured payloads are read, so an organization that does not capture has nothing scored. The judge goes through the
gateway like any call: policy, budget and logs apply. A request is never re-graded, and never over a score it already has.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

import redis.asyncio as aioredis
from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.config import settings
from app.models.evaluation import Evaluator
from app.models.job import Job
from app.models.organization import Organization
from app.models.request_log import RequestLog
from app.models.request_payload import RequestPayload
from app.models.request_score import RequestScore
from app.models.scoring_policy import ScoringPolicy
from app.services import evaluators, jobs, org_budget
from app.services.policy_service import policy_store

logger = logging.getLogger(__name__)

KIND = "scoring.run"
PER_JOB = 5  # judge calls in one job, well inside the job's time limit
READ_PER_JOB = 500  # captured requests looked at in one job, most of them not sampled
SETTLE_SECONDS = 60  # a payload is written after the answer; younger ones may still be out of order


def sampled(policy_id: uuid.UUID, request_id: uuid.UUID, rate: float) -> bool:
	"""The same answer every time for the same request, so a repeated job grades the same ones."""
	digest = hashlib.sha256(policy_id.bytes + request_id.bytes).digest()
	return int.from_bytes(digest[:8], "big") < rate * 2**64


async def enqueue_due() -> None:
	"""Give every enabled policy one job, unless it already has one waiting or running."""
	async with database.AsyncSessionLocal() as db:
		org_ids = list((await db.scalars(select(Organization.id).where(Organization.is_active.is_(True)))).all())
	for org_id in org_ids:
		try:
			async with database.org_scoped_session(org_id) as db:
				# Locked, so two API processes cannot both queue a job for one policy.
				for policy in await db.scalars(
					select(ScoringPolicy).where(ScoringPolicy.org_id == org_id, ScoringPolicy.enabled.is_(True)).with_for_update(skip_locked=True)
				):
					pending = policy.job_id and await db.scalar(select(Job.id).where(Job.id == policy.job_id, Job.status.in_(("queued", "running"))))
					if not pending:
						policy.job_id = await jobs.enqueue(db, org_id, KIND, {"policy_id": str(policy.id)})
				await db.commit()
		except Exception:
			logger.exception("could not queue the scoring of organization %s", org_id)


async def _next_payloads(db: AsyncSession, policy: ScoringPolicy) -> list[RequestPayload]:
	now = datetime.now(UTC)
	query = select(RequestPayload).where(
		RequestPayload.org_id == policy.org_id,
		tuple_(RequestPayload.created_at, RequestPayload.id) > (policy.cursor_at, policy.cursor_id),
		RequestPayload.created_at <= now.replace(tzinfo=None) - timedelta(seconds=SETTLE_SECONDS),
		RequestPayload.expires_at > now,
	)
	if policy.model:
		query = query.where(RequestPayload.request_id.in_(select(RequestLog.request_id).where(RequestLog.org_id == policy.org_id, RequestLog.model == policy.model)))
	return list(await db.scalars(query.order_by(RequestPayload.created_at, RequestPayload.id).limit(READ_PER_JOB)))


@jobs.handler(KIND)
async def score_captured(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	policy = await db.get(ScoringPolicy, uuid.UUID(payload["policy_id"]))
	if policy is None or policy.org_id != org_id or not policy.enabled:
		return
	evaluator = await db.get(Evaluator, policy.evaluator_id)
	redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
	graded = 0
	try:
		config = await policy_store.load(org_id, db, redis)
		for captured in await _next_payloads(db, policy):
			if sampled(policy.id, captured.request_id, float(policy.sample_rate)):
				if graded >= PER_JOB:
					policy.job_id = await jobs.enqueue(db, org_id, KIND, {"policy_id": str(policy.id)})
					return
				# Out of budget: stay here, and grade these once there is money again.
				if await org_budget.used_up(db, redis, org_id, policy.created_by) is not None:
					return
				graded += 1
				verdict = await evaluators.evaluate(
					evaluator.type, evaluator.config, db=db, redis=redis, org_id=org_id, user_id=policy.created_by, policy_config=config,
					question=list(captured.messages), output=captured.output, expected=None, run_id=str(policy.id),
				)
				if verdict.error:
					policy.failed += 1
				else:
					policy.scored += 1
					await db.execute(
						insert(RequestScore)
						.values(id=uuid.uuid4(), org_id=org_id, request_id=captured.request_id, score_name=evaluator.name, value=verdict.score, source="judge")
						.on_conflict_do_nothing(index_elements=["org_id", "request_id", "score_name"])
					)
			policy.cursor_at, policy.cursor_id = captured.created_at, captured.id
	finally:
		await redis.aclose()
