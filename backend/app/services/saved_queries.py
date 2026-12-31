"""Run a saved question on its schedule. Each run queues the next one, so deleting the question ends the chain."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.saved_query import SavedQuery
from app.services import jobs, notify
from app.services.query_builder import QueryError, QuerySpec, compile_query

logger = logging.getLogger(__name__)

KIND = "saved_query"
EVERY = {"daily": timedelta(days=1), "weekly": timedelta(weeks=1)}
STATEMENT_TIMEOUT_MS = 5_000  # the same limit as a question asked by hand


async def schedule_next(db: AsyncSession, query: SavedQuery) -> None:
	if query.schedule in EVERY:
		await jobs.enqueue(db, query.org_id, KIND, {"query_id": str(query.id)}, run_after=datetime.now(UTC) + EVERY[query.schedule])


async def _count_rows(db: AsyncSession, query: SavedQuery) -> int | None:
	"""None when the question can no longer be answered. A savepoint keeps that failure from losing the next run."""
	try:
		statement, _ = compile_query(QuerySpec.model_validate(query.spec), query.org_id)
		async with db.begin_nested():
			await db.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))
			rows = len((await db.execute(statement)).all())
			await db.execute(text("SET LOCAL statement_timeout = 0"))
		return rows
	except (DBAPIError, QueryError, ValueError):
		logger.exception("saved query %s could not be run", query.id)
		return None


@jobs.handler(KIND)
async def run_saved_query(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	query = await db.get(SavedQuery, uuid.UUID(payload["query_id"]))
	if query is None or query.org_id != org_id:
		return
	rows = await _count_rows(db, query)
	query.last_run_at = datetime.now(UTC).replace(tzinfo=None)
	outcome = "could not be run" if rows is None else f"returned {rows} row{'' if rows == 1 else 's'}"
	await notify.notify(
		db, org_id, "report.ready",
		{"title": query.name, "text": f"Your saved question {outcome}. Open the console to see it."},
		f"saved-query:{query.id}:{query.last_run_at:%Y-%m-%d}",
	)
	await schedule_next(db, query)
