"""Calls made in the provider's own shape, Anthropic's Messages API first. The body goes as it was sent, so a newer field or beta is never dropped on the way."""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BASE = "https://api.anthropic.com"
DEFAULT_VERSION = "2023-06-01"
TIMEOUT = httpx.Timeout(600.0, connect=5.0)


class UpstreamError(Exception):
	"""A refusal from the provider, kept whole so the client sees what the provider said."""

	def __init__(self, status_code: int, body: Any) -> None:
		super().__init__(f"The provider answered {status_code}")
		self.status_code = status_code
		self.body = body


async def open_stream(client: httpx.AsyncClient, url: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[httpx.AsyncClient, httpx.Response]:
	"""An open response the caller must close (``close``). A refusal is raised, already closed."""
	try:
		response = await client.send(client.build_request("POST", url, json=body, headers=headers), stream=True)
		if response.status_code >= 300:
			await response.aread()
			try:
				detail = response.json()
			except ValueError:
				detail = None
			raise UpstreamError(response.status_code, detail)
	except BaseException:
		await client.aclose()
		raise
	return client, response


async def send(api_key: str, body: dict[str, Any], version: str | None, beta: str | None, query: str = "") -> tuple[httpx.AsyncClient, httpx.Response]:
	headers = {"x-api-key": api_key, "anthropic-version": version or DEFAULT_VERSION, "content-type": "application/json"}
	if beta:
		headers["anthropic-beta"] = beta
	base = (os.environ.get("ANTHROPIC_API_BASE") or DEFAULT_BASE).rstrip("/")
	url = f"{base}/v1/messages" + (f"?{query}" if query else "")
	return await open_stream(httpx.AsyncClient(timeout=TIMEOUT), url, body, headers)


async def close(client: httpx.AsyncClient, response: httpx.Response) -> None:
	try:
		await response.aclose()
	finally:
		await client.aclose()
