"""Time buckets and cursor pages against real Postgres."""

import uuid
from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from app.models.request_log import RequestLog
from app.schemas.paging import paginate
from app.services.timeseries import bucketed
from tests.e2e.conftest import _run


def _log(org_id: uuid.UUID, at: datetime, latency_ms: int = 100) -> None:
	async def insert(session):
		await session.execute(
			text(
				"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, latency_ms, created_at) "
				"SELECT gen_random_uuid(), :org, id, 'm', 'openai', 200, :latency, :at FROM users WHERE org_id = :org LIMIT 1"
			),
			{"org": org_id, "latency": latency_ms, "at": at},
		)
		await session.commit()

	_run(insert)


def _series(org_id, agg, bucket, start, end, column=RequestLog.latency_ms) -> list[tuple[datetime, float]]:
	points = _run(lambda session: bucketed(session, RequestLog, org_id, column, agg, bucket, start, end))
	return [(point.at, point.value) for point in points]


def test_empty_hours_are_zero_and_another_org_is_not_counted(make_tenant):
	tenant, other = make_tenant(), make_tenant()
	_log(tenant.org_id, datetime(2026, 3, 1, 10, 15))
	_log(tenant.org_id, datetime(2026, 3, 1, 10, 45), latency_ms=300)
	_log(tenant.org_id, datetime(2026, 3, 1, 12, 0))
	_log(other.org_id, datetime(2026, 3, 1, 11, 0))

	start, end = datetime(2026, 3, 1, 10), datetime(2026, 3, 1, 13)

	assert _series(tenant.org_id, "count", "hour", start, end) == [(datetime(2026, 3, 1, 10), 2), (datetime(2026, 3, 1, 11), 0), (datetime(2026, 3, 1, 12), 1)]
	assert [value for _, value in _series(tenant.org_id, "avg", "hour", start, end)] == [200, 0, 100]


def test_days_count_only_what_is_inside_the_range(make_tenant):
	tenant = make_tenant()
	_log(tenant.org_id, datetime(2026, 3, 1, 8))  # before the start, in the first bucket's day
	_log(tenant.org_id, datetime(2026, 3, 1, 20))
	_log(tenant.org_id, datetime(2026, 3, 3, 0))  # the end is not included

	found = _series(tenant.org_id, "sum", "day", datetime(2026, 3, 1, 12), datetime(2026, 3, 3))

	assert found == [(datetime(2026, 3, 1), 100), (datetime(2026, 3, 2), 0)]


def test_a_range_with_too_many_buckets_is_refused(make_tenant):
	with pytest.raises(HTTPException) as raised:
		_series(make_tenant().org_id, "count", "hour", datetime(2020, 1, 1), datetime(2026, 1, 1))
	assert raised.value.status_code == 400


def test_pages_follow_each_other_without_gaps_or_repeats(make_tenant):
	tenant = make_tenant()
	same_instant = datetime(2026, 3, 2, 9)
	for at in (datetime(2026, 3, 1), same_instant, same_instant, same_instant, datetime(2026, 3, 3)):
		_log(tenant.org_id, at)
	query = select(RequestLog).where(RequestLog.org_id == tenant.org_id)

	seen, cursor, totals = [], None, []
	for _ in range(5):
		items, cursor, total = _run(lambda session: paginate(session, query, RequestLog, cursor=cursor, limit=2))
		seen += [(row.created_at, row.id) for row in items]
		totals.append(total)
		if cursor is None:
			break

	assert seen == sorted(seen, reverse=True)
	assert len({row_id for _, row_id in seen}) == 5
	assert totals == [5, 5, 5]
