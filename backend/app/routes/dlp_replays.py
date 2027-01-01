"""Try a data protection rule on past traffic before turning it on."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.job import Job
from app.models.replay import Replay
from app.models.request_payload import RequestPayload
from app.models.team import Team
from app.modules import require_module
from app.routes.dlp import RuleIn, _admins_only, _check
from app.services import jobs, replay as replay_service
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/dlp/replays", tags=["Data protection"], dependencies=[Depends(require_module("dlp")), Depends(_admins_only)])

DEFAULT_PERIOD = timedelta(days=7)


class ReplayIn(BaseModel):
	model_config = ConfigDict(extra="forbid", populate_by_name=True)

	rule: RuleIn
	start: datetime | None = Field(default=None, alias="from")
	end: datetime | None = Field(default=None, alias="to")


class ReplaySummary(BaseModel):
	id: uuid.UUID
	rule: dict
	period_start: datetime
	period_end: datetime
	state: str  # queued | done | failed
	eligible: int
	scanned: int
	matched: int
	created_at: datetime


class TeamCount(BaseModel):
	team: str
	matched: int


class ReplayOut(ReplaySummary):
	by_team: list[TeamCount]
	excerpts: list[str]


def _naive_utc(moment: datetime) -> datetime:
	return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


async def _summaries(db: AsyncSession, rows: list[Replay]) -> list[ReplaySummary]:
	"""A replay whose job gave up is reported as failed."""
	failed = set(await db.scalars(select(Job.id).where(Job.id.in_([r.job_id for r in rows]), Job.status == "failed")))
	return [
		ReplaySummary(
			id=r.id, rule=r.rule, period_start=r.period_start, period_end=r.period_end, state="failed" if r.job_id in failed else r.state,
			eligible=r.eligible, scanned=r.scanned, matched=r.matched, created_at=r.created_at,
		)
		for r in rows
	]


@router.post("", response_model=ReplaySummary, status_code=status.HTTP_202_ACCEPTED)
async def start_replay(body: ReplayIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> ReplaySummary:
	rule = body.rule
	_check(rule.kind, rule.config)
	if rule.kind == "builtin" and rule.config.get("detector") == "pii":
		raise HTTPException(
			status_code=422,
			detail={"error": "cannot_replay", "detail": "Captured text already has personal data replaced. Turn the rule on in monitor mode instead."},
		)
	end = _naive_utc(body.end) if body.end else datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=1)
	start = _naive_utc(body.start) if body.start else end - DEFAULT_PERIOD
	if start >= end:
		raise HTTPException(status_code=422, detail={"error": "invalid_period", "detail": "The period must start before it ends."})
	row = Replay(
		id=uuid.uuid4(), org_id=current_user.org_id, rule=rule.model_dump(), period_start=start, period_end=end, created_by=current_user.id,
		state="queued", eligible=0, scanned=0, matched=0, created_at=datetime.now(UTC).replace(tzinfo=None),
	)
	row.job_id = await jobs.enqueue(db, current_user.org_id, replay_service.KIND, {"replay_id": str(row.id)})
	db.add(row)
	await db.flush()
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="dlp_replay.create",
		resource_type="dlp_replay", resource_id=str(row.id), after={"rule": rule.name, "kind": rule.kind}, ip_address=get_ip(request),
	)
	[summary] = await _summaries(db, [row])
	await db.commit()
	return summary


@router.get("", response_model=list[ReplaySummary])
async def list_replays(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ReplaySummary]:
	rows = await db.scalars(select(Replay).where(Replay.org_id == current_user.org_id).order_by(Replay.created_at.desc()).limit(50))
	return await _summaries(db, list(rows.all()))


@router.get("/{replay_id}", response_model=ReplayOut)
async def read_replay(replay_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> ReplayOut:
	row = await db.scalar(select(Replay).where(Replay.id == replay_id, Replay.org_id == current_user.org_id))
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Replay not found")
	[summary] = await _summaries(db, [row])
	names = {str(t.id): t.name for t in await db.scalars(select(Team).where(Team.org_id == current_user.org_id))}
	# Excerpts are cut from the captured text each time, so they are gone when it expires.
	payloads = await db.execute(
		select(RequestPayload.messages, RequestPayload.output).where(
			RequestPayload.org_id == current_user.org_id, RequestPayload.request_id.in_([uuid.UUID(s) for s in row.samples]),
			RequestPayload.expires_at > datetime.now(UTC),
		)
	)
	excerpts = [replay_service.excerpt_of(messages, output, row.rule) for messages, output in payloads.all()]
	by_team = [
		TeamCount(team=names.get(key, "Deleted team") if key else "No team", matched=count)
		for key, count in sorted(row.by_team.items(), key=lambda item: -item[1])
	]
	return ReplayOut(**summary.model_dump(), by_team=by_team, excerpts=[e for e in excerpts if e])
