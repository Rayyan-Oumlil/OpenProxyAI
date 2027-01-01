"""Alerts, baselines and investigation cases. Admins only."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.agent import Agent, AgentAction
from app.models.api_key import ApiKey
from app.models.detection import Case, CaseEvent, Detection
from app.models.organization import Organization
from app.models.request_decision import RequestDecision
from app.models.user import User
from app.services import agents as agent_service
from app.services import detection, sealed_export
from app.services.admin_audit_service import get_ip, log_admin_action

Severity = Literal["low", "medium", "high"]
AROUND = timedelta(hours=1)  # the timeline reaches this far on each side of the case's alerts


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can see detections")


router = APIRouter(prefix="/api/v1", tags=["Detection and response"], dependencies=[Depends(_admins_only)])


class DetectionOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	kind: str
	severity: str
	subject_type: str
	subject_id: uuid.UUID
	subject_name: str
	evidence: dict
	case_id: uuid.UUID | None
	created_at: datetime


class Detections(BaseModel):
	detections: list[DetectionOut]
	open: int
	high: int
	median_close_minutes: float | None
	per_day: list[int]
	settings: dict


class Series(BaseModel):
	metric: str
	values: list[int]


class CaseIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	title: str = Field(min_length=1, max_length=200)
	severity: Severity
	detection_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class CaseChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	state: Literal["investigating", "waiting", "closed"] | None = None
	severity: Severity | None = None
	owner_id: uuid.UUID | None = None


class Note(BaseModel):
	model_config = ConfigDict(extra="forbid")

	text: str = Field(min_length=1, max_length=1000)


class Response(BaseModel):
	model_config = ConfigDict(extra="forbid")

	action: Literal["revoke_key", "pause_agent"]
	subject_id: uuid.UUID


class CaseOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	title: str
	severity: str
	state: str
	owner_id: uuid.UUID | None
	opened_at: datetime
	closed_at: datetime | None
	alerts: int = 0


class EventOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	at: datetime
	actor: str
	text: str


class Moment(BaseModel):
	at: datetime
	what: str  # request | tool
	outcome: str
	detail: str
	request_id: uuid.UUID | None = None


class CaseDetail(CaseOut):
	detections: list[DetectionOut]
	events: list[EventOut]
	timeline: list[Moment]


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


def _days(rows, since: datetime) -> list[int]:
	counts = {day.date(): n for day, n in rows}
	return [counts.get((since + timedelta(days=i)).date(), 0) for i in range(30)]


async def _per_day(db: AsyncSession, column, *where) -> list[int]:
	since = (_now() - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
	day = func.date_trunc("day", column)
	return _days((await db.execute(select(day, func.count()).where(column >= since, *where).group_by(day))).all(), since)


async def _case(db: AsyncSession, org_id: uuid.UUID, case_id: uuid.UUID) -> Case:
	case = await db.scalar(select(Case).where(Case.id == case_id, Case.org_id == org_id))
	if case is None:
		raise HTTPException(status_code=404, detail="Case not found")
	return case


def _event(db: AsyncSession, case: Case, actor: str, text: str) -> None:
	db.add(CaseEvent(id=uuid.uuid4(), org_id=case.org_id, case_id=case.id, at=_now(), actor=actor, text=text))


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, case_id: uuid.UUID, after: dict) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action, resource_type="case",
		resource_id=str(case_id), after=after, ip_address=get_ip(request),
	)


async def _out(db: AsyncSession, case: Case) -> CaseOut:
	alerts = await db.scalar(select(func.count()).select_from(Detection).where(Detection.case_id == case.id))
	return CaseOut.model_validate(case).model_copy(update={"alerts": alerts})


@router.get("/detections", response_model=Detections)
async def list_detections(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Detections:
	org = current_user.org_id
	rows = list(await db.scalars(select(Detection).where(Detection.org_id == org).order_by(Detection.created_at.desc()).limit(100)))
	# Open: nobody has closed a case about it.
	unresolved = (
		select(Detection.severity).outerjoin(Case, Case.id == Detection.case_id)
		.where(Detection.org_id == org, or_(Case.id.is_(None), Case.state != "closed"))
	)
	severities = list(await db.scalars(unresolved))
	median = await db.scalar(
		select(func.percentile_cont(0.5).within_group(func.extract("epoch", Case.closed_at - Case.opened_at)))
		.where(Case.org_id == org, Case.closed_at >= _now() - timedelta(days=30))
	)
	return Detections(
		detections=[DetectionOut.model_validate(r) for r in rows], open=len(severities), high=severities.count("high"),
		median_close_minutes=None if median is None else round(median / 60, 1),
		per_day=await _per_day(db, Detection.created_at, Detection.org_id == org),
		settings=detection.settings_of(await db.get(Organization, org)),
	)


class DetectionSettings(BaseModel):
	model_config = ConfigDict(extra="forbid")

	sensitivity: Literal["low", "medium", "high"]
	weekly_report: bool


@router.put("/detections/settings", response_model=DetectionSettings)
async def save_settings(body: DetectionSettings, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> DetectionSettings:
	org = await db.get(Organization, current_user.org_id)
	org.settings = {**(org.settings or {}), "detection": body.model_dump()}
	await log_admin_action(
		db, org_id=org.id, actor_id=current_user.id, actor_email=current_user.email, action="detection.settings", resource_type="organization",
		resource_id=str(org.id), after=body.model_dump(), ip_address=get_ip(request),
	)
	await db.commit()
	return body


@router.get("/detections/baselines", response_model=list[Series])
async def baselines(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[Series]:
	decided = RequestDecision.org_id == current_user.org_id
	return [
		Series(metric="requests", values=await _per_day(db, RequestDecision.created_at, decided)),
		Series(metric="stopped", values=await _per_day(db, RequestDecision.created_at, decided, RequestDecision.outcome == "stopped")),
		Series(metric="tool_calls", values=await _per_day(db, AgentAction.created_at, AgentAction.org_id == current_user.org_id)),
	]


@router.post("/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
async def open_case(body: CaseIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> CaseOut:
	org = current_user.org_id
	wanted = set(body.detection_ids)
	found = list(await db.scalars(select(Detection.id).where(Detection.org_id == org, Detection.id.in_(wanted))))
	if len(found) != len(wanted):
		raise HTTPException(status_code=404, detail="Detection not found")
	case = Case(id=uuid.uuid4(), org_id=org, title=body.title, severity=body.severity, state="investigating", owner_id=current_user.id, opened_at=_now())
	db.add(case)
	await db.flush()
	await db.execute(update(Detection).where(Detection.org_id == org, Detection.id.in_(wanted)).values(case_id=case.id))
	_event(db, case, current_user.email, "Case opened")
	await _audit(db, request, current_user, "case.create", case.id, {"title": case.title, "alerts": len(wanted)})
	await db.flush()
	out = await _out(db, case)
	await db.commit()
	return out


@router.get("/cases", response_model=list[CaseOut])
async def list_cases(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[CaseOut]:
	rows = await db.scalars(select(Case).where(Case.org_id == current_user.org_id).order_by(Case.opened_at.desc()).limit(200))
	return [await _out(db, case) for case in rows.all()]


async def _timeline(db: AsyncSession, org_id: uuid.UUID, found: list[Detection]) -> list[Moment]:
	"""What the case's subjects did around the time of its alerts: codes and names, never request text."""
	if not found:
		return []
	start = min(d.created_at for d in found) - AROUND
	end = max(d.created_at for d in found) + AROUND
	keys = {d.subject_id for d in found if d.subject_type == "api_key"}
	agents = {d.subject_id for d in found if d.subject_type == "agent"}
	decisions = await db.scalars(
		select(RequestDecision)
		.where(RequestDecision.org_id == org_id, RequestDecision.api_key_id.in_(keys), RequestDecision.created_at.between(start, end))
		.order_by(RequestDecision.created_at).limit(500)
	)
	moments = [
		Moment(at=d.created_at, what="request", outcome=d.outcome, detail=d.reason_code or d.stage, request_id=d.request_id) for d in decisions
	]
	actions = await db.scalars(
		select(AgentAction)
		.where(AgentAction.org_id == org_id, AgentAction.agent_id.in_(agents), AgentAction.created_at.between(start, end))
		.order_by(AgentAction.created_at).limit(500)
	)
	moments += [Moment(at=a.created_at, what="tool", outcome=a.outcome, detail=a.tool) for a in actions]
	return sorted(moments, key=lambda m: m.at)


