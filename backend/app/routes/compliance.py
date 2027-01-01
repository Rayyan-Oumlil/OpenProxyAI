"""Framework status and the evidence pack (admins only)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.routes.posture import _admins_only
from app.services import evidence, frameworks
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.compliance_facts import gather

router = APIRouter(prefix="/api/v1/governance", tags=["Compliance"], dependencies=[Depends(_admins_only)])

LONGEST = timedelta(days=366)


@router.get("/frameworks")
async def read_frameworks(
	current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> list[dict[str, Any]]:
	return frameworks.assess(await gather(db, current_user.org_id, redis))


@router.get("/evidence")
async def evidence_pack(
	start: date, end: date, request: Request, current_user: CurrentUser,
	db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> Response:
	if end < start or end - start > LONGEST:
		raise HTTPException(status_code=422, detail={"error": "bad_period", "detail": "Choose a period of at most one year that ends after it starts."})
	try:
		pack = await evidence.build(db, current_user.org_id, redis, start, end, current_user.email)
	except evidence.TooMuch as exc:
		raise HTTPException(status_code=422, detail={"error": "period_too_large", "detail": str(exc)}) from exc
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="evidence.exported",
		resource_type="evidence_pack", after={"start": start.isoformat(), "end": end.isoformat()}, ip_address=get_ip(request),
	)
	await db.commit()
	return Response(
		pack, media_type="application/zip",
		headers={"Content-Disposition": f'attachment; filename="evidence-{start.isoformat()}-{end.isoformat()}.zip"'},
	)
