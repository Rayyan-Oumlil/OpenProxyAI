"""A rule run over past traffic to see what it would have matched. It holds counts and request ids, never text."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Replay(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "replays"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	job_id: Mapped[uuid.UUID | None] = mapped_column()
	rule: Mapped[dict] = mapped_column(JSONB, nullable=False)
	period_start: Mapped[datetime] = mapped_column(nullable=False)  # naive UTC
	period_end: Mapped[datetime] = mapped_column(nullable=False)
	state: Mapped[str] = mapped_column(nullable=False, server_default="queued")
	eligible: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	scanned: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	matched: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	by_team: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
	samples: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
