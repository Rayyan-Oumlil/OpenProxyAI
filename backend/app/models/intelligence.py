"""The topic a captured question was labelled with, and what a person asked to have added about themself."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class QuestionLabel(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "question_labels"
	__table_args__ = (UniqueConstraint("org_id", "request_id", name="uq_question_labels_request"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	request_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	topic: Mapped[str] = mapped_column(String(80), nullable=False)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class UserContext(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "user_contexts"
	__table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_user_contexts_user"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
	style: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
	tasks: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
	language: Mapped[str] = mapped_column(String(60), nullable=False, server_default="")
