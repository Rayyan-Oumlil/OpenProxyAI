"""Chat surfaces outside the console (Slack, Teams), behind one interface.

No adapter ships yet: each needs an app registration with the vendor. An adapter verifies the vendor's request, turns it
into an ``Incoming`` for one organization, and calls ``deliver``; the answer, its rules and its logs are the console's.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

import redis.asyncio as aioredis
from sqlalchemy import func, select

from app.config import settings
from app.database import org_scoped_session
from app.models.assistant import Assistant, AssistantVersion
from app.models.user import User
from app.services import assistants

UNKNOWN_PERSON = "I do not know who you are here. Ask an administrator to add your work email."
NOT_AVAILABLE = "This assistant is not available to you."
NO_ANSWER = "I could not answer that."


@dataclass(frozen=True)
class Incoming:
	email: str  # the vendor's verified address of the sender
	text: str
	thread: str


class Channel(Protocol):
	name: str

	async def send(self, thread: str, text: str) -> None: ...


async def deliver(channel: Channel, org_id: uuid.UUID, assistant_id: uuid.UUID, message: Incoming) -> None:
	redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
	try:
		async with org_scoped_session(org_id) as db:
			text = await _answer(db, redis, org_id, assistant_id, message)
			await db.commit()
	finally:
		await redis.aclose()
	await channel.send(message.thread, text)


async def _answer(db, redis, org_id: uuid.UUID, assistant_id: uuid.UUID, message: Incoming) -> str:
	user = await db.scalar(
		select(User).where(User.org_id == org_id, func.lower(User.email) == message.email.lower(), User.is_active.is_(True))
	)
	if user is None:
		return UNKNOWN_PERSON
	assistant = await db.scalar(select(Assistant).where(Assistant.id == assistant_id, Assistant.org_id == org_id))
	live = assistant and await db.scalar(
		select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == assistant.version)
	)
	if not live or assistant.status != "published" or not assistants.in_audience(await assistants.teams_of(db, user.id), live.snapshot["team_ids"]):
		return NOT_AVAILABLE
	reply = await assistants.answer(db, redis, org_id, user.id, assistant, live.snapshot, [{"role": "user", "content": message.text}])
	if reply.pending is not None:
		assistants.hold(db, assistant, live.snapshot, user.id, reply.pending)
		return assistants.WAITING
	return reply.content if not reply.error else NO_ANSWER
