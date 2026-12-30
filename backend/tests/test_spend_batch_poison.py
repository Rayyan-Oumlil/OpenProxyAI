import uuid
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app import database
from app.services import spend_batch_service

DELETED_KEY = uuid.uuid4()
UNKNOWN_USER = uuid.uuid4()


class _ListRedis:
    def __init__(self, items):
        self.lists = {spend_batch_service.BATCH_QUEUE_KEY: list(items)}

    async def lpop(self, key):
        items = self.lists.get(key, [])
        return items.pop(0) if items else None

    async def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)


class _FkSession:
    """Rejects rows the way the request_logs foreign keys do."""

    def __init__(self, saved):
        self.saved = saved
        self.pending = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, row):
        self.pending.append(row)

    async def flush(self):
        for row in self.pending:
            if row.provider_key_id == DELETED_KEY or row.user_id == UNKNOWN_USER:
                raise IntegrityError("INSERT", {}, Exception("foreign key violation"))

    async def commit(self):
        await self.flush()
        self.saved.extend(self.pending)
        self.pending = []


@pytest.fixture
def saved(monkeypatch):
    rows = []

    async def _set_org(db, org_id):
        return None

    monkeypatch.setattr(database, "AsyncSessionLocal", lambda: _FkSession(rows))
    monkeypatch.setattr(database, "set_session_org_id", _set_org)
    monkeypatch.setattr(spend_batch_service.settings, "BATCH_SPEND_ENABLED", True)
    return rows


def _entry(*, user_id=None, provider_key_id=None):
    return spend_batch_service._serialize_log_entry(
        uuid.uuid4(), uuid.uuid4(), user_id or uuid.uuid4(), None, "gpt-4o", "openai",
        1, 1, 2, Decimal("0.001"), 10, None, 200, None, {},
        provider_key_id=provider_key_id,
    )


async def test_deleted_provider_key_does_not_block_the_queue(saved):
    redis = _ListRedis([_entry(), _entry(provider_key_id=DELETED_KEY), _entry()])

    assert await spend_batch_service.flush_request_logs_batch(redis) == 3

    assert [row.provider_key_id for row in saved] == [None, None, None]
    assert redis.lists[spend_batch_service.BATCH_QUEUE_KEY] == []


async def test_unwritable_entry_is_set_aside_not_retried_forever(saved):
    bad = _entry(user_id=UNKNOWN_USER)
    redis = _ListRedis([bad, _entry()])

    assert await spend_batch_service.flush_request_logs_batch(redis) == 1

    assert len(saved) == 1
    assert redis.lists[spend_batch_service.BATCH_QUEUE_KEY] == []
    assert len(redis.lists[spend_batch_service.BATCH_DEAD_LETTER_KEY]) == 1
