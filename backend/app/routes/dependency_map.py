"""The dependency map and the AI bill of materials. Admins only."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.organization import Organization
from app.services import dependency_map
from app.services.admin_audit_service import get_ip, log_admin_action


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can see the dependency map")


router = APIRouter(prefix="/api/v1/dependency-map", tags=["Dependency map"], dependencies=[Depends(_admins_only)])


class NodeOut(BaseModel):
	id: str
	type: str
	name: str
	details: dict[str, str]


class EdgeOut(BaseModel):
	source: str
	target: str
	seen: str


class MapOut(BaseModel):
	nodes: list[NodeOut]
	edges: list[EdgeOut]


@router.get("", response_model=MapOut)
async def read_map(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> MapOut:
	return MapOut(**asdict(await dependency_map.build(db, current_user.org_id)))


@router.get("/bom")
async def read_bom(request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Response:
	"""CycloneDX 1.6 as a file. The export is recorded in the audit log."""
	graph = await dependency_map.build(db, current_user.org_id)
	name = await db.scalar(select(Organization.name).where(Organization.id == current_user.org_id))
	body = json.dumps(dependency_map.to_cyclonedx(graph, name, current_user.org_id), indent=2)
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="ai_bom.exported",
		resource_type="ai_bom", resource_id=str(current_user.org_id), after={"parts": len(graph.nodes)}, ip_address=get_ip(request),
	)
	await db.commit()
	return Response(
		content=body, media_type="application/vnd.cyclonedx+json",
		headers={"Content-Disposition": f'attachment; filename="ai-bom-{date.today().isoformat()}.cdx.json"'},
	)
