"""What a data protection rule finds, and what is left of the text after masking it."""

import pytest

from app.services import dlp_engine
from app.services.dlp_engine import Rule


def rule(kind: str, action: str = "block", applies_to: str = "both", **config) -> Rule:
	return Rule(id=f"r-{kind}-{action}", name=kind, kind=kind, config=config, action=action, applies_to=applies_to, version=1)


WORDS = rule("words", words=["Project Falcon", "Northwind"])


def found(text: str, *rules: Rule, direction: str = "prompts") -> list[str]:
	normalized, findings = dlp_engine.scan(text, list(rules), direction)
	return [normalized[f.start:f.end] for f in findings]


def test_words_match_whole_words_in_any_case():
	assert found("about project falcon and northwinds", WORDS) == ["project falcon"]


def test_a_user_pattern_is_matched():
	assert found("ref CLM-12345 done", rule("regex", pattern=r"CLM-\d{5}")) == ["CLM-12345"]


def test_personal_data_uses_the_built_in_detector():
	assert found("write to ada@example.com", rule("builtin", detector="pii")) == ["ada@example.com"]


def test_secrets_are_found():
	key = "AKIA" + "ABCDEFGHIJKLMNOP"  # split so scanners do not flag this file
	assert found(f"aws_key={key}", rule("builtin", detector="secrets")) == [key]


def test_the_whole_private_key_is_found_not_only_its_first_line():
	begin, end = "-----BEGIN RSA " + "PRIVATE KEY-----", "-----END RSA " + "PRIVATE KEY-----"
	block = f"{begin}\nMIIEabc123\n{end}"
	assert found(f"here:\n{block}\nthanks", rule("builtin", detector="secrets")) == [block]


def test_a_rule_only_reads_the_direction_it_applies_to():
	answers = rule("words", applies_to="answers", words=["falcon"])
	assert found("falcon", answers) == []
	assert found("falcon", answers, direction="answers") == ["falcon"]


def test_a_catastrophic_regex_times_out():
	slow = rule("regex", pattern=r"(a+)+$")
	_, findings = dlp_engine.scan("a" * 5000 + "!", [slow], "prompts")
	assert [f.label for f in findings] == ["timed_out"]


def test_masking_replaces_only_the_matches_of_masking_rules():
	mask, watch = rule("words", action="mask", words=["falcon"]), rule("words", action="monitor", words=["owl"])
	normalized, findings = dlp_engine.scan("falcon and owl", [mask, watch], "prompts")
	assert dlp_engine.mask(normalized, findings) == "[REDACTED] and owl"


def test_overlapping_matches_are_masked_once():
	rules = [rule("words", action="mask", words=["project falcon"]), rule("regex", action="mask", pattern="falcon launch")]
	normalized, findings = dlp_engine.scan("the project falcon launch", rules, "prompts")
	assert dlp_engine.mask(normalized, findings) == "the [REDACTED]"


def test_the_excerpt_never_contains_the_matched_value():
	text = "x" * 200 + " mail ada@example.com about Project Falcon " + "y" * 200
	normalized, findings = dlp_engine.scan(text, [WORDS], "prompts")
	excerpt = dlp_engine.excerpt(normalized, findings, findings[0])
	assert "Falcon" not in excerpt and "ada@example.com" not in excerpt  # personal data is hidden even without a rule for it
	assert "[REDACTED]" in excerpt and len(excerpt) < 200


@pytest.mark.parametrize(("actions", "strongest"), [(["monitor", "mask"], "mask"), (["mask", "block", "warn"], "block"), ([], None)])
def test_the_strongest_action_wins(actions, strongest):
	rules = [rule("words", action=a, words=["falcon"]) for a in actions]
	assert dlp_engine.strongest(dlp_engine.scan("falcon", rules, "prompts")[1]) == strongest


@pytest.mark.parametrize(("kind", "config"), [
	("words", {"words": []}), ("regex", {"pattern": "("}), ("builtin", {"detector": "magic"}), ("classifier", {}), ("regex", {"pattern": ""}),
])
def test_a_rule_that_cannot_work_is_refused(kind, config):
	with pytest.raises(ValueError):
		dlp_engine.check_config(kind, config)


# Built from pieces so scanners do not flag this file.
_BODY = "a1B2_c3-D4" * 10


@pytest.mark.parametrize("key", [
	"sk-" + "proj-" + _BODY, "sk-" + "svcacct-" + _BODY, "sk-" + "admin-" + _BODY,
	"sk-" + "ant-api03-" + _BODY + "AA", "sk-" + "ant-admin01-" + _BODY + "AA",
])
def test_current_openai_and_anthropic_keys_are_found_whole(key):
	assert found(f'use "{key}" today', rule("builtin", detector="secrets")) == [key]


@pytest.mark.parametrize("text", ["sk-proj-YOUR_KEY_HERE", "the sk-ant- prefix", "risk-project-" + _BODY, "task-admin-" + _BODY])
def test_placeholders_and_look_alikes_are_not_keys(text):
	assert found(text, rule("builtin", detector="secrets")) == []


AWS_ID, AWS_SECRET = "AKIA" + "IOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY"


def test_the_secret_half_of_an_aws_key_is_found_next_to_its_id():
	text = f"aws key {AWS_ID} and secret {AWS_SECRET}."
	assert found(text, rule("builtin", detector="secrets")) == [AWS_ID, AWS_SECRET]


@pytest.mark.parametrize("text", [
	"commit 3f786850e387550fdab836ed7e6dc881de23001b",
	f"{AWS_ID} built at commit 3f786850e387550fdab836ed7e6dc881de23001b",
	f"see {AWS_SECRET} without any key id",
])
def test_other_forty_character_strings_are_left_alone(text):
	assert AWS_SECRET not in found(text, rule("builtin", detector="secrets")) and not any(len(v) == 40 for v in found(text, rule("builtin", detector="secrets")))
