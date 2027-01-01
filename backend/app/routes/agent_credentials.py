"""Short-lived agent credentials.

``POST /v1/agent-credentials`` is how an agent gets one, with its own key. The console lists, issues and revokes them
under ``/api/v1/agents/{id}/credentials``.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, ProxyAuth, get_db
from app.models.agent import Agent
from app.models.agent_credential import AgentCredential
from app.models.api_key import ApiKey
from app.modules import require_module
from app.routes.dlp import _admins_only
from app.services import agent_credentials as service
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.attribute_rules import Pattern

router = APIRouter(tags=["Agent identities"])
admin_router = APIRouter(
	prefix="/api/v1/agents", tags=["Agent identities"], dependencies=[Depends(require_module("observability")), Depends(_admins_only)],
)


class CredentialIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	ttl_seconds: int = Field(default=service.DEFAULT_TTL, ge=service.MIN_TTL, le=service.MAX_TTL)
	permissions: list[str] | None = None  # left out: what the key has
	tools: list[Pattern] = Field(default_factory=list, max_length=100)  # "server__tool" patterns; empty: no narrowing
	models: list[Pattern] = Field(default_factory=list, max_length=100)


class CredentialOut(BaseModel):
	id: uuid.UUID
	token_prefix: str
	permissions: list[str]
	tools: list[str]
	models: list[str]
	expires_at: datetime
	revoked_at: datetime | None
	created_at: datetime
	active: bool


class IssuedOut(CredentialOut):
	token: str  # shown once


def _view(row: AgentCredential) -> dict:
	return {
		**{name: getattr(row, name) for name in CredentialOut.model_fields if name != "active"},
		"active": row.revoked_at is None and row.expires_at > service.now(),
	}


async def _issue(db: AsyncSession, agent: Agent, key: ApiKey, body: CredentialIn, request: Request, actor_id: uuid.UUID, actor_email: str) -> IssuedOut:
	try:
		token, row = await service.issue(db, agent, key, **body.model_dump())
	except service.Refused as exc:
		raise HTTPException(status_code=422, detail={"error": exc.code, "detail": str(exc)}) from exc
	await log_admin_action(
		db, org_id=agent.org_id, actor_id=actor_id, actor_email=actor_email, action="agent_credential.issued", resource_type="agent",
		resource_id=str(agent.id), ip_address=get_ip(request),
		after={"credential_id": str(row.id), "ttl_seconds": body.ttl_seconds, "permissions": row.permissions, "tools": row.tools, "models": row.models},
	)
	view = IssuedOut(**_view(row), token=token)
	await db.commit()
	return view


@router.post("/v1/agent-credentials", response_model=IssuedOut, status_code=status.HTTP_201_CREATED)
async def issue_for_own_key(body: CredentialIn, request: Request, auth: ProxyAuth, db: AsyncSession = Depends(get_db)) -> IssuedOut:
	user, api_key = auth
	if api_key.scope is not None:
		raise HTTPException(status_code=403, detail="A short-lived credential cannot issue another.")
	agent = await db.scalar(select(Agent).where(Agent.api_key_id == api_key.id, Agent.org_id == api_key.org_id))
	if agent is None:
		raise HTTPException(status_code=403, detail="This key is not registered to an agent.")
	return await _issue(db, agent, api_key, body, request, user.id, user.email)


async def _agent(db: AsyncSession, org_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
	agent = await db.scalar(select(Agent).where(Agent.id == agent_id, Agent.org_id == org_id))
	if agent is None:
		raise HTTPException(status_code=404, detail="Agent not found")
	return agent


@admin_router.get("/{agent_id}/credentials", response_model=list[CredentialOut])
async def list_credentials(agent_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[CredentialOut]:
	await _agent(db, current_user.org_id, agent_id)
	rows = await db.scalars(
		select(AgentCredential).where(AgentCredential.agent_id == agent_id, AgentCredential.org_id == current_user.org_id)
		.order_by(AgentCredential.created_at.desc()).limit(50)
	)
	return [CredentialOut(**_view(r)) for r in rows]


@admin_router.post("/{agent_id}/credentials", response_model=IssuedOut, status_code=status.HTTP_201_CREATED)
async def issue_for_agent(
	agent_id: uuid.UUID, body: CredentialIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> IssuedOut:
	agent = await _agent(db, current_user.org_id, agent_id)
	key = await db.scalar(select(ApiKey).where(ApiKey.id == agent.api_key_id, ApiKey.org_id == current_user.org_id))
	# The credential acts as the key's owner, so only that person may take one out for themselves to hold.
	if key.user_id != current_user.id:
		raise HTTPException(status_code=403, detail={"error": "not_key_owner", "detail": "Only the owner of the agent's key can issue a credential for it here."})
	return await _issue(db, agent, key, body, request, current_user.id, current_user.email)


@admin_router.delete("/{agent_id}/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke(
	agent_id: uuid.UUID, credential_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> None:
	row = await db.scalar(select(AgentCredential).where(
		AgentCredential.id == credential_id, AgentCredential.agent_id == agent_id, AgentCredential.org_id == current_user.org_id,
	))
	if row is None:
		raise HTTPException(status_code=404, detail="Credential not found")
	row.revoked_at = row.revoked_at or service.now()
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="agent_credential.revoked",
		resource_type="agent", resource_id=str(agent_id), after={"credential_id": str(credential_id)}, ip_address=get_ip(request),
	)
	await db.commit()
