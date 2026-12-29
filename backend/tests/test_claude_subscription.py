import pytest
from fastapi import HTTPException

from app.config import settings
from app.services import claude_subscription as subscription


@pytest.fixture
def owner(monkeypatch):
	monkeypatch.setattr(settings, "CLAUDE_CODE_OAUTH_TOKEN", "t")
	monkeypatch.setattr(settings, "REGISTER_ALLOWED_EMAILS", "me@example.com")

	async def ask(model, messages):
		return f"from {model}"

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
