"""Internal MCP servers (private or plain http) behind the operator switch ALLOW_INTERNAL_MCP_SERVERS."""

import socket

import httpx
import pytest

from app.config import Settings, settings
from app.routes import mcp_servers as mcp_servers_route
from app.services import mcp_client
from tests.test_mcp_client import FakeUpstream
from tests.test_mcp_routes import AUTH, admin_api  # noqa: F401 - fixture

PRIVATE_IP = "10.0.0.5"

PRIVATE_URLS = [
	"http://tools.corp.internal:8100/mcp",
	"https://tools.corp.internal/mcp",
	"http://10.0.0.5/mcp",
]

FORBIDDEN_IPS = [
	"169.254.169.254",  # AWS, GCP, Azure metadata
	"169.254.0.7",
	"fe80::1",
	"224.0.0.1",
	"ff02::1",
	"0.0.0.0",
	"::",
	"fd00:ec2::254",  # AWS IPv6 metadata
	"fd20:ce::254",  # GCP IPv6 metadata
	"100.100.100.200",  # Alibaba metadata
	"192.0.0.192",  # Oracle metadata
	"168.63.129.16",  # Azure platform endpoint
	"::ffff:169.254.169.254",
	"64:ff9b::a9fe:a9fe",  # the metadata address behind NAT64
	"2002:a9fe:a9fe::1",  # and behind 6to4
]


@pytest.fixture
def dns(monkeypatch):
	"""Every hostname resolves to the given addresses; literals resolve to themselves. Records the lookups."""
	lookups: list[str] = []

	def install(*ips: str) -> list[str]:
		def getaddrinfo(host, port, *args, **kwargs):
			lookups.append(host)
			literal = host[0].isdigit() or ":" in host
			return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ([host] if literal else ips)]

		monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
		return lookups

	return install


@pytest.fixture
def upstream(monkeypatch):
	fake = FakeUpstream()
	monkeypatch.setattr(mcp_client, "_make_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake)))
	return fake


@pytest.fixture
def switch(monkeypatch):
	def set_to(value: bool) -> None:
		monkeypatch.setattr(settings, "ALLOW_INTERNAL_MCP_SERVERS", value)

	set_to(False)
	return set_to


def test_the_switch_is_off_by_default():
	assert Settings.model_fields["ALLOW_INTERNAL_MCP_SERVERS"].default is False


# ── connecting ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("url", PRIVATE_URLS + ["http://tools.example.com/mcp"])
async def test_off_refuses_private_and_plain_http_before_any_request(url, dns, upstream, switch):
	dns(PRIVATE_IP if "example.com" not in url else "93.184.216.34")
	with pytest.raises(mcp_client.McpUpstreamError, match="rejected"):
		await mcp_client.call_upstream(url, "Bearer t", "tools/list", {})
	assert upstream.requests == []


async def test_on_reaches_a_plain_http_server_at_the_validated_ip(dns, upstream, switch):
	switch(True)
	lookups = dns(PRIVATE_IP)
	result = await mcp_client.call_upstream("http://tools.corp.internal:8100/mcp", "Bearer t", "tools/list", {})
	assert result["echo"] == "tools/list"
	assert lookups == ["tools.corp.internal"]  # resolved once: a second answer cannot redirect the call
	assert upstream.requests
	for request in upstream.requests:
		assert str(request.url) == "http://10.0.0.5:8100/mcp"
		assert request.headers["host"] == "tools.corp.internal:8100"


async def test_on_keeps_tls_verification_against_the_name(dns, upstream, switch):
	switch(True)
	dns(PRIVATE_IP)
	await mcp_client.call_upstream("https://tools.corp.internal/mcp", None, "tools/list", {})
	for request in upstream.requests:
		assert request.url.host == PRIVATE_IP
		assert request.extensions["sni_hostname"] == "tools.corp.internal"


async def test_on_brackets_an_ipv6_literal_in_the_host_header(dns, upstream, switch):
	switch(True)
	dns()
	await mcp_client.call_upstream("http://[fd12::5]:8100/mcp", None, "tools/list", {})
	assert upstream.requests[0].headers["host"] == "[fd12::5]:8100"


@pytest.mark.parametrize("ip", FORBIDDEN_IPS)
async def test_on_still_refuses_link_local_multicast_unspecified_and_metadata(ip, dns, upstream, switch):
	switch(True)
	dns(ip)
	with pytest.raises(mcp_client.McpUpstreamError, match="rejected"):
		await mcp_client.call_upstream("http://sneaky.corp.internal/mcp", "Bearer t", "tools/list", {})
	assert upstream.requests == []


async def test_on_refuses_a_name_with_one_forbidden_answer(dns, upstream, switch):
	switch(True)
	dns(PRIVATE_IP, "169.254.169.254")
	with pytest.raises(mcp_client.McpUpstreamError, match="rejected"):
		await mcp_client.call_upstream("http://mixed.corp.internal/mcp", None, "tools/list", {})
	assert upstream.requests == []


async def test_turning_the_switch_off_cuts_off_registered_servers(dns, upstream, switch):
	switch(True)
	dns(PRIVATE_IP)
	await mcp_client.call_upstream("http://tools.corp.internal/mcp", None, "tools/list", {})
	sent = len(upstream.requests)
	switch(False)
	with pytest.raises(mcp_client.McpUpstreamError, match="rejected"):
		await mcp_client.call_upstream("http://tools.corp.internal/mcp", None, "tools/list", {})
	assert len(upstream.requests) == sent


# ── registering ──────────────────────────────────────────────────────────────


@pytest.fixture
def real_url_check(admin_api, monkeypatch):  # noqa: F811
	from app.utils.ssrf import is_safe_https_url

	monkeypatch.setattr(mcp_servers_route, "is_safe_https_url", is_safe_https_url)
	return admin_api


def _register(client, url: str):
	return client.post("/api/v1/mcp-servers", json={"name": "corp", "url": url}, headers=AUTH)


@pytest.mark.parametrize("url", PRIVATE_URLS)
def test_off_registration_refuses_and_names_the_setting(url, client, real_url_check, dns, switch):
	dns(PRIVATE_IP)
	response = _register(client, url)
	assert response.status_code == 400
	assert "ALLOW_INTERNAL_MCP_SERVERS" in response.json()["detail"]
	assert real_url_check.db.added == []


@pytest.mark.parametrize("url", PRIVATE_URLS)
def test_on_registration_accepts_private_and_plain_http(url, client, real_url_check, dns, switch):
	switch(True)
	dns(PRIVATE_IP)
	response = _register(client, url)
	assert response.status_code == 201, response.text
	assert real_url_check.db.added[0].url == url


@pytest.mark.parametrize(
	"url", ["http://169.254.169.254/latest", "http://100.100.100.200/mcp", "ftp://tools.corp.internal/mcp", "http://[fe80::1]/mcp"]
)
def test_on_registration_still_refuses_forbidden_targets(url, client, real_url_check, dns, switch):
	switch(True)
	dns(PRIVATE_IP)
	response = _register(client, url)
	assert response.status_code == 400
	assert real_url_check.db.added == []
