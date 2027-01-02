"""Claude Code signed in to a Claude plan, sent on with the caller's own login.

Anthropic does not let a product route requests through other people's plan credentials, so this serves only the accounts
named in ``CLAUDE_PLAN_EMAILS``. The login is held for the length of the request: never stored, never logged.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.config import settings

# The gateway key travels here, because Authorization carries the login.
KEY_HEADER = "x-openproxyai-key"

# Named, not everything: a cookie or a forwarding header must never reach the provider.
_SENT_ON = ("authorization", "user-agent", "x-app")
_SENT_ON_PREFIXES = ("anthropic-", "x-stainless-", "x-claude-code-")
_RELAYED = ("retry-after", "x-should-retry", "request-id")
_RELAYED_PREFIX = "anthropic-ratelimit-"


def has_login(authorization: str | None) -> bool:
	scheme, _, token = (authorization or "").partition(" ")
	token = token.strip()
	return scheme.lower() == "bearer" and bool(token) and not token.startswith("opai_")


def allowed(email: str) -> bool:
	named = {entry.strip().lower() for entry in settings.CLAUDE_PLAN_EMAILS.split(",") if entry.strip()}
	return email.strip().lower() in named


def forwarded(headers: Mapping[str, str]) -> dict[str, str]:
	"""What of the client's request headers goes to the provider."""
	return {name: value for name, value in headers.items() if name in _SENT_ON or name.startswith(_SENT_ON_PREFIXES)}


def relayed(headers: Mapping[str, str]) -> dict[str, str]:
	"""What of the provider's response headers goes back: Claude Code reads the plan's limits from them."""
	return {name: value for name, value in headers.items() if name in _RELAYED or name.startswith(_RELAYED_PREFIX)}