@router.get("/cases/{case_id}", response_model=CaseDetail)
async def read_case(case_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> CaseDetail:
	case = await _case(db, current_user.org_id, case_id)
	found = list(await db.scalars(select(Detection).where(Detection.case_id == case.id).order_by(Detection.created_at)))
	events = await db.scalars(select(CaseEvent).where(CaseEvent.case_id == case.id).order_by(CaseEvent.at))
	return CaseDetail(
		**(await _out(db, case)).model_dump(), detections=[DetectionOut.model_validate(d) for d in found],
		events=[EventOut.model_validate(e) for e in events], timeline=await _timeline(db, current_user.org_id, found),
	)


class Checked(BaseModel):
	intact: bool
	first_changed_record: int | None


@router.get("/cases/{case_id}/export")
async def export_case(case_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> dict:
	"""The case, its alerts, what was done and the replay, sealed so that a later edit shows."""
	found = await read_case(case_id, current_user, db)
	whole = found.model_dump(mode="json")
	records = [{"type": "case", "exported_at": _now().isoformat(), "exported_by": current_user.email}
		| {k: v for k, v in whole.items() if k not in ("detections", "events", "timeline")}]
	for kind, key in (("alert", "detections"), ("event", "events"), ("moment", "timeline")):
		records += [{"type": kind} | item for item in whole[key]]
	await _audit(db, request, current_user, "case.export", case_id, {"records": len(records)})
	await db.commit()
	return sealed_export.seal(records)


@router.post("/cases/verify", response_model=Checked)
async def verify_export(document: dict, current_user: CurrentUser) -> Checked:
	intact, first = sealed_export.check(document)
	return Checked(intact=intact, first_changed_record=first)


@router.patch("/cases/{case_id}", response_model=CaseOut)
async def change_case(case_id: uuid.UUID, body: CaseChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> CaseOut:
	case = await _case(db, current_user.org_id, case_id)
	changes = body.model_dump(exclude_none=True)
	if body.owner_id and not await db.scalar(select(User.id).where(User.id == body.owner_id, User.org_id == current_user.org_id)):
		raise HTTPException(status_code=404, detail="User not found")
	for name, value in changes.items():
		setattr(case, name, value)
	if body.state:
		case.closed_at = _now() if body.state == "closed" else None
		_event(db, case, current_user.email, f"State set to {body.state}")
	await _audit(db, request, current_user, "case.update", case.id, body.model_dump(exclude_none=True, mode="json"))
	await db.flush()
	out = await _out(db, case)
	await db.commit()
	return out


@router.post("/cases/{case_id}/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def add_note(case_id: uuid.UUID, body: Note, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> EventOut:
	case = await _case(db, current_user.org_id, case_id)
	event = CaseEvent(id=uuid.uuid4(), org_id=case.org_id, case_id=case.id, at=_now(), actor=current_user.email, text=body.text)
	db.add(event)
	await _audit(db, request, current_user, "case.note", case.id, {})
	out = EventOut.model_validate(event)
	await db.commit()
	return out


@router.post("/cases/{case_id}/respond", response_model=CaseOut)
async def respond(case_id: uuid.UUID, body: Response, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> CaseOut:
	"""Act on a subject of this case, and only on one: the case is the record of why."""
	case = await _case(db, current_user.org_id, case_id)
	kind = "api_key" if body.action == "revoke_key" else "agent"
	named = await db.scalar(
		select(Detection.id).where(Detection.case_id == case.id, Detection.subject_type == kind, Detection.subject_id == body.subject_id).limit(1)
	)
	if named is None:
		raise HTTPException(status_code=409, detail={"error": "not_in_case", "detail": "That is not a subject of this case."})
	if body.action == "revoke_key":
		key = await db.scalar(select(ApiKey).where(ApiKey.id == body.subject_id, ApiKey.org_id == current_user.org_id))
		if key is None:
			raise HTTPException(status_code=404, detail="API key not found")
		key.is_active = False
		done = "Key revoked"
	else:
		agent = await db.scalar(select(Agent).where(Agent.id == body.subject_id, Agent.org_id == current_user.org_id))
		if agent is None:
			raise HTTPException(status_code=404, detail="Agent not found")
		await agent_service.set_paused(db, agent, True)
		done = "Agent paused"
	_event(db, case, current_user.email, done)
	await _audit(db, request, current_user, f"case.{body.action}", case.id, {"subject_id": str(body.subject_id)})
	await db.flush()
	out = await _out(db, case)
	await db.commit()
	return out
