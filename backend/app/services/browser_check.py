"""Which data protection rules the browser extension can run on typed text, on the person's computer."""

from __future__ import annotations

import regex

# Constructs JavaScript rejects or reads differently than Python: named groups, inline flags, \A and \Z, atomic groups,
# possessive quantifiers, POSIX classes.
_PYTHON_ONLY = regex.compile(r"\(\?P|\(\?[aiLmsux-]+[:)]|\\[AZG]|\(\?>|[*+?}]\+|\[\[:")


def why_not_in_browser(kind: str, config: dict, applies_to: str) -> str | None:
	"""None when the extension can run the rule; otherwise the sentence to show the administrator."""
	if applies_to == "answers":
		return "The browser only sees what a person types, not the answers"
	if kind == "documents":
		return "Copies of documents cannot be checked in the browser"
	if kind == "builtin" and config.get("detector") in ("names", "health"):
		return "Names and health data are checked on the server only"
	if kind == "regex" and _PYTHON_ONLY.search(config.get("pattern", "")):
		return "This pattern uses a construct the browser reads differently"
	return None
