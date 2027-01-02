"""XML from outside: a document with a DOCTYPE is refused, which closes entity expansion and external entities."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.parsers import expat

from app.services.integration_hub.errors import ConnectorError


def _refuse(*_args) -> None:
	raise ConnectorError("XML with a DOCTYPE is not accepted")


def parse(document: str | bytes) -> ET.Element:
	guard = expat.ParserCreate()
	guard.StartDoctypeDeclHandler = _refuse
	try:
		guard.Parse(document, True)
		return ET.fromstring(document)
	except (expat.ExpatError, ET.ParseError, LookupError) as exc:
		raise ConnectorError("The XML could not be read") from exc
