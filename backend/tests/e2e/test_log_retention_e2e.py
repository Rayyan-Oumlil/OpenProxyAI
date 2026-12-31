"""The hourly job that archives request logs past the plan's retention, against real Postgres."""

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.main import archive_old_logs
from tests.e2e.conftest import _run

pytestmark = pytest.mark.e2e


def _log(org_id: uuid.UUID, label: str, age_days: int) -> None:
	async def insert(session):
		await session.execute(
			text(
				"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, created_at) "
				"SELECT gen_random_uuid(), :org, id, :label, 'openai', 200, :at FROM users WHERE org_id = :org LIMIT 1"
			),
			{"org": org_id, "label": label, "at": datetime.now(UTC).replace(tzinfo=None) - timedelta(days=age_days)},
		)
		await session.commit()

	_run(insert)


def _archived(org_id: uuid.UUID) -> dict[str, bool]:
	async def query(session):
		rows = await session.execute(text("SELECT model, archived_at IS NOT NULL FROM request_logs WHERE org_id = :org"), {"org": org_id})
		return dict(rows.all())

	return _run(query)


def test_logs_past_the_plan_retention_are_archived(make_tenant, monkeypatch):
	tenant = make_tenant()  # community plan: 7 days
	_log(tenant.org_id, "old", 30)
	_log(tenant.org_id, "recent", 1)
	engine = create_async_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
	monkeypatch.setattr("app.main.AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))

	asyncio.run(archive_old_logs())

	assert _archived(tenant.org_id) == {"old": True, "recent": False}
