"""Copied passages of protected documents are recognised from hashes alone. Pure: no database."""

from app.services import dlp_engine

SECRET = "The merger with Northwind closes on the third of May at a price of forty two dollars for each share held."


def _rule(*texts: str) -> dlp_engine.Rule:
	hashes = sorted({h for t in texts for h in dlp_engine.fingerprints(t)})
	return dlp_engine.Rule(id="r", name="Board papers", kind="documents", config={"hashes": hashes}, action="mask")


def test_a_copied_passage_is_caught_and_masked():
	text, found = dlp_engine.scan(f"Can you shorten this: {SECRET.upper()} Thanks.", [_rule(SECRET)], "prompts")
	assert found and found[0].label == "protected_document"
	masked = dlp_engine.mask(text, found)
	assert "Northwind".upper() not in masked and masked.startswith("Can you shorten this") and masked.endswith("Thanks.")


def test_an_unrelated_paragraph_and_a_few_shared_words_are_not():
	rule = _rule(SECRET)
	assert dlp_engine.scan("Please draft a note about the office move planned for the spring, with dates.", [rule], "prompts")[1] == []
	assert dlp_engine.scan("The merger with Northwind closes on Friday.", [rule], "prompts")[1] == []


def test_a_rule_without_documents_matches_nothing_and_holds_no_text():
	dlp_engine.check_config("documents", {})
	assert dlp_engine.scan(SECRET, [_rule()], "prompts")[1] == []
	assert all(len(h) == 16 and h.isalnum() for h in dlp_engine.fingerprints(SECRET))
