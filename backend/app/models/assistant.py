"""An assistant somebody assembled: instructions, a model, documents, and who may use it.

The columns are the draft being edited. What people talk to is the newest version's snapshot.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Assistant(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "assistants"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	instructions: Mapped[str] = mapped_column(Text, nullable=False)
	model: Mapped[str] = mapped_column(String(200), nullable=False)
	team_ids: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # empty: everyone
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="draft")  # draft | published | paused
	version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AssistantVersion(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "assistant_versions"
	__table_args__ = (UniqueConstraint("assistant_id", "version", name="uq_assistant_versions_number"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False)
	version: Mapped[int] = mapped_column(Integer, nullable=False)
	snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)  # instructions, model, team_ids
	note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
	published_by: Mapped[str] = mapped_column(String(255), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AssistantChunk(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "assistant_chunks"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False)
	document: Mapped[str] = mapped_column(String(200), nullable=False)
	position: Mapped[int] = mapped_column(Integer, nullable=False)
	text: Mapped[str] = mapped_column(Text, nullable=False)
