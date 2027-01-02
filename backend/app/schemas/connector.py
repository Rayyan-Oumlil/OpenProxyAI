"""Schemas for the Integration Hub admin API. Credentials go in and never come out."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.mcp_server import ScanMode, ServerName
from app.services.integration_hub.openapi import RESERVED_HEADERS

Kind = Literal["openapi", "soap", "database"]
MAX_DOCUMENT = 2 * 1024 * 1024
_REQUIRED = {"none": (), "bearer": ("token",), "basic": ("username", "password"), "api_key": ("header", "value")}


class AuthIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	type: Literal["none", "bearer", "basic", "api_key"] = "none"
	token: str | None = Field(default=None, min_length=1, max_length=8192)
	username: str | None = Field(default=None, min_length=1, max_length=256)
	password: str | None = Field(default=None, min_length=1, max_length=4096)
	header: str | None = Field(default=None, min_length=1, max_length=64)
	value: str | None = Field(default=None, min_length=1, max_length=8192)

	@model_validator(mode="after")
	def _complete(self) -> "AuthIn":
		if missing := [name for name in _REQUIRED[self.type] if not getattr(self, name)]:
			raise ValueError(f"{self.type} authentication needs {', '.join(missing)}")
		for name in ("token", "value"):
			if (secret := getattr(self, name)) and any(ord(c) < 32 or ord(c) > 126 for c in secret):
				raise ValueError(f"{name} has characters a header cannot carry")
		if self.type == "api_key" and (not re.fullmatch(r"[A-Za-z0-9-]+", self.header) or self.header.lower() in RESERVED_HEADERS - {"authorization"}):
			raise ValueError("That header cannot carry an API key")
		return self

	def secret(self) -> dict[str, str]:
		return {"type": self.type, **{name: getattr(self, name) for name in _REQUIRED[self.type]}}


class DatabaseIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	host: str = Field(min_length=1, max_length=253, pattern=r"^[A-Za-z0-9._:-]+$")
	port: int = Field(default=5432, ge=1, le=65535)
	database: str = Field(min_length=1, max_length=63, pattern=r"^[A-Za-z0-9_$-]+$")
	user: str = Field(min_length=1, max_length=63)
	password: str = Field(min_length=1, max_length=1024)
	sslmode: Literal["verify", "require", "disable"] = "verify"
	tables: list[str] = Field(min_length=1, max_length=50, description='Allowed tables, as "table" or "schema.table".')


def _health_path(value: str | None) -> str | None:
	if value and (not re.fullmatch(r"/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*(\?[^#\s]*)?", value) or value.startswith("//") or ".." in value):
		raise ValueError("The health check path must start with / and stay under the address")
	return value


class ConnectorCreate(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: ServerName
	kind: Kind
	base_url: str | None = Field(default=None, max_length=2048)
	document: str | None = Field(default=None, max_length=MAX_DOCUMENT, description="The OpenAPI or WSDL file's text.")
	template: str | None = Field(default=None, max_length=40)
	auth: AuthIn = Field(default_factory=AuthIn)
	database: DatabaseIn | None = None
	health_path: str | None = Field(default=None, max_length=512)
	scan_mode: ScanMode = "log"

	_path = field_validator("health_path")(_health_path)

	@model_validator(mode="after")
	def _one_source(self) -> "ConnectorCreate":
		if self.kind == "database":
			if self.database is None or self.document or self.template or self.base_url:
				raise ValueError("A database connector takes the database settings and nothing else")
		elif self.database is not None or bool(self.document) == bool(self.template):
			raise ValueError("Give either a document or a template")
		if self.template and self.kind != "openapi":
			raise ValueError("Templates are OpenAPI connectors")
		return self


class ConnectorUpdate(BaseModel):
	model_config = ConfigDict(extra="forbid")

	is_active: bool | None = None
	base_url: str | None = Field(default=None, min_length=1, max_length=2048)
	auth: AuthIn | None = None
	password: str | None = Field(default=None, min_length=1, max_length=1024, description="Database connectors only.")
	enabled_tools: list[str] | None = Field(default=None, max_length=1000)
	health_path: str | None = Field(default=None, max_length=512, description="An empty string clears it.")
	scan_mode: ScanMode | None = None

	_path = field_validator("health_path")(_health_path)


class VersionCreate(BaseModel):
	model_config = ConfigDict(extra="forbid")

	document: str | None = Field(default=None, max_length=MAX_DOCUMENT)
	tables: list[str] | None = Field(default=None, min_length=1, max_length=50)


class ToolOut(BaseModel):
	name: str
	description: str
	write: bool
	enabled: bool
	target: str  # "GET /orders", "SOAP GetPrice", "SELECT public.orders"


class VersionOut(BaseModel):
	version: int
	tool_count: int
	created_at: datetime


class ConnectorResponse(BaseModel):
	id: UUID
	name: str
	kind: str
	base_url: str
	auth_type: str
	has_secret: bool
	is_active: bool
	scan_mode: str
	template: str | None
	health_path: str | None
	health_status: str
	health_detail: str | None
	health_checked_at: datetime | None
	current_version: int
	tables: list[str]
	tools: list[ToolOut]
	skipped: list[dict[str, str]]
	versions: list[VersionOut]
	created_at: datetime
