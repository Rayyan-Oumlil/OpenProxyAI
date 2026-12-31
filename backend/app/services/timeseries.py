"""One reading of ``from`` and ``to``, and one way to turn rows into a chart.

Timestamps in these tables are naive UTC, so everything here is too.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

MAX_BUCKETS = 2200  # 90 days by the hour

_STEPS = {"hour": timedelta(hours=1), "day": timedelta(days=1)}
_AGGREGATES = {"count": lambda column: func.count(), "sum": func.sum, "avg": func.avg, "max": func.max}


class Point(BaseModel):
	at: datetime
	value: float


@dataclass(frozen=True)
class TimeRange:
	start: datetime | None  # included
	end: datetime | None  # not included

	def or_last(self, length: timedelta, now: datetime | None = None) -> tuple[datetime, datetime]:
		"""Both ends, for a chart: a missing end is now, a missing start is ``length`` before the end."""
		end = self.end or now or datetime.now(UTC).replace(tzinfo=None)
		return self.start or end - length, end


def _bad_range(detail: str) -> HTTPException:
	return HTTPException(status_code=400, detail={"error": "invalid_time_range", "detail": detail})


def _parse(value: str | None, *, is_end: bool) -> datetime | None:
	if value is None:
		return None
	try:
		if len(value) == 10:  # a bare date means the whole day, so as an end it is the next midnight
			day = datetime.combine(date.fromisoformat(value), datetime.min.time())
			return day + timedelta(days=1) if is_end else day
		moment = datetime.fromisoformat(value)
	except (ValueError, OverflowError) as exc:
		raise _bad_range("from and to take an ISO date or date and time") from exc
	return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def parse_range(start: str | None, end: str | None) -> TimeRange:
	found = TimeRange(_parse(start, is_end=False), _parse(end, is_end=True))
	if found.start is not None and found.end is not None and found.start >= found.end:
		raise _bad_range("from must be before to")
	return found


def _floor(moment: datetime, bucket: str) -> datetime:
	moment = moment.replace(minute=0, second=0, microsecond=0)
	return moment if bucket == "hour" else moment.replace(hour=0)


async def bucketed(
	db: AsyncSession, model: Any, org_id: uuid.UUID, column: Any, agg: Literal["count", "sum", "avg", "max"],
	bucket: Literal["hour", "day"], start: datetime, end: datetime, where: Sequence[Any] = (),
) -> list[Point]:
	"""``agg`` of ``column`` per hour or day over ``model.created_at``, with zero for a bucket that has no row."""
	step, first = _STEPS[bucket], _floor(start, bucket)
	count = -((first - end) // step)  # rounded up
	if count > MAX_BUCKETS:
		raise _bad_range(f"the range holds more than {MAX_BUCKETS} points: shorten it or group by day")
	# The unit is written into the SQL so that SELECT and GROUP BY are the same expression to Postgres.
	slot = func.date_trunc(literal_column(f"'{bucket}'"), model.created_at)
	rows = await db.execute(
		select(slot, _AGGREGATES[agg](column))
		.where(model.org_id == org_id, model.created_at >= start, model.created_at < end, *where)
		.group_by(slot)
	)
	found = {at: float(value or 0) for at, value in rows.all()}
	return [Point(at=at, value=found.get(at, 0.0)) for at in (first + step * i for i in range(max(count, 0)))]
