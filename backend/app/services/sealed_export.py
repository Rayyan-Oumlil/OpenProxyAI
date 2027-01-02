"""Seal a set of records so that a later edit, removal or reordering can be detected.

Each record's hash covers the one before it, and the last hash is signed with a key derived from the server's secret. It shows
that a file was not changed after it left the server. It says nothing about what was changed in the database before that.
"""

import hashlib
import hmac
import json
from typing import Any

from app.config import settings


def _canonical(value: Any) -> Any:
	"""A browser rewrites 2.0 as 2: both must hash the same."""
	if isinstance(value, dict):
		return {key: _canonical(item) for key, item in value.items()}
	if isinstance(value, list):
		return [_canonical(item) for item in value]
	if isinstance(value, float) and value.is_integer():
		return int(value)
	return value


def _hash(previous: str, record: dict) -> str:
	body = json.dumps(_canonical(record), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
	return hashlib.sha256(f"{previous}\n{body}".encode()).hexdigest()


def _sign(last: str, count: int) -> str:
	key = hashlib.sha256(b"sealed-export\n" + settings.SECRET_KEY.encode()).digest()
	return hmac.new(key, f"{count}:{last}".encode(), hashlib.sha256).hexdigest()


def seal(records: list[dict]) -> dict:
	last, sealed = "", []
	for record in records:
		last = _hash(last, record)
		sealed.append({"record": record, "hash": last})
	return {"records": sealed, "signature": _sign(last, len(sealed))}


def check(document: dict) -> tuple[bool, int | None]:
	"""(intact, the first record that does not match). None with False: records are missing or the signature is not ours."""
	last = ""
	records = document.get("records")
	if not isinstance(records, list):
		return False, None
	for index, item in enumerate(records):
		if not isinstance(item, dict) or not isinstance(item.get("record"), dict):
			return False, index
		last = _hash(last, item["record"])
		if item.get("hash") != last:
			return False, index
	return hmac.compare_digest(str(document.get("signature")), _sign(last, len(records))), None
