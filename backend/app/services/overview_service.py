"""The home and governance screens: what the gateway decided, what protects the organization, what it costs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.request_decision import RequestDecision
from app.models.request_log import RequestLog
from app.services.policy_service import PolicyConfig, policy_store
from app.services.timeseries import TimeRange

DEFAULT_WINDOW = timedelta(days=30)

State = Literal["blocking", "masking", "log_only", "off"]


class Outcomes(BaseModel):
	passed: int = 0
	flagged: int = 0
	stopped: int = 0
	failed: int = 0
	recovered: int = 0


class Protection(BaseModel):
	key: str
	state: State
	count: int = 0  # how many words, models or kinds the rule names; 0 means none or all


class HomeOverview(BaseModel):
	outcomes: Outcomes
	total: int
	protections: list[Protection]


class GovernanceOverview(BaseModel):
	spend_usd: float
	budget_monthly_usd: float | None
	budget_share: float | None  # this calendar month's spend over the monthly budget
	active_people: int
	active_api_keys: int
	models_in_use: int
	cost_per_request_usd: float | None
	cost_per_request_change: float | None  # against the period of the same length just before; 1.0 is twice as much


def _protections(config: PolicyConfig, has_budget: bool) -> list[Protection]:
	mode = config.enforcement_mode.lower().strip()

	def rule(key: str, on: bool, count: int = 0) -> Protection:
		state: State = "off" if not on or mode == "off" else "blocking" if mode == "enforce" else "log_only"
		return Protection(key=key, state=state, count=count)

	return [
		rule("personal_data", config.pii_detection_enabled, len(config.pii_entities)),
		rule("prompt_injection", config.prompt_injection_detection_enabled),
		rule("blocked_keywords", bool(config.blocked_keywords), len(config.blocked_keywords)),
		Protection(key="answer_redaction", state="masking" if config.response_pii_redact and mode != "off" else "off"),
		rule("allowed_models", bool(config.allowed_models), len(config.allowed_models)),
		Protection(key="company_budget", state="blocking" if has_budget else "off"),
	]


async def home(db: AsyncSession, redis: Redis, org_id: uuid.UUID, window: TimeRange) -> HomeOverview:
	start, end = window.or_last(DEFAULT_WINDOW)
	rows = await db.execute(
		select(RequestDecision.outcome, func.count())
		.where(RequestDecision.org_id == org_id, RequestDecision.created_at >= start, RequestDecision.created_at < end)
		.group_by(RequestDecision.outcome)
	)
	outcomes = Outcomes(**dict(rows.all()))
	config = await policy_store.load(org_id, db, redis)
	budget = await db.scalar(select(Organization.budget_monthly_usd).where(Organization.id == org_id))
	return HomeOverview(outcomes=outcomes, total=sum(outcomes.model_dump().values()), protections=_protections(config, budget is not None))


def _in(org_id: uuid.UUID, start: datetime, end: datetime) -> tuple:
	return (RequestLog.org_id == org_id, RequestLog.created_at >= start, RequestLog.created_at < end, RequestLog.archived_at.is_(None))


async def _cost_per_request(db: AsyncSession, org_id: uuid.UUID, start: datetime, end: datetime) -> float | None:
	found = await db.scalar(select(func.avg(RequestLog.cost_usd)).where(*_in(org_id, start, end), RequestLog.status_code < 400))
	return None if found is None else float(found)


async def governance(db: AsyncSession, org_id: uuid.UUID, window: TimeRange) -> GovernanceOverview:
	start, end = window.or_last(DEFAULT_WINDOW)
	spend, people, keys, models = (
		await db.execute(
			select(
				func.coalesce(func.sum(RequestLog.cost_usd), 0), func.count(RequestLog.user_id.distinct()),
				func.count(RequestLog.api_key_id.distinct()), func.count(RequestLog.model.distinct()),
			).where(*_in(org_id, start, end))
		)
	).one()
	cost = await _cost_per_request(db, org_id, start, end)
	before = await _cost_per_request(db, org_id, start - (end - start), start)
	budget = await db.scalar(select(Organization.budget_monthly_usd).where(Organization.id == org_id))
	share = None
	if budget:
		month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
		# Archived rows still cost money, so the month's total counts them.
		this_month = await db.scalar(
			select(func.coalesce(func.sum(RequestLog.cost_usd), 0)).where(RequestLog.org_id == org_id, RequestLog.created_at >= month_start)
		)
		share = float(this_month / budget)
	return GovernanceOverview(
		spend_usd=float(spend), budget_monthly_usd=None if budget is None else float(budget), budget_share=share,
		active_people=people, active_api_keys=keys, models_in_use=models, cost_per_request_usd=cost,
		cost_per_request_change=None if cost is None or not before else round(cost / before - 1, 4),
	)
