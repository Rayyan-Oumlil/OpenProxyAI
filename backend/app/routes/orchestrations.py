"""Start a job across several published assistants, and approve the steps that wait."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.assistant import Assistant, Orchestration
from app.services import jobs, orchestration
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/orchestrations", tags=["Assistants"])


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


ADMIN = [Depends(_admins_only)]


class StepIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	assistant_id: uuid.UUID
	needs_approval: bool = False
	when: str | None = Field(default=None, min_length=1, max_length=200)  # run only if the answer before contains this
	retries: int = Field(default=0, ge=0, le=3)
	delegate_to: list[uuid.UUID] = Field(default_factory=list, max_length=5)  # the step's assistant picks one of these


class RunIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	task: str = Field(min_length=1, max_length=10_000)
	steps: list[StepIn] = Field(min_length=1, max_length=10)
	budget_usd: float = Field(gt=0, le=1000)


class StepOut(BaseModel):
	name: str
	needs_approval: bool
	state: str
	output: str | None
	approved_by: str | None = None
	when: str | None = None
	attempts: int = 0
	delegated_to: str | None = None


class RunOut(BaseModel):
	id: uuid.UUID
	task: str
	state: str  # running | approval | action (a tool call waits) | done | failed | over_budget | cancelled
	steps: list[StepOut]
	budget_usd: float
	spent_usd: float
	error: str | None
	created_at: datetime


def _out(run: Orchestration) -> RunOut:
	return RunOut(**{name: getattr(run, name) for name in RunOut.model_fields})


async def _found(db: AsyncSession, org_id: uuid.UUID, run_id: uuid.UUID) -> Orchestration:
	run = await db.scalar(select(Orchestration).where(Orchestration.id == run_id, Orchestration.org_id == org_id).with_for_update())
	if run is None:
		raise HTTPException(status_code=404, detail="Job not found")
	return run


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, run: Orchestration) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="orchestration", resource_id=str(run.id), after={"state": run.state}, ip_address=get_ip(request),
	)


@router.post("", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED, dependencies=ADMIN)
async def start(body: RunIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	wanted = {i for s in body.steps for i in (s.assistant_id, *s.delegate_to)}
	rows = await db.scalars(
		select(Assistant).where(Assistant.org_id == current_user.org_id, Assistant.id.in_(wanted), Assistant.status == "published")
	)
	names = {a.id: a.name for a in rows}
	if wanted - names.keys():
		raise HTTPException(status_code=404, detail="Every step needs a published assistant")
	run = Orchestration(
		id=uuid.uuid4(), org_id=current_user.org_id, task=body.task, state="running", budget_usd=Decimal(str(body.budget_usd)),
		spent_usd=Decimal("0"), created_by=current_user.id, created_at=datetime.now(UTC).replace(tzinfo=None),
		steps=[
			{
				"assistant_id": str(s.assistant_id), "name": names[s.assistant_id], "needs_approval": s.needs_approval, "state": "waiting",
				"output": None, "when": s.when, "retries": s.retries, "attempts": 0,
				"delegate_to": [{"id": str(i), "name": names[i]} for i in s.delegate_to],
			}
			for s in body.steps
		],
	)
	db.add(run)
	await jobs.enqueue(db, current_user.org_id, orchestration.KIND, {"run_id": str(run.id)})
	await _audit(db, request, current_user, "orchestration.start", run)
	out = _out(run)
	await db.commit()
	return out


@router.get("", response_model=list[RunOut], dependencies=ADMIN)
async def list_runs(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[RunOut]:
	rows = await db.scalars(
		select(Orchestration).where(Orchestration.org_id == current_user.org_id).order_by(Orchestration.created_at.desc()).limit(50)
	)
	return [_out(r) for r in rows.all()]


@router.get("/exceptions", response_model=list[RunOut], dependencies=ADMIN)
async def exceptions(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[RunOut]:
	"""Jobs that stopped on a failure and wait for a person to retry or skip the step."""
	rows = await db.scalars(
		select(Orchestration).where(Orchestration.org_id == current_user.org_id, Orchestration.state == "failed")
		.order_by(Orchestration.created_at.desc()).limit(100)
	)
	return [_out(r) for r in rows.all()]


async def _failed(db: AsyncSession, org_id: uuid.UUID, run_id: uuid.UUID) -> tuple[Orchestration, int]:
	run = await _found(db, org_id, run_id)
	if run.state != "failed":
		raise HTTPException(status_code=409, detail={"error": "not_failed", "detail": "This job is not waiting on a failure."})
	return run, orchestration.current_step(run.steps)


@router.post("/{run_id}/retry", response_model=RunOut, dependencies=ADMIN)
async def retry(run_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	run, index = await _failed(db, current_user.org_id, run_id)
	run.steps = [{**s, "attempts": 0, "chosen": None, "delegated_to": None} if i == index else s for i, s in enumerate(run.steps)]
	run.state, run.error = "running", None
	await jobs.enqueue(db, current_user.org_id, orchestration.KIND, {"run_id": str(run.id)})
	await _audit(db, request, current_user, "orchestration.retry", run)
	out = _out(run)
	await db.commit()
	return out


@router.post("/{run_id}/skip", response_model=RunOut, dependencies=ADMIN)
async def skip(run_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	run, index = await _failed(db, current_user.org_id, run_id)
	run.steps = [{**s, "state": "skipped"} if i == index else s for i, s in enumerate(run.steps)]
	run.error = None
	await orchestration.move_on(db, current_user.org_id, run)
	await _audit(db, request, current_user, "orchestration.skip", run)
	out = _out(run)
	await db.commit()
	return out


@router.post("/{run_id}/approve", response_model=RunOut, dependencies=ADMIN)
async def approve(run_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	run = await _found(db, current_user.org_id, run_id)
	if run.state != "approval":
		raise HTTPException(status_code=409, detail={"error": "nothing_to_approve", "detail": "No step is waiting."})
	index = orchestration.current_step(run.steps)
	run.steps = [{**s, "approved_by": current_user.email} if i == index else s for i, s in enumerate(run.steps)]
	run.state = "running"
	await jobs.enqueue(db, current_user.org_id, orchestration.KIND, {"run_id": str(run.id)})
	await _audit(db, request, current_user, "orchestration.approve", run)
	out = _out(run)
	await db.commit()
	return out


@router.post("/{run_id}/cancel", response_model=RunOut, dependencies=ADMIN)
async def cancel(run_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	run = await _found(db, current_user.org_id, run_id)
	if run.state not in ("running", "approval", "action"):
		raise HTTPException(status_code=409, detail={"error": "finished", "detail": "This job has ended."})
	run.state = "cancelled"
	await _audit(db, request, current_user, "orchestration.cancel", run)
	out = _out(run)
	await db.commit()
	return out
