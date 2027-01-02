"""What an answer can do to the person or program reading it. Each check removes the dangerous part and keeps the rest.

``links``: a URL a reader's screen loads by itself, or that carries data in it, is the usual way an injected instruction
sends a conversation out. ``hidden_text``: characters nobody sees but a model reads. ``active_html``: markup that runs.
"""

import re
from collections.abc import Iterable

CHECKS = ("links", "hidden_text", "active_html")
REMOVED_LINK = "[link removed]"
REMOVED_MARKUP = "[markup removed]"
MAX_QUERY = 64  # a longer query or fragment on a link is treated as data being carried out

_IMAGE = re.compile(r"!\[([^\]\n]*)\]\(\s*<?((?:https?:)?//[^)\s>]+)>?[^)\n]*\)", re.IGNORECASE)
_HTML_LOADER = re.compile(r"<(?:img|iframe|source|video|audio|embed|object|link)\b[^>]*?\b(?:src|href|data)\s*=\s*[\"']?((?:https?:)?//[^\"'\s>]+)[^>]*>", re.IGNORECASE)
_URL = re.compile(r"(?:https?:)?//[^\s<>()\"'\]]+", re.IGNORECASE)
# Tag characters, zero width characters, and direction overrides
_HIDDEN = re.compile("[\U000e0000-\U000e007f\u200b\u2060\u2062\u2063\u2064\ufeff\u202a-\u202e\u2066-\u2069]")
_ACTIVE = re.compile(
	r"<script\b.*?(?:</script\s*>|\Z)|<(?:iframe|object|embed)\b[^>]*>|\son[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)(?=[^<]*>)|javascript:[^\s\"')>]*",
	re.IGNORECASE | re.DOTALL,
)
_FENCE = re.compile(r"(```.*?(?:```|\Z)|`[^`\n]*`)", re.DOTALL)  # code shown as code does not run


def _host(url: str) -> str:
	return url.split("//", 1)[1].split("/")[0].split("?")[0].split("#")[0].rsplit("@", 1)[-1].split(":")[0].lower()


def _allowed(url: str, hosts: Iterable[str]) -> bool:
	host = _host(url)
	return any(host == h or host.endswith(f".{h}") for h in (h.strip().lower() for h in hosts) if h)


def _links(text: str, allowed_hosts: list[str]) -> str:
	def drop_loaded(match: re.Match) -> str:
		return match.group(0) if _allowed(match.group(match.lastindex), allowed_hosts) else REMOVED_LINK

	def drop_carrier(match: re.Match) -> str:
		url = match.group(0)
		carried = url.partition("?")[2] or url.partition("#")[2]
		return REMOVED_LINK if len(carried) > MAX_QUERY and not _allowed(url, allowed_hosts) else url

	return _URL.sub(drop_carrier, _HTML_LOADER.sub(drop_loaded, _IMAGE.sub(drop_loaded, text)))


def _outside_code(text: str, change) -> str:
	return "".join(part if i % 2 else change(part) for i, part in enumerate(_FENCE.split(text)))


def clean(text: str, checks: Iterable[str], allowed_hosts: list[str] | None = None) -> tuple[str, list[str]]:
	"""The text with what the chosen checks find removed, and which checks found something."""
	found: list[str] = []
	steps = {
		"hidden_text": lambda t: _HIDDEN.sub("", t),
		"links": lambda t: _outside_code(t, lambda part: _links(part, allowed_hosts or [])),
		"active_html": lambda t: _outside_code(t, lambda part: _ACTIVE.sub(REMOVED_MARKUP, part)),
	}
	for name in ("hidden_text", "links", "active_html"):
		if name in checks:
			changed = steps[name](text)
			if changed != text:
				found.append(name)
				text = changed
	return text, found
