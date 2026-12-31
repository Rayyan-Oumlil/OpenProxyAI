"""Monthly budgets of the company and of each person (``budget_monthly_usd``): ``None`` is no cap, ``0`` refuses every paid call.

Spend is counted in Redis like the other budgets. That counter only knows the calls made since it was created, so once a month it
is topped up from the request log: for calls made before this budget was enforced, and for a counter Redis lost.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.request_log import RequestLog
from app.models.user import User
from app.services.spend_holds import MONTHLY_TTL_SECONDS, org_month_key, user_month_key

REFUSAL = "Company monthly budget reached."
PERSON_REFUSAL = "Your monthly budget reached."


async def monthly_budget(db: AsyncSession, redis: Any, org_id: uuid.UUID) -> Decimal | None:
	"""The company's cap to check a request against, with this month's counter brought up to date. ``None`` when there is none."""
	budget = await db.scalar(select(Organization.budget_monthly_usd).where(Organization.id == org_id))
	if budget is not None:
		await _add_logged_spend(db, redis, org_month_key(org_id), RequestLog.org_id == org_id)
	return budget


async def person_budget(db: AsyncSession, redis: Any, org_id: uuid.UUID, user_id: uuid.UUID) -> Decimal | None:
	"""The same for one person."""
	budget = await db.scalar(select(User.budget_monthly_usd).where(User.id == user_id, User.org_id == org_id))
	if budget is not None:
		await _add_logged_spend(db, redis, user_month_key(user_id), RequestLog.org_id == org_id, RequestLog.user_id == user_id)
	return budget


async def used_up(db: AsyncSession, redis: Any, org_id: uuid.UUID, user_id: uuid.UUID | None = None) -> str | None:
	"""For callers that hold nothing: why this month's spend leaves no room, or None."""
	budget = await monthly_budget(db, redis, org_id)
	if budget is not None and await _counted(redis, org_month_key(org_id)) >= budget:
		return REFUSAL
	if user_id is None:
		return None
	budget = await person_budget(db, redis, org_id, user_id)
	if budget is not None and await _counted(redis, user_month_key(user_id)) >= budget:
		return PERSON_REFUSAL
	return None


async def _counted(redis: Any, key: str) -> Decimal:
	return Decimal(str(await redis.get(key) or "0"))


async def _add_logged_spend(db: AsyncSession, redis: Any, key: str, *whose: Any) -> None:
	now = datetime.now(UTC)
	done = f"{key}:counted"
	if await redis.get(done):
		return
	month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)  # the column is UTC without a time zone
	logged = await db.scalar(select(func.coalesce(func.sum(RequestLog.cost_usd), 0)).where(*whose, RequestLog.created_at >= month_start))
	if not await redis.set(done, "1", ex=MONTHLY_TTL_SECONDS, nx=True):
		return  # another request got there first
	missing = Decimal(str(logged)) - await _counted(redis, key)
	if missing > 0:
		await redis.incrbyfloat(key, float(missing))
		await redis.expire(key, MONTHLY_TTL_SECONDS)
