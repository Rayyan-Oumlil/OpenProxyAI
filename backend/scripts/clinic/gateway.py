"""The real gateway, with one demo-only exception: it may reach the clinic's tool server inside compose.

The product only calls MCP servers over public HTTPS (app/utils/ssrf.py). That guard is not changed; this
entrypoint lets exactly one URL through, and refuses to start outside development.
"""

import asyncio
import socket
from urllib.parse import urlparse

from app.config import settings
from app.main import app
from app.services import mcp_client
from scripts.clinic.tools import SERVER_URL

if settings.APP_ENV != "development":
	raise RuntimeError("scripts.clinic.gateway is demo code: it only runs with APP_ENV=development")

_resolve_public_ip = mcp_client.resolve_public_ip


async def _resolve(url: str) -> str | None:
	if url == SERVER_URL:
		return await asyncio.to_thread(socket.gethostbyname, urlparse(url).hostname)
	return await _resolve_public_ip(url)


mcp_client.resolve_public_ip = _resolve

__all__ = ["app"]
