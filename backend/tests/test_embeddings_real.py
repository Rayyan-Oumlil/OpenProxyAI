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


def test_a_reworded_sentence_is_found_inside_a_longer_prompt_and_ordinary_requests_are_not(monkeypatch):
	import numpy as np

	from app.services import reworded

	monkeypatch.setattr(settings, "EMBEDDINGS_ENABLED", True)
	protected = (
		"The merger with the northern supplier will be announced on the fifth of March after the board approves the price. "
		"Staff at the Montreal site will be offered a transfer or eight weeks of severance pay."
	)
	passages = np.array(embeddings.embed([protected[s:e] for s, e in reworded.windows(protected)]), dtype=np.float32)
	threshold = embeddings.preset().reworded_threshold
	prompt = (
		"Can you tighten up this note for me before lunch? "
		"Once directors sign off on the figure, we reveal on March 5 that we are combining with our vendor from the north."
	)
	found = reworded.matches(prompt, passages, threshold)
	assert found and any("combining with our vendor" in prompt[s:e] for s, e in found)
	for ordinary in (
		"Please help me write a birthday message for my colleague who loves gardening and long walks.",
		"What is the difference between a list and a tuple in Python, and when should I use each?",
		"Summarise the main points of our quarterly marketing plan for the new mobile application.",
	):
		assert reworded.matches(ordinary, passages, threshold) == [], ordinary
