"""Web pages: the addresses given and, if asked, the pages they link to on the same site and below the same path.

``robots.txt`` is respected. A redirect is followed only to the same host, and every hop goes through the guarded client.
"""

from __future__ import annotations

import uuid
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings
from app.services import text_extraction
from app.services.connectors import http
from app.services.connectors.base import ConnectorError, Entry

AGENT = "OpenProxyAI-knowledge"
MAX_PAGES = 200
MAX_REDIRECTS = 3
_SKIPPED = {"script", "style", "nav", "header", "footer", "aside", "noscript", "svg", "form", "template"}
_BLOCKS = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "ul", "ol", "pre"}
_FORMATS = {"text/plain": ".txt", "text/markdown": ".txt", "application/pdf": ".pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"}


class Config(BaseModel):
	model_config = ConfigDict(extra="forbid")

	urls: list[str] = Field(min_length=1, max_length=20)
	follow_links: bool = False
	max_pages: int = Field(default=50, ge=1, le=MAX_PAGES)

	@field_validator("urls")
	@classmethod
	def _addresses(cls, values: list[str]) -> list[str]:
		allowed = ("https", "http") if settings.ALLOW_INTERNAL_PROVIDER_ENDPOINTS else ("https",)
		for value in values:
			parts = urlsplit(value)
			if parts.scheme not in allowed or not parts.hostname or parts.username or len(value) > 500:
				raise ValueError("Each address must be a full https address")
		return values


class Secret(BaseModel):
	model_config = ConfigDict(extra="forbid")


class _Page(HTMLParser):
	"""The words a reader would see in a page's body, and its links."""

	def __init__(self) -> None:
		super().__init__(convert_charrefs=True)
		self.parts: list[str] = []
		self.links: list[str] = []
		self._hidden = 0

	def handle_starttag(self, tag, attrs):
		if tag == "a":
			href = dict(attrs).get("href")
			if href:
				self.links.append(href)
		if tag in _SKIPPED:
			self._hidden += 1
		elif tag in _BLOCKS:
			self.parts.append("\n")

	def handle_endtag(self, tag):
		if tag in _SKIPPED:
			self._hidden = max(0, self._hidden - 1)
		elif tag in _BLOCKS:
			self.parts.append("\n")

	def handle_data(self, data):
		if not self._hidden:
			self.parts.append(data)

	def text(self) -> str:
		lines = (" ".join(line.split()) for line in "".join(self.parts).split("\n"))
		return "\n\n".join(line for line in lines if line)


def _below(url: str, start: str) -> bool:
	"""On the same site, and under the folder of the starting address."""
	page, root = urlsplit(url), urlsplit(start)
	folder = root.path[: root.path.rfind("/") + 1] or "/"
	return (page.scheme, page.netloc) == (root.scheme, root.netloc) and (page.path or "/").startswith(folder)


class Web:
	def __init__(self, org_id: uuid.UUID, config: Config, secret: Secret) -> None:
		self._config = config
		self._robots: dict[str, RobotFileParser] = {}

	async def _allowed(self, client, url: str) -> bool:
		parts = urlsplit(url)
		site = f"{parts.scheme}://{parts.netloc}"
		if site not in self._robots:
			status, _, body = await http.get(client, site + "/robots.txt", {"User-Agent": AGENT}, 500_000)
			rules = RobotFileParser()
			# A site with no robots file allows everything; one that cannot serve it is not read.
			if status >= 500:
				rules.disallow_all = True
			else:
				rules.parse(body.decode("utf-8", "replace").splitlines() if status == 200 else [])
			self._robots[site] = rules
		return self._robots[site].can_fetch(AGENT, url)

	async def _page(self, client, url: str) -> tuple[str, str, bytes]:
		"""Final address, media type and body."""
		for _ in range(MAX_REDIRECTS + 1):
			if not await self._allowed(client, url):
				raise ConnectorError("The site's robots.txt does not allow this page.")
			status, headers, body = await http.get(client, url, {"User-Agent": AGENT}, text_extraction.MAX_FILE_BYTES)
			if status in (301, 302, 303, 307, 308):
				target = urljoin(url, headers.get("location", ""))
				if urlsplit(target).netloc != urlsplit(url).netloc or urlsplit(target).scheme not in ("http", "https"):
					raise ConnectorError("The page redirects to another site.")
				url = target
				continue
			if status != 200:
				raise ConnectorError(f"The page answered {status}.")
			return url, headers.get("content-type", "").split(";")[0].strip().lower(), body
		raise ConnectorError("The page redirects too many times.")

	async def list(self) -> list[Entry]:
		queue = [(url, url) for url in dict.fromkeys(self._config.urls)]
		seen = {url for url, _ in queue}
		found: dict[str, Entry] = {}
		failures: list[str] = []
		async with http.client() as client:
			while queue and len(found) < self._config.max_pages:
				url, start = queue.pop(0)
				try:
					final, media, body = await self._page(client, url)
				except ConnectorError as exc:
					# A starting address that fails stops the sync: going on would remove everything it used to hold.
					if url in self._config.urls:
						raise
					failures.append(str(exc))
					continue
				if media in ("text/html", "application/xhtml+xml"):
					page = _Page()
					page.feed(body.decode("utf-8", "replace"))
					data, suffix = page.text().encode(), ".txt"
					if self._config.follow_links:
						for link in page.links:
							target = urldefrag(urljoin(final, link))[0]
							if target not in seen and _below(target, start) and len(seen) < MAX_PAGES * 3:
								seen.add(target)
								queue.append((target, start))
				elif media in _FORMATS:
					data, suffix = body, _FORMATS[media]
				else:
					continue
				found[final] = Entry(id=final, name=final, revision=None, data=data, format=suffix)
		return list(found.values())

	async def fetch(self, entry: Entry) -> bytes:
		assert entry.data is not None
		return entry.data
