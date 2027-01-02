"""Calls to REST and SOAP systems. Every request goes through the guarded client: validated address, no redirects."""

from __future__ import annotations

import asyncio
import base64
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit
from xml.sax.saxutils import escape

import httpx

from app.config import settings
from app.services.integration_hub import safe_xml
from app.services.integration_hub.errors import ConnectorError
from app.services.mcp_client import McpUpstreamError
from app.services.provider_client import Resolver, guarded_http_client

SWITCH = "ALLOW_INTERNAL_CONNECTORS"
MAX_RESPONSE_BYTES = 1024 * 1024
TIMEOUT_SECONDS = 30.0  # the whole call, however slowly the system drips
SOAP_ENVELOPES = {"1.1": "http://schemas.xmlsoap.org/soap/envelope/", "1.2": "http://www.w3.org/2003/05/soap-envelope"}

# Replaced by tests with a fake system.
TRANSPORT: httpx.AsyncBaseTransport | None = None
RESOLVER: Resolver | None = None


@dataclass(frozen=True)
class HttpTarget:
	base_url: str
	auth: dict[str, str]
	resolver: Resolver | None = None
	inner: httpx.AsyncBaseTransport | None = None


def target_for(base_url: str, auth: dict[str, str]) -> HttpTarget:
	return HttpTarget(base_url=base_url, auth=auth, resolver=RESOLVER, inner=TRANSPORT)


def url_refusal(url: str) -> str | None:
	"""Why this address cannot be a base URL, judged on its text. The address it resolves to is checked on every call."""
	try:
		parts = urlsplit(url)
		parts.port  # noqa: B018 - raises on a bad port
	except ValueError:
		return "The address is not a URL"
	schemes = ("http", "https") if settings.ALLOW_INTERNAL_CONNECTORS else ("https",)
	if parts.scheme not in schemes or not parts.hostname:
		return "The address must use HTTPS"
	if parts.username or parts.password or parts.query or parts.fragment:
		return "The address must not carry a user name, a query or a fragment"
	return None


def auth_headers(auth: dict[str, str]) -> dict[str, str]:
	kind = auth.get("type", "none")
	if kind == "bearer":
		return {"Authorization": f"Bearer {auth['token']}"}
	if kind == "basic":
		pair = base64.b64encode(f"{auth['username']}:{auth['password']}".encode()).decode()
		return {"Authorization": f"Basic {pair}"}
	if kind == "api_key":
		return {auth["header"]: auth["value"]}
	return {}


def _redact(text: str, auth: dict[str, str]) -> str:
	secrets_ = [auth.get(k) for k in ("token", "password", "value")]
	secrets_ += [value.split(" ", 1)[-1] for value in auth_headers(auth).values()]
	for secret in sorted({s for s in secrets_ if s and len(s) >= 4}, key=len, reverse=True):
		text = text.replace(secret, "[credential removed]")
	return text


def _result(text: str, is_error: bool = False) -> dict[str, Any]:
	return {"content": [{"type": "text", "text": text}], "isError": is_error}


async def send(
	target: HttpTarget, method: str, url: str, *, headers: dict[str, str] | None = None, params: dict | None = None,
	content: bytes | None = None,
) -> tuple[int, str]:
	"""(status, body). Raises McpUpstreamError for anything that is not an answer from the system itself."""
	if reason := url_refusal(target.base_url):
		raise McpUpstreamError(reason)
	client = guarded_http_client(
		internal=True, switch=SWITCH, resolver=target.resolver, inner=target.inner, timeout=TIMEOUT_SECONDS,
	)
	try:
		async with asyncio.timeout(TIMEOUT_SECONDS), client:
			request = client.build_request(
				method, url, params=params or None, content=content,
				headers={**(headers or {}), **auth_headers(target.auth), "Accept-Encoding": "identity"},
			)
			response = await client.send(request, stream=True)
			try:
				if 300 <= response.status_code < 400:
					raise McpUpstreamError(f"redirect rejected (HTTP {response.status_code})")
				if response.headers.get("content-encoding", "identity").lower() != "identity":
					raise McpUpstreamError("the system used an unsupported content-encoding")
				body = bytearray()
				async for chunk in response.aiter_bytes():
					body.extend(chunk)
					if len(body) > MAX_RESPONSE_BYTES:
						raise McpUpstreamError("the answer is too large")
				return response.status_code, body.decode(response.charset_encoding or "utf-8", errors="replace")
			finally:
				await response.aclose()
	except (httpx.HTTPError, httpx.InvalidURL) as exc:
		raise McpUpstreamError(f"request failed: {exc.__class__.__name__}") from exc
	except (TimeoutError, LookupError, UnicodeError) as exc:
		raise McpUpstreamError(f"request failed: {exc.__class__.__name__}") from exc


def _scalar(value: Any, name: str) -> str:
	if isinstance(value, bool):
		return "true" if value else "false"
	if isinstance(value, (str, int, float)):
		return str(value)
	raise ConnectorError(f"{name} must be a single value")


def check_arguments(schema: dict, arguments: dict[str, Any]) -> None:
	"""Only declared inputs, with every required one. Types are left to the system being called."""
	properties = schema.get("properties", {})
	if unknown := sorted(set(arguments) - set(properties)):
		raise ConnectorError(f"Unknown argument: {unknown[0][:80]}")
	if missing := [name for name in schema.get("required", []) if arguments.get(name) is None]:
		raise ConnectorError(f"Missing argument: {missing[0]}")


