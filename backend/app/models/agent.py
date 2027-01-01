"""An agent is an API key with a name; what it did with tools, and what is waiting for a person."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Agent(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "agents"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(100), nullable=False)
	purpose: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
	privilege: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")  # what its owner says it may do
	owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	api_key_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=False, unique=True)
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
	limits: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AgentAction(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "agent_actions"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	tool: Mapped[str] = mapped_column(String(200), nullable=False)
	args_hash: Mapped[str] = mapped_column(String(64), nullable=False)
	outcome: Mapped[str] = mapped_column(String(10), nullable=False)  # allowed | waiting | limit | loop
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class Approval(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "approvals"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
	tool: Mapped[str] = mapped_column(String(200), nullable=False)
	args_hash: Mapped[str] = mapped_column(String(64), nullable=False)
	preview: Mapped[str] = mapped_column(String(600), nullable=False, server_default="")  # masked; emptied once decided
	requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	state: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")  # pending | approved | denied | used
	expires_at: Mapped[datetime] = mapped_column(nullable=False)  # naive UTC
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
