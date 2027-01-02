"""Names and health data, found by the words around them. Rule based: what it misses and over-flags is in the docs."""

import pytest

from app.services import browser_check, dlp_engine
from tests.test_dlp_engine import found, rule

NAMES = rule("builtin", detector="names")
HEALTH = rule("builtin", "mask", detector="health")


@pytest.mark.parametrize(
	("text", "names"),
	[
		("Please call Dr. Amina Benali tomorrow", ["Amina Benali"]),
		("My name is Jordan and I need help", ["Jordan"]),
		("The claim of our client Maria Lopez was refused", ["Maria Lopez"]),
		("Écrire à Mme Dubois avant lundi", ["Dubois"]),
		("je m'appelle Karim", ["Karim"]),
		("The patient portal is down", []),
		("Our client services team meets Monday", []),
		("Summarise the Project Falcon report", []),
	],
)
def test_names_are_found_by_the_words_that_introduce_them(text, names):
	assert found(text, NAMES) == names


@pytest.mark.parametrize(
	("text", "flagged"),
	[
		("I was diagnosed with diabetes last year", True),
		("Our employee is on sick leave after surgery", True),
		("Elle est enceinte de trois mois", True),
		("Mrs. Okafor started chemotherapy in March", True),
		("Write a leaflet explaining what diabetes is", False),
		("The cancer research budget grew by 4%", False),
		("He sent the report. Diabetes is common.", False),
		("Prof. Martin started chemotherapy", True),
		("Mlle. Roy est enceinte", True),
		("I was diagnosed with ADHD", True),
		("I have to diagnose why the server crashes", False),
		("Can you run my diagnostic script?", False),
	],
)
def test_health_terms_count_only_when_they_are_about_a_person(text, flagged):
	assert bool(found(text, HEALTH)) is flagged


def test_masking_health_data_removes_the_whole_sentence():
	normalized, findings = dlp_engine.scan("Notes below. I have HIV. Thanks.", [HEALTH], "prompts")
	masked = dlp_engine.mask(normalized, findings)
	assert "HIV" not in masked and "I have" not in masked and "Notes below." in masked and "Thanks." in masked


def test_both_run_on_the_server_only():
	for detector in ("names", "health"):
		dlp_engine.check_config("builtin", {"detector": detector})
		assert browser_check.why_not_in_browser("builtin", {"detector": detector}, "prompts")