def _rest_request(base_url: str, call: dict, arguments: dict) -> tuple[str, dict, dict, bytes | None]:
	path, params, headers = call["path"], {}, {}
	for param in call["params"]:
		name, where = param["name"], param["in"]
		value = arguments.get(name)
		if value is None:
			continue
		if where == "query":
			params[name] = [_scalar(v, name) for v in value] if isinstance(value, list) else _scalar(value, name)
			continue
		text = _scalar(value, name)
		if where == "header":
			if any(ord(c) < 32 or ord(c) > 126 for c in text):
				raise ConnectorError(f"{name} has characters a header cannot carry")
			headers[name] = text
			continue
		if text in ("", ".", ".."):
			raise ConnectorError(f"{name} is not a usable path value")
		path = path.replace("{" + name + "}", quote(text, safe=""))
	content = None
	if call["body"] and arguments.get("body") is not None:
		content = json.dumps(arguments["body"], ensure_ascii=False, separators=(",", ":")).encode()
		headers["Content-Type"] = "application/json"
	return base_url.rstrip("/") + path, params, headers, content


def _xml_value(name: str, schema: dict, value: Any, prefix: str) -> str:
	if value is None:
		return ""
	if schema.get("type") == "array":
		items = value if isinstance(value, list) else [value]
		return "".join(_xml_value(name, schema.get("items", {}), item, prefix) for item in items)
	if schema.get("type") == "object":
		if not isinstance(value, dict):
			raise ConnectorError(f"{name} must be an object")
		properties = schema.get("properties", {})
		check_arguments(schema, value)
		inner = "".join(_xml_value(k, s, value.get(k), prefix) for k, s in properties.items())
	else:
		text = _scalar(value, name)
		if any(ord(c) < 32 and c not in "\t\r\n" for c in text):
			raise ConnectorError(f"{name} has characters XML cannot carry")
		inner = escape(text)
	return f"<{prefix}{name}>{inner}</{prefix}{name}>"


def _soap_request(operation: dict, arguments: dict) -> tuple[dict[str, str], bytes]:
	call = operation["call"]
	properties = operation["input_schema"].get("properties", {})
	prefix = "m:" if call["qualified"] else ""
	fields = "".join(_xml_value(name, properties[name], arguments.get(name), prefix) for name in call["fields"])
	namespace = escape(call["namespace"], {'"': "&quot;"})
	declaration = f' xmlns:m="{namespace}"' if call["namespace"] else ""
	element = f"m:{call['element']}" if call["namespace"] else call["element"]
	envelope = (
		f'<?xml version="1.0" encoding="utf-8"?><soapenv:Envelope xmlns:soapenv="{SOAP_ENVELOPES[call["version"]]}">'
		f"<soapenv:Body><{element}{declaration}>{fields}</{element}></soapenv:Body></soapenv:Envelope>"
	)
	action = quote(call["action"], safe=":/#?&=.-_~%;,+@!$'()*[]")
	if call["version"] == "1.1":
		headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{action}"'}
	else:
		headers = {"Content-Type": f'application/soap+xml; charset=utf-8; action="{action}"'}
	return headers, envelope.encode()


def _is_fault(text: str) -> bool:
	try:
		root = safe_xml.parse(text)
	except ConnectorError:
		return False
	return any(root.find(f"{{{ns}}}Body/{{{ns}}}Fault") is not None for ns in SOAP_ENVELOPES.values())


async def execute(target: HttpTarget, operation: dict, arguments: dict[str, Any]) -> dict[str, Any]:
	"""Run one operation and return an MCP tool result. Refused arguments never reach the system."""
	call = operation["call"]
	try:
		check_arguments(operation["input_schema"], arguments)
		if call["type"] == "soap":
			headers, content = _soap_request(operation, arguments)
			method, url, params = "POST", target.base_url, None
		else:
			url, params, headers, content = _rest_request(target.base_url, call, arguments)
			method = call["method"]
	except ConnectorError as exc:
		return _result(str(exc), is_error=True)
	status, body = await send(target, method, url, headers=headers, params=params, content=content)
	if call["type"] == "soap" and _is_fault(body):
		return _result("The system answered with a SOAP fault", is_error=True)
	if status >= 500:
		raise McpUpstreamError(f"the system answered HTTP {status}")
	if status >= 400:
		# Its error text is not passed on: it is written by the other side and can carry instructions or internals.
		return _result(f"The system answered HTTP {status}", is_error=True)
	return _result(_redact(body, target.auth))


async def check(target: HttpTarget, kind: str, health_path: str | None) -> tuple[str, str]:
	"""(status, sentence). Only a successful request with the credential on a path chosen for it is "ok"."""
	url = target.base_url.rstrip("/") + health_path if health_path else target.base_url + ("?wsdl" if kind == "soap" else "")
	try:
		status, _ = await send(target, "GET", url)
	except McpUpstreamError as exc:
		return "failed", str(exc)
	if status in (401, 403):
		return "failed", f"The system refused the credential (HTTP {status})"
	if health_path:
		if 200 <= status < 300:
			return "ok", f"GET {health_path} answered HTTP {status}"
		return "failed", f"GET {health_path} answered HTTP {status}"
	if status >= 500:
		return "failed", f"The system answered HTTP {status}"
	return "reachable", f"The system answered HTTP {status}. The credential was not verified: set a health check path to verify it"
