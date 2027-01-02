"""Admin API of the Integration Hub: /api/v1/connectors. The tools themselves are served by the MCP gateway."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import CurrentUser, get_db
from app.models.connector import Connector, ConnectorVersion
from app.models.mcp_server import McpServer
from app.schemas.connector import (
	ConnectorCreate,
	ConnectorResponse,
	ConnectorUpdate,
	ToolOut,
	VersionCreate,
	VersionOut,
)
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.integration_hub import database, http, hub, openapi, templates, wsdl
from app.services.integration_hub.errors import ConnectorError
from app.services.crypto_service import encrypt
from app.utils.ssrf import resolve_safe_url

router = APIRouter(prefix="/api/v1/connectors", tags=["Integration Hub"])


def address_refusal(url: str) -> str | None:
	"""Why this address may not be registered, or None. It is checked again on every call."""
	if reason := http.url_refusal(url):
		return reason
	if resolve_safe_url(url, internal=settings.ALLOW_INTERNAL_CONNECTORS)[0]:
		return None
	return "The address must resolve to a public address (internal systems need the operator setting ALLOW_INTERNAL_CONNECTORS)"


def _refuse(code: int, detail: str) -> HTTPException:
	return HTTPException(status_code=code, detail=detail)


def _require_admin(user) -> None:
	if user.role != "admin":
		raise _refuse(status.HTTP_403_FORBIDDEN, "Only organization admins can manage connectors")


async def _owned(db: AsyncSession, connector_id: UUID, org_id: UUID, *, lock: bool = False) -> Connector:
	query = select(Connector).where(Connector.id == connector_id, Connector.org_id == org_id)
	connector = await db.scalar(query.with_for_update() if lock else query)
	if connector is None:
		raise _refuse(status.HTTP_404_NOT_FOUND, "Connector not found")
	return connector


async def _versions(db: AsyncSession, connector: Connector) -> list[ConnectorVersion]:
	rows = await db.scalars(
		select(ConnectorVersion).where(ConnectorVersion.connector_id == connector.id).order_by(ConnectorVersion.version.desc())
	)
	return list(rows.all())


def _target(call: dict) -> str:
	if call["type"] == "http":
		return f"{call['method']} {call['path']}"
	if call["type"] == "soap":
		return f"SOAP {call['element']}"
	return f"SELECT {call['schema']}.{call['table']}"


async def _response(db: AsyncSession, connector: Connector) -> ConnectorResponse:
	versions = await _versions(db, connector)
	current = next(v for v in versions if v.version == connector.current_version)
	on = set(connector.enabled_tools)
	return ConnectorResponse(
		id=connector.id, name=connector.name, kind=connector.kind, base_url=connector.base_url, auth_type=connector.auth_type,
		has_secret=bool(connector.secret_encrypted), is_active=connector.is_active, scan_mode=connector.scan_mode,
		template=connector.template, health_path=connector.config.get("health_path"), health_status=connector.health_status,
		health_detail=connector.health_detail, health_checked_at=connector.health_checked_at,
		current_version=connector.current_version, tables=connector.config.get("database", {}).get("tables", []),
		tools=[
			ToolOut(name=op["name"], description=op["description"], write=op["write"], enabled=op["name"] in on, target=_target(op["call"]))
			for op in current.operations
		],
		skipped=current.skipped,
		versions=[VersionOut(version=v.version, tool_count=len(v.operations), created_at=v.created_at) for v in versions],
		created_at=connector.created_at,
	)


async def _parse(kind: str, document: str) -> openapi.Parsed:
	try:
		# Off the event loop: a large file takes long enough to stall every other request.
		return await asyncio.to_thread((wsdl if kind == "soap" else openapi).parse, document)
	except ConnectorError as exc:
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
	except RecursionError as exc:
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is nested too deeply") from exc
	except (TypeError, AttributeError, KeyError, ValueError) as exc:
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file does not have the structure this format requires") from exc


def _table_operations(tables: list[str]) -> list[dict]:
	try:
		return database.operations(tables)
	except ConnectorError as exc:
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


async def _audit(db: AsyncSession, request: Request, user, action: str, connector: Connector, **details) -> None:
	await log_admin_action(
		db, org_id=user.org_id, actor_id=user.id, actor_email=user.email, action=f"connector.{action}", resource_type="connector",
		resource_id=str(connector.id), after={"name": connector.name, "kind": connector.kind, **details}, ip_address=get_ip(request),
	)


def _untested(connector: Connector) -> None:
	connector.health_status, connector.health_detail, connector.health_checked_at = "untested", None, None


@router.get("", response_model=list[ConnectorResponse])
async def list_connectors(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ConnectorResponse]:
	rows = await db.scalars(select(Connector).where(Connector.org_id == current_user.org_id).order_by(Connector.name))
	return [await _response(db, connector) for connector in rows.all()]


@router.get("/templates")
async def list_templates(current_user: CurrentUser) -> list[dict]:
	return templates.catalog()


@router.get("/{connector_id}", response_model=ConnectorResponse)
async def get_connector(connector_id: UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> ConnectorResponse:
	return await _response(db, await _owned(db, connector_id, current_user.org_id))


async def _database_parts(body: ConnectorCreate) -> tuple[str, dict, dict, list[dict]]:
	"""(base_url, secret, config, operations) of a database connector. Nothing is connected to yet."""
	values = body.database.model_dump(exclude={"password"})
	try:
		await database.resolve(body.database.host, body.database.port)
	except ConnectorError as exc:
		raise _refuse(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
	if body.database.sslmode == "disable" and not settings.ALLOW_INTERNAL_CONNECTORS:
		raise _refuse(status.HTTP_400_BAD_REQUEST, "TLS can only be turned off when the operator allows internal databases")
	operations = _table_operations(body.database.tables)
	url = f"postgresql://{body.database.host}:{body.database.port}/{body.database.database}"
	return url, {"type": "password", "password": body.database.password}, {"database": values}, operations


@router.post("", response_model=ConnectorResponse, status_code=status.HTTP_201_CREATED)
async def create_connector(
	body: ConnectorCreate, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> ConnectorResponse:
	_require_admin(current_user)
	skipped: list[dict] = []
	if await db.scalar(select(McpServer.id).where(McpServer.org_id == current_user.org_id, McpServer.name == body.name)):
		raise _refuse(status.HTTP_409_CONFLICT, f"An MCP server is already named {body.name}")
	if body.kind == "database":
		base_url, secret, config, operations = await _database_parts(body)
	else:
		try:
			document = templates.document(body.template) if body.template else body.document
		except ConnectorError as exc:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
		parsed = await _parse(body.kind, document)
		base_url = body.base_url or parsed.server_url
		if not base_url:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give the address of the system: the file does not carry one")
		if reason := address_refusal(base_url):
			raise _refuse(status.HTTP_400_BAD_REQUEST, reason)
		secret, config, operations, skipped = body.auth.secret(), {}, parsed.operations, parsed.skipped
		if body.health_path:
			config["health_path"] = body.health_path
	connector = Connector(
		id=uuid4(), org_id=current_user.org_id, name=body.name, kind=body.kind, base_url=base_url, auth_type=secret["type"],
		secret_encrypted=encrypt(json.dumps(secret)) if secret["type"] != "none" else None, config=config,
		enabled_tools=[op["name"] for op in operations if not op["write"]], current_version=1, scan_mode=body.scan_mode,
		template=body.template,
	)
	db.add(connector)
	try:
		await db.flush()
	except IntegrityError as exc:
		raise _refuse(status.HTTP_409_CONFLICT, f"A connector named {body.name} already exists") from exc
	db.add(ConnectorVersion(
		org_id=current_user.org_id, connector_id=connector.id, version=1, operations=operations, skipped=skipped,
		created_by=current_user.id,
	))
	await db.flush()
	await db.refresh(connector)
	await _audit(db, request, current_user, "created", connector, base_url=base_url, auth_type=secret["type"], tools=len(operations))
	response = await _response(db, connector)
	await db.commit()
	return response


@router.patch("/{connector_id}", response_model=ConnectorResponse)
async def update_connector(
	connector_id: UUID, body: ConnectorUpdate, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> ConnectorResponse:
	_require_admin(current_user)
	connector = await _owned(db, connector_id, current_user.org_id, lock=True)
	is_database = connector.kind == "database"
	if is_database and (body.base_url or body.auth or body.health_path):
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Only the password of a database connector can change; register a new one for another database")
	if not is_database and body.password:
		raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "password is for database connectors; use auth")
	if body.base_url and body.base_url != connector.base_url:
		# Otherwise whoever can edit the address could have the stored credential sent anywhere.
		if connector.secret_encrypted and body.auth is None:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Enter the credential again to move this connector to another address")
		if reason := address_refusal(body.base_url):
			raise _refuse(status.HTTP_400_BAD_REQUEST, reason)
		connector.base_url = body.base_url
		_untested(connector)
	if body.auth is not None:
		secret = body.auth.secret()
		connector.auth_type = secret["type"]
		connector.secret_encrypted = encrypt(json.dumps(secret)) if secret["type"] != "none" else None
		_untested(connector)
	if body.password:
		connector.secret_encrypted = encrypt(json.dumps({"type": "password", "password": body.password}))
		_untested(connector)
	if body.health_path is not None:
		connector.config = {k: v for k, v in connector.config.items() if k != "health_path"} | (
			{"health_path": body.health_path} if body.health_path else {}
		)
		_untested(connector)
	if body.enabled_tools is not None:
		current = next(v for v in await _versions(db, connector) if v.version == connector.current_version)
		if unknown := set(body.enabled_tools) - {op["name"] for op in current.operations}:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, f"No such tool: {sorted(unknown)[0][:80]}")
		connector.enabled_tools = sorted(set(body.enabled_tools))
	if body.is_active is not None:
		connector.is_active = body.is_active
	if body.scan_mode is not None:
		connector.scan_mode = body.scan_mode
	await db.flush()
	await _audit(
		db, request, current_user, "updated", connector, base_url=connector.base_url, is_active=connector.is_active,
		enabled_tools=connector.enabled_tools, credential_changed=bool(body.auth or body.password),
	)
	response = await _response(db, connector)
	await db.commit()
	return response


@router.post("/{connector_id}/versions", response_model=ConnectorResponse, status_code=status.HTTP_201_CREATED)
async def add_version(
	connector_id: UUID, body: VersionCreate, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> ConnectorResponse:
	_require_admin(current_user)
	connector = await _owned(db, connector_id, current_user.org_id, lock=True)
	versions = await _versions(db, connector)
	current = next(v for v in versions if v.version == connector.current_version)
	skipped: list[dict] = []
	if connector.kind == "database":
		if not body.tables or body.document:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give the allowed tables")
		operations = _table_operations(body.tables)
		connector.config = {**connector.config, "database": {**connector.config["database"], "tables": body.tables}}
	else:
		if not body.document or body.tables:
			raise _refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give the new file")
		parsed = await _parse(connector.kind, body.document)
		operations, skipped = parsed.operations, parsed.skipped
	number = versions[0].version + 1
	db.add(ConnectorVersion(
		org_id=current_user.org_id, connector_id=connector.id, version=number, operations=operations, skipped=skipped,
		created_by=current_user.id,
	))
	connector.enabled_tools = hub.carried_over(connector.enabled_tools, current.operations, operations)
	connector.current_version = number
	_untested(connector)
	await db.flush()
	await _audit(db, request, current_user, "version_added", connector, version=number, tools=len(operations))
	response = await _response(db, connector)
	await db.commit()
	return response


@router.post("/{connector_id}/versions/{number}/activate", response_model=ConnectorResponse)
async def activate_version(
	connector_id: UUID, number: int, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> ConnectorResponse:
	_require_admin(current_user)
	connector = await _owned(db, connector_id, current_user.org_id, lock=True)
	versions = {v.version: v for v in await _versions(db, connector)}
	if number not in versions:
		raise _refuse(status.HTTP_404_NOT_FOUND, "Version not found")
	operations = versions[number].operations
	connector.enabled_tools = hub.carried_over(connector.enabled_tools, versions[connector.current_version].operations, operations)
	connector.current_version = number
	if connector.kind == "database":
		tables = [f"{op['call']['schema']}.{op['call']['table']}" for op in operations]
		connector.config = {**connector.config, "database": {**connector.config["database"], "tables": tables}}
	_untested(connector)
	await db.flush()
	await _audit(db, request, current_user, "version_activated", connector, version=number)
	response = await _response(db, connector)
	await db.commit()
	return response


@router.post("/{connector_id}/check", response_model=ConnectorResponse)
async def check_connector(
	connector_id: UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> ConnectorResponse:
	"""Try the connection now. The stored status is what the last check found."""
	_require_admin(current_user)
	connector = await _owned(db, connector_id, current_user.org_id)
	connector.health_status, connector.health_detail = await hub.check(connector)
	connector.health_checked_at = datetime.now(UTC).replace(tzinfo=None)
	await db.flush()
	await _audit(db, request, current_user, "checked", connector, status=connector.health_status)
	response = await _response(db, connector)
	await db.commit()
	return response


@router.delete("/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connector(
	connector_id: UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)
) -> None:
	_require_admin(current_user)
	connector = await _owned(db, connector_id, current_user.org_id)
	await _audit(db, request, current_user, "deleted", connector, base_url=connector.base_url)
	await db.delete(connector)
	await db.commit()
