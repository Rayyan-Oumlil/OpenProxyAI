"""What the gateway decided about one request and why. Fixed codes only, never request text."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, desc
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class RequestDecision(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "request_decisions"
	__table_args__ = (
		Index("ix_request_decisions_org_created", "org_id", desc("created_at")),
		Index("ix_request_decisions_org_outcome_created", "org_id", "outcome", desc("created_at")),
		Index("ix_request_decisions_org_request", "org_id", "request_id"),
	)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	request_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	api_key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_keys.id", ondelete="SET NULL"))
	team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
	channel: Mapped[str] = mapped_column(String(20), nullable=False)
	outcome: Mapped[str] = mapped_column(String(20), nullable=False)
	stage: Mapped[str] = mapped_column(String(20), nullable=False)
	rule_id: Mapped[str | None] = mapped_column(String(100))
	reason_code: Mapped[str | None] = mapped_column(String(100))
	data_class: Mapped[str | None] = mapped_column(String(20))
	detail: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
