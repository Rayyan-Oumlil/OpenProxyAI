"""One time-range parser and the bucket grid; the database side is in tests/e2e/test_timeseries_e2e.py."""

from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.services.timeseries import TimeRange, parse_range


def test_times_with_a_zone_become_naive_utc():
	found = parse_range("2026-03-01T10:00:00-05:00", "2026-03-01T18:00:00Z")
	assert found == TimeRange(datetime(2026, 3, 1, 15), datetime(2026, 3, 1, 18))


def test_a_bare_date_covers_the_whole_day():
	assert parse_range("2026-03-01", "2026-03-01") == TimeRange(datetime(2026, 3, 1), datetime(2026, 3, 2))


def test_both_ends_are_optional():
	assert parse_range(None, None) == TimeRange(None, None)


@pytest.mark.parametrize(("start", "end"), [("soon", None), (None, "2026-13-01"), ("2026-03-02", "2026-03-01T00:00:00")])
def test_a_range_that_makes_no_sense_is_a_400(start, end):
	with pytest.raises(HTTPException) as raised:
		parse_range(start, end)
	assert raised.value.status_code == 400


def test_a_missing_end_of_range_is_filled_for_a_chart():
	now = datetime(2026, 3, 31, 12)
	assert TimeRange(None, None).or_last(timedelta(days=30), now) == (now - timedelta(days=30), now)
	assert TimeRange(datetime(2026, 3, 1), None).or_last(timedelta(days=30), now) == (datetime(2026, 3, 1), now)
