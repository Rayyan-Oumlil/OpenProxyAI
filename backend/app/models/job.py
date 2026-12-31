"""A unit of background work that survives a restart and is run by exactly one worker at a time."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Job(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "jobs"
	__table_args__ = (Index("ix_jobs_org_status_run_after", "org_id", "status", "run_after"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	kind: Mapped[str] = mapped_column(String(100), nullable=False)
	payload: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="queued")  # queued | running | done | failed
	attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
	run_after: Mapped[datetime] = mapped_column(nullable=False)
	lease_until: Mapped[datetime | None] = mapped_column()
	error: Mapped[str | None] = mapped_column(String(100))  # the exception's class name: its message can quote customer data
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	finished_at: Mapped[datetime | None] = mapped_column()
