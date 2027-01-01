"""Tool names from free text: the characters agents accept, unique, and never containing the gateway's separator."""

from __future__ import annotations

import re

MAX_NAME = 64


def tool_name(text: str, taken: set[str]) -> str:
	base = re.sub(r"_{2,}", "_", re.sub(r"[^A-Za-z0-9_-]+", "_", text)).strip("_-")[:MAX_NAME] or "operation"
	name, n = base, 1
	while name in taken:
		n += 1
		suffix = f"_{n}"
		name = base[: MAX_NAME - len(suffix)] + suffix
	taken.add(name)
	return name
