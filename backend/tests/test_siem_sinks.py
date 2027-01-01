"""Splunk HTTP Event Collector and Microsoft Sentinel delivery, against a stand-in transport that records requests."""

import json
import uuid

import httpx
import pytest

from app.config import settings
from app.services import siem_cloud, telemetry as tm
from app.services.security_events import SecurityEvent

EVENT = SecurityEvent("AI-DLP-BLOCK", org_id=uuid.uuid4(), reason="pii_detected", details={"model": "openai/gpt-6-luna"})


@pytest.fixture
def requests(monkeypatch) -> list[httpx.Request]:
	seen: list[httpx.Request] = []

	def handle(request: httpx.Request) -> httpx.Response:
		seen.append(request)
		if request.url.host == "login.microsoftonline.com":
			return httpx.Response(200, json={"access_token": f"token-{len(seen)}", "expires_in": 3600})
		if request.url.host == "refused.example.com":
			return httpx.Response(403, json={"text": "Invalid token", "code": 4})
		return httpx.Response(204 if "dataCollectionRules" in request.url.path else 200)

	monkeypatch.setattr(siem_cloud, "TRANSPORT", httpx.MockTransport(handle))
	return seen


@pytest.fixture
def splunk(monkeypatch):
	for name, value in (("SIEM_SPLUNK_HEC_URL", "https://splunk.example.com:8088"), ("SIEM_SPLUNK_HEC_TOKEN", "hec-value"), ("SIEM_SPLUNK_INDEX", "")):
		monkeypatch.setattr(settings, name, value)


@pytest.fixture
def sentinel(monkeypatch):
	for name, value in (
		("SIEM_SENTINEL_TENANT_ID", "11111111-2222-3333-4444-555555555555"), ("SIEM_SENTINEL_CLIENT_ID", "app-id"),
		("SIEM_SENTINEL_CLIENT_SECRET", "app-value"), ("SIEM_SENTINEL_ENDPOINT", "https://opx.canadacentral-1.ingest.monitor.azure.com"),
		("SIEM_SENTINEL_DCR_ID", "dcr-0123456789abcdef0123456789abcdef"), ("SIEM_SENTINEL_STREAM", "Custom-OpenProxyAI"),
	):
		monkeypatch.setattr(settings, name, value)


def _exporter(kind: str, fmt: str) -> tm.SiemExporter:
	return tm.SiemExporter(fmt, tm.build_sink(kind), syslog_framing=False, max_queue=10)


async def _send(exporter: tm.SiemExporter, *events: SecurityEvent) -> None:
	await exporter.deliver(list(events))


async def test_splunk_gets_one_request_with_an_envelope_per_event(requests, splunk):
	await _send(_exporter("splunk_hec", "json"), EVENT, EVENT)
	[request] = requests
	assert str(request.url) == "https://splunk.example.com:8088/services/collector/event"
	assert request.headers["authorization"] == "Splunk hec-value"
	first, second = [json.loads(line) for line in request.content.decode().splitlines()]
	assert first == second
	assert (first["source"], first["sourcetype"], first["event"]["event"]) == ("openproxyai", "openproxyai:security", "AI-DLP-BLOCK")
	assert first["time"] == pytest.approx(EVENT.timestamp.timestamp(), abs=0.001)
	assert "index" not in first


async def test_splunk_can_carry_cef_into_a_named_index(requests, splunk, monkeypatch):
	monkeypatch.setattr(settings, "SIEM_SPLUNK_INDEX", "ai")
	await _send(_exporter("splunk_hec", "cef"), EVENT)
	sent = json.loads(requests[0].content)
	assert sent["sourcetype"] == "cef" and sent["event"].startswith("CEF:0|OpenProxyAI|") and sent["index"] == "ai"


async def test_sentinel_signs_in_once_and_posts_an_array_to_the_stream(requests, sentinel):
	exporter = _exporter("sentinel", "json")
	await _send(exporter, EVENT)
	await _send(exporter, EVENT, EVENT)
	token, first, second = requests
	assert str(token.url) == "https://login.microsoftonline.com/11111111-2222-3333-4444-555555555555/oauth2/v2.0/token"
	form = dict(httpx.QueryParams(token.content.decode()))
	assert form == {"client_id": "app-id", "client_secret": "app-value", "scope": "https://monitor.azure.com//.default", "grant_type": "client_credentials"}
	assert str(first.url) == (
		"https://opx.canadacentral-1.ingest.monitor.azure.com/dataCollectionRules/dcr-0123456789abcdef0123456789abcdef"
		"/streams/Custom-OpenProxyAI?api-version=2023-01-01"
	)
	assert first.headers["authorization"] == second.headers["authorization"] == "Bearer token-1"
	[row] = json.loads(first.content)
	assert row["TimeGenerated"] == EVENT.timestamp.isoformat() and row["event"] == "AI-DLP-BLOCK" and row["detail_model"] == "openai/gpt-6-luna"
	assert len(json.loads(second.content)) == 2


async def test_a_refused_delivery_raises_so_it_is_counted(requests, splunk, monkeypatch):
	monkeypatch.setattr(settings, "SIEM_SPLUNK_HEC_URL", "https://refused.example.com")
	with pytest.raises(httpx.HTTPStatusError):
		await _send(_exporter("splunk_hec", "json"), EVENT)


@pytest.mark.parametrize(
	("kind", "change"),
	[
		("splunk_hec", {"SIEM_SPLUNK_HEC_URL": "http://splunk.example.com:8088"}),
		("splunk_hec", {"SIEM_SPLUNK_HEC_TOKEN": ""}),
		("sentinel", {"SIEM_SENTINEL_ENDPOINT": ""}),
		("sentinel", {"SIEM_SENTINEL_TENANT_ID": "../other"}),
		("sentinel", {"AIRGAP_MODE": True}),
	],
)
def test_a_half_set_up_destination_fails_at_startup(splunk, sentinel, monkeypatch, kind, change):
	for name, value in change.items():
		monkeypatch.setattr(settings, name, value)
	with pytest.raises(ValueError):
		tm.build_sink(kind)


def test_sentinel_needs_json(sentinel):
	with pytest.raises(ValueError, match="SIEM_FORMAT=json"):
		_exporter("sentinel", "cef")
