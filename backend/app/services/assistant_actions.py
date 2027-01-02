"""Decide a tool call that waited for a person, run it if allowed, and let the assistant finish its answer."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import Assistant, AssistantAction, Orchestration
from app.services import assistant_tools, assistants, orchestration

DECLINED = "An administrator declined this call. It was not run."


async def decide(db: AsyncSession, redis, action: AssistantAction, approved: bool, by: str) -> None:
	"""``action`` is locked and pending. It is marked taken and committed first, so no second decision can run it again."""
	action.status, action.decided_by, action.decided_at = "running", by, datetime.now(UTC).replace(tzinfo=None)
	await db.commit()
	org_id, user_id = action.org_id, action.user_id
	assistant = await db.scalar(select(Assistant).where(Assistant.id == action.assistant_id, Assistant.org_id == org_id))
	if approved and assistant.status == "published":
		gateway = await assistant_tools.open_gateway(db, redis, org_id, user_id)
		result = await gateway.call(action.tool, action.arguments)
	else:
		result = DECLINED
	messages = [*action.messages, {"role": "tool", "tool_call_id": action.call_id, "content": result}]
	reply = await assistants.answer(db, redis, org_id, user_id, assistant, action.snapshot, messages)
	if reply.pending is not None:
		assistants.hold(db, assistant, action.snapshot, user_id, reply.pending, action.orchestration_id)
	# A declined call stays "declined" in the record even though the assistant went on to answer.
	action.status = "failed" if reply.error else "done" if approved else "rejected"
	action.answer = reply.error or reply.content or (assistants.WAITING if reply.pending else "")
	if action.orchestration_id:
		await _resume(db, org_id, action.orchestration_id, reply)
	await db.commit()


async def _resume(db: AsyncSession, org_id: uuid.UUID, run_id: uuid.UUID, reply: assistants.Reply) -> None:
	run = await db.scalar(select(Orchestration).where(Orchestration.id == run_id, Orchestration.org_id == org_id).with_for_update())
	if run is not None and run.state == "action":
		await orchestration.settle(db, org_id, run, reply)
