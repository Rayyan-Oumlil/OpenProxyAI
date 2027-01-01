"""The policy file as it was after a change made through it."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class PolicyVersion(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "policy_versions"
	__table_args__ = (UniqueConstraint("org_id", "number", name="uq_policy_versions_number"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	number: Mapped[int] = mapped_column(Integer, nullable=False)
	document: Mapped[str] = mapped_column(Text, nullable=False)
	note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
	created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
