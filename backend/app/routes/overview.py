"""The console's home and governance figures."""

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.modules import require_module
from app.services import overview_service
from app.services.timeseries import TimeRange, parse_range

router = APIRouter(prefix="/api/v1/overview", tags=["Overview"])


def time_range(start: str | None = Query(None, alias="from", max_length=40), end: str | None = Query(None, alias="to", max_length=40)) -> TimeRange:
	return parse_range(start, end)


@router.get("/home", response_model=overview_service.HomeOverview)
async def get_home(
	current_user: CurrentUser, window: TimeRange = Depends(time_range), db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> overview_service.HomeOverview:
	return await overview_service.home(db, redis, current_user.org_id, window)


@router.get("/governance", response_model=overview_service.GovernanceOverview, dependencies=[Depends(require_module("governance"))])
async def get_governance(
	current_user: CurrentUser, window: TimeRange = Depends(time_range), db: AsyncSession = Depends(get_db),
) -> overview_service.GovernanceOverview:
	return await overview_service.governance(db, current_user.org_id, window)
