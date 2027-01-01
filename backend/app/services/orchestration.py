"""Run a job made of assistant steps, one step per queued job.

Each step's answer is the next one's material. A step that needs approval waits for a person, and nothing starts once
the job's budget is spent: the step that crosses it finishes, the next one does not.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.assistant import Assistant, AssistantVersion, Orchestration
from app.services import assistants, jobs

KIND = "orchestration.step"


def _prompt(task: str, previous: str | None) -> str:
	if previous is None:
		return task
	return f"{task}\n\nThe previous step answered:\n{previous}"


@jobs.handler(KIND)
async def advance(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
	try:
		await _advance(db, redis, org_id, payload)
	finally:
		await redis.aclose()


async def _advance(db: AsyncSession, redis: aioredis.Redis, org_id: uuid.UUID, payload: dict) -> None:
	run = await db.scalar(
		select(Orchestration).where(Orchestration.id == uuid.UUID(payload["run_id"]), Orchestration.org_id == org_id).with_for_update()
	)
	if run is None or run.state != "running":
		return
	index = next((i for i, s in enumerate(run.steps) if s["state"] != "done"), None)
	if index is None:
		run.state = "done"
		return
	step = run.steps[index]
	if step["needs_approval"] and not step.get("approved_by"):
		run.state = "approval"
		return
	if run.spent_usd >= run.budget_usd:
		run.state = "over_budget"
		return
	assistant = await db.scalar(select(Assistant).where(Assistant.id == uuid.UUID(step["assistant_id"]), Assistant.org_id == org_id))
	live = assistant and await db.scalar(
		select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == assistant.version)
	)
	if live is None or assistant.status != "published":
		run.state, run.error = "failed", f"{step['name']} is no longer published."
		return
	previous = run.steps[index - 1]["output"] if index else None
	outcome, _ = await assistants.answer(
		db, redis, org_id, run.created_by, assistant, live.snapshot, [{"role": "user", "content": _prompt(run.task, previous)}]
	)
	run.spent_usd += Decimal(str(outcome.cost_usd))
	if outcome.error:
		run.state, run.error = "failed", outcome.error[:500]
		return
	# A new list: the column only notices a replaced value.
	run.steps = [{**s, "state": "done", "output": outcome.content} if i == index else s for i, s in enumerate(run.steps)]
	if index == len(run.steps) - 1:
		run.state = "done"
	elif run.spent_usd >= run.budget_usd:
		run.state = "over_budget"
	else:
		await jobs.enqueue(db, org_id, KIND, payload)
