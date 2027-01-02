"""What each connector reads, and what it refuses to reach."""

import uuid

import httpx
import pytest

from app.config import settings
from app.services import connectors
from app.services.connectors import ConnectorError, http

ORG = uuid.uuid4()


def served(monkeypatch, handler) -> list[httpx.Request]:
	"""Answer the connectors' requests from ``handler``, keeping what they sent."""
	seen: list[httpx.Request] = []

	def keep(request: httpx.Request) -> httpx.Response:
		seen.append(request)
		return handler(request)

	monkeypatch.setattr(http, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(keep)))
	return seen


@pytest.fixture
def root(monkeypatch, tmp_path):
	monkeypatch.setattr(settings, "KNOWLEDGE_FOLDER_ROOT", str(tmp_path))
	(tmp_path / str(ORG) / "policies").mkdir(parents=True)
	return tmp_path


async def test_a_folder_source_reads_the_organizations_own_folder_only(root):
	(root / str(ORG) / "policies" / "a.txt").write_text("one")
	(root / str(ORG) / "policies" / "skip.exe").write_text("x")
	(root / "outside.txt").write_text("another organization's file")
	try:
		(root / str(ORG) / "policies" / "link.txt").symlink_to(root / "outside.txt")
	except OSError:
		pass  # no rights to make links here: the other checks still run
	source = connectors.build("folder", ORG, {"path": "policies"}, {})
	[entry] = await source.list()
	assert entry.name == "a.txt" and await source.fetch(entry) == b"one"
	for path in ("..", "../..", "/etc"):
		with pytest.raises(ConnectorError):
			await connectors.build("folder", ORG, {"path": path}, {}).list()


async def test_folder_sources_are_off_until_the_operator_names_a_root(monkeypatch):
	monkeypatch.setattr(settings, "KNOWLEDGE_FOLDER_ROOT", "")
	with pytest.raises(ConnectorError, match="KNOWLEDGE_FOLDER_ROOT"):
		await connectors.build("folder", ORG, {}, {}).list()


S3_CONFIG = {"endpoint": "https://storage.example.com", "bucket": "docs", "prefix": "hr/"}
S3_SECRET = {"access_key_id": "test-key", "secret_access_key": uuid.uuid4().hex}


def _listing(keys: list[str], token: str | None) -> str:
	items = "".join(f"<Contents><Key>{k}</Key><ETag>\"e-{k}\"</ETag></Contents>" for k in keys)
	more = f"<IsTruncated>true</IsTruncated><NextContinuationToken>{token}</NextContinuationToken>" if token else "<IsTruncated>false</IsTruncated>"
	return f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{items}{more}</ListBucketResult>'


async def test_s3_lists_every_page_and_signs_each_request(monkeypatch):
	def answer(request):
		if request.url.params.get("list-type"):
			second = request.url.params.get("continuation-token") == "next"
			return httpx.Response(200, text=_listing(["hr/b.txt"], None) if second else _listing(["hr/a b.txt", "hr/dir/", "hr/c.bin"], "next"))
		return httpx.Response(200, content=b"body")

	seen = served(monkeypatch, answer)
	source = connectors.build("s3", ORG, S3_CONFIG, S3_SECRET)
	entries = await source.list()
	assert [(e.id, e.revision) for e in entries] == [("hr/a b.txt", "e-hr/a b.txt"), ("hr/b.txt", "e-hr/b.txt")]
	assert await source.fetch(entries[0]) == b"body"
	assert seen[-1].url.raw_path == b"/docs/hr/a%20b.txt"
	for request in seen:
		assert request.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=test-key/")
		assert S3_SECRET["secret_access_key"] not in str(request.headers)


async def test_a_refused_key_is_said_without_repeating_it(monkeypatch):
	served(monkeypatch, lambda request: httpx.Response(403))
	with pytest.raises(ConnectorError) as refused:
		await connectors.build("s3", ORG, S3_CONFIG, S3_SECRET).list()
	assert "403" in str(refused.value) and S3_SECRET["secret_access_key"] not in str(refused.value)


@pytest.mark.parametrize(
	("kind", "config", "secret"),
	[
		("s3", {**S3_CONFIG, "endpoint": "http://storage.example.com"}, S3_SECRET),
		("s3", {**S3_CONFIG, "endpoint": "https://storage.example.com/path"}, S3_SECRET),
		("s3", S3_CONFIG, {}),
		("web", {"urls": ["http://example.com"]}, {}),
		("web", {"urls": ["file:///etc/passwd"]}, {}),
		("web", {"urls": []}, {}),
		("ftp", {}, {}),
	],
)
def test_settings_that_are_not_accepted(monkeypatch, kind, config, secret):
	monkeypatch.setattr(settings, "ALLOW_INTERNAL_PROVIDER_ENDPOINTS", False)
	with pytest.raises(ValueError):
		connectors.validate(kind, config, secret)


def _site(pages: dict[str, tuple[str, str]], robots: str = ""):
	def answer(request):
		path = request.url.path
		if path == "/robots.txt":
			return httpx.Response(200, text=robots) if robots else httpx.Response(404)
		if path not in pages:
			return httpx.Response(404)
		media, body = pages[path]
		if media == "redirect":
			return httpx.Response(302, headers={"location": body})
		return httpx.Response(200, text=body, headers={"content-type": media})

	return answer


PAGE = ("text/html", "<html><head><script>secretScript()</script></head><body><nav>menu</nav><h1>Refunds</h1>"
        "<p>Refunds take ten days.</p><a href='two.html#top'>next</a><a href='/other/x.html'>up</a>"
        "<a href='https://elsewhere.example/y'>away</a><a href='private.html'>no</a></body></html>")


async def test_the_web_connector_reads_the_words_and_stays_below_the_start(monkeypatch):
	pages = {"/docs/one.html": PAGE, "/docs/two.html": ("text/plain", "Appeals go to Legal."), "/docs/private.html": ("text/plain", "no")}
	seen = served(monkeypatch, _site(pages, "User-agent: *\nDisallow: /docs/private.html"))
	source = connectors.build("web", ORG, {"urls": ["https://example.com/docs/one.html"], "follow_links": True}, {})
	entries = await source.list()
	assert [e.name for e in entries] == ["https://example.com/docs/one.html", "https://example.com/docs/two.html"]
	first = (await source.fetch(entries[0])).decode()
	assert "Refunds take ten days." in first and "secretScript" not in first and "menu" not in first
	assert {r.url.host for r in seen} == {"example.com"}
	assert "/other/x.html" not in {r.url.path for r in seen}


async def test_a_redirect_to_another_site_is_not_followed(monkeypatch):
	seen = served(monkeypatch, _site({"/a": ("redirect", "https://internal.example/x")}))
	with pytest.raises(ConnectorError, match="another site"):
		await connectors.build("web", ORG, {"urls": ["https://example.com/a"]}, {}).list()
	assert {r.url.host for r in seen} == {"example.com"}


async def test_a_private_address_is_refused_by_the_guard(monkeypatch):
	monkeypatch.setattr(settings, "ALLOW_INTERNAL_PROVIDER_ENDPOINTS", False)
	with pytest.raises(ConnectorError):
		await connectors.build("web", ORG, {"urls": ["https://127.0.0.1/"]}, {}).list()
