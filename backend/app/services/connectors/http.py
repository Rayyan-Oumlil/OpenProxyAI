"""Outbound reads for connectors: through the guarded client, with a ceiling on what is accepted."""

from __future__ import annotations

import httpx

from app.services.connectors.base import ConnectorError
from app.services.provider_client import guarded_http_client

TIMEOUT = 30.0


def client() -> httpx.AsyncClient:
	# Private addresses are reached only where the operator allows it (ALLOW_INTERNAL_PROVIDER_ENDPOINTS).
	return guarded_http_client(internal=True, timeout=TIMEOUT)


async def get(http: httpx.AsyncClient, url: str, headers: dict[str, str], limit: int) -> tuple[int, httpx.Headers, bytes]:
	"""Status, headers and body. A body longer than ``limit`` is cut one byte past it, so the caller can tell."""
	try:
		async with http.stream("GET", url, headers=headers) as response:
			body = bytearray()
			async for chunk in response.aiter_bytes():
				body += chunk
				if len(body) > limit:
					break
			return response.status_code, response.headers, bytes(body[: limit + 1])
	except httpx.HTTPError as exc:
		raise ConnectorError(f"The server could not be reached ({type(exc).__name__}).") from exc
