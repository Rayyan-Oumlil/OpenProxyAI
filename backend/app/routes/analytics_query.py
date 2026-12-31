"""POST /api/v1/analytics/query: a structured, read-only query over the org's own logs and scores (Phase 5, slice 5.9).

Admins only, and every query is written to the admin audit log (the spec, never the rows). It runs in a read-only transaction with a short
statement timeout, limited to the caller's org twice over (an explicit filter and row-level security).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.saved_query import SavedQuery
from app.services.saved_queries import schedule_next
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.query_builder import AGGREGATES, OPERATORS, VIEWS, QueryError, QuerySpec, compile_query

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])

STATEMENT_TIMEOUT_MS = 5_000


class QueryResult(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool  # the limit was reached, so there may be more


class ViewInfo(BaseModel):
    name: str
    columns: dict[str, str]  # column -> kind


class QueryCatalog(BaseModel):
    views: list[ViewInfo]
    aggregates: list[str]
    operators: list[str]


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


@router.get("/query/catalog", response_model=QueryCatalog)
async def query_catalog(current_user: CurrentUser) -> QueryCatalog:
    """What can be queried, so a client can build the form from it instead of guessing."""
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can query analytics")
    return QueryCatalog(
        views=[ViewInfo(name=v.name, columns={name: kind for name, (_, kind) in v.columns.items()}) for v in VIEWS.values()],
        aggregates=list(AGGREGATES), operators=list(OPERATORS),
    )


@router.post("/query", response_model=QueryResult)
async def run_query(spec: QuerySpec, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> QueryResult:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can query analytics")
    try:
        query, columns = compile_query(spec, current_user.org_id)
    except QueryError as exc:
        raise HTTPException(status_code=422, detail={"error": "invalid_query", "detail": str(exc)}) from None

    await log_admin_action(
        db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="analytics.queried",
        resource_type="analytics_query", resource_id=spec.view, after={"spec": spec.model_dump(mode="json", by_alias=True)}, ip_address=get_ip(request),
    )
    await db.commit()  # the audit entry is kept even if the query then fails or times out

    # A new transaction: read-only, and the statement is cut off if it runs long. Both are LOCAL, so they end with the transaction.
    await db.execute(text("SET LOCAL transaction_read_only = on"))
    await db.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))
    try:
        rows = (await db.execute(query)).all()
    except DBAPIError as exc:
        await db.rollback()
        if "statement timeout" in str(exc.orig).lower():
            raise HTTPException(status_code=408, detail={"error": "query_timeout", "detail": "The query took too long. Narrow the time window or add filters."}) from None
        raise
    finally:
        await db.rollback()  # nothing was written; end the read-only transaction
    return QueryResult(columns=columns, rows=[[_json_safe(v) for v in row] for row in rows], row_count=len(rows), truncated=len(rows) >= spec.limit)


class SavedQueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    spec: QuerySpec
    schedule: Literal["none", "daily", "weekly"] = "none"


class SavedQueryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    spec: dict[str, Any]
    schedule: str
    last_run_at: datetime | None


def _admins_only(current_user: CurrentUser) -> None:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can query analytics")


@router.get("/saved-queries", response_model=list[SavedQueryOut])
async def list_saved_queries(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[SavedQueryOut]:
    _admins_only(current_user)
    rows = await db.scalars(select(SavedQuery).where(SavedQuery.org_id == current_user.org_id).order_by(SavedQuery.created_at))
    return [SavedQueryOut.model_validate(row) for row in rows]


@router.post("/saved-queries", response_model=SavedQueryOut, status_code=status.HTTP_201_CREATED)
async def save_query(body: SavedQueryIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> SavedQueryOut:
    _admins_only(current_user)
    try:
        compile_query(body.spec, current_user.org_id)
    except QueryError as exc:
        raise HTTPException(status_code=422, detail={"error": "invalid_query", "detail": str(exc)}) from None
    query = SavedQuery(
        id=uuid4(), org_id=current_user.org_id, name=body.name, schedule=body.schedule, created_by=current_user.id,
        spec=body.spec.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    db.add(query)
    await schedule_next(db, query)
    await log_admin_action(
        db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="analytics.query_saved",
        resource_type="saved_query", resource_id=str(query.id), after={"name": query.name, "schedule": query.schedule}, ip_address=get_ip(request),
    )
    await db.commit()
    return SavedQueryOut.model_validate(query)


@router.delete("/saved-queries/{query_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_query(query_id: UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
    _admins_only(current_user)
    query = await db.scalar(select(SavedQuery).where(SavedQuery.id == query_id, SavedQuery.org_id == current_user.org_id))
    if query is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved query not found")
    await log_admin_action(
        db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="analytics.query_deleted",
        resource_type="saved_query", resource_id=str(query.id), before={"name": query.name}, ip_address=get_ip(request),
    )
    await db.delete(query)
    await db.commit()
