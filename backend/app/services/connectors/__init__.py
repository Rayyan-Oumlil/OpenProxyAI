"""The places knowledge can be read from. Each is a ``base.Connector`` with the settings and secret it takes."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.services.connectors import folder, s3, web
from app.services.connectors.base import MAX_ITEMS, Connector, ConnectorError, Entry


@dataclass(frozen=True)
class Kind:
	connector: type
	config: type[BaseModel]
	secret: type[BaseModel]


KINDS: dict[str, Kind] = {
	"folder": Kind(folder.Folder, folder.Config, folder.Secret),
	"s3": Kind(s3.S3, s3.Config, s3.Secret),
	"web": Kind(web.Web, web.Config, web.Secret),
}


def _said(exc: ValidationError) -> str:
	"""Which field is wrong and why, without the value: it may be a credential."""
	return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'value'}: {e['msg']}" for e in exc.errors())


def validate(kind: str, config: dict, secret: dict) -> tuple[dict, dict]:
	"""The settings and secret as they will be stored. Raises ValueError."""
	if kind not in KINDS:
		raise ValueError(f"There is no {kind!r} source")
	try:
		return KINDS[kind].config(**config).model_dump(), KINDS[kind].secret(**secret).model_dump()
	except ValidationError as exc:
		raise ValueError(_said(exc)) from exc


def build(kind: str, org_id: uuid.UUID, config: dict, secret: dict) -> Connector:
	try:
		return KINDS[kind].connector(org_id, KINDS[kind].config(**config), KINDS[kind].secret(**secret))
	except (KeyError, ValidationError) as exc:
		raise ConnectorError("The source's settings are no longer accepted. Save them again.") from exc


__all__ = ["KINDS", "MAX_ITEMS", "Connector", "ConnectorError", "Entry", "build", "validate"]
