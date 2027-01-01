"""Which captured requests get graded automatically, and by which evaluator."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class ScoringPolicy(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "scoring_policies"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	evaluator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evaluators.id", ondelete="CASCADE"), nullable=False)
	sample_rate: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False)
	model: Mapped[str | None] = mapped_column(String(200))  # only requests for this model; None means all
	enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
	job_id: Mapped[uuid.UUID | None] = mapped_column()
	scored: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	failed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
	# How far it has read: the captured request last looked at, sampled or not.
	cursor_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	cursor_id: Mapped[uuid.UUID] = mapped_column(nullable=False, default=lambda: uuid.UUID(int=0))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
