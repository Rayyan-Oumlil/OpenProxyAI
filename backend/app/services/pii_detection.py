"""The built-in PII detector: one implementation behind policy blocking, response redaction and data classification.

It finds email addresses, US Social Security numbers and payment card numbers. Presidio, when installed, replaces it
(and can find many more kinds); this is what runs by default. An org's ``pii_entities`` can narrow it to some of the
three (see ``selected_kinds``).

Text is normalized before it is read (compatibility forms folded, so fullwidth digits and ``＠`` count; invisible
format characters removed, so a zero-width space cannot split a number). Cards must pass the Luhn check and SSNs must
be a number the Social Security Administration could issue, which keeps order numbers and version strings from being
called PII. Deliberately not detected: nine bare digits (too ambiguous), spelled-out addresses (``jane [at] example``)
and phone numbers.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Final

REDACTION: Final = "[REDACTED]"

# Order matters: it is the order entities are reported and the order a blocked request names the first one.
ENTITY_ORDER: Final = ("email", "ssn", "payment_card")

# What an org may write in ``pii_entities``: our kind names, the Presidio names, and "EMAIL" (once shown in the docs).
ENTITY_NAMES: Final = {
	**{kind: kind for kind in ENTITY_ORDER},
	"EMAIL_ADDRESS": "email",
	"EMAIL": "email",
	"US_SSN": "ssn",
	"CREDIT_CARD": "payment_card",
}

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_NOBODY = {"noreply", "no-reply", "donotreply", "do-not-reply", "notifications", "mailer-daemon", "postmaster", "git", "root", "ubuntu", "ec2-user"}
_FILE_ENDINGS = {"png", "jpg", "jpeg", "gif", "svg", "webp"}
# The signed-in caller's own address, lower case: their client adds it to what it sends, so finding it says nothing.
own_addresses: ContextVar[frozenset[str]] = ContextVar("own_addresses", default=frozenset())
_SSN = re.compile(r"(?<!\d)(\d{3})([-. ])(\d{2})\2(\d{4})(?!\d)")  # one separator, used consistently
_DIGIT_RUN = re.compile(r"(?<!\d)\d(?:[ -]?\d)*(?!\d)")
_CARD_LENGTHS = range(13, 20)
# What the card networks issue: Visa, Mastercard, American Express, Diners, JCB, then Discover and UnionPay. Without it,
# one account number, timestamp or file name in ten passes the Luhn check and reads as a card.
_CARD_NUMBER = re.compile(
	r"4\d{12}(?:\d{3}){0,2}|(?:5[1-5]\d{2}|222[1-9]|22[3-9]\d|2[3-6]\d{2}|27[01]\d|2720)\d{12}|3[47]\d{13}"
	r"|3(?:0[0-5]|[689]\d)\d{11}(?:\d{2,5})?|35(?:2[89]|[3-8]\d)\d{12,15}|(?:6011|65\d{2}|64[4-9]\d|62\d{2})\d{12,15}"
)
_CARD_GROUPS = {(4, 4, 4, 4), (4, 4, 4, 4, 3), (4, 6, 5), (4, 6, 4)}  # how a card is written with spaces or dashes
# An identifier, not a number: its all-digit groups pass the Luhn check often enough to raise false alarms.
_UUID = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")


@dataclass(frozen=True)
class Hit:
	entity: str
	start: int
	end: int


def normalize(text: str) -> str:
	"""Fold compatibility forms (NFKC) and drop invisible format characters (zero-width, soft hyphen, bidi marks)."""
	folded = unicodedata.normalize("NFKC", text)
	return "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")


def luhn_valid(digits: str) -> bool:
	if not digits or not digits.isdigit():
		return False
	total = 0
	for index, ch in enumerate(reversed(digits)):
		value = int(ch)
		if index % 2 == 1:
			value *= 2
			if value > 9:
				value -= 9
		total += value
	return total % 10 == 0


def _ssn_issuable(area: str, group: str, serial: str) -> bool:
	return "001" <= area <= "899" and area != "666" and group != "00" and serial != "0000"


def _card_hits(text: str) -> list[Hit]:
	"""Luhn-valid 13-19 digit numbers, written as whole groups (never a window that cuts a group in half)."""
	hits: list[Hit] = []
	for run in _DIGIT_RUN.finditer(text):
		groups = [(m.group(), run.start() + m.start(), run.start() + m.end()) for m in re.finditer(r"\d+", run.group())]
		i = 0
		while i < len(groups):
			found = None
			digits = ""
			for j in range(i, len(groups)):
				digits += groups[j][0]
				if len(digits) > 19:
					break
				written = tuple(len(group) for group, _, _ in groups[i:j + 1])
				if len(digits) in _CARD_LENGTHS and (len(written) == 1 or written in _CARD_GROUPS) and _CARD_NUMBER.fullmatch(digits) and luhn_valid(digits):
					found = j
			if found is None:
				i += 1
				continue
			hits.append(Hit("payment_card", groups[i][1], groups[found][2]))
			i = found + 1
	identifiers = [m.span() for m in _UUID.finditer(text)]
	return [hit for hit in hits if not any(start <= hit.start and hit.end <= end for start, end in identifiers)]


def _is_personal(address: str) -> bool:
	"""Whether an address says something about someone: not a system's, not the caller's own, not code that looks like one."""
	local, _, host = address.lower().rpartition("@")
	return not (
		local in _NOBODY or local.endswith(("+", "-"))  # "+@router.get" in a diff
		or host.endswith("noreply.github.com") or host.rsplit(".", 1)[-1] in _FILE_ENDINGS  # "logo@2x.png"
		or address.lower() in own_addresses.get()
	)


def find(text: str) -> list[Hit]:
	"""Hits in ``text``, which must already be normalized, in the order they appear."""
	hits = [Hit("email", m.start(), m.end()) for m in _EMAIL.finditer(text) if _is_personal(m.group())]
	hits += [Hit("ssn", m.start(), m.end()) for m in _SSN.finditer(text) if _ssn_issuable(m.group(1), m.group(3), m.group(4))]
	hits += _card_hits(text)
	return sorted(hits, key=lambda h: h.start)


def selected_kinds(names: Sequence[str]) -> frozenset[str]:
	"""The kinds a ``pii_entities`` list asks for. A list that names none of ours (empty, or only Presidio-only kinds)
	means all of them: it must never switch detection off."""
	return frozenset(ENTITY_NAMES[n] for n in names if n in ENTITY_NAMES) or frozenset(ENTITY_ORDER)


def rejected_names(requested: Sequence[str], stored: Sequence[str]) -> list[str]:
	"""Names that cannot be saved while this detector is in use. Names already stored (compliance templates list
	Presidio-only kinds) may stay, as long as the list still names at least one kind we can find."""
	if list(requested) == list(stored):
		return []
	if requested and not any(n in ENTITY_NAMES for n in requested):
		return list(requested)
	return [n for n in requested if n not in ENTITY_NAMES and n not in stored]


def entities(text: str, kinds: Collection[str] = ENTITY_ORDER) -> list[str]:
	"""Each of ``kinds`` found in the text once, in ``ENTITY_ORDER``."""
	found = {hit.entity for hit in find(normalize(text))}
	return [kind for kind in ENTITY_ORDER if kind in found and kind in kinds]


def redact(text: str, kinds: Collection[str] = ENTITY_ORDER) -> str:
	"""``text`` with every hit of ``kinds`` replaced. Text with no hit comes back exactly as it was (normalization is only for looking)."""
	normalized = normalize(text)
	hits = [hit for hit in find(normalized) if hit.entity in kinds]
	if not hits:
		return text
	out, cursor = [], 0
	for hit in hits:
		if hit.start < cursor:  # overlapping hits: the earlier one already covered it
			continue
		out.append(normalized[cursor:hit.start])
		out.append(REDACTION)
		cursor = hit.end
	out.append(normalized[cursor:])
	return "".join(out)
