"""An app's own provider API key, sent on with its call: the call is checked and recorded, and the gateway never stores the key."""

from __future__ import annotations

from collections.abc import Mapping

# Named, not everything: a cookie, a forwarding header or the gateway key must never reach the provider.
_SENT_ON = {"anthropic": ("x-api-key", "user-agent", "x-app"), "openai": ("authorization", "user-agent")}
_SENT_ON_PREFIXES = {"anthropic": ("anthropic-", "x-stainless-"), "openai": ("openai-", "x-stainless-")}


def is_provider_key(value: str | None) -> bool:
	key = (value or "").strip()
	return bool(key) and not key.startswith("opai_")


def forwarded(provider: str, headers: Mapping[str, str]) -> dict[str, str]:
	"""What of the client's request headers goes to the provider."""
	return {name: value for name, value in headers.items() if name in _SENT_ON[provider] or name.startswith(_SENT_ON_PREFIXES[provider])}
