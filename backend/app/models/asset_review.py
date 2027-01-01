"""Who answers for an AI asset, and when it must be looked at again."""

import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class AssetReview(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "asset_reviews"
	__table_args__ = (UniqueConstraint("org_id", "asset_type", "asset_id", name="uq_asset_reviews_asset"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	asset_type: Mapped[str] = mapped_column(String(10), nullable=False)  # model | agent | mcp_server | api_key
	asset_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
	owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	review_by: Mapped[date | None] = mapped_column()
	purpose: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
	risk_rating: Mapped[str | None] = mapped_column(String(10))  # None until a person assesses it
	validation_state: Mapped[str] = mapped_column(String(30), nullable=False, server_default="not_validated")
	validated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
	validated_at: Mapped[datetime | None] = mapped_column()
	updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
