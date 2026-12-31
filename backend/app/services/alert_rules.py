"""Check each alert rule against the request log. A rule that starts holding opens a firing and tells the organization once."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.models.alert_rule import AlertFiring, AlertRule
from app.models.organization import Organization
from app.models.request_log import RequestLog
from app.services import notify
from app.services.policy_service import POLICY_BLOCK_STATUS

logger = logging.getLogger(__name__)


def _expression(metric: str):
	if metric == "error_rate":  # the server side failed; a refusal is not a failure
		return func.count().filter(RequestLog.status_code >= 500) * 1.0 / func.nullif(func.count(), 0)
	if metric == "p95_ms":
		return func.percentile_cont(0.95).within_group(RequestLog.latency_ms)
	if metric == "spend":
		return func.coalesce(func.sum(RequestLog.cost_usd), 0)
	if metric == "blocked_count":
		return func.count().filter(RequestLog.status_code == POLICY_BLOCK_STATUS)
	return func.count()  # request_count


async def measure(db: AsyncSession, rule: AlertRule, start: datetime, end: datetime) -> Decimal | None:
	"""None when there is nothing to measure: no error rate or latency without requests."""
	where = [RequestLog.org_id == rule.org_id, RequestLog.created_at >= start, RequestLog.created_at < end]
	for column in ("provider", "model"):
		if rule.filter.get(column):
			where.append(getattr(RequestLog, column) == rule.filter[column])
	found = await db.scalar(select(_expression(rule.metric)).select_from(RequestLog).where(*where))
	return None if found is None else Decimal(str(found))


async def _holds(db: AsyncSession, rule: AlertRule, now: datetime) -> tuple[bool, Decimal]:
	if rule.weekdays_only and now.weekday() >= 5:
		return False, Decimal("0")
	window = timedelta(minutes=rule.window_minutes)
	value = await measure(db, rule, now - window, now)
	if value is None:
		return False, Decimal("0")
	if rule.comparison == "below":
		return value < rule.threshold, value
	if rule.comparison == "times_previous":
		before = await measure(db, rule, now - 2 * window, now - window)
		return bool(before) and value >= before * rule.threshold, value
	return value > rule.threshold, value


async def check(org_id: uuid.UUID, now: datetime) -> None:
	"""``now`` is naive UTC, like the request log."""
	async with database.org_scoped_session(org_id) as db:
		rules = (await db.scalars(select(AlertRule).where(AlertRule.org_id == org_id, AlertRule.enabled.is_(True)))).all()
		for rule in rules:
			holds, value = await _holds(db, rule, now)
			open_firing = await db.scalar(select(AlertFiring).where(AlertFiring.rule_id == rule.id, AlertFiring.ended_at.is_(None)))
			rule.last_checked_at = now
			if holds and open_firing is None:
				firing = AlertFiring(id=uuid.uuid4(), org_id=org_id, rule_id=rule.id, started_at=now, value=value)
				db.add(firing)
				await notify.notify(
					db, org_id, "alert.firing",
					{"title": rule.name, "text": f"The alert \"{rule.name}\" is firing.", "metric": rule.metric, "value": float(value)},
					f"alert:{firing.id}",
				)
			elif not holds and open_firing is not None:
				open_firing.ended_at = now
		await db.commit()


async def run_alert_rules() -> None:
	"""One pass over every organization, read one at a time because the table is behind row-level security."""
	now = datetime.now(UTC).replace(tzinfo=None)
	async with database.AsyncSessionLocal() as db:
		org_ids = list((await db.scalars(select(Organization.id).where(Organization.is_active.is_(True)))).all())
	for org_id in org_ids:
		try:
			await check(org_id, now)
		except Exception:
			logger.exception("could not check the alert rules of organization %s", org_id)
