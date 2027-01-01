"""Captured conversations worth reusing, waiting for a person, and what was approved. Admins only.

A conversation waits when a judge graded it well, or a person or application scored it: above zero is useful, zero or
below is marked down. Approving keeps its text as knowledge; rejecting keeps only that it was rejected.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.knowledge_item import KnowledgeItem
from app.models.request_payload import RequestPayload
from app.models.request_score import RequestScore
from app.services import model_runner
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.policy_service import policy_store

JUDGE_PASSES = 0.75  # 4 out of 5


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can review conversations")


router = APIRouter(prefix="/api/v1/review-queue", tags=["Review queue"], dependencies=[Depends(_admins_only)])
knowledge_router = APIRouter(prefix="/api/v1/knowledge", tags=["Review queue"], dependencies=[Depends(_admins_only)])


class Waiting(BaseModel):
	request_id: uuid.UUID
	reason: str
	score: float
	question: str
	answer: str


class Decision(BaseModel):
	model_config = ConfigDict(extra="forbid")

	request_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
	approve: bool


class Decided(BaseModel):
	decided: int


class Knowledge(BaseModel):
	id: uuid.UUID
	request_id: uuid.UUID
	question: str
	answer: str
	approved_by: str
	approved_at: datetime
	state: str
	synthetic: bool


class Model(BaseModel):
	model_config = ConfigDict(extra="forbid")

	model: str = Field(min_length=1, max_length=200)


def _knowledge(r: KnowledgeItem) -> Knowledge:
	return Knowledge(
		id=r.id, request_id=r.request_id, question=r.question, answer=r.answer, approved_by=r.decided_by_email,
		approved_at=r.decided_at, state=r.state, synthetic=r.synthetic,
	)


def _question(messages: list) -> str:
	for message in reversed(messages):
		if message.get("role") == "user":
			content = message.get("content")
			if isinstance(content, list):
				content = " ".join(part.get("text", "") for part in content if isinstance(part, dict))
			return str(content or "")
	return ""


def _waiting(org_id: uuid.UUID):
	"""Captured, scored in a way that earns a look, and not yet decided."""
	return select(RequestPayload).where(
		RequestPayload.org_id == org_id,
		RequestPayload.expires_at > func.now(),
		exists().where(
			RequestScore.org_id == org_id, RequestScore.request_id == RequestPayload.request_id,
			or_(RequestScore.source != "judge", RequestScore.value >= JUDGE_PASSES),
		),
		~exists().where(KnowledgeItem.org_id == org_id, KnowledgeItem.request_id == RequestPayload.request_id),
	)


def _reason(scores: list[RequestScore]) -> tuple[str, float]:
	"""What a person said counts before what a judge said."""
	people = [float(s.value) for s in scores if s.source != "judge"]
	if people:
		worst = min(people)
		return ("Marked down", worst) if worst <= 0 else ("Marked as useful", max(people))
	return "Graded well", max(float(s.value) for s in scores)


@router.get("", response_model=list[Waiting])
async def list_waiting(current_user: CurrentUser, limit: int = Query(50, ge=1, le=100), db: AsyncSession = Depends(get_db)) -> list[Waiting]:
	rows = list(await db.scalars(_waiting(current_user.org_id).order_by(RequestPayload.created_at.desc(), RequestPayload.id).limit(limit)))
	scores: dict[uuid.UUID, list[RequestScore]] = {}
	for score in await db.scalars(
		select(RequestScore).where(RequestScore.org_id == current_user.org_id, RequestScore.request_id.in_([r.request_id for r in rows]))
	):
		scores.setdefault(score.request_id, []).append(score)
	waiting = []
	for row in rows:
		reason, score = _reason(scores[row.request_id])
		waiting.append(Waiting(request_id=row.request_id, reason=reason, score=score, question=_question(row.messages), answer=row.output))
	return waiting


@router.post("/decide", response_model=Decided)
async def decide(body: Decision, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Decided:
	"""Approve or reject. What is not waiting (decided already, gone, or another organization's) is left as it is."""
	rows = await db.scalars(_waiting(current_user.org_id).where(RequestPayload.request_id.in_(body.request_ids)))
	decided: list[str] = []
	for row in rows.all():
		added = await db.execute(
			insert(KnowledgeItem)
			.values(
				id=uuid.uuid4(), org_id=current_user.org_id, request_id=row.request_id, state="approved" if body.approve else "rejected",
				question=_question(row.messages) if body.approve else None, answer=row.output if body.approve else None,
				decided_by=current_user.id, decided_by_email=current_user.email,
			)
			.on_conflict_do_nothing(index_elements=["org_id", "request_id"])
		)
		if added.rowcount:
			decided.append(str(row.request_id))
	if decided:
		await log_admin_action(
			db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email,
			action="knowledge.approve" if body.approve else "knowledge.reject", resource_type="knowledge_item", resource_id=decided[0],
			after={"request_ids": decided}, ip_address=get_ip(request),
		)
	await db.commit()
	return Decided(decided=len(decided))


@knowledge_router.get("", response_model=list[Knowledge])
async def list_knowledge(
	current_user: CurrentUser, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db: AsyncSession = Depends(get_db),
) -> list[Knowledge]:
	rows = await db.scalars(
		select(KnowledgeItem).where(KnowledgeItem.org_id == current_user.org_id, KnowledgeItem.state.in_(("approved", "draft")))
		.order_by(KnowledgeItem.decided_at.desc(), KnowledgeItem.id).limit(limit).offset(offset)
	)
	return [_knowledge(r) for r in rows]


@knowledge_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_knowledge(item_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	"""The text goes; that it was turned down stays, so it does not come back to the queue."""
	item = await db.scalar(select(KnowledgeItem).where(
		KnowledgeItem.id == item_id, KnowledgeItem.org_id == current_user.org_id, KnowledgeItem.state.in_(("approved", "draft")),
	))
	if item is None:
		raise HTTPException(status_code=404, detail="Knowledge item not found")
	item.state, item.question, item.answer = "rejected", None, None
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="knowledge.remove",
		resource_type="knowledge_item", resource_id=str(item_id), after={}, ip_address=get_ip(request),
	)
	await db.commit()


@knowledge_router.post("/{item_id}/synthetic", response_model=Knowledge, status_code=status.HTTP_201_CREATED)
async def make_synthetic(
	item_id: uuid.UUID, body: Model, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> Knowledge:
	"""Ask a model for another wording of an approved question. It is a draft until a person keeps it, and stays marked."""
	source = await db.scalar(select(KnowledgeItem).where(
		KnowledgeItem.id == item_id, KnowledgeItem.org_id == current_user.org_id, KnowledgeItem.state == "approved",
		KnowledgeItem.synthetic.is_(False),
	))
	if source is None:
		raise HTTPException(status_code=404, detail="Knowledge item not found")
	outcome = await model_runner.run_prompt(
		db=db, redis=redis, org_id=current_user.org_id, user_id=current_user.id, model=body.model, source="synthetic",
		messages=[
			{"role": "system", "content": "Rewrite the question in other words, keeping its meaning. Answer with the question only."},
			{"role": "user", "content": source.question},
		],
		policy_config=await policy_store.load(current_user.org_id, db, redis), max_tokens=300,
	)
	if outcome.error:
		raise HTTPException(status_code=446 if outcome.refused else 502, detail={"error": "no_answer", "detail": outcome.error})
	row = KnowledgeItem(
		id=uuid.uuid4(), org_id=current_user.org_id, request_id=uuid.uuid4(), state="draft", synthetic=True, question=outcome.content.strip(),
		answer=source.answer, decided_by=current_user.id, decided_by_email=current_user.email,
		decided_at=datetime.now(UTC).replace(tzinfo=None),
	)
	db.add(row)
	out = _knowledge(row)
	await db.commit()
	return out


@knowledge_router.post("/{item_id}/keep", response_model=Knowledge)
async def keep(item_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Knowledge:
	row = await db.scalar(select(KnowledgeItem).where(
		KnowledgeItem.id == item_id, KnowledgeItem.org_id == current_user.org_id, KnowledgeItem.state == "draft",
	))
	if row is None:
		raise HTTPException(status_code=404, detail="Draft not found")
	row.state, row.decided_by, row.decided_by_email = "approved", current_user.id, current_user.email
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="knowledge.keep_synthetic",
		resource_type="knowledge_item", resource_id=str(item_id), after={}, ip_address=get_ip(request),
	)
	out = _knowledge(row)
	await db.commit()
	return out
