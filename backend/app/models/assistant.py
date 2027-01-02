"""An assistant somebody assembled: instructions, a model, documents, and who may use it.

The columns are the draft being edited. What people talk to is the newest version's snapshot.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, text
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
	source_ids: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # knowledge sources it reads
	tools: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # [{"name", "approval"}]
	memory: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
	release_checks: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))  # lowest scores a release may have
	test_cases: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	staged_version: Mapped[int | None] = mapped_column(Integer)


class AssistantVersion(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "assistant_versions"
	__table_args__ = (UniqueConstraint("assistant_id", "version", name="uq_assistant_versions_number"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False)
	version: Mapped[int] = mapped_column(Integer, nullable=False)
	snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)  # instructions, model, team_ids, source_ids
	note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
	published_by: Mapped[str] = mapped_column(String(255), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AssistantChunk(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "assistant_chunks"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	assistant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"))  # an upload
	source_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("source_documents.id", ondelete="CASCADE"))  # or a source
	document: Mapped[str] = mapped_column(String(200), nullable=False)
	position: Mapped[int] = mapped_column(Integer, nullable=False)
	team_ids: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # who may read it; empty: everyone
	text: Mapped[str] = mapped_column(Text, nullable=False)  # declared after ``team_ids``: it shadows sqlalchemy's ``text``
	embedding: Mapped[list[float] | None] = mapped_column(Vector(), deferred=True)
	embedding_model: Mapped[str | None] = mapped_column(String(200))


class Orchestration(UUIDPrimaryKeyMixin, Base):
	"""One job across several assistants, and how far it got."""

	__tablename__ = "orchestrations"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	task: Mapped[str] = mapped_column(Text, nullable=False)
	steps: Mapped[list] = mapped_column(JSONB, nullable=False)
	state: Mapped[str] = mapped_column(String(20), nullable=False)
	budget_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
	spent_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, server_default=text("0"))
	error: Mapped[str | None] = mapped_column(String(500))
	created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AssistantAction(UUIDPrimaryKeyMixin, Base):
	"""A tool call an assistant asked for that waits for a person, with what is needed to finish the answer."""

	__tablename__ = "assistant_actions"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True)
	user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	tool: Mapped[str] = mapped_column(String(200), nullable=False)
	call_id: Mapped[str] = mapped_column(String(200), nullable=False)
	arguments: Mapped[dict] = mapped_column(JSON, nullable=False)
	messages: Mapped[list] = mapped_column(JSON, nullable=False)
	snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")  # pending | running | done | rejected | failed
	answer: Mapped[str | None] = mapped_column(Text)
	decided_by: Mapped[str | None] = mapped_column(String(255))
	decided_at: Mapped[datetime | None] = mapped_column()
	orchestration_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orchestrations.id", ondelete="CASCADE"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AssistantMemory(UUIDPrimaryKeyMixin, Base):
	"""Something one person asked one assistant to keep. Only that person reads it."""

	__tablename__ = "assistant_memories"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True)
	user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	text: Mapped[str] = mapped_column(Text, nullable=False)  # declared last: it shadows sqlalchemy's ``text``


class AssistantCheck(UUIDPrimaryKeyMixin, Base):
	"""One run of an assistant's test questions against one version, and the scores it got."""

	__tablename__ = "assistant_checks"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	assistant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True)
	version: Mapped[int] = mapped_column(Integer, nullable=False)
	scores: Mapped[dict] = mapped_column(JSON, nullable=False)
	cases: Mapped[list] = mapped_column(JSON, nullable=False)
	passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
	created_by: Mapped[str] = mapped_column(String(255), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
