import pytest
from fastapi import HTTPException

from app.config import settings
from app.services import claude_subscription as subscription


# As Claude reports it: cached input is counted apart from input_tokens
CLAUDE_USAGE = {"input_tokens": 7, "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3, "output_tokens": 41}


@pytest.fixture
def owner(monkeypatch):
	monkeypatch.setattr(settings, "CLAUDE_CODE_OAUTH_TOKEN", "t")
	monkeypatch.setattr(settings, "REGISTER_ALLOWED_EMAILS", "me@example.com")

	async def ask(model, messages):
		return f"from {model}", CLAUDE_USAGE

	monkeypatch.setattr(subscription, "_ask", ask)


async def never(**kwargs):
	raise AssertionError("the real provider must not be called")


@pytest.mark.asyncio
async def test_anthropic_models_use_the_subscription(owner):
	reply = await subscription.with_subscription(never)(model="anthropic/claude-sonnet-5-6", messages=[{"role": "user", "content": "hi"}])
	assert reply.choices[0].message.content == "from claude-sonnet-5-6"


@pytest.mark.asyncio
async def test_streaming_works(owner):
	stream = await subscription.with_subscription(never)(model="anthropic/claude-sonnet-5-6", messages=[{"role": "user", "content": "hi"}], stream=True)
	assert "".join([chunk.choices[0].delta.content or "" async for chunk in stream]) == "from claude-sonnet-5-6"


@pytest.mark.asyncio
async def test_tools_are_refused(owner):
	with pytest.raises(HTTPException):
		await subscription.with_subscription(never)(model="anthropic/x", messages=[], tools=[{}])


@pytest.mark.asyncio
async def test_off_without_an_owner(owner, monkeypatch):
	monkeypatch.setattr(settings, "REGISTER_ALLOWED_EMAILS", "")

	async def real(**kwargs):
		return "real"

	assert await subscription.with_subscription(real)(model="anthropic/x", messages=[]) == "real"


@pytest.mark.asyncio
async def test_reports_the_tokens_claude_used(owner):
	reply = await subscription.with_subscription(never)(model="anthropic/claude-sonnet-5-6", messages=[{"role": "user", "content": "hi"}])
	assert (reply.usage.prompt_tokens, reply.usage.completion_tokens, reply.usage.total_tokens) == (12, 41, 53)


@pytest.mark.asyncio
async def test_a_stream_reports_the_tokens_claude_used(owner):
	stream = await subscription.with_subscription(never)(
		model="anthropic/claude-sonnet-5-6", messages=[{"role": "user", "content": "hi"}], stream=True, stream_options={"include_usage": True},
	)
	usages = [chunk.usage async for chunk in stream if getattr(chunk, "usage", None)]
	assert [(u.prompt_tokens, u.completion_tokens, u.total_tokens) for u in usages] == [(12, 41, 53)]
