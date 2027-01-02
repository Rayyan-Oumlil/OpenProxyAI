"""Cleaning, classifying and comparing documents."""

from app.services import corpus
from app.services.dlp_engine import Rule


def test_headers_footers_and_control_characters_are_removed_and_broken_words_rejoined():
	pages = [f"ACME Confidential\nPage {n} of 3\nBody of page {n} is about reim-\nbursement\x00 {word} case.\nLegal desk" for n, word in ((1, "water"), (2, "fire"), (3, "theft"))]
	text = corpus.clean("\f".join(pages))
	assert "ACME" not in text and "Legal desk" not in text and "Page 2 of" not in text
	assert text.count("reimbursement") == 3 and "Body of page 2" in text


def test_a_short_document_keeps_every_line():
	assert corpus.clean("Title\fTitle") == "Title\n\nTitle"


def test_sensitivity_comes_from_the_detectors_and_the_rules():
	rule = Rule(id="r1", name="Code names", kind="words", config={"words": ["atlas"]}, action="block")
	assert corpus.classify("Lunch is at noon.", []) == ("low", [])
	risk, types = corpus.classify("Write to ada@example.com.", [])
	assert risk == "medium" and types
	assert corpus.classify("Project Atlas", [rule]) == ("high", ["Code names"])


def test_nearly_the_same_documents_score_high_and_different_ones_low():
	base = " ".join(f"clause {n} says the claimant sends form {n} to the desk" for n in range(40))
	edited = base.replace("form 7 ", "form seven ")
	other = " ".join(f"recipe {n} needs flour sugar and {n} eggs from the market" for n in range(40))
	assert corpus.similarity(corpus.sketch(base), corpus.sketch(edited)) >= corpus.NEAR_DUPLICATE
	assert corpus.similarity(corpus.sketch(base), corpus.sketch(other)) < 0.1
	assert corpus.similarity(corpus.sketch("too short"), corpus.sketch("too short")) == 0.0
