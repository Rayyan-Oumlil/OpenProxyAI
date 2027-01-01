"""What the browser extension reports, and what the organization decided about it.

A sighting is a service, a day and a count. No address beyond the service, no page content, deleted after 90 days.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Device(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "devices"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	channel: Mapped[str] = mapped_column(String(20), nullable=False)
	version: Mapped[str] = mapped_column(String(20), nullable=False)
	token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
	last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class AppSighting(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "app_sightings"
	__table_args__ = (UniqueConstraint("device_id", "app", "account_kind", "day", name="uq_app_sightings_device_day"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
	user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
	app: Mapped[str] = mapped_column(String(40), nullable=False)
	account_kind: Mapped[str] = mapped_column(String(10), nullable=False)  # company | personal | unknown
	day: Mapped[date] = mapped_column(nullable=False)
	visits: Mapped[int] = mapped_column(Integer, nullable=False)


class OrgApp(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "org_apps"
	__table_args__ = (UniqueConstraint("org_id", "app", name="uq_org_apps_app"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
	app: Mapped[str] = mapped_column(String(40), nullable=False)
	status: Mapped[str] = mapped_column(String(15), nullable=False)  # approved | not_approved | in_review


class AccessRule(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "access_rules"

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	position: Mapped[int] = mapped_column(Integer, nullable=False)
	app: Mapped[str] = mapped_column(String(40), nullable=False)  # a catalogue key, or * for every service
	action: Mapped[str] = mapped_column(String(10), nullable=False)  # allow | warn | block
	note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
