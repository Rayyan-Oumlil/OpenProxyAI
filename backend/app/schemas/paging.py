"""One way to page a list: newest first, a cursor instead of a page number, so new rows do not shift what comes next.

``schemas.logs.Page`` (page numbers) still serves the screens that have not moved here.
"""

from __future__ import annotations

import base64
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Generic, TypeVar

from fastapi import HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.timeseries import TimeRange, parse_range

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

T = TypeVar("T")


class CursorPage(BaseModel, Generic[T]):
	items: list[T]
	next_cursor: str | None
	total: int


@dataclass(frozen=True)
class ListParams:
	q: str | None
	cursor: str | None
	limit: int
	range: TimeRange


def list_params(
	q: str | None = Query(default=None, max_length=200),
	cursor: str | None = Query(default=None, max_length=200),
	limit: int = Query(default=DEFAULT_LIMIT, ge=1),
	start: str | None = Query(default=None, alias="from", max_length=40),
	end: str | None = Query(default=None, alias="to", max_length=40),
) -> ListParams:
	return ListParams(q=q, cursor=cursor, limit=min(limit, MAX_LIMIT), range=parse_range(start, end))


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
	return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{row_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
	try:
		at, row_id = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii").split("|")
		moment = datetime.fromisoformat(at)
		if moment.tzinfo is not None:
			raise ValueError("cursor times are naive")
		return moment, uuid.UUID(row_id)
	except ValueError as exc:  # bad base64, bad text, wrong number of parts, bad time or id
		raise HTTPException(status_code=400, detail={"error": "invalid_cursor", "detail": "Unknown cursor"}) from exc


async def paginate(db: AsyncSession, query: Select, model: Any, *, cursor: str | None, limit: int) -> tuple[list[Any], str | None, int]:
	"""``(items, next_cursor, total)`` of ``query``, newest first. ``query`` selects ``model`` and is already filtered to one org.

	``total`` counts everything the filters match, not only what is left after the cursor.
	"""
	total = await db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
	if cursor:
		query = query.where(tuple_(model.created_at, model.id) < decode_cursor(cursor))
	rows = list((await db.scalars(query.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1))).all())
	if len(rows) <= limit:
		return rows, None, total
	last = rows[limit - 1]
	return rows[:limit], encode_cursor(last.created_at, last.id), total
