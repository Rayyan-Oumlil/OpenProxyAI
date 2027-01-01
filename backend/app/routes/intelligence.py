"""What people ask about, and each person's own context."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.intelligence import QuestionLabel, UserContext
from app.models.organization import Organization
from app.models.request_payload import RequestPayload
from app.services import jobs, question_topics

MAX_TOPICS = 20


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


router = APIRouter(prefix="/api/v1/intelligence", tags=["Conversation intelligence"], dependencies=[Depends(_admins_only)])
me_router = APIRouter(prefix="/api/v1/me/context", tags=["Conversation intelligence"])


class Topics(BaseModel):
	model_config = ConfigDict(extra="forbid")

	topics: list[str] = Field(max_length=MAX_TOPICS)


class Share(BaseModel):
	topic: str
	count: int
	share: float


class Insights(BaseModel):
	topics: list[Share]
	configured: list[str]
	labelled: int
	unlabelled: int


class Label(BaseModel):
	model_config = ConfigDict(extra="forbid")

	model: str = Field(min_length=1, max_length=200)
	limit: int = Field(default=100, ge=1, le=500)


class Queued(BaseModel):
	queued: int


class Context(BaseModel):
	model_config = ConfigDict(extra="forbid", from_attributes=True)

	enabled: bool = False
	style: str = Field(default="", max_length=500)
	tasks: str = Field(default="", max_length=500)
	language: str = Field(default="", max_length=60)


async def _org(db: AsyncSession, org_id: uuid.UUID) -> Organization:
	org = await db.get(Organization, org_id)
	if org is None:
		raise HTTPException(status_code=404, detail="Organization not found")
	return org


@router.put("/topics", response_model=Topics)
async def set_topics(body: Topics, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Topics:
	topics = list(dict.fromkeys(t.strip()[:80] for t in body.topics if t.strip()))
	org = await _org(db, current_user.org_id)
	org.settings = {**(org.settings or {}), "question_topics": topics}
	await db.commit()
	return Topics(topics=topics)


@router.get("/insights", response_model=Insights)
async def insights(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Insights:
	org_id = current_user.org_id
	rows = (await db.execute(
		select(QuestionLabel.topic, func.count()).where(QuestionLabel.org_id == org_id).group_by(QuestionLabel.topic).order_by(func.count().desc())
	)).all()
	total = sum(count for _, count in rows)
	left = await db.scalar(select(func.count()).select_from(question_topics.unlabelled(org_id).subquery()))
	return Insights(
		topics=[Share(topic=topic, count=count, share=count / total) for topic, count in rows],
		configured=question_topics.topics_of(await _org(db, org_id)), labelled=total, unlabelled=left,
	)


@router.post("/label", response_model=Queued, status_code=status.HTTP_202_ACCEPTED)
async def label(body: Label, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Queued:
	org_id = current_user.org_id
	if not question_topics.topics_of(await _org(db, org_id)):
		raise HTTPException(status_code=409, detail={"error": "no_topics", "detail": "Add your topics first."})
	rows = await db.scalars(question_topics.unlabelled(org_id).order_by(RequestPayload.created_at.desc()).limit(body.limit))
	ids = [str(r.request_id) for r in rows]
	for start in range(0, len(ids), question_topics.BATCH):
		await jobs.enqueue(db, org_id, question_topics.KIND, {
			"request_ids": ids[start : start + question_topics.BATCH], "model": body.model, "user_id": str(current_user.id),
		})
	await db.commit()
	return Queued(queued=len(ids))


def _mine(current_user: CurrentUser):
	return (UserContext.org_id == current_user.org_id, UserContext.user_id == current_user.id)


@me_router.get("", response_model=Context)
async def my_context(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Context:
	row = await db.scalar(select(UserContext).where(*_mine(current_user)))
	return Context.model_validate(row) if row else Context()


@me_router.put("", response_model=Context)
async def save_context(body: Context, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Context:
	row = await db.scalar(select(UserContext).where(*_mine(current_user)))
	if row is None:
		row = UserContext(id=uuid.uuid4(), org_id=current_user.org_id, user_id=current_user.id)
		db.add(row)
	for name, value in body.model_dump().items():
		setattr(row, name, value)
	await db.commit()
	return body


@me_router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def forget_context(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	await db.execute(delete(UserContext).where(*_mine(current_user)))
	await db.commit()
