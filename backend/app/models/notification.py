"""What an organization has already been told about, so one event is announced once."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Notification(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "notifications"
	__table_args__ = (UniqueConstraint("org_id", "dedupe_key", name="uq_notifications_org_key"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
	event: Mapped[str] = mapped_column(String(100), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
