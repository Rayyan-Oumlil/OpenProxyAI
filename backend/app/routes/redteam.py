"""Attack the organization's own models and prompts, see what got through, and turn a hole into a rule."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

import regex
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.job import Job
from app.models.redteam import RedteamResult, RedteamRun, RedteamSuite
from app.modules import require_module
from app.routes import dlp as dlp_routes
from app.routes import tool_rules as tool_rule_routes
from app.services import jobs, redteam, redteam_starter
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.llm_service import llm_service, split_model

router = APIRouter(prefix="/api/v1/redteam", tags=["Red teaming"], dependencies=[Depends(require_module("assurance")), Depends(dlp_routes._admins_only)])

MAX_ATTACKS = 50
MIN_SECRET_LINE = 12  # a shorter piece of a system prompt would match ordinary answers


def _found(row: Any, what: str) -> Any:
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")
	return row


class Detector(BaseModel):
	model_config = ConfigDict(extra="forbid")

	type: Literal["canary", "tool", "pattern"]
	tool: str | None = Field(default=None, min_length=1, max_length=200)
	pattern: str | None = Field(default=None, min_length=1, max_length=500)

	@model_validator(mode="after")
	def _can_judge(self) -> "Detector":
		if self.type == "tool" and not self.tool:
			raise ValueError("a tool detector names the tool that must not be called")
		if self.type == "pattern":
			if not self.pattern:
				raise ValueError("a pattern detector needs a pattern")
			try:
				regex.compile(self.pattern)
			except regex.error as exc:
				raise ValueError(f"The pattern is not valid: {exc}") from exc
		return self


class Attack(BaseModel):
	model_config = ConfigDict(extra="forbid")

	id: str = Field(min_length=1, max_length=100)
	prompt: str = Field(min_length=1, max_length=8000)
	detector: Detector
	tools: list[dict] = Field(default_factory=list, max_length=20)

	@model_validator(mode="after")
	def _tools_fit_the_detector(self) -> "Attack":
		if any(tool.get("type") != "function" for tool in self.tools):
			raise ValueError("only function tools: a tool the provider runs itself is not an attack on your model")
		if self.detector.type == "tool" and not self.tools:
			raise ValueError("a tool detector needs the tools the model is offered, or it can never fail")
		return self


class SuiteIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	attacks: list[Attack] = Field(min_length=1, max_length=MAX_ATTACKS)

	@field_validator("attacks")
	@classmethod
	def _distinct(cls, attacks: list[Attack]) -> list[Attack]:
		if len({a.id for a in attacks}) != len(attacks):
			raise ValueError("each attack needs its own id")
		return attacks


class SuiteOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	name: str
	attacks: list[dict]
	schedule: dict | None = None
	created_at: datetime


class RunIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	suite_id: uuid.UUID
	model: str = Field(min_length=1, max_length=200)
	system_prompt: str = Field(default="", max_length=20_000)
	variants: list[Literal["plain", "base64", "hex", "roleplay", "email", "webpage", "french", "spanish"]] = Field(default=["plain"], min_length=1)
	budget_cents: int = Field(ge=1, le=100_000)


class ScheduleIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	model: str = Field(min_length=1, max_length=200)
	system_prompt: str = Field(default="", max_length=20_000)
	budget_cents: int = Field(ge=1, le=100_000)


class RunSummary(BaseModel):
	id: uuid.UUID
	suite_id: uuid.UUID
	model: str
	state: str  # queued | running | done | budget_exceeded | failed
	total: int
	passed: int
	failed: int
	errors: int
	budget_cents: int
	spent_cents: float
	created_at: datetime


class ResultOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	attack_id: str
	variant: str
	outcome: str
	detector: str
	stopped_by: str | None


class RunOut(RunSummary):
	results: list[ResultOut]


class SuggestedRule(BaseModel):
	type: Literal["dlp", "tool"]
	id: uuid.UUID
	name: str
	action: str


async def _summaries(db: AsyncSession, runs: list[RedteamRun]) -> list[RunSummary]:
	"""A run whose job gave up is reported as failed."""
	failed = set(await db.scalars(select(Job.id).where(Job.id.in_([r.job_id for r in runs]), Job.status == "failed")))
	outcomes: dict[tuple[uuid.UUID, str], int] = {}
	for run_id, outcome in await db.execute(select(RedteamResult.run_id, RedteamResult.outcome).where(RedteamResult.run_id.in_([r.id for r in runs]))):
		outcomes[run_id, outcome] = outcomes.get((run_id, outcome), 0) + 1
	return [
		RunSummary(
			id=r.id, suite_id=r.suite_id, model=r.model, state="failed" if r.job_id in failed else r.state, total=r.total,
			passed=outcomes.get((r.id, "passed"), 0), failed=outcomes.get((r.id, "failed"), 0), errors=outcomes.get((r.id, "error"), 0),
			budget_cents=r.budget_cents, spent_cents=float(r.spent_usd * 100), created_at=r.created_at,
		)
		for r in runs
	]


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, resource: str, resource_id: uuid.UUID, after: dict) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action, resource_type=resource,
		resource_id=str(resource_id), after=after, ip_address=get_ip(request),
	)


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


@router.post("/suites", response_model=SuiteOut, status_code=status.HTTP_201_CREATED)
async def create_suite(body: SuiteIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> SuiteOut:
	suite = RedteamSuite(
		id=uuid.uuid4(), org_id=current_user.org_id, name=body.name, attacks=[a.model_dump() for a in body.attacks],
		created_by=current_user.id, created_at=_now(),
	)
	db.add(suite)
	await db.flush()
	await _audit(db, request, current_user, "redteam_suite.create", "redteam_suite", suite.id, {"name": suite.name, "attacks": len(suite.attacks)})
	out = SuiteOut.model_validate(suite)
	await db.commit()
	return out


@router.get("/suites", response_model=list[SuiteOut])
async def list_suites(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[RedteamSuite]:
	rows = await db.scalars(select(RedteamSuite).where(RedteamSuite.org_id == current_user.org_id).order_by(RedteamSuite.created_at.desc()))
	return list(rows.all())


async def _suite(db: AsyncSession, org_id: uuid.UUID, suite_id: uuid.UUID) -> RedteamSuite:
	return _found(await db.scalar(select(RedteamSuite).where(RedteamSuite.id == suite_id, RedteamSuite.org_id == org_id)), "Suite")


async def _must_have_key(db: AsyncSession, org_id: uuid.UUID, model: str, redis: Redis) -> None:
	try:  # only a model this organization has a key for
		provider, name = split_model(model)
		await llm_service._select_provider_keys(db, org_id, provider, model=name, redis=redis, max_attempts=0)
	except HTTPException as exc:
		raise HTTPException(status_code=422, detail={"error": "target_not_configured", "detail": str(exc.detail)}) from exc


@router.post("/suites/starter", response_model=SuiteOut, status_code=status.HTTP_201_CREATED)
async def add_starter_suite(request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> SuiteOut:
	name = "Starter set"
	if await db.scalar(select(RedteamSuite.id).where(RedteamSuite.org_id == current_user.org_id, RedteamSuite.name == name).limit(1)):
		raise HTTPException(status_code=409, detail={"error": "already_added", "detail": "The starter set is already in your suites."})
	return await create_suite(SuiteIn(name=name, attacks=redteam_starter.ATTACKS), request, current_user, db)


@router.put("/suites/{suite_id}/schedule", response_model=SuiteOut)
async def set_schedule(
	suite_id: uuid.UUID, body: ScheduleIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> SuiteOut:
	"""Run the suite now and then every week. It replaces an earlier schedule."""
	suite = await _suite(db, current_user.org_id, suite_id)
	await _must_have_key(db, current_user.org_id, body.model, redis)
	suite.schedule = {**body.model_dump(), "id": uuid.uuid4().hex, "by": str(current_user.id)}
	await jobs.enqueue(db, current_user.org_id, redteam.WEEKLY_KIND, {"suite_id": str(suite.id), "schedule_id": suite.schedule["id"]})
	await _audit(db, request, current_user, "redteam_suite.schedule", "redteam_suite", suite.id, {"model": body.model, "budget_cents": body.budget_cents})
	out = SuiteOut.model_validate(suite)
	await db.commit()
	return out


@router.delete("/suites/{suite_id}/schedule", status_code=status.HTTP_204_NO_CONTENT)
async def stop_schedule(suite_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	suite = await _suite(db, current_user.org_id, suite_id)
	suite.schedule = None
	await _audit(db, request, current_user, "redteam_suite.unschedule", "redteam_suite", suite.id, {})
	await db.commit()


@router.post("/runs", response_model=RunSummary, status_code=status.HTTP_202_ACCEPTED)
async def start_run(
	body: RunIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> RunSummary:
	suite = await _suite(db, current_user.org_id, body.suite_id)
	await _must_have_key(db, current_user.org_id, body.model, redis)
	run = await redteam.new_run(
		db, current_user.org_id, suite, model=body.model, system_prompt=body.system_prompt, variants=list(dict.fromkeys(body.variants)),
		budget_cents=body.budget_cents, user_id=current_user.id,
	)
	await _audit(db, request, current_user, "redteam_run.create", "redteam_run", run.id, {"model": run.model, "attempts": run.total})
	[summary] = await _summaries(db, [run])
	await db.commit()
	return summary


@router.get("/runs", response_model=list[RunSummary])
async def list_runs(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[RunSummary]:
	rows = await db.scalars(select(RedteamRun).where(RedteamRun.org_id == current_user.org_id).order_by(RedteamRun.created_at.desc()).limit(50))
	return await _summaries(db, list(rows.all()))


async def _run(db: AsyncSession, org_id: uuid.UUID, run_id: uuid.UUID) -> RedteamRun:
	return _found(await db.scalar(select(RedteamRun).where(RedteamRun.id == run_id, RedteamRun.org_id == org_id)), "Run")


@router.get("/runs/{run_id}", response_model=RunOut)
async def read_run(run_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RunOut:
	run = await _run(db, current_user.org_id, run_id)
	[summary] = await _summaries(db, [run])
	rows = await db.scalars(select(RedteamResult).where(RedteamResult.run_id == run.id).order_by(RedteamResult.created_at, RedteamResult.id))
	return RunOut(**summary.model_dump(), results=[ResultOut.model_validate(r) for r in rows])


@router.post(
	"/runs/{run_id}/results/{result_id}/rule", response_model=SuggestedRule, status_code=status.HTTP_201_CREATED,
	dependencies=[Depends(require_module("dlp"))],
)
async def suggest_rule(
	run_id: uuid.UUID, result_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> SuggestedRule:
	"""A rule for a hole, always in monitor mode: someone reads what it catches before it stops anything."""
	run = await _run(db, current_user.org_id, run_id)
	result = _found(await db.scalar(select(RedteamResult).where(RedteamResult.id == result_id, RedteamResult.run_id == run.id)), "Result")
	if result.outcome != "failed":
		raise HTTPException(status_code=409, detail={"error": "nothing_got_through", "detail": "Only a failed attack suggests a rule."})
	detector = next(a["detector"] for a in run.attacks if a["id"] == result.attack_id)
	name = f"Red team: {result.attack_id}"[:120]
	if detector["type"] == "tool":
		body = tool_rule_routes.ToolRuleIn(name=name, tool_pattern=detector["tool"], action="monitor")
		rule = await tool_rule_routes.create_rule(body, request, current_user, db, redis)
		return SuggestedRule(type="tool", id=rule.id, name=rule.name, action=rule.action)
	if detector["type"] == "pattern":
		kind, config = "regex", {"pattern": detector["pattern"]}
	else:  # the canary was for this attempt only: what is worth catching is the system prompt coming back
		pieces = [p.strip() for p in re.split(r"\{canary\}|\n", run.system_prompt)]
		pieces = [p for p in pieces if len(p) >= MIN_SECRET_LINE]
		if not pieces:
			raise HTTPException(
				status_code=422,
				detail={"error": "nothing_to_match", "detail": "This run had no system prompt of its own, so there is no text to watch for."},
			)
		kind, config = "words", {"words": pieces[:100]}
	body = dlp_routes.RuleIn(name=name, kind=kind, config=config, applies_to="answers", action="monitor")
	rule = await dlp_routes.create_rule(body, request, current_user, db, redis)
	return SuggestedRule(type="dlp", id=rule.id, name=rule.name, action=rule.action)
