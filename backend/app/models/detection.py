"""Something unusual the gateway noticed, and the investigation a person opened about it.

Evidence holds counts, codes and names. Never request text.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, desc
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Case(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "cases"
	__table_args__ = (Index("ix_cases_org_opened", "org_id", desc("opened_at")),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	title: Mapped[str] = mapped_column(String(200), nullable=False)
	severity: Mapped[str] = mapped_column(String(10), nullable=False)
	state: Mapped[str] = mapped_column(String(15), nullable=False, server_default="investigating")
	owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	opened_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	closed_at: Mapped[datetime | None] = mapped_column()


class CaseEvent(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "case_events"
	__table_args__ = (Index("ix_case_events_case", "case_id", "at"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
	at: Mapped[datetime] = mapped_column(nullable=False)
	actor: Mapped[str] = mapped_column(String(255), nullable=False)
	text: Mapped[str] = mapped_column(String(1000), nullable=False)


class Detection(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "detections"
	__table_args__ = (
		UniqueConstraint("org_id", "dedupe_key", name="uq_detections_org_dedupe"),
		Index("ix_detections_org_created", "org_id", desc("created_at")),
	)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	kind: Mapped[str] = mapped_column(String(20), nullable=False)  # repeated_blocks | unusual_volume | new_tool
	severity: Mapped[str] = mapped_column(String(10), nullable=False)
	subject_type: Mapped[str] = mapped_column(String(10), nullable=False)  # api_key | user | agent
	subject_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	subject_name: Mapped[str] = mapped_column(String(255), nullable=False)
	evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
	dedupe_key: Mapped[str] = mapped_column(String(255), nullable=False)
	case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(nullable=False)
