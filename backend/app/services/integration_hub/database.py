"""A read-only PostgreSQL connector over a list of allowed tables.

Callers never send SQL. A tool call names columns, filters and an order; the query is built here with quoted identifiers
checked against the table's real columns and every value as a parameter. The database enforces read-only as well: each
query runs inside a READ ONLY transaction.
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import asyncpg

from app.config import settings
from app.services.integration_hub.errors import ConnectorError
from app.services.mcp_client import McpUpstreamError
from app.utils.ssrf import ip_allowed

MAX_ROWS = 500
DEFAULT_ROWS = 50
MAX_RESULT_BYTES = 1024 * 1024
CONNECT_TIMEOUT = 10.0
QUERY_TIMEOUT_MS = 10_000
SSL_MODES = ("verify", "require", "disable")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_$]{0,62}")
_OPERATORS = {"eq": "=", "ne": "<>", "lt": "<", "lte": "<=", "gt": ">", "gte": ">=", "like": "LIKE", "is_null": "IS NULL", "not_null": "IS NOT NULL"}


def split_table(name: str) -> tuple[str, str]:
	"""("schema", "table") of an allowed-table entry. System catalogs can never be allowed."""
	parts = name.split(".")
	schema, table = parts if len(parts) == 2 else ("public", parts[0])
	if len(parts) > 2 or not _IDENTIFIER.fullmatch(schema) or not _IDENTIFIER.fullmatch(table):
		raise ConnectorError(f"Not a table name: {name[:80]}")
	if schema.lower().startswith("pg_") or schema.lower() == "information_schema" or table.lower().startswith("pg_"):
		raise ConnectorError("System catalogs cannot be allowed")
	return schema, table


def _quoted(identifier: str) -> str:
	return '"' + identifier.replace('"', '""') + '"'


def _count(arguments: dict, key: str, default: int, low: int, high: int) -> int:
	value = arguments.get(key, default)
	if type(value) is not int or not low <= value <= high:
		raise ConnectorError(f"{key} must be a whole number from {low} to {high}")
	return value


def _column(name: Any, columns: dict[str, str]) -> str:
	if not isinstance(name, str) or name not in columns:
		raise ConnectorError(f"No such column: {str(name)[:80]}. The columns are: {', '.join(columns)}")
	return _quoted(name)


def build_query(schema: str, table: str, columns: dict[str, str], arguments: dict[str, Any]) -> tuple[str, list[str]]:
	"""``columns`` maps each real column to its database type."""
	if unknown := set(arguments) - {"columns", "where", "order_by", "descending", "limit", "offset"}:
		raise ConnectorError(f"Unknown argument: {sorted(unknown)[0][:80]}")
	wanted = arguments.get("columns") or list(columns)
	if not isinstance(wanted, list):
		raise ConnectorError("columns must be a list")
	selected = ", ".join(_column(name, columns) for name in wanted)
	filters, params = [], []
	where = arguments.get("where") or []
	if not isinstance(where, list) or len(where) > 20:
		raise ConnectorError("where must be a list of at most 20 conditions")
	for condition in where:
		if not isinstance(condition, dict) or condition.get("op") not in _OPERATORS:
			raise ConnectorError(f"Each condition needs a column and an op among {', '.join(_OPERATORS)}")
		name, op = condition.get("column"), condition["op"]
		column = _column(name, columns)
		if op in ("is_null", "not_null"):
			filters.append(f"{column} {_OPERATORS[op]}")
			continue
		value = condition.get("value")
		if not isinstance(value, (str, int, float)):
			raise ConnectorError(f"The condition on {name} needs a single value")
		params.append(("true" if value else "false") if isinstance(value, bool) else str(value))
		# Sent as text and converted by the database, so one rule covers every column type.
		filters.append(
			f"{column}::text LIKE ${len(params)}::text" if op == "like" else f"{column} {_OPERATORS[op]} ${len(params)}::text::{columns[name]}"
		)
	sql = f"SELECT {selected} FROM {_quoted(schema)}.{_quoted(table)}"
	if filters:
		sql += " WHERE " + " AND ".join(filters)
	if arguments.get("order_by") is not None:
		sql += f" ORDER BY {_column(arguments['order_by'], columns)}" + (" DESC" if arguments.get("descending") is True else "")
	limit = _count(arguments, "limit", DEFAULT_ROWS, 1, MAX_ROWS)
	return f"{sql} LIMIT {limit} OFFSET {_count(arguments, 'offset', 0, 0, 100_000)}", params


@dataclass(frozen=True)
class Connection:
	host: str
	port: int
	database: str
	user: str
	password: str
	sslmode: str = "verify"

	@classmethod
	def from_settings(cls, values: dict, password: str) -> Connection:
		return cls(
			host=values["host"], port=int(values.get("port") or 5432), database=values["database"], user=values["user"],
			password=password, sslmode=values.get("sslmode") or "verify",
		)


async def resolve(host: str, port: int) -> str:
	"""The address to connect to, checked. Connecting to it (not to the name) closes the DNS-rebinding window."""

	def lookup() -> list[str]:
		try:
			return [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
		except (OSError, UnicodeError, ValueError):
			return []

	addresses = await asyncio.to_thread(lookup)
	if not addresses or not all(ip_allowed(a, internal=settings.ALLOW_INTERNAL_CONNECTORS) for a in addresses):
		raise ConnectorError(
			"The database address does not resolve to an address the gateway may connect to "
			"(internal databases need the operator setting ALLOW_INTERNAL_CONNECTORS)"
		)
	return addresses[0]


class _NamedContext(ssl.SSLContext):
	"""TLS checked against the host name while the socket goes to the address that was validated."""

	hostname = ""

	def wrap_bio(self, incoming, outgoing, server_side=False, server_hostname=None, session=None):
		return super().wrap_bio(incoming, outgoing, server_side=server_side, server_hostname=self.hostname, session=session)


def _ssl(options: Connection):
	if options.sslmode == "disable":
		if not settings.ALLOW_INTERNAL_CONNECTORS:
			raise ConnectorError("TLS can only be turned off when the operator allows internal databases")
		return False
	context = _NamedContext(ssl.PROTOCOL_TLS_CLIENT)
	context.hostname = options.host
	if options.sslmode == "require":  # encrypted, certificate not checked
		context.check_hostname = False
		context.verify_mode = ssl.CERT_NONE
	else:
		context.load_default_certs()
	return context


@asynccontextmanager
async def connect(options: Connection) -> AsyncIterator[asyncpg.Connection]:
	"""A connection already inside a READ ONLY transaction."""
	address = await resolve(options.host, options.port)
	conn = await asyncpg.connect(
		host=address, port=options.port, user=options.user, password=options.password, database=options.database,
		ssl=_ssl(options), timeout=CONNECT_TIMEOUT, command_timeout=QUERY_TIMEOUT_MS / 1000 + 5, statement_cache_size=0,
	)
	try:
		async with conn.transaction(readonly=True):
			await conn.execute(f"SET LOCAL statement_timeout = {QUERY_TIMEOUT_MS}")
			yield conn
	finally:
		conn.terminate()


async def _columns(conn: asyncpg.Connection, schema: str, table: str) -> dict[str, str]:
	rows = await conn.fetch(
		"SELECT attname, format_type(atttypid, NULL) AS type FROM pg_attribute "
		"WHERE attrelid = to_regclass($1) AND attnum > 0 AND NOT attisdropped ORDER BY attnum",
		f"{_quoted(schema)}.{_quoted(table)}",
	)
	return {row["attname"]: row["type"] for row in rows}


def _result(text: str, is_error: bool = False) -> dict[str, Any]:
	return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _encode(rows: list[dict]) -> str:
	truncated = False
	while True:
		text = json.dumps({"rows": rows, "truncated": truncated}, default=str, ensure_ascii=False)
		if len(text.encode()) <= MAX_RESULT_BYTES:
			return text
		rows, truncated = rows[: len(rows) // 2], True


_FAILURES = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError, ssl.SSLError, ConnectorError)


async def run_query(options: Connection, schema: str, table: str, arguments: dict[str, Any]) -> dict[str, Any]:
	try:
		async with connect(options) as conn:
			columns = await _columns(conn, schema, table)
			if not columns:
				raise McpUpstreamError(f"table {schema}.{table} does not exist or is not visible")
			try:
				sql, params = build_query(schema, table, columns, arguments)
				rows = await conn.fetch(sql, *params)
			except ConnectorError as exc:
				return _result(str(exc), is_error=True)
			except (asyncpg.DataError, asyncpg.UndefinedFunctionError):
				return _result("A value or operator does not fit the column type", is_error=True)
			return _result(_encode([dict(row) for row in rows]))
	except _FAILURES as exc:
		raise McpUpstreamError(f"database query failed: {exc.__class__.__name__}") from exc


def _message(exc: BaseException) -> str:
	text = "".join(c for c in str(exc) if c.isprintable())[:200]
	return text or exc.__class__.__name__


async def check(options: Connection, tables: list[str]) -> tuple[str, str]:
	"""Connect, read nothing from each allowed table, and say whether the role could write (it should not be able to)."""
	writable: list[str] = []
	try:
		async with connect(options) as conn:
			for name in tables:
				schema, table = split_table(name)
				qualified = f"{_quoted(schema)}.{_quoted(table)}"
				if not await _columns(conn, schema, table):
					return "failed", f"Table {name} does not exist or is not visible to this role"
				await conn.fetch(f"SELECT * FROM {qualified} LIMIT 0")
				if await conn.fetchval("SELECT has_table_privilege($1, 'INSERT, UPDATE, DELETE, TRUNCATE')", qualified):
					writable.append(name)
	except _FAILURES as exc:
		return "failed", _message(exc)
	detail = f"Connected and read {len(tables)} table(s) in a read-only transaction"
	if writable:
		detail += f". This role can also write to {', '.join(writable)}: use a role with SELECT only"
	return "ok", detail


def operations(tables: list[str]) -> list[dict]:
	"""One query tool per allowed table."""
	made = []
	for name in tables:
		schema, table = split_table(name)
		made.append({
			"name": f"query_{table}" if schema == "public" else f"query_{schema}_{table}",
			"description": f"Read rows of {schema}.{table}. Call it with only a small limit first to see the columns.",
			"write": False,
			"input_schema": {
				"type": "object",
				"properties": {
					"columns": {"type": "array", "items": {"type": "string"}},
					"where": {"type": "array", "items": {"type": "object", "properties": {
						"column": {"type": "string"}, "op": {"type": "string", "enum": list(_OPERATORS)}, "value": {},
					}, "required": ["column", "op"]}},
					"order_by": {"type": "string"},
					"descending": {"type": "boolean"},
					"limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
					"offset": {"type": "integer", "minimum": 0},
				},
				"additionalProperties": False,
			},
			"call": {"type": "sql", "schema": schema, "table": table},
		})
	if len({op["name"] for op in made}) != len(made):
		raise ConnectorError("Two allowed tables would produce the same tool name, or a table is listed twice")
	return made
