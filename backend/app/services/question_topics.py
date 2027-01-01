"""Label captured questions with a topic from the organization's own list. One job per batch, one model call per question."""

from __future__ import annotations

import uuid

import redis.asyncio as aioredis
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.intelligence import QuestionLabel
from app.models.organization import Organization
from app.models.request_payload import RequestPayload
from app.services import jobs, model_runner
from app.services.policy_service import policy_store

KIND = "intelligence.label"
BATCH = 10
OTHER = "Other"
QUESTION_CHARS = 2000


def topics_of(org: Organization) -> list[str]:
	return list((org.settings or {}).get("question_topics") or [])


def unlabelled(org_id: uuid.UUID):
	return select(RequestPayload).where(
		RequestPayload.org_id == org_id,
		~exists().where(QuestionLabel.org_id == org_id, QuestionLabel.request_id == RequestPayload.request_id),
	)


def _question(messages: list) -> str:
	return next((str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), "")[:QUESTION_CHARS]


def _pick(answer: str, topics: list[str]) -> str:
	"""Only a topic from the list counts: the model's own wording is never stored."""
	said = answer.strip().strip('."').casefold()
	return next((t for t in topics if t.casefold() == said), OTHER)


@jobs.handler(KIND)
async def label_batch(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	org = await db.get(Organization, org_id)
	topics = topics_of(org) if org else []
	if not topics:
		return
	rows = list(await db.scalars(unlabelled(org_id).where(RequestPayload.request_id.in_([uuid.UUID(r) for r in payload["request_ids"]]))))
	redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
	try:
		policy = await policy_store.load(org_id, db, redis)
		ask = f"Answer with exactly one of these topics and nothing else: {'; '.join(topics)}; {OTHER}."
		for row in rows:
			outcome = await model_runner.run_prompt(
				db=db, redis=redis, org_id=org_id, user_id=uuid.UUID(payload["user_id"]), model=payload["model"], source="topic_label",
				messages=[{"role": "system", "content": ask}, {"role": "user", "content": _question(row.messages)}], policy_config=policy,
				max_tokens=20, temperature=0,
			)
			if outcome.error:
				continue  # left unlabelled, so a later run picks it up
			await db.execute(
				insert(QuestionLabel)
				.values(id=uuid.uuid4(), org_id=org_id, request_id=row.request_id, topic=_pick(outcome.content, topics))
				.on_conflict_do_nothing(index_elements=["org_id", "request_id"])
			)
	finally:
		await redis.aclose()
