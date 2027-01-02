"""Cleaning a document, saying how sensitive it is, and telling whether two are nearly the same. Pure."""

from __future__ import annotations

import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

import regex

from app.services import dlp_engine

SKETCH_SIZE = 200
NEAR_DUPLICATE = 0.9  # share of word runs two documents have in common
REPEATED_SHARE = 0.6  # a first or last line on this share of the pages is a header or footer
_FINDERS = (
	dlp_engine.Rule(id="secrets", name="Secrets", kind="builtin", config={"detector": "secrets"}),
	dlp_engine.Rule(id="pii", name="Personal data", kind="builtin", config={"detector": "pii"}),
)
_CONTROL = regex.compile(r"[^\P{Cc}\n\t\f]|\p{Cf}")
_BROKEN_WORD = regex.compile(r"(\p{Ll})-\n(\p{Ll})")
_PAGE_NUMBER = regex.compile(r"\d+")


def _edges(page: list[str]) -> set[str]:
	return {_PAGE_NUMBER.sub("#", line.strip()) for line in (*page[:2], *page[-2:]) if line.strip()}


def _without_repeats(pages: list[str]) -> list[str]:
	"""Headers and footers: the lines at the top or bottom of most pages, page numbers aside."""
	if len(pages) < 3:
		return pages
	split = [page.strip("\n").split("\n") for page in pages]
	counts = Counter(line for page in split for line in _edges(page))
	repeated = {line for line, count in counts.items() if count >= max(3, REPEATED_SHARE * len(pages))}
	if not repeated:
		return pages
	return [
		"\n".join(line for i, line in enumerate(page) if not ((i < 2 or i >= len(page) - 2) and _PAGE_NUMBER.sub("#", line.strip()) in repeated))
		for page in split
	]


def clean(text: str) -> str:
	"""One form of the text: plain characters, no control codes, no page headers, words broken at a line end rejoined."""
	text = unicodedata.normalize("NFKC", text.replace("\r\n", "\n").replace("\r", "\n"))
	text = _CONTROL.sub("", text)
	text = "\n\n".join(_without_repeats(text.split("\f")))
	text = _BROKEN_WORD.sub(r"\1\2", text)
	text = regex.sub(r"[ \t]+", " ", text)
	text = regex.sub(r" ?\n ?", "\n", text)
	return regex.sub(r"\n{3,}", "\n\n", text).strip()


def classify(text: str, rules: Sequence[dlp_engine.Rule]) -> tuple[str, list[str]]:
	"""How sensitive (low, medium, high) and what was found, by the built-in detectors and the organization's rules."""
	# Whole documents are classified by what they contain. Comparing by meaning is for prompts: a long file is over its limit.
	findings = dlp_engine.scan(text, [*_FINDERS, *(replace(r, passages=None, stale=False) for r in rules)], "prompts")[1]
	high = any(f.rule_id == "secrets" or f.action == "block" for f in findings)
	types = sorted({f.label if f.rule_id in ("pii", "secrets") else f.rule_name for f in findings})
	return "high" if high else "medium" if findings else "low", types


def sketch(text: str) -> list[str]:
	"""The smallest hashes of the text's word runs: a small sample from which the overlap of two texts is estimated."""
	return sorted(dlp_engine.fingerprints(text))[:SKETCH_SIZE]


def similarity(first: Sequence[str], second: Sequence[str]) -> float:
	"""Estimated share of word runs in common (Jaccard, from the two samples). 0 for texts too short to have any."""
	if not first or not second:
		return 0.0
	union = sorted(set(first) | set(second))[:SKETCH_SIZE]
	common = set(first) & set(second)
	return sum(1 for item in union if item in common) / len(union)
