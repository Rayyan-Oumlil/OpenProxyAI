"""An organization's data protection rules, and each time one of them (or a policy check) caught something."""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class DlpRule(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "dlp_rules"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	kind: Mapped[str] = mapped_column(String(20), nullable=False)
	config: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
	applies_to: Mapped[str] = mapped_column(String(10), nullable=False, server_default="prompts")
	action: Mapped[str] = mapped_column(String(10), nullable=False, server_default="monitor")
	enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
	version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
	# Also sent to the browser extension, which then holds the rule's words or pattern on people's computers.
	in_browser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), nullable=False)


class DlpPassage(UUIDPrimaryKeyMixin, Base):
	"""The vector of one window of a protected document (``services/reworded``). The text is not kept."""

	__tablename__ = "dlp_passages"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dlp_rules.id", ondelete="CASCADE"), nullable=False, index=True)
	document: Mapped[str] = mapped_column(String(200), nullable=False)
	embedding: Mapped[list[float]] = mapped_column(Vector(), nullable=False)
	embedding_model: Mapped[str] = mapped_column(String(200), nullable=False)


class DlpIncident(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "dlp_incidents"
	__table_args__ = (Index("ix_dlp_incidents_org_created", "org_id", "created_at", "id"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	request_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	rule_id: Mapped[str] = mapped_column(String(100), nullable=False)  # a rule's id, or the name of a policy check
	rule_name: Mapped[str] = mapped_column(String(120), nullable=False)  # kept, so a deleted rule's incidents stay readable
	rule_version: Mapped[int] = mapped_column(Integer, nullable=False)
	severity: Mapped[str] = mapped_column(String(10), nullable=False)
	user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	channel: Mapped[str] = mapped_column(String(20), nullable=False)
	action_taken: Mapped[str] = mapped_column(String(10), nullable=False)
	state: Mapped[str] = mapped_column(String(20), nullable=False, server_default="open")
	assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	note: Mapped[str | None] = mapped_column(Text)
	excerpt_masked: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	closed_at: Mapped[datetime | None] = mapped_column()


class ToolRuleRow(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "tool_rules"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	tool_pattern: Mapped[str] = mapped_column(String(200), nullable=False)
	argument_pattern: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
	action: Mapped[str] = mapped_column(String(10), nullable=False, server_default="monitor")
	enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
	version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class DiscoveredFile(UUIDPrimaryKeyMixin, Base):
	"""What a scan found in a file. The file's text is not kept."""

	__tablename__ = "discovered_files"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(200), nullable=False)
	source: Mapped[str] = mapped_column(String(20), nullable=False, server_default="upload")
	sensitive_types: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	risk: Mapped[str] = mapped_column(String(10), nullable=False)  # low | medium | high
	digest: Mapped[str] = mapped_column(String(64), nullable=False)  # of the bytes, so the same file is one row
	scanned_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class GuardEvent(UUIDPrimaryKeyMixin, Base):
	"""A chunk the retrieval check kept out of a prompt: why, and for which key. Never its text."""

	__tablename__ = "guard_events"
	__table_args__ = (Index("ix_guard_events_org_created", "org_id", "created_at"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	api_key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_keys.id", ondelete="SET NULL"))
	chunk_id: Mapped[str] = mapped_column(String(200), nullable=False)
	reason: Mapped[str] = mapped_column(String(30), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
