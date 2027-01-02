"""Rules by attribute (team, role, agent, data class, time): they only ever restrict."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.services.attribute_rules import Attributes, AttributeRule, applying, from_stored, verdict

THURSDAY_NOON = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)


def rule(**fields):
	return AttributeRule.model_validate({"id": "r1", "effect": "block", **fields})


def attrs(**fields):
	return Attributes(**{"role": "member", "team_ids": frozenset({"t1"}), "now": THURSDAY_NOON, **fields})


def hit(a_rule, attributes):
	found = verdict([a_rule], attributes)
	return found is not None


def test_every_condition_given_must_hold():
	both = rule(teams=["t1"], data_class_at_least="confidential")
	assert hit(both, attrs(model="openai/x", data_class="secret"))
	assert not hit(both, attrs(model="openai/x", data_class="internal"))
	assert not hit(both, attrs(model="openai/x", data_class="secret", team_ids=frozenset({"t2"})))


def test_model_and_tool_rules_apply_to_their_own_kind_of_call():
	models = rule(models=["openai/*"])
	tools = rule(tools=["payments__*"])
	assert hit(models, attrs(model="openai/x")) and not hit(models, attrs(tool="payments__refund"))
	assert hit(tools, attrs(tool="payments__refund")) and not hit(tools, attrs(model="openai/x"))
	assert hit(rule(roles=["member"]), attrs(tool="any__tool")) and hit(rule(roles=["member"]), attrs(model="openai/x"))
	assert not hit(rule(roles=["admin"]), attrs(model="openai/x"))


@pytest.mark.parametrize("window, expected", [
	({"days": ["thu"], "from": "09:00", "to": "17:00", "match": "inside"}, True),
	({"days": ["thu"], "from": "09:00", "to": "17:00", "match": "outside"}, False),
	({"days": ["sat", "sun"], "from": "00:00", "to": "23:59", "match": "inside"}, False),
	({"days": ["thu"], "from": "22:00", "to": "13:00", "match": "inside"}, True),  # runs past midnight
	({"days": ["thu"], "from": "09:00", "to": "17:00", "match": "inside", "timezone": "Asia/Tokyo"}, False),  # 21:00 there
])
def test_time_windows(window, expected):
	assert hit(rule(time=window), attrs(model="openai/x")) is expected


def test_a_block_wins_over_a_log_and_a_log_is_still_reported():
	log, block = rule(id="watch", effect="log"), rule(id="stop")
	assert verdict([log, block], attrs(model="m")).id == "stop"
	assert verdict([log], attrs(model="m")).effect == "log"


@pytest.mark.parametrize("bad", [
	{"id": "x", "effect": "allow"},
	{"id": "Has Space", "effect": "block"},
	{"id": "x", "effect": "block", "unknown": 1},
	{"id": "x", "effect": "block", "tools": ["a__b"], "data_class_at_least": "secret"},
	{"id": "x", "effect": "block", "time": {"days": ["mon"], "from": "25:00", "to": "09:00", "match": "inside"}},
	{"id": "x", "effect": "block", "time": {"days": ["mon"], "from": "09:00", "to": "17:00", "match": "inside", "timezone": "Mars/Base"}},
])
def test_rules_that_cannot_be_meant_are_refused(bad):
	with pytest.raises(ValidationError):
		AttributeRule.model_validate(bad)


def test_a_stored_rule_that_cannot_be_read_blocks_everything():
	[broken] = from_stored([{"id": "x", "effect": "allow"}])
	assert hit(broken, attrs(model="m")) and hit(broken, attrs(tool="a__b"))


def test_applying_picks_the_rules_that_could_hit_this_caller_whatever_the_tool():
	mine, theirs = rule(id="mine", tools=["a__*"]), rule(id="theirs", tools=["a__*"], teams=["t2"])
	assert [r.id for r in applying([mine, theirs], attrs(tool=""))] == ["mine"]


def test_a_tool_outside_the_credential_or_under_a_rule_is_blocked_even_with_the_policy_off():
	from app.services.policy_service import PolicyConfig, PolicyService

	config = PolicyConfig(enforcement_mode="off", caller_tools=("docs__*",), caller_rules=[rule(id="no-delete", tools=["docs__delete"])])
	policy = PolicyService()
	assert policy.evaluate_tool_call("docs__read", {}, config).allowed
	assert policy.evaluate_tool_call("payments__refund", {}, config).reason_code == "credential_scope"
	assert policy.evaluate_tool_call("docs__delete", {}, config).reason_code == "attribute_rule"
