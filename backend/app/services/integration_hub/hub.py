"""Connectors as upstreams of the MCP gateway, so policy, grants, bundles, trust rules and the audit log apply to them."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.connector import Connector, ConnectorVersion
from app.services.integration_hub import database, http
from app.services.crypto_service import decrypt
from app.services.mcp_client import McpUpstreamError
from app.services.mcp_gateway import UpstreamCall, UpstreamServer

PREFIX = "connector:"
METHOD_NOT_FOUND = -32601


def secret_of(connector: Connector) -> dict[str, str]:
	return json.loads(decrypt(connector.secret_encrypted)) if connector.secret_encrypted else {"type": "none"}


def database_options(connector: Connector) -> database.Connection:
	return database.Connection.from_settings(connector.config["database"], secret_of(connector)["password"])


def carried_over(enabled: list[str], before: list[dict], after: list[dict]) -> list[str]:
	"""Which tools stay on after the definition changes. A new or changed write is never switched on by itself."""
	old = {op["name"]: op for op in before}
	on = set(enabled)
	kept = []
	for op in after:
		previous = old.get(op["name"])
		if previous is None:
			keep = not op["write"]
		elif op["write"] and previous["call"] != op["call"]:
			keep = False
		else:
			keep = op["name"] in on
		if keep:
			kept.append(op["name"])
	return kept


async def load(db: AsyncSession, org_id: uuid.UUID) -> tuple[list[UpstreamServer], dict[str, tuple[Connector, list[dict]]]]:
	rows = await db.execute(
		select(Connector, ConnectorVersion)
		.join(ConnectorVersion, and_(
			ConnectorVersion.connector_id == Connector.id, ConnectorVersion.version == Connector.current_version
		))
		.where(Connector.org_id == org_id, Connector.is_active.is_(True))
		.order_by(Connector.name)
	)
	servers: list[UpstreamServer] = []
	loaded: dict[str, tuple[Connector, list[dict]]] = {}
	for connector, version in rows.all():
		url = f"{PREFIX}{connector.id}"
		off = frozenset(op["name"] for op in version.operations) - frozenset(connector.enabled_tools)
		servers.append(UpstreamServer(
			id=connector.id, name=connector.name, url=url, auth_header=None, scan_mode=connector.scan_mode,
			apply_tool_rules=True, disabled=off,
		))
		loaded[url] = (connector, version.operations)
	return servers, loaded


def dispatcher(loaded: dict[str, tuple[Connector, list[dict]]], upstream: UpstreamCall) -> UpstreamCall:
	"""The gateway's upstream caller: connectors are answered here, everything else goes to ``upstream``."""

	async def call(url: str, auth_header: str | None, method: str, params: dict | None) -> dict[str, Any]:
		if not url.startswith(PREFIX):
			return await upstream(url, auth_header, method, params)
		connector, operations = loaded[url]
		on = {op["name"]: op for op in operations if op["name"] in set(connector.enabled_tools)}
		if method == "tools/list":
			return {"tools": [
				{
					"name": op["name"], "description": op["description"], "inputSchema": op["input_schema"],
					"annotations": {"readOnlyHint": not op["write"]},
				}
				for op in on.values()
			]}
		if method != "tools/call":
			raise McpUpstreamError(f"a connector has no {method}", code=METHOD_NOT_FOUND)
		operation = on.get((params or {}).get("name"))
		if operation is None:
			return {"content": [{"type": "text", "text": "No such tool"}], "isError": True}
		arguments = (params or {}).get("arguments") or {}
		if operation["call"]["type"] == "sql":
			return await database.run_query(
				database_options(connector), operation["call"]["schema"], operation["call"]["table"], arguments
			)
		return await http.execute(http.target_for(connector.base_url, secret_of(connector)), operation, arguments)

	return call


async def check(connector: Connector) -> tuple[str, str]:
	if connector.kind == "database":
		return await database.check(database_options(connector), connector.config["database"]["tables"])
	return await http.check(
		http.target_for(connector.base_url, secret_of(connector)), connector.kind, connector.config.get("health_path")
	)
