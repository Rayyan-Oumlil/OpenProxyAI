"""The real model, where it is installed: what search and reworded-text matching rely on."""

import pytest

from app.config import settings
from app.services import embeddings

pytest.importorskip("fastembed")


def _similar(a: list[float], b: list[float]) -> float:
	return sum(x * y for x, y in zip(a, b, strict=True))


def test_a_rewording_is_closer_than_the_threshold_and_unrelated_text_is_not(monkeypatch):
	monkeypatch.setattr(settings, "EMBEDDINGS_ENABLED", True)
	original, reworded, unrelated = embeddings.embed([
		"The merger with the northern supplier will be announced on the fifth of March after the board approves the price.",
		"Once directors sign off on the figure, we reveal on March 5 that we are combining with our vendor from the north.",
		"Please help me write a birthday message for my colleague who loves gardening.",
	])
	preset = embeddings.preset()
	assert _similar(original, reworded) >= preset.reworded_threshold > _similar(original, unrelated)
	[question] = embeddings.embed(["When will the supplier merger be announced?"], query=True)
	[other] = embeddings.embed(["What should I cook tonight?"], query=True)
	assert _similar(question, original) >= preset.search_floor > _similar(other, original)
