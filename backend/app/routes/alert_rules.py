"""The alert rules screen."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.alert_rule import AlertFiring, AlertRule
from app.modules import require_module
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/alert-rules", tags=["Alert rules"], dependencies=[Depends(require_module("observability"))])


class Filter(BaseModel):
	model_config = ConfigDict(extra="forbid")

	provider: str | None = Field(default=None, max_length=50)
	model: str | None = Field(default=None, max_length=200)


class RuleIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	metric: Literal["error_rate", "p95_ms", "spend", "blocked_count", "request_count"]
	comparison: Literal["above", "below", "times_previous"] = "above"
	threshold: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
	window_minutes: int = Field(ge=1, le=1440)
	weekdays_only: bool = False
	filter: Filter = Field(default_factory=Filter)


class RuleChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	enabled: bool


class RuleOut(BaseModel):
	id: uuid.UUID
	name: str
	metric: str
	comparison: str
	threshold: float
	window_minutes: int
	weekdays_only: bool
	filter: dict[str, str]
	enabled: bool
	state: Literal["firing", "quiet", "new"]
	firing_since: datetime | None


class Rules(BaseModel):
	headline: str
	rules: list[RuleOut]


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


def _out(rule: AlertRule, since: datetime | None) -> RuleOut:
	state = "firing" if since else "new" if rule.last_checked_at is None else "quiet"
	return RuleOut(
		id=rule.id, name=rule.name, metric=rule.metric, comparison=rule.comparison, threshold=float(rule.threshold),
		window_minutes=rule.window_minutes, weekdays_only=rule.weekdays_only, filter=rule.filter, enabled=rule.enabled,
		state=state, firing_since=since,
	)


def _headline(rules: list[RuleOut]) -> str:
	firing = [r.name for r in rules if r.state == "firing"]
	if not firing:
		return "No alert is firing."
	return f"{len(firing)} alert{' is' if len(firing) == 1 else 's are'} firing: {', '.join(firing)}."


async def _since(db: AsyncSession, org_id: uuid.UUID) -> dict[uuid.UUID, datetime]:
	rows = await db.execute(select(AlertFiring.rule_id, AlertFiring.started_at).where(AlertFiring.org_id == org_id, AlertFiring.ended_at.is_(None)))
	return dict(rows.all())


async def _mine(db: AsyncSession, org_id: uuid.UUID, rule_id: uuid.UUID) -> AlertRule:
	rule = await db.scalar(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.org_id == org_id))
	if rule is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert rule not found")
	return rule


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, rule: AlertRule) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="alert_rule", resource_id=str(rule.id), after={"name": rule.name, "enabled": rule.enabled}, ip_address=get_ip(request),
	)


@router.get("", response_model=Rules)
async def list_rules(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Rules:
	_admins_only(current_user)
	since = await _since(db, current_user.org_id)
	rows = await db.scalars(select(AlertRule).where(AlertRule.org_id == current_user.org_id).order_by(AlertRule.created_at))
	rules = [_out(rule, since.get(rule.id)) for rule in rows]
	return Rules(headline=_headline(rules), rules=rules)


@router.post("", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
async def create_rule(body: RuleIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RuleOut:
	_admins_only(current_user)
	rule = AlertRule(
		id=uuid.uuid4(), org_id=current_user.org_id, **body.model_dump(exclude={"filter"}), filter=body.filter.model_dump(exclude_none=True), enabled=True,
	)
	db.add(rule)
	await _audit(db, request, current_user, "alert_rule.created", rule)
	out = _out(rule, None)
	await db.commit()
	return out


@router.patch("/{rule_id}", response_model=RuleOut)
async def change_rule(rule_id: uuid.UUID, body: RuleChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RuleOut:
	_admins_only(current_user)
	rule = await _mine(db, current_user.org_id, rule_id)
	rule.enabled = body.enabled
	if not body.enabled:  # a rule that is off is not firing
		firing = await db.scalar(select(AlertFiring).where(AlertFiring.rule_id == rule.id, AlertFiring.ended_at.is_(None)))
		if firing is not None:
			firing.ended_at = datetime.utcnow()
	await _audit(db, request, current_user, "alert_rule.updated", rule)
	out = _out(rule, (await _since(db, current_user.org_id)).get(rule.id) if body.enabled else None)
	await db.commit()
	return out


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(rule_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	_admins_only(current_user)
	rule = await _mine(db, current_user.org_id, rule_id)
	await _audit(db, request, current_user, "alert_rule.deleted", rule)
	await db.delete(rule)
	await db.commit()
