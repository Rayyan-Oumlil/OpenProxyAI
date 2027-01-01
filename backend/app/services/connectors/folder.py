"""Files in a folder on the gateway's own disk (or a share mounted there).

The operator sets ``KNOWLEDGE_FOLDER_ROOT``; each organization reads only below ``<root>/<organization id>``, so one
organization cannot name another's files. Links that lead outside that folder are not followed.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.config import settings
from app.services import text_extraction
from app.services.connectors.base import MAX_ITEMS, ConnectorError, Entry, too_many


class Config(BaseModel):
	model_config = ConfigDict(extra="forbid")

	path: str = Field(default="", max_length=500)  # below the organization's folder


class Secret(BaseModel):
	model_config = ConfigDict(extra="forbid")


class Folder:
	def __init__(self, org_id: uuid.UUID, config: Config, secret: Secret) -> None:
		self._org_id, self._path = org_id, config.path

	def _base(self) -> tuple[Path, Path]:
		"""The organization's folder, and the part of it this source reads."""
		if not settings.KNOWLEDGE_FOLDER_ROOT:
			raise ConnectorError("Folder sources are off on this installation: KNOWLEDGE_FOLDER_ROOT is not set.")
		home = (Path(settings.KNOWLEDGE_FOLDER_ROOT) / str(self._org_id)).resolve()
		chosen = (home / self._path).resolve()
		if not chosen.is_relative_to(home):
			raise ConnectorError("The path leads outside your organization's folder.")
		if not chosen.is_dir():
			raise ConnectorError("There is no such folder.")
		return home, chosen

	def _walk(self) -> list[Entry]:
		home, chosen = self._base()
		found: list[Entry] = []
		for directory, _, names in os.walk(chosen):
			for name in sorted(names):
				path = Path(directory) / name
				if name.startswith(".") or not text_extraction.supported(name) or not path.resolve().is_relative_to(home):
					continue
				stat = path.stat()
				relative = path.relative_to(chosen).as_posix()
				found.append(Entry(id=relative, name=relative, revision=f"{stat.st_mtime_ns}-{stat.st_size}"))
				if len(found) > MAX_ITEMS:
					raise too_many()
		return found

	def _read(self, entry: Entry) -> bytes:
		home, chosen = self._base()
		path = (chosen / entry.id).resolve()
		if not path.is_relative_to(home):
			raise ConnectorError("The file leads outside your organization's folder.")
		with path.open("rb") as file:
			return file.read(text_extraction.size_limit(entry.name) + 1)

	async def list(self) -> list[Entry]:
		try:
			return await asyncio.to_thread(self._walk)
		except OSError as exc:
			raise ConnectorError(f"The folder could not be read ({type(exc).__name__}).") from exc

	async def fetch(self, entry: Entry) -> bytes:
		try:
			return await asyncio.to_thread(self._read, entry)
		except OSError as exc:
			raise ConnectorError(f"The file could not be read ({type(exc).__name__}).") from exc
