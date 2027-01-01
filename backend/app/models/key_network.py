"""Which networks each API key has called from. Only the network is kept, not the address."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class KeyNetwork(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "key_networks"
	__table_args__ = (UniqueConstraint("org_id", "api_key_id", "network", name="uq_key_networks_seen"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	api_key_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=False)
	network: Mapped[str] = mapped_column(String(50), nullable=False)
	first_seen: Mapped[datetime] = mapped_column(nullable=False)
	last_seen: Mapped[datetime] = mapped_column(nullable=False)
