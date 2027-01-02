"""What a Claude call saves: what the person typed, and the words of the reply. Nothing else."""

from app.services import messages_transcript as transcript

NOTE = "<system-reminder>\nThe user's email is ada@example.com.\n</system-reminder>"


def _text(value: str) -> dict:
	return {"type": "text", "text": value}


def _turn(role: str, *blocks: dict) -> dict:
	return {"role": role, "content": list(blocks)}


def test_the_prompt_is_what_was_typed_last():
	sent = {"messages": [{"role": "user", "content": "first"}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "second"}]}

	assert transcript.prompt(sent) == "second"


def test_notes_the_agent_adds_are_left_out():
	sent = {"messages": [_turn("user", _text(NOTE), _text("fix the test")), {"role": "user", "content": f"{NOTE}\n"}]}

	assert transcript.prompt(sent) == "fix the test"


def test_a_turn_that_answers_a_tool_call_is_not_something_typed():
	result = {"type": "tool_result", "tool_use_id": "t1", "content": "DB_PASSWORD=hunter2"}
	sent = {"messages": [
		_turn("user", _text("read the file")),
		_turn("assistant", {"type": "tool_use", "id": "t1", "name": "Read", "input": {}}),
		_turn("user", result, _text("Base directory for this skill: /tmp")),
	]}

	assert transcript.prompt(sent) == "read the file"


def test_an_attachment_is_named_not_kept():
	image = {"type": "image", "source": {"type": "base64", "data": "AAAA"}}

	assert transcript.prompt({"messages": [_turn("user", _text("what is this"), image)]}) == "what is this\n[image]"
	assert transcript.prompt({"messages": [_turn("user", image)]}) == "[image]"


def test_nothing_typed_is_an_empty_prompt():
	assert transcript.prompt({"messages": [{"role": "user", "content": NOTE}]}) == ""


def test_a_reply_is_its_words_and_the_tools_used_without_thinking_or_arguments():
	body = {"content": [
		{"type": "thinking", "thinking": "hmm"}, _text("running it"), {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}},
	]}
	events = [
		{"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
		{"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "hmm"}},
		{"type": "content_block_start", "index": 1, "content_block": _text("")},
		{"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "running it"}},
	]

	assert transcript.reply_of_body(body) == "running it\n[used Bash]"
	assert transcript.reply_of_stream(events) == "running it"  # no tool block in this stream


def test_a_reply_that_only_calls_tools_says_which():
	calls = [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "cat .env"}}, {"type": "tool_use", "id": "t2", "name": "Read", "input": {}}]
	events = [{"type": "content_block_start", "index": index, "content_block": block} for index, block in enumerate(calls)]
	events.append({"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": '{"command": "cat .env"}'}})

	assert transcript.reply_of_body({"content": calls}) == "[used Bash, Read]"
	assert transcript.reply_of_stream(events) == "[used Bash, Read]"


def test_a_reply_with_only_thinking_is_empty():
	assert transcript.reply_of_body({"content": [{"type": "thinking", "thinking": "hmm"}]}) == ""
