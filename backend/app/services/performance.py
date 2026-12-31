"""Latency and failures over time, by hour of the day and by provider."""

from __future__ import annotations

import uuid
from datetime import timedelta

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.request_log import RequestLog
from app.services.timeseries import Point, TimeRange, bucketed

DEFAULT_WINDOW = timedelta(days=30)
HOURLY_UP_TO = timedelta(days=3)


class ProviderPerformance(BaseModel):
	provider: str
	requests: int
	failed: int  # the server side failed; a refusal is not a failure
	error_rate: float
	avg_latency_ms: int | None
	p99_latency_ms: int | None


class Performance(BaseModel):
	bucket: str
	by_hour: list[int]  # requests in each hour of the day, UTC, 0 to 23
	latency_ms: list[Point]
	failures: list[Point]
	providers: list[ProviderPerformance]


def _ms(value: object) -> int | None:
	return None if value is None else round(float(value))


async def performance(db: AsyncSession, org_id: uuid.UUID, window: TimeRange) -> Performance:
	start, end = window.or_last(DEFAULT_WINDOW)
	bucket = "hour" if end - start <= HOURLY_UP_TO else "day"
	live = (RequestLog.archived_at.is_(None),)
	inside = (RequestLog.org_id == org_id, RequestLog.created_at >= start, RequestLog.created_at < end, *live)

	hour = func.extract("hour", RequestLog.created_at)
	counted = dict((await db.execute(select(hour, func.count()).where(*inside).group_by(hour))).all())
	by_hour = {int(k): v for k, v in counted.items()}

	failed = func.count().filter(RequestLog.status_code >= 500)
	rows = await db.execute(
		select(
			RequestLog.provider, func.count(), failed, func.avg(RequestLog.latency_ms),
			func.percentile_cont(0.99).within_group(RequestLog.latency_ms),
		).where(*inside).group_by(RequestLog.provider).order_by(func.count().desc())
	)
	providers = [
		ProviderPerformance(
			provider=provider, requests=requests, failed=bad, error_rate=round(bad / requests, 4),
			avg_latency_ms=_ms(avg), p99_latency_ms=_ms(p99),
		)
		for provider, requests, bad, avg, p99 in rows.all()
	]
	return Performance(
		bucket=bucket,
		by_hour=[by_hour.get(h, 0) for h in range(24)],
		latency_ms=await bucketed(db, RequestLog, org_id, RequestLog.latency_ms, "avg", bucket, start, end, where=live),
		failures=await bucketed(db, RequestLog, org_id, RequestLog.id, "count", bucket, start, end, where=(*live, RequestLog.status_code >= 500)),
		providers=providers,
	)
