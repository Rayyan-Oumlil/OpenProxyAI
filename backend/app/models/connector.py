"""A business system exposed as governed tools (Integration Hub), and the versions of its definition."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDPrimaryKeyMixin


class Connector(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "connectors"
	__table_args__ = (UniqueConstraint("org_id", "name", name="uq_connectors_org_name"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	name: Mapped[str] = mapped_column(String(40), nullable=False)  # tools are "<name>__<operation>"
	kind: Mapped[str] = mapped_column(String(10), nullable=False)  # openapi | soap | database
	base_url: Mapped[str] = mapped_column(Text, nullable=False)
	auth_type: Mapped[str] = mapped_column(String(10), nullable=False, server_default="none")
	# The credential as Fernet-encrypted JSON; never returned by the API.
	secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
	config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)  # health_path, database address and tables
	enabled_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
	current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
	scan_mode: Mapped[str] = mapped_column(String(10), nullable=False, server_default="log")
	is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
	template: Mapped[str | None] = mapped_column(String(40), nullable=True)
	health_status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="untested")  # untested | ok | reachable | failed
	health_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
	health_checked_at: Mapped[datetime | None] = mapped_column(nullable=True)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class ConnectorVersion(UUIDPrimaryKeyMixin, Base):
	__tablename__ = "connector_versions"
	__table_args__ = (UniqueConstraint("connector_id", "version", name="uq_connector_versions_number"),)

	org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
	connector_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False, index=True)
	version: Mapped[int] = mapped_column(Integer, nullable=False)
	# JSON, not JSONB: the order of a SOAP operation's fields matters and JSONB reorders keys.
	operations: Mapped[list] = mapped_column(JSON, nullable=False)
	skipped: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
	created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
	created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
