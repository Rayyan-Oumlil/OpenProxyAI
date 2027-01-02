"""Tool calls an assistant asked for that wait for a person. Administrators decide; whoever asked can follow."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.assistant import Assistant, AssistantAction
from app.models.user import User
from app.services import assistant_actions
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/assistant-actions", tags=["Assistants"])


class ActionOut(BaseModel):
	id: uuid.UUID
	assistant: str
	asked_by: str
	tool: str
	arguments: dict
	status: str  # pending | running | done | rejected | failed
	answer: str | None
	decided_by: str | None
	created_at: datetime


async def _listed(db: AsyncSession, org_id: uuid.UUID, *where) -> list[ActionOut]:
	rows = await db.execute(
		select(AssistantAction, Assistant.name, User.email)
		.join(Assistant, Assistant.id == AssistantAction.assistant_id)
		.join(User, User.id == AssistantAction.user_id)
		.where(AssistantAction.org_id == org_id, *where)
		.order_by(AssistantAction.created_at.desc()).limit(100)
	)
	return [
		ActionOut(
			id=a.id, assistant=name, asked_by=email, tool=a.tool, arguments=a.arguments, status=a.status, answer=a.answer,
			decided_by=a.decided_by, created_at=a.created_at,
		)
		for a, name, email in rows.all()
	]


@router.get("", response_model=list[ActionOut])
async def list_actions(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ActionOut]:
	"""An administrator sees every call; anyone else sees the ones their own questions led to."""
	mine = () if current_user.role == "admin" else (AssistantAction.user_id == current_user.id,)
	return await _listed(db, current_user.org_id, *mine)


async def _decide(
	action_id: uuid.UUID, approved: bool, request: Request, current_user: CurrentUser, db: AsyncSession, redis: Redis,
) -> ActionOut:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
	action = await db.scalar(
		select(AssistantAction).where(AssistantAction.id == action_id, AssistantAction.org_id == current_user.org_id).with_for_update()
	)
	if action is None:
		raise HTTPException(status_code=404, detail="Call not found")
	if action.status != "pending":
		raise HTTPException(status_code=409, detail={"error": "decided", "detail": "This call has already been decided."})
	org_id = current_user.org_id
	await log_admin_action(
		db, org_id=org_id, actor_id=current_user.id, actor_email=current_user.email,
		action="assistant.call_approved" if approved else "assistant.call_rejected", resource_type="assistant_action",
		resource_id=str(action.id), after={"tool": action.tool}, ip_address=get_ip(request),
	)
	await assistant_actions.decide(db, redis, action, approved, current_user.email)
	[decided] = await _listed(db, org_id, AssistantAction.id == action_id)
	return decided


@router.post("/{action_id}/approve", response_model=ActionOut)
async def approve(
	action_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> ActionOut:
	return await _decide(action_id, True, request, current_user, db, redis)


@router.post("/{action_id}/reject", response_model=ActionOut)
async def reject(
	action_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> ActionOut:
	return await _decide(action_id, False, request, current_user, db, redis)
