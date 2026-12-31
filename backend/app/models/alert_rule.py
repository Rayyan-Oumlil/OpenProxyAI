"""A condition an organization wants to hear about, and each time it happened."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class AlertRule(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "alert_rules"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	metric: Mapped[str] = mapped_column(String(20), nullable=False)
	comparison: Mapped[str] = mapped_column(String(20), nullable=False, server_default="above")
	threshold: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
	window_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
	weekdays_only: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
	filter: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))  # {"provider": ..., "model": ...}
	enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
	last_checked_at: Mapped[datetime | None] = mapped_column()
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AlertFiring(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "alert_firings"
	__table_args__ = (Index("uq_alert_firings_open", "rule_id", unique=True, postgresql_where=text("ended_at IS NULL")),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False)
	started_at: Mapped[datetime] = mapped_column(nullable=False)
	ended_at: Mapped[datetime | None] = mapped_column()
	value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
