"""The browser extension checks typed text itself, so its rules must match what the server's engine matches."""

import json
from pathlib import Path

import pytest

from app.services import dlp_engine
from app.services.browser_check import why_not_in_browser

PARITY = json.loads((Path(__file__).resolve().parents[2] / "extension" / "parity.json").read_text(encoding="utf-8"))
RULES = [dlp_engine.Rule(**rule) for rule in PARITY["rules"]]


@pytest.mark.parametrize("case", PARITY["cases"], ids=lambda c: c["text"][:30])
def test_the_server_engine_agrees_with_the_shared_cases(case):
	_, findings = dlp_engine.scan(case["text"], RULES, "prompts")
	assert sorted({f.rule_id for f in findings}) == sorted(case["matches"])


@pytest.mark.parametrize("pattern", ["(?P<name>a+)", "(?i)secret", r"\Aabc", r"abc\Z", "(?>ab)c", "a++", "[[:alpha:]]+"])
def test_a_pattern_the_browser_reads_differently_is_refused(pattern):
	assert why_not_in_browser("regex", {"pattern": pattern}, "prompts")


def test_what_the_browser_cannot_check():
	assert why_not_in_browser("documents", {"hashes": []}, "prompts")
	assert why_not_in_browser("words", {"words": ["a"]}, "answers")
	assert why_not_in_browser("regex", {"pattern": r"C-\d{4}\b"}, "both") is None
	assert why_not_in_browser("builtin", {"detector": "secrets"}, "prompts") is None
