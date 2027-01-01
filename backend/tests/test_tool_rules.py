"""Which tool calls a rule matches. Pure."""

from app.services.tool_rules import ToolRule, apply


def _rule(tool: str = "Bash", argument: str = "", action: str = "block") -> ToolRule:
	return ToolRule(id="r1", name="No forced deletes", tool_pattern=tool, argument_pattern=argument, action=action)


def test_the_tool_name_is_matched_as_a_pattern():
	entries, blocked = apply([("mcp__db__drop", "{}")], [_rule("mcp__db__*")])

	assert blocked == "No forced deletes"
	assert [(e["action"], e["excerpt"]) for e in entries] == [("block", "mcp__db__drop")]


def test_the_argument_pattern_reads_the_decoded_value():
	assert apply([("Bash", '{"command": "rm \\u002drf /"}')], [_rule(argument=r"rm\s+-rf")])[1]
	assert apply([("Bash", '{"command": "ls"}')], [_rule(argument=r"rm\s+-rf")]) == ([], None)
	assert apply([("Read", '{"command": "rm -rf /"}')], [_rule(argument="rm")]) == ([], None)


def test_monitor_records_and_lets_the_call_through():
	entries, blocked = apply([("Bash", "{}")], [_rule(action="monitor")])

	assert blocked is None and len(entries) == 1


def test_unreadable_arguments_are_still_matched_as_text():
	assert apply([("Bash", "rm -rf / {")], [_rule(argument="rm -rf")])[1]


def test_a_pattern_that_times_out_counts_as_a_match():
	assert apply([("Bash", '{"command": "' + "a" * 5000 + '!"}')], [_rule(argument=r"(a|a)+$")])[1]


def test_no_excerpt_ever_carries_the_arguments():
	entries, _ = apply([("Bash", '{"command": "echo hunter2"}')], [_rule()])

	assert "hunter2" not in str(entries)
