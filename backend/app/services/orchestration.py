"""Run a job made of assistant steps, one step per queued job.

Each step's answer is the next one's material. A step that needs approval waits for a person, and nothing starts once
the job's budget is spent: the step that crosses it finishes, the next one does not.
"""

from __future__ import annotations

import re
import uuid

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


FINISHED = ("done", "skipped")


def current_step(steps: list[dict]) -> int | None:
	return next((i for i, s in enumerate(steps) if s["state"] not in FINISHED), None)


def _changed(run: Orchestration, index: int, **values) -> None:
	# A new list: the column only notices a replaced value.
	run.steps = [{**s, **values} if i == index else s for i, s in enumerate(run.steps)]


def _previous(run: Orchestration, index: int) -> str | None:
	return next((s["output"] for s in reversed(run.steps[:index]) if s["state"] == "done"), None)


async def move_on(db: AsyncSession, org_id: uuid.UUID, run: Orchestration) -> None:
	"""After a step ended: finish the job, stop it at its budget, or queue the next step."""
	if current_step(run.steps) is None:
		run.state = "done"
	elif run.spent_usd >= run.budget_usd:
		run.state = "over_budget"
	else:
		run.state = "running"
		await jobs.enqueue(db, org_id, KIND, {"run_id": str(run.id)})


async def _published(db: AsyncSession, org_id: uuid.UUID, assistant_id: str) -> tuple[Assistant, dict] | None:
	assistant = await db.scalar(select(Assistant).where(Assistant.id == uuid.UUID(assistant_id), Assistant.org_id == org_id))
	if assistant is None or assistant.status != "published":
		return None
	live = await db.scalar(
		select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == assistant.version)
	)
	return (assistant, live.snapshot) if live else None


def _choice(answer: str, candidates: list[dict]) -> dict | None:
	"""The one candidate the coordinator named, or None when it named nobody or several."""
	named = [c for c in candidates if re.search(rf"(?<!\w){re.escape(c['name'])}(?!\w)", answer, re.IGNORECASE)]
	return named[0] if len(named) == 1 else None


async def _advance(db: AsyncSession, redis: aioredis.Redis, org_id: uuid.UUID, payload: dict) -> None:
	run = await db.scalar(
		select(Orchestration).where(Orchestration.id == uuid.UUID(payload["run_id"]), Orchestration.org_id == org_id).with_for_update()
	)
	if run is None or run.state != "running":
		return
	index = current_step(run.steps)
	if index is None:
		run.state = "done"
		return
	step = run.steps[index]
	previous = _previous(run, index)
	if step.get("when") and step["when"].casefold() not in (previous or "").casefold():
		_changed(run, index, state="skipped")
		await move_on(db, org_id, run)
		return
	if step["needs_approval"] and not step.get("approved_by"):
		run.state = "approval"
		return
	if run.spent_usd >= run.budget_usd:
		run.state = "over_budget"
		return
	choosing = bool(step.get("delegate_to")) and not step.get("chosen")
	published = await _published(db, org_id, step.get("chosen") or step["assistant_id"])
	if published is None:
		run.state, run.error = "failed", f"{step.get('delegated_to') or step['name']} is no longer published."
		return
	assistant, snapshot = published
	question = _prompt(run.task, previous)
	if choosing:
		names = ", ".join(c["name"] for c in step["delegate_to"])
		question = f"{question}\n\nChoose who should do this. Reply with exactly one name from this list: {names}."
		snapshot = {**snapshot, "tools": [], "memory": False}  # choosing is not doing
	reply = await assistants.answer(db, redis, org_id, run.created_by, assistant, snapshot, [{"role": "user", "content": question}])
	if reply.pending is not None:
		assistants.hold(db, assistant, snapshot, run.created_by, reply.pending, run.id)
		run.spent_usd += reply.cost_usd
		run.state = "action"
		return
	if choosing and not reply.error:
		run.spent_usd += reply.cost_usd
		chosen = _choice(reply.content, step["delegate_to"])
		if chosen is None:
			run.state, run.error = "failed", f"{step['name']} did not choose one assistant."
			return
		_changed(run, index, chosen=chosen["id"], delegated_to=chosen["name"])
		await move_on(db, org_id, run)
		return
	await settle(db, org_id, run, reply)


async def settle(db: AsyncSession, org_id: uuid.UUID, run: Orchestration, reply: assistants.Reply) -> None:
	"""Put a step's answer on the job and queue the next one, or try the step again. ``run`` is locked."""
	index = current_step(run.steps)
	step = run.steps[index]
	run.spent_usd += reply.cost_usd
	if reply.pending is not None:
		run.state = "action"
		return
	if reply.error:
		attempts = step.get("attempts", 0) + 1
		_changed(run, index, attempts=attempts)
		# A refusal by policy or routing would be refused again.
		if not reply.refused and attempts <= step.get("retries", 0):
			await move_on(db, org_id, run)
		else:
			run.state, run.error = "failed", reply.error[:500]
		return
	_changed(run, index, state="done", output=reply.content)
	await move_on(db, org_id, run)
