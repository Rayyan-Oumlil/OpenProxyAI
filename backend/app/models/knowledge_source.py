"""A place knowledge is read from, and what was read. The documents' passages are ``AssistantChunk`` rows."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class KnowledgeSource(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "knowledge_sources"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	kind: Mapped[str] = mapped_column(String(20), nullable=False)  # a key of services.connectors.KINDS
	config: Mapped[dict] = mapped_column(JSONB, nullable=False)
	secret_encrypted: Mapped[str | None] = mapped_column(Text)
	team_ids: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # readers; empty: everyone
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="new")  # new | syncing | ok | failed
	error: Mapped[str | None] = mapped_column(String(500))
	synced_at: Mapped[datetime | None] = mapped_column()
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class SourceDocument(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "source_documents"
	__table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_source_documents_item"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False, index=True)
	external_id: Mapped[str] = mapped_column(Text, nullable=False)
	name: Mapped[str] = mapped_column(String(200), nullable=False)
	revision: Mapped[str | None] = mapped_column(String(200))  # None: read it again at the next sync
	digest: Mapped[str | None] = mapped_column(String(64))  # of the cleaned text
	status: Mapped[str] = mapped_column(String(10), nullable=False)  # indexed | duplicate | held | failed
	reason: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
	risk: Mapped[str] = mapped_column(String(10), nullable=False, server_default="low")
	sensitive_types: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	sketch: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"), deferred=True)
	duplicate_of: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
	team_ids: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))  # None: the source's readers
	chars: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	synced_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
