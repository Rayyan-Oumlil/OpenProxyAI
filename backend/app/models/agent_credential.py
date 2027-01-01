"""A short-lived credential of an agent. Only its hash is kept."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class AgentCredential(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "agent_credentials"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
	token_prefix: Mapped[str] = mapped_column(String(20), nullable=False)
	permissions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	tools: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	models: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	expires_at: Mapped[datetime] = mapped_column(nullable=False)  # naive UTC
	revoked_at: Mapped[datetime | None] = mapped_column()
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
