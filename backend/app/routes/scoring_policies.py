"""Which evaluators grade live traffic, and how much of it. Admins only."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.evaluation import Evaluator
from app.models.scoring_policy import ScoringPolicy
from app.services.admin_audit_service import get_ip, log_admin_action


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can manage automatic scoring")


router = APIRouter(prefix="/api/v1/scoring-policies", tags=["Evaluators"], dependencies=[Depends(_admins_only)])


class PolicyIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	evaluator_id: uuid.UUID
	sample_rate: float = Field(gt=0, le=1)
	model: str | None = Field(default=None, max_length=200)


class PolicyChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	sample_rate: float | None = Field(default=None, gt=0, le=1)


class PolicyOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	evaluator_id: uuid.UUID
	sample_rate: float
	model: str | None
	enabled: bool
	scored: int
	failed: int
	created_at: datetime


async def _found(db: AsyncSession, org_id: uuid.UUID, policy_id: uuid.UUID) -> ScoringPolicy:
	policy = await db.scalar(select(ScoringPolicy).where(ScoringPolicy.id == policy_id, ScoringPolicy.org_id == org_id))
	if policy is None:
		raise HTTPException(status_code=404, detail="Scoring policy not found")
	return policy


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, policy_id: uuid.UUID, after: dict) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="scoring_policy", resource_id=str(policy_id), after=after, ip_address=get_ip(request),
	)


@router.post("", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
async def create_policy(body: PolicyIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> PolicyOut:
	evaluator = await db.scalar(select(Evaluator).where(Evaluator.id == body.evaluator_id, Evaluator.org_id == current_user.org_id))
	if evaluator is None:
		raise HTTPException(status_code=404, detail="Evaluator not found")
	if evaluator.type == "exact":
		raise HTTPException(status_code=422, detail="An exact evaluator needs an expected answer, which live traffic does not have")
	now = datetime.now(UTC).replace(tzinfo=None)  # only traffic from now on
	policy = ScoringPolicy(
		id=uuid.uuid4(), org_id=current_user.org_id, evaluator_id=evaluator.id, sample_rate=body.sample_rate, model=body.model,
		enabled=True, scored=0, failed=0, cursor_at=now, created_by=current_user.id, created_at=now,
	)
	db.add(policy)
	await db.flush()
	await _audit(db, request, current_user, "scoring_policy.create", policy.id, {"evaluator": evaluator.name, "sample_rate": body.sample_rate})
	out = PolicyOut.model_validate(policy)
	await db.commit()
	return out


@router.get("", response_model=list[PolicyOut])
async def list_policies(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ScoringPolicy]:
	rows = await db.scalars(select(ScoringPolicy).where(ScoringPolicy.org_id == current_user.org_id).order_by(ScoringPolicy.created_at.desc()))
	return list(rows.all())


@router.patch("/{policy_id}", response_model=PolicyOut)
async def change_policy(
	policy_id: uuid.UUID, body: PolicyChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> PolicyOut:
	policy = await _found(db, current_user.org_id, policy_id)
	changes = body.model_dump(exclude_none=True)
	for name, value in changes.items():
		setattr(policy, name, value)
	await _audit(db, request, current_user, "scoring_policy.update", policy.id, changes)
	out = PolicyOut.model_validate(policy)
	await db.commit()
	return out


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_policy(policy_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	policy = await _found(db, current_user.org_id, policy_id)
	await db.delete(policy)
	await _audit(db, request, current_user, "scoring_policy.delete", policy_id, {})
	await db.commit()
