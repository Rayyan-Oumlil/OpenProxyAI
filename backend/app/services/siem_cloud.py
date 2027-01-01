"""SIEM destinations with their own HTTP intake: Splunk HTTP Event Collector and Microsoft Sentinel.

Both are addresses the operator sets in the environment, never a request body. They must be https, redirects are not
followed, and a half set up destination stops the gateway from starting.
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import time
import uuid
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.services.security_events import SecurityEvent, to_cef

TIMEOUT_SECONDS = 5.0
LOGIN_HOST = "https://login.microsoftonline.com"
MONITOR_SCOPE = "https://monitor.azure.com//.default"  # the double slash is Microsoft's own
LOGS_API_VERSION = "2023-01-01"
TRANSPORT: httpx.AsyncBaseTransport | None = None  # replaced in tests
_HOST = socket.gethostname()


def _https(name: str) -> str:
	url = str(getattr(settings, name)).strip().rstrip("/")
	if urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
		raise ValueError(f"{name} must be an https address")
	return url


def _required(name: str) -> str:
	value = str(getattr(settings, name)).strip()
	if not value:
		raise ValueError(f"{name} is required for this SIEM_SINK")
	return value


def _matching(name: str, pattern: str) -> str:
	value = _required(name)
	if not re.fullmatch(pattern, value):
		raise ValueError(f"{name} has an unexpected shape")
	return value


def _client(verify: ssl.SSLContext | bool = True) -> httpx.AsyncClient:
	return httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, verify=verify, transport=TRANSPORT)


class SplunkHecSink:
	formats = ("json", "cef")

	def __init__(self) -> None:
		self._url = _https("SIEM_SPLUNK_HEC_URL") + "/services/collector/event"
		self._headers = {"Authorization": f"Splunk {_required('SIEM_SPLUNK_HEC_TOKEN')}"}
		self._index = settings.SIEM_SPLUNK_INDEX.strip()
		ca = settings.SIEM_SPLUNK_CA_FILE.strip()
		self._verify = ssl.create_default_context(cafile=ca) if ca else True
		self._client: httpx.AsyncClient | None = None

	def render(self, event: SecurityEvent, fmt: str) -> str:
		envelope = {
			"time": round(event.timestamp.timestamp(), 3), "host": _HOST, "source": "openproxyai",
			"sourcetype": "cef" if fmt == "cef" else "openproxyai:security",
			"event": to_cef(event) if fmt == "cef" else event.as_dict(),
		}
		if self._index:
			envelope["index"] = self._index
		return json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))

	async def send(self, lines: list[str]) -> None:
		self._client = self._client or _client(self._verify)
		response = await self._client.post(self._url, content="\n".join(lines).encode(), headers=self._headers)
		response.raise_for_status()

	async def close(self) -> None:
		if self._client is not None:
			await self._client.aclose()
			self._client = None


class SentinelSink:
	"""Azure Monitor Logs Ingestion API, into the table a data collection rule writes for the Sentinel workspace."""

	formats = ("json",)

	def __init__(self) -> None:
		if settings.AIRGAP_MODE:
			raise ValueError("SIEM_SINK=sentinel is a cloud service and is not allowed with AIRGAP_MODE")
		tenant = _required("SIEM_SENTINEL_TENANT_ID")
		self._token_url = f"{LOGIN_HOST}/{uuid.UUID(tenant)}/oauth2/v2.0/token"
		self._form = {
			"client_id": _required("SIEM_SENTINEL_CLIENT_ID"), "client_secret": _required("SIEM_SENTINEL_CLIENT_SECRET"),
			"scope": MONITOR_SCOPE, "grant_type": "client_credentials",
		}
		rule = _matching("SIEM_SENTINEL_DCR_ID", r"dcr-[0-9a-f]{32}")
		stream = _matching("SIEM_SENTINEL_STREAM", r"[A-Za-z0-9_-]{1,64}")
		self._url = f"{_https('SIEM_SENTINEL_ENDPOINT')}/dataCollectionRules/{rule}/streams/{stream}?api-version={LOGS_API_VERSION}"
		self._client: httpx.AsyncClient | None = None
		self._token = ""
		self._expires = 0.0

	def render(self, event: SecurityEvent, fmt: str) -> str:
		return json.dumps({"TimeGenerated": event.timestamp.isoformat(), **event.as_dict()}, ensure_ascii=False, separators=(",", ":"))

	async def _bearer(self, client: httpx.AsyncClient) -> str:
		if time.monotonic() >= self._expires:
			response = await client.post(self._token_url, data=self._form)
			response.raise_for_status()
			data = response.json()
			self._token, self._expires = data["access_token"], time.monotonic() + float(data.get("expires_in", 0)) - 60
		return self._token

	async def send(self, lines: list[str]) -> None:
		self._client = self._client or _client()
		headers = {"Authorization": f"Bearer {await self._bearer(self._client)}", "Content-Type": "application/json"}
		response = await self._client.post(self._url, content=f"[{','.join(lines)}]".encode(), headers=headers)
		if response.status_code == 401:
			self._expires = 0.0  # a rotated secret or an early expiry: sign in again next time
		response.raise_for_status()

	async def close(self) -> None:
		if self._client is not None:
			await self._client.aclose()
			self._client = None
