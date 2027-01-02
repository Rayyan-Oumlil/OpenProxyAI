"""The risk register: /api/v1/governance/risks (admins only).

A risk points at what it is about: an asset, a posture finding, a case or a detection. A link is checked when it is added
and named when it is read, so a finding that was fixed or a model that was removed shows as gone rather than silently.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.risk import Risk
from app.models.user import User
from app.routes.posture import _admins_only
from app.services import risk_register
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/governance/risks", tags=["Risk register"], dependencies=[Depends(_admins_only)])

Status = Literal["open", "mitigating", "accepted", "closed"]
Treatment = Literal["mitigate", "accept", "transfer", "avoid"]


class Link(BaseModel):
	model_config = ConfigDict(extra="forbid")

	kind: Literal["asset", "finding", "case", "detection"]
	ref: str = Field(min_length=1, max_length=120)


class LinkOut(BaseModel):
	kind: str
	ref: str
	label: str | None  # None once what it pointed at is gone


class RiskIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	title: str = Field(min_length=1, max_length=200)
	description: str = Field(default="", max_length=2000)
	likelihood: int = Field(ge=1, le=5)
	impact: int = Field(ge=1, le=5)
	status: Status = "open"
	treatment: Treatment = "mitigate"
	mitigation: str = Field(default="", max_length=2000)
	owner_id: uuid.UUID | None = None  # the caller when left out
	review_by: date | None = None
	links: list[Link] = Field(default_factory=list, max_length=50)


class RiskChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	title: str | None = Field(default=None, min_length=1, max_length=200)
	description: str | None = Field(default=None, max_length=2000)
	likelihood: int | None = Field(default=None, ge=1, le=5)
	impact: int | None = Field(default=None, ge=1, le=5)
	status: Status | None = None
	treatment: Treatment | None = None
	mitigation: str | None = Field(default=None, max_length=2000)
	owner_id: uuid.UUID | None = None
	review_by: date | None = None
	links: list[Link] | None = Field(default=None, max_length=50)


class RiskOut(BaseModel):
	id: uuid.UUID
	title: str
	description: str
	likelihood: int
	impact: int
	score: int
	level: str
	status: str
	treatment: str
	mitigation: str
	owner: str | None
	review_by: date | None
	links: list[LinkOut]
	created_at: datetime
	updated_at: datetime


async def _views(db: AsyncSession, org_id: uuid.UUID, redis: Redis, rows: list[Risk]) -> list[RiskOut]:
	labels = await risk_register.labels(db, org_id, redis) if rows else {}
	emails = dict((await db.execute(select(User.id, User.email).where(User.org_id == org_id))).all())
	return [
		RiskOut(
			id=r.id, title=r.title, description=r.description, likelihood=r.likelihood, impact=r.impact, score=r.likelihood * r.impact,
			level=risk_register.level(r.likelihood, r.impact), status=r.status, treatment=r.treatment, mitigation=r.mitigation,
			owner=emails.get(r.owner_id), review_by=r.review_by, created_at=r.created_at, updated_at=r.updated_at,
			links=[LinkOut(**link, label=labels.get((link["kind"], link["ref"]))) for link in r.links],
		)
		for r in rows
	]


def _invalid(error: str, detail: str) -> HTTPException:
	return HTTPException(status_code=422, detail={"error": error, "detail": detail})


async def _check(db: AsyncSession, org_id: uuid.UUID, redis: Redis, risk: Risk, new_links: list[dict]) -> None:
	if risk.status == "accepted" and (risk.review_by is None or risk.owner_id is None):
		raise _invalid("acceptance_incomplete", "An accepted risk needs an owner and a date to look at it again.")
	if risk.owner_id and not await db.scalar(select(User.id).where(User.id == risk.owner_id, User.org_id == org_id)):
		raise HTTPException(status_code=404, detail="User not found")
	if new_links:
		known = await risk_register.labels(db, org_id, redis)
		if any((link["kind"], link["ref"]) not in known for link in new_links):
			raise _invalid("unknown_link", "A link points at something this organization does not have.")


async def _load(db: AsyncSession, org_id: uuid.UUID, risk_id: uuid.UUID) -> Risk:
	row = await db.scalar(select(Risk).where(Risk.id == risk_id, Risk.org_id == org_id))
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Risk not found")
	return row


async def _audit(db: AsyncSession, request: Request, user, action: str, risk: Risk) -> None:
	await log_admin_action(
		db, org_id=user.org_id, actor_id=user.id, actor_email=user.email, action=action, resource_type="risk", resource_id=str(risk.id),
		after={"title": risk.title, "status": risk.status, "likelihood": risk.likelihood, "impact": risk.impact}, ip_address=get_ip(request),
	)
	await db.commit()


@router.get("", response_model=list[RiskOut])
async def list_risks(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> list[RiskOut]:
	rows = list(await db.scalars(select(Risk).where(Risk.org_id == current_user.org_id).order_by(
		(Risk.status == "closed"), (Risk.likelihood * Risk.impact).desc(), Risk.created_at,
	)))
	return await _views(db, current_user.org_id, redis, rows)


@router.get("/link-options", response_model=list[LinkOut])
async def link_options(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> list[LinkOut]:
	found = await risk_register.labels(db, current_user.org_id, redis)
	return [LinkOut(kind=kind, ref=ref, label=label) for (kind, ref), label in found.items()]


@router.post("", response_model=RiskOut, status_code=status.HTTP_201_CREATED)
async def create_risk(
	body: RiskIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> RiskOut:
	org = current_user.org_id
	values = body.model_dump()
	values["owner_id"] = body.owner_id or current_user.id
	risk = Risk(id=uuid.uuid4(), org_id=org, **values)
	await _check(db, org, redis, risk, values["links"])
	db.add(risk)
	await db.flush()
	await db.refresh(risk)
	[view] = await _views(db, org, redis, [risk])
	await _audit(db, request, current_user, "risk.created", risk)
	return view


@router.patch("/{risk_id}", response_model=RiskOut)
async def change_risk(
	risk_id: uuid.UUID, body: RiskChange, request: Request, current_user: CurrentUser,
	db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> RiskOut:
	org = current_user.org_id
	risk = await _load(db, org, risk_id)
	changes = body.model_dump(exclude_unset=True)
	if any(value is None for key, value in changes.items() if key != "review_by"):
		raise _invalid("null_field", "Only the review date can be cleared.")
	added = [link for link in changes.get("links", []) if link not in risk.links]
	for name, value in changes.items():
		setattr(risk, name, value)
	await _check(db, org, redis, risk, added)
	await db.flush()
	await db.refresh(risk)
	[view] = await _views(db, org, redis, [risk])
	await _audit(db, request, current_user, "risk.updated", risk)
	return view


@router.delete("/{risk_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_risk(risk_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	risk = await _load(db, current_user.org_id, risk_id)
	await db.delete(risk)
	await _audit(db, request, current_user, "risk.deleted", risk)
