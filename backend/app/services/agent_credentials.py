"""Short-lived credentials for agents: issued by the agent's own key or an administrator, never by another credential.

The token names its organization so the row can be found under row-level security; the id is not a secret, and the hash
must match inside that organization. Whatever the agent's key may not do, its credentials may not do either.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_session_org_id
from app.models.agent import Agent
from app.models.agent_credential import AgentCredential
from app.models.api_key import ApiKey

PREFIX = "opai_agt_"
MIN_TTL, DEFAULT_TTL, MAX_TTL = 60, 900, 3600
ACTIVE_LIMIT = 100


def now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


def _digest(token: str) -> str:
	return hashlib.sha256(token.encode()).hexdigest()


class Refused(ValueError):
	def __init__(self, code: str, detail: str):
		super().__init__(detail)
		self.code = code


async def issue(
	db: AsyncSession, agent: Agent, key: ApiKey, *, ttl_seconds: int, permissions: list[str] | None, tools: list[str], models: list[str],
) -> tuple[str, AgentCredential]:
	"""The token is returned once. Does not commit."""
	held = list(key.permissions or [])
	wanted = held if permissions is None else permissions
	if not wanted or not set(wanted) <= set(held):
		raise Refused("permissions_exceed_key", "A credential can only have permissions the agent's key has, and at least one.")
	active = (await db.execute(select(AgentCredential.id).where(
		AgentCredential.agent_id == agent.id, AgentCredential.revoked_at.is_(None), AgentCredential.expires_at > now(),
	).limit(ACTIVE_LIMIT))).all()
	if len(active) >= ACTIVE_LIMIT:
		raise Refused("too_many_credentials", f"This agent already has {ACTIVE_LIMIT} credentials that still work.")
	token = f"{PREFIX}{agent.org_id.hex}_{secrets.token_urlsafe(32)}"
	row = AgentCredential(
		id=uuid.uuid4(), org_id=agent.org_id, agent_id=agent.id, token_hash=_digest(token), token_prefix=f"{PREFIX}…{token[-4:]}",
		permissions=sorted(set(wanted)), tools=tools, models=models, expires_at=now() + timedelta(seconds=ttl_seconds), created_at=now(),
	)
	db.add(row)
	return token, row


async def find(db: AsyncSession, token: str) -> tuple[AgentCredential, uuid.UUID] | None:
	"""(the credential, the agent's API key) while the token still works. Scopes ``db`` to the token's organization."""
	try:
		org_id = uuid.UUID(hex=token[len(PREFIX):len(PREFIX) + 32])
	except ValueError:
		return None
	await set_session_org_id(db, org_id)
	row = (await db.execute(
		select(AgentCredential, Agent.api_key_id).join(Agent, Agent.id == AgentCredential.agent_id).where(
			AgentCredential.token_hash == _digest(token), AgentCredential.org_id == org_id,
			AgentCredential.revoked_at.is_(None), AgentCredential.expires_at > now(),
		)
	)).first()
	return (row[0], row[1]) if row else None
