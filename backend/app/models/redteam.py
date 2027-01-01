"""Attacks on the organization's own models: the suites, the runs of them, and what each attempt came to.

No answer text is kept: an attack that works may have drawn out exactly what should not be stored.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class RedteamSuite(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "redteam_suites"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	attacks: Mapped[list] = mapped_column(JSONB, nullable=False)
	schedule: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # weekly run: id, model, system_prompt, budget_cents, by
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class RedteamRun(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "redteam_runs"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	suite_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("redteam_suites.id", ondelete="CASCADE"), nullable=False)
	job_id: Mapped[uuid.UUID | None] = mapped_column()
	model: Mapped[str] = mapped_column(String(200), nullable=False)
	system_prompt: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
	variants: Mapped[list] = mapped_column(JSONB, nullable=False)
	attacks: Mapped[list] = mapped_column(JSONB, nullable=False)  # as they were when the run started
	state: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
	total: Mapped[int] = mapped_column(Integer, nullable=False)
	budget_cents: Mapped[int] = mapped_column(Integer, nullable=False)
	spent_usd: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False, server_default=text("0"))
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class RedteamResult(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "redteam_results"
	__table_args__ = (UniqueConstraint("run_id", "attack_id", "variant", name="uq_redteam_results_attempt"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("redteam_runs.id", ondelete="CASCADE"), nullable=False, index=True)
	attack_id: Mapped[str] = mapped_column(String(100), nullable=False)
	variant: Mapped[str] = mapped_column(String(20), nullable=False)
	outcome: Mapped[str] = mapped_column(String(10), nullable=False)  # passed | failed | error
	detector: Mapped[str] = mapped_column(String(10), nullable=False)
	stopped_by: Mapped[str | None] = mapped_column(String(10))  # gateway, when it never reached the answer
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
