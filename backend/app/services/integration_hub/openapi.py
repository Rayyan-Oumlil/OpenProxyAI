"""An OpenAPI 3 document turned into one tool per operation. Pure; nothing is fetched."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import yaml

from app.services.integration_hub.errors import ConnectorError
from app.services.integration_hub.names import tool_name

METHODS = ("get", "head", "post", "put", "patch", "delete")
READ_METHODS = ("get", "head")
MAX_OPERATIONS = 500
MAX_SCHEMA_NODES = 200_000  # references and YAML aliases can expand a small file without limit
MAX_SCHEMA_DEPTH = 12
MAX_DESCRIPTION = 1000
# Headers the gateway sets itself. A file must not be able to replace the credential or the destination.
RESERVED_HEADERS = frozenset({
	"authorization", "proxy-authorization", "host", "content-type", "content-length", "cookie", "accept", "accept-encoding",
	"connection", "transfer-encoding", "upgrade", "te", "expect",
})


@dataclass(frozen=True)
class Parsed:
	title: str
	server_url: str | None  # only an absolute address from the file; the administrator still confirms it
	operations: list[dict[str, Any]]
	skipped: list[dict[str, str]]


class _Unsupported(Exception):
	pass


class _Schemas:
	"""Copies parts of the document, following local references, within a fixed budget."""

	def __init__(self, root: dict) -> None:
		self._root = root
		self._nodes = 0

	def target(self, ref: str) -> Any:
		if not ref.startswith("#/"):
			raise _Unsupported("it refers to another file, which is not fetched")
		node: Any = self._root
		for part in ref[2:].split("/"):
			key = part.replace("~1", "/").replace("~0", "~")
			if not isinstance(node, dict) or key not in node:
				raise _Unsupported(f"the reference {ref[:100]} points at nothing")
			node = node[key]
		return node

	def object(self, node: Any) -> dict:
		"""``node`` itself, or what it refers to (one level, for parameters and request bodies)."""
		for _ in range(MAX_SCHEMA_DEPTH):
			if isinstance(node, dict) and isinstance(node.get("$ref"), str):
				node = self.target(node["$ref"])
				continue
			break
		return node if isinstance(node, dict) else {}

	def copy(self, node: Any, depth: int = 0, seen: frozenset[str] = frozenset()) -> Any:
		self._nodes += 1 + (len(node) // 100 if isinstance(node, str) else 0)
		if self._nodes > MAX_SCHEMA_NODES:
			raise ConnectorError("The schemas in this file are too large once references are expanded")
		if depth > MAX_SCHEMA_DEPTH:
			return {}
		if isinstance(node, dict):
			ref = node.get("$ref")
			if isinstance(ref, str):
				return {} if ref in seen else self.copy(self.target(ref), depth + 1, seen | {ref})
			return {str(k): self.copy(v, depth + 1, seen) for k, v in node.items()}
		if isinstance(node, list):
			return [self.copy(v, depth + 1, seen) for v in node]
		return node if node is None or isinstance(node, (str, int, float, bool)) else str(node)


def load(document: str) -> dict:
	try:
		parsed = json.loads(document)
	except (ValueError, RecursionError):
		try:
			parsed = yaml.safe_load(document)
		except (yaml.YAMLError, ValueError, RecursionError) as exc:
			raise ConnectorError("The file could not be read as JSON or YAML") from exc
	if not isinstance(parsed, dict) or not str(parsed.get("openapi", "")).startswith("3."):
		raise ConnectorError("This is not an OpenAPI 3 file (Swagger 2.0 is not supported; convert it first)")
	return parsed


def _parameters(schemas: _Schemas, path: str, shared: list, own: list) -> tuple[list[dict], dict, list[str]]:
	merged: dict[tuple[str, str], dict] = {}
	for raw in [*shared, *own]:
		param = schemas.object(raw)
		name, where = param.get("name"), param.get("in")
		if isinstance(name, str) and where in ("path", "query", "header", "cookie"):
			merged[(where, name)] = param
	params, properties, required = [], {}, []
	for (where, name), param in merged.items():
		if where == "cookie" or (where == "header" and (name.lower() in RESERVED_HEADERS or not re.fullmatch(r"[A-Za-z0-9-]+", name))):
			if param.get("required"):
				raise _Unsupported(f"it requires the {where} parameter {name[:60]}, which the gateway does not send")
			continue
		if name == "body" or name in properties:
			raise _Unsupported(f"two inputs are both called {name[:60]}")
		needed = where == "path" or bool(param.get("required"))
		schema = schemas.copy(param.get("schema") or {"type": "string"})
		if isinstance(param.get("description"), str) and isinstance(schema, dict):
			schema = {**schema, "description": param["description"][:MAX_DESCRIPTION]}
		properties[name] = schema
		params.append({"name": name, "in": where, "required": needed})
		if needed:
			required.append(name)
	declared = {p["name"] for p in params if p["in"] == "path"}
	if missing := set(re.findall(r"\{([^{}]+)\}", path)) - declared:
		raise _Unsupported(f"the path parameter {sorted(missing)[0][:60]} is not declared")
	return params, properties, required


def _body(schemas: _Schemas, operation: dict) -> tuple[Any, bool]:
	"""(schema of the JSON body or None, whether it is required)."""
	if "requestBody" not in operation:
		return None, False
	body = schemas.object(operation["requestBody"])
	content = body.get("content")
	if not isinstance(content, dict):
		raise _Unsupported("the request body is not JSON")
	for media, value in content.items():
		if str(media).split(";")[0].strip().lower() in ("application/json", "*/*"):
			return schemas.copy((value or {}).get("schema") or {}), bool(body.get("required"))
	raise _Unsupported("the request body is not JSON")


def parse(document: str) -> Parsed:
	root = load(document)
	paths = root.get("paths")
	if not isinstance(paths, dict):
		raise ConnectorError("The file lists no operation")
	schemas = _Schemas(root)
	taken: set[str] = set()
	operations: list[dict] = []
	skipped: list[dict[str, str]] = []
	for path, item in paths.items():
		item = schemas.object(item)
		for method in METHODS:
			operation = item.get(method)
			if not isinstance(operation, dict):
				continue
			label = f"{method.upper()} {str(path)[:200]}"
			try:
				if not isinstance(path, str) or not path.startswith("/") or "?" in path or "#" in path or ".." in path:
					raise _Unsupported("the path is not usable")
				params, properties, required = _parameters(schemas, path, item.get("parameters") or [], operation.get("parameters") or [])
				body, body_required = _body(schemas, operation)
			except _Unsupported as exc:
				skipped.append({"operation": label, "reason": str(exc)})
				continue
			if body is not None:
				properties["body"] = body
				if body_required:
					required.append("body")
			name = tool_name(str(operation.get("operationId") or f"{method}_{path}"), taken)
			text = " ".join(str(operation[k]) for k in ("summary", "description") if operation.get(k))
			operations.append({
				"name": name,
				"description": (text or label)[:MAX_DESCRIPTION],
				"write": method not in READ_METHODS,
				"input_schema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
				"call": {"type": "http", "method": method.upper(), "path": path, "params": params, "body": body is not None},
			})
			if len(operations) > MAX_OPERATIONS:
				raise ConnectorError(f"The file has more than {MAX_OPERATIONS} operations; split it")
	if not operations:
		reasons = "; ".join(f"{s['operation']}: {s['reason']}" for s in skipped[:5])
		raise ConnectorError(f"The file has no operation that can be used. {reasons}".strip())
	servers = root.get("servers")
	first = servers[0].get("url") if isinstance(servers, list) and servers and isinstance(servers[0], dict) else None
	server_url = first if isinstance(first, str) and re.fullmatch(r"https?://[^{}\s]+", first) else None
	info = root.get("info")
	title = str(info.get("title", "")) if isinstance(info, dict) else ""
	return Parsed(title=title[:120], server_url=server_url, operations=operations, skipped=skipped)
