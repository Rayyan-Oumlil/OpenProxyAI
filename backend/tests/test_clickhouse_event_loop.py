import asyncio
import time

import pytest

from app.services import clickhouse_service


class _SlowClient:
    rows = 0

    def insert(self, *args, **kwargs):
        time.sleep(0.3)
        self.rows += 1


@pytest.mark.asyncio
async def test_a_slow_insert_does_not_stall_other_requests(monkeypatch):
    client = _SlowClient()
    monkeypatch.setattr(clickhouse_service, "_get_client", lambda: client)
    ticks = []

    async def other_request():
        for _ in range(5):
            await asyncio.sleep(0.02)
            ticks.append(time.perf_counter())

    start = time.perf_counter()
    await asyncio.gather(clickhouse_service.write_log({}), other_request())

    assert client.rows == 1 and ticks[0] - start < 0.2
