"""request_logs.created_at has no time zone, so the sampling cutoff must not carry one (the driver refuses to compare them)."""
import pytest

from app.services.adaptive_sampling_service import run_adaptive_sampling
from tests.test_adaptive_sampling import FakeDBForSampling, FakeRedisForAdaptive


class _RecordingDB(FakeDBForSampling):
    async def execute(self, stmt, params=None):
        self.params = params
        return await super().execute(stmt, params)


@pytest.mark.asyncio
async def test_sampling_cutoff_is_a_naive_utc_time():
    db = _RecordingDB()
    await run_adaptive_sampling(FakeRedisForAdaptive(), db)
    assert db.params["cutoff"].tzinfo is None
