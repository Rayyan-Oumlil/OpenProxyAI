"""What a person decided about a captured conversation.

Only an approved one keeps its text, which then outlives the capture it came from. Nothing waiting is stored here.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class KnowledgeItem(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "knowledge_items"
	__table_args__ = (UniqueConstraint("org_id", "request_id", name="uq_knowledge_items_org_request"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	request_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	state: Mapped[str] = mapped_column(String(10), nullable=False)  # approved | rejected | draft (synthetic, not yet kept)
	synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))  # written by a model, forever marked
	question: Mapped[str | None] = mapped_column(Text)
	answer: Mapped[str | None] = mapped_column(Text)
	decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	decided_by_email: Mapped[str] = mapped_column(String(255), nullable=False)  # the name stays when the account goes
	decided_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
