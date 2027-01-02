"""A risk an organization decided to track, and what it is about."""

import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Risk(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "risks"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	title: Mapped[str] = mapped_column(String(200), nullable=False)
	description: Mapped[str] = mapped_column(String(2000), nullable=False, server_default="")
	likelihood: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 to 5
	impact: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 to 5
	status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
	treatment: Mapped[str] = mapped_column(String(10), nullable=False, server_default="mitigate")
	mitigation: Mapped[str] = mapped_column(String(2000), nullable=False, server_default="")
	owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	review_by: Mapped[date | None] = mapped_column()
	links: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))  # [{kind, ref}]
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), nullable=False)
