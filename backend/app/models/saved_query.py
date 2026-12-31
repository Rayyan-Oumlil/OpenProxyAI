"""A question an admin kept, and how often it runs by itself."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class SavedQuery(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "saved_queries"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(120), nullable=False)
	spec: Mapped[dict] = mapped_column(JSONB, nullable=False)  # a query_builder.QuerySpec, never SQL
	schedule: Mapped[str] = mapped_column(String(10), nullable=False, server_default="none")  # none | daily | weekly
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	last_run_at: Mapped[datetime | None] = mapped_column()
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
