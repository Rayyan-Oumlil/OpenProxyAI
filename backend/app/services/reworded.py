"""Catching a protected document that somebody put in their own words, by meaning instead of by its words.

Text is cut into windows of one or two sentences, on both sides. A window of a prompt that is close enough to a window of
a protected document is a match. Only the documents' vectors are stored. This is a likeness, not a proof: it misses some
rewordings and can match other text on the same subject, which is why the threshold is the organization's to set.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

import numpy as np
import regex

from app.services import embeddings

MIN_WORDS = 8  # a shorter sentence is joined to the next: it says too little to be compared
MAX_WORDS = 60  # a longer one is cut
MAX_WINDOWS = 200  # per text checked, about 6,000 words
MAX_PASSAGES = 5000  # per rule
_SENTENCE = regex.compile(r"[^.!?\n]+[.!?]*")
_WORD = regex.compile(r"\S+")


def _units(text: str) -> Iterator[tuple[int, int]]:
	"""Spans of ``MIN_WORDS`` to ``MAX_WORDS`` words, ending at a sentence where possible."""
	held: list[tuple[int, int]] = []
	for sentence in _SENTENCE.finditer(text):
		held += [(sentence.start() + w.start(), sentence.start() + w.end()) for w in _WORD.finditer(sentence.group())]
		while len(held) >= MAX_WORDS:
			yield held[0][0], held[MAX_WORDS - 1][1]
			held = held[MAX_WORDS:]
		if len(held) >= MIN_WORDS:
			yield held[0][0], held[-1][1]
			held = []
	if held:
		yield held[0][0], held[-1][1]


def windows(text: str) -> list[tuple[int, int]]:
	"""Each unit, and each unit with the next, so a passage split across two sentences is still compared whole."""
	units = list(_units(text))
	pairs = [(first[0], second[1]) for first, second in zip(units, units[1:])]
	return [*units, *pairs]


@lru_cache(maxsize=2048)
def _vector(model: str, window: str) -> tuple[float, ...]:
	return tuple(embeddings.embed([window])[0])


def matches(text: str, passages: np.ndarray, threshold: float) -> list[tuple[int, int]] | None:
	"""The spans of ``text`` that read like a protected passage, or None when it could not be checked."""
	spans = windows(text)
	if len(spans) > MAX_WINDOWS * 2:
		return None
	if not spans:
		return []
	try:
		model = embeddings.model_id()
		asked = np.array([_vector(model, text[start:end]) for start, end in spans], dtype=np.float32)
	except embeddings.Unavailable:
		return None
	closest = (asked @ passages.T).max(axis=1)
	return [span for span, score in zip(spans, closest, strict=True) if score >= threshold]
