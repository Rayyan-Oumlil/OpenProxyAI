"""Agents and the approvals their tool calls wait for."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.agent import Agent, AgentAction, Approval
from app.models.api_key import ApiKey
from app.models.user import User
from app.modules import require_module
from app.routes.dlp import _admins_only
from app.services import agents as service
from app.services.admin_audit_service import get_ip, log_admin_action

_GATE = [Depends(require_module("observability")), Depends(_admins_only)]
router = APIRouter(prefix="/api/v1/agents", tags=["Agents"], dependencies=_GATE)
approvals_router = APIRouter(prefix="/api/v1/approvals", tags=["Agents"], dependencies=_GATE)

NEW_FOR = timedelta(days=7)


class Loop(BaseModel):
	model_config = ConfigDict(extra="forbid")

	repeats: int = Field(ge=2, le=1000)
	seconds: int = Field(ge=1, le=86_400)


class Limits(BaseModel):
	model_config = ConfigDict(extra="forbid")

	sign_off: list[str] = Field(default_factory=list, max_length=50)  # tool name patterns, as "server__tool"
	actions_per_day: int | None = Field(default=None, ge=0)
	loop: Loop | None = None
	short_lived_only: bool = False  # its key only issues short-lived credentials


class AgentIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=100)
	purpose: str = Field(default="", max_length=500)
	privileges: str = Field(default="", max_length=200)
	api_key_id: uuid.UUID
	owner_id: uuid.UUID | None = None
	limits: Limits = Limits()


class AgentChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=100)
	purpose: str | None = Field(default=None, max_length=500)
	privileges: str | None = Field(default=None, max_length=200)
	limits: Limits | None = None


class AgentOut(BaseModel):
	id: uuid.UUID
	name: str
	owner: str
	purpose: str
	privileges: str
	api_key_id: uuid.UUID
	limits: dict
	tool_servers: int  # servers it has called
	actions_today: int
	state: str  # healthy | new | paused


class AgentsSummary(BaseModel):
	agents: list[AgentOut]
	actions_today: int
	waiting_approval: int
	loops_stopped: int


class ApprovalOut(BaseModel):
	id: uuid.UUID
	agent: str
	tool: str
	preview: str
	state: str
	created_at: datetime
	expires_at: datetime


class Decision(BaseModel):
	model_config = ConfigDict(extra="forbid")

	approve: bool


def _missing(what: str) -> HTTPException:
	return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


async def _agent(db: AsyncSession, org_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
	row = await db.scalar(select(Agent).where(Agent.id == agent_id, Agent.org_id == org_id))
	if row is None:
		raise _missing("Agent")
	return row


async def _views(db: AsyncSession, org_id: uuid.UUID, rows: list[Agent]) -> list[AgentOut]:
	ids = [a.id for a in rows]
	today = dict((await db.execute(
		select(AgentAction.agent_id, func.count()).where(
			AgentAction.agent_id.in_(ids), AgentAction.outcome == "allowed", AgentAction.created_at >= service.day_start(),
		).group_by(AgentAction.agent_id)
	)).all())
	used = (await db.execute(select(AgentAction.agent_id, AgentAction.tool).where(AgentAction.agent_id.in_(ids)).distinct())).all()
	servers = {agent_id: len({tool.partition("__")[0] for a, tool in used if a == agent_id}) for agent_id in ids}
	people = {u.id: u.email for u in await db.scalars(select(User).where(User.org_id == org_id, User.id.in_([a.owner_id for a in rows])))}
	return [
		AgentOut(
			id=a.id, name=a.name, owner=people.get(a.owner_id, ""), purpose=a.purpose, privileges=a.privilege, api_key_id=a.api_key_id,
			limits=a.limits, tool_servers=servers[a.id], actions_today=today.get(a.id, 0),
			state="paused" if a.status == "paused" else "new" if service.now() - a.created_at < NEW_FOR else "healthy",
		)
		for a in rows
	]


async def _done(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, resource: str, resource_id: uuid.UUID, after: dict) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action, resource_type=resource,
		resource_id=str(resource_id), after=after, ip_address=get_ip(request),
	)
	await db.commit()


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(body: AgentIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> AgentOut:
	key = await db.scalar(select(ApiKey).where(ApiKey.id == body.api_key_id, ApiKey.org_id == current_user.org_id))
	if key is None:
		raise _missing("API key")
	owner_id = body.owner_id or key.user_id
	if await db.scalar(select(User.id).where(User.id == owner_id, User.org_id == current_user.org_id)) is None:
		raise _missing("Owner")
	if await db.scalar(select(Agent.id).where(Agent.api_key_id == key.id)) is not None:
		raise HTTPException(status_code=409, detail={"error": "key_in_use", "detail": "Another agent already uses this key."})
	agent = Agent(
		id=uuid.uuid4(), org_id=current_user.org_id, name=body.name, purpose=body.purpose, privilege=body.privileges, owner_id=owner_id,
		api_key_id=key.id, status="active", limits=body.limits.model_dump(), created_at=service.now(),
	)
	db.add(agent)
	await db.flush()
	await service.set_exchange_only(db, agent, body.limits.short_lived_only)
	[view] = await _views(db, current_user.org_id, [agent])
	await _done(db, request, current_user, "agent.create", "agent", agent.id, {"name": agent.name, "limits": agent.limits})
	return view


@router.get("", response_model=AgentsSummary)
async def list_agents(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> AgentsSummary:
	rows = list(await db.scalars(select(Agent).where(Agent.org_id == current_user.org_id).order_by(Agent.created_at)))
	views = await _views(db, current_user.org_id, rows)
	waiting = await db.scalar(
		select(func.count()).select_from(Approval).where(
			Approval.org_id == current_user.org_id, Approval.state == "pending", Approval.expires_at > service.now(),
		)
	)
	loops = await db.scalar(
		select(func.count()).select_from(AgentAction).where(
			AgentAction.org_id == current_user.org_id, AgentAction.outcome == "loop", AgentAction.created_at >= service.day_start(),
		)
	)
	return AgentsSummary(agents=views, actions_today=sum(v.actions_today for v in views), waiting_approval=waiting, loops_stopped=loops)


@router.patch("/{agent_id}", response_model=AgentOut)
async def change_agent(
	agent_id: uuid.UUID, body: AgentChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> AgentOut:
	agent = await _agent(db, current_user.org_id, agent_id)
	changes = body.model_dump(exclude_none=True)
	if "privileges" in changes:
		changes["privilege"] = changes.pop("privileges")
	for name, value in changes.items():
		setattr(agent, name, value)
	if "limits" in changes:
		await service.set_exchange_only(db, agent, changes["limits"]["short_lived_only"])
	await db.flush()
	[view] = await _views(db, current_user.org_id, [agent])
	await _done(db, request, current_user, "agent.update", "agent", agent.id, {"name": agent.name, "limits": agent.limits})
	return view


async def _switch(agent_id: uuid.UUID, paused: bool, request: Request, current_user: CurrentUser, db: AsyncSession) -> AgentOut:
	agent = await _agent(db, current_user.org_id, agent_id)
	await service.set_paused(db, agent, paused)
	[view] = await _views(db, current_user.org_id, [agent])
	await _done(db, request, current_user, "agent.pause" if paused else "agent.resume", "agent", agent.id, {"name": agent.name})
	return view


@router.post("/{agent_id}/pause", response_model=AgentOut)
async def pause_agent(agent_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> AgentOut:
	return await _switch(agent_id, True, request, current_user, db)


@router.post("/{agent_id}/resume", response_model=AgentOut)
async def resume_agent(agent_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> AgentOut:
	return await _switch(agent_id, False, request, current_user, db)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	agent = await _agent(db, current_user.org_id, agent_id)
	if agent.status == "paused":
		raise HTTPException(status_code=409, detail={"error": "agent_paused", "detail": "Resume the agent or revoke its key first."})
	await service.set_exchange_only(db, agent, False)  # the key goes back to being an ordinary one
	await db.delete(agent)
	await _done(db, request, current_user, "agent.delete", "agent", agent.id, {"name": agent.name})


@approvals_router.get("", response_model=list[ApprovalOut])
async def list_approvals(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ApprovalOut]:
	rows = await db.execute(
		select(Approval, Agent.name).join(Agent, Agent.id == Approval.agent_id)
		.where(Approval.org_id == current_user.org_id, Approval.state == "pending", Approval.expires_at > service.now())
		.order_by(Approval.created_at)
	)
	return [
		ApprovalOut(id=a.id, agent=name, tool=a.tool, preview=a.preview, state=a.state, created_at=a.created_at, expires_at=a.expires_at)
		for a, name in rows.all()
	]


@approvals_router.post("/{approval_id}/decide", response_model=ApprovalOut)
async def decide(
	approval_id: uuid.UUID, body: Decision, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> ApprovalOut:
	row = await db.scalar(select(Approval).where(Approval.id == approval_id, Approval.org_id == current_user.org_id))
	if row is None:
		raise _missing("Approval")
	agent = await _agent(db, current_user.org_id, row.agent_id)
	key_user = await db.scalar(select(ApiKey.user_id).where(ApiKey.id == agent.api_key_id))
	if current_user.id in (row.requested_by, agent.owner_id, key_user):
		raise HTTPException(status_code=403, detail={"error": "own_request", "detail": "Someone else has to decide on your agent's calls."})
	changed = await db.execute(
		update(Approval)
		.where(Approval.id == row.id, Approval.state == "pending", Approval.expires_at > service.now())
		.values(
			state="approved" if body.approve else "denied", decided_by=current_user.id, preview="",
			expires_at=service.now() + service.APPROVAL_LIFETIME,
		)
		.returning(Approval.expires_at)
	)
	expires_at = changed.scalar()
	if expires_at is None:
		raise HTTPException(status_code=409, detail={"error": "not_pending", "detail": "It was already decided, or it expired."})
	view = ApprovalOut(
		id=row.id, agent=agent.name, tool=row.tool, preview="", state="approved" if body.approve else "denied",
		created_at=row.created_at, expires_at=expires_at,
	)
	await _done(db, request, current_user, "approval.decide", "approval", row.id, {"tool": row.tool, "approve": body.approve})
	return view
