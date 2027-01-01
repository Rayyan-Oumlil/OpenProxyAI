"""What every connector does: list what is there, and hand over one item's bytes.

To add a source, write a class with these two methods and a ``validate`` for its settings, and register it in
``connectors.KINDS``. A connector never writes to the system it reads.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

MAX_ITEMS = 2000  # a source with more is refused: a partial copy would look like a complete one


class ConnectorError(Exception):
	"""Why the source could not be read, in one sentence that may be shown to an admin. Never holds a credential."""


@dataclass(frozen=True)
class Entry:
	id: str  # stable within the source
	name: str
	revision: str | None  # changes when the content does; None when only reading it would tell
	data: bytes | None = None  # set when listing already fetched it
	format: str = ""  # ".txt", ".pdf" or ".docx" when the name does not say


class Connector(Protocol):
	async def list(self) -> list[Entry]: ...

	async def fetch(self, entry: Entry) -> bytes: ...


def too_many() -> ConnectorError:
	return ConnectorError(f"The source holds more than {MAX_ITEMS} files. Point it at a smaller part.")
