"""What each key or team did over the last 30 days, from the request log."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.request_log import RequestLog

WINDOW = timedelta(days=30)


class Usage(BaseModel):
	requests_30d: int = 0
	spend_30d: float = 0.0
	p99_ms_30d: int | None = None  # None: nothing to measure
	error_rate_30d: float | None = None  # share of requests that failed on the server side; a refusal is not a failure


async def usage_by(db: AsyncSession, org_id: uuid.UUID, key: Any) -> dict[str, Usage]:
	"""``str(key) -> Usage`` over ``org_id``'s log rows. A key with no row is not in the result."""
	since = datetime.now(UTC).replace(tzinfo=None) - WINDOW
	rows = await db.execute(
		select(
			key, func.count(), func.sum(RequestLog.cost_usd),
			func.percentile_cont(0.99).within_group(RequestLog.latency_ms),
			func.count().filter(RequestLog.status_code >= 500),
		)
		.where(RequestLog.org_id == org_id, RequestLog.created_at >= since, RequestLog.archived_at.is_(None), key.is_not(None))
		.group_by(key)
	)
	return {
		str(found): Usage(
			requests_30d=count, spend_30d=float(spend or 0),
			p99_ms_30d=None if p99 is None else round(p99), error_rate_30d=round(failed / count, 4),
		)
		for found, count, spend, p99, failed in rows.all()
	}
