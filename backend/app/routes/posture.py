"""Security posture, security analytics and the governance center. Admins only."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.asset_review import AssetReview
from app.models.request_decision import RequestDecision
from app.models.user import User
from app.services import posture
from app.services.admin_audit_service import get_ip, log_admin_action

AssetType = Literal["model", "agent", "mcp_server", "api_key"]


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can see the security posture")


router = APIRouter(prefix="/api/v1", tags=["Security posture"], dependencies=[Depends(_admins_only)])


class FindingOut(BaseModel):
	check: str
	severity: str
	title: str
	fix: str
	asset_type: str | None
	asset_id: uuid.UUID | None
	asset_name: str | None


class Posture(BaseModel):
	findings: list[FindingOut]


class Reason(BaseModel):
	reason: str
	count: int


class Analytics(BaseModel):
	stopped_by_reason: list[Reason]
	stopped_per_day: list[int]


class AssetOut(BaseModel):
	asset_type: str
	asset_id: uuid.UUID
	name: str
	owner: str | None
	review_by: date | None


class ReviewIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	asset_type: AssetType
	asset_id: uuid.UUID
	review_by: date
	owner_id: uuid.UUID | None = None  # the caller when left out


@router.get("/posture", response_model=Posture)
async def read_posture(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> Posture:
	return Posture(findings=[FindingOut(**asdict(f)) for f in await posture.findings(db, current_user.org_id, redis)])


@router.get("/posture/analytics", response_model=Analytics)
async def analytics(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Analytics:
	since = (datetime.now(UTC).replace(tzinfo=None) - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
	stopped = (RequestDecision.org_id == current_user.org_id, RequestDecision.outcome == "stopped", RequestDecision.created_at >= since)
	reason = func.coalesce(RequestDecision.reason_code, RequestDecision.stage)
	reasons = await db.execute(select(reason, func.count()).where(*stopped).group_by(reason).order_by(func.count().desc(), reason).limit(10))
	day = func.date_trunc("day", RequestDecision.created_at)
	per_day = {when.date(): n for when, n in await db.execute(select(day, func.count()).where(*stopped).group_by(day))}
	return Analytics(
		stopped_by_reason=[Reason(reason=r, count=n) for r, n in reasons],
		stopped_per_day=[per_day.get((since + timedelta(days=i)).date(), 0) for i in range(30)],
	)


@router.get("/governance/assets", response_model=list[AssetOut])
async def list_assets(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[AssetOut]:
	org = current_user.org_id
	reviews = {(r.asset_type, r.asset_id): r for r in await db.scalars(select(AssetReview).where(AssetReview.org_id == org))}
	emails = dict((await db.execute(select(User.id, User.email).where(User.org_id == org))).all())
	out = []
	for asset in await posture.assets(db, org):
		review = reviews.get((asset.asset_type, asset.asset_id))
		out.append(AssetOut(**asdict(asset), owner=emails.get(review.owner_id) if review else None, review_by=review.review_by if review else None))
	return out


@router.put("/governance/reviews", response_model=ReviewIn)
async def set_review(body: ReviewIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> ReviewIn:
	org = current_user.org_id
	if not any(a.asset_id == body.asset_id and a.asset_type == body.asset_type for a in await posture.assets(db, org)):
		raise HTTPException(status_code=404, detail="Asset not found")
	owner = body.owner_id or current_user.id
	if not await db.scalar(select(User.id).where(User.id == owner, User.org_id == org)):
		raise HTTPException(status_code=404, detail="User not found")
	values = {"owner_id": owner, "review_by": body.review_by, "updated_at": datetime.now(UTC).replace(tzinfo=None)}
	await db.execute(
		insert(AssetReview)
		.values(id=uuid.uuid4(), org_id=org, asset_type=body.asset_type, asset_id=body.asset_id, **values)
		.on_conflict_do_update(index_elements=["org_id", "asset_type", "asset_id"], set_=values)
	)
	await log_admin_action(
		db, org_id=org, actor_id=current_user.id, actor_email=current_user.email, action="asset_review.set", resource_type=body.asset_type,
		resource_id=str(body.asset_id), after={"review_by": body.review_by.isoformat(), "owner_id": str(owner)}, ip_address=get_ip(request),
	)
	await db.commit()
	return body.model_copy(update={"owner_id": owner})
