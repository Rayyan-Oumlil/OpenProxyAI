from types import SimpleNamespace

import pytest

from app.routes import playground
from app.services import claude_subscription


class _Keys:
    def __init__(self, *providers):
        self.keys = [SimpleNamespace(provider=p, model_patterns=None) for p in providers]

    async def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.keys)


@pytest.mark.asyncio
async def test_lists_only_chat_models_the_organization_can_call(monkeypatch):
    monkeypatch.setattr(claude_subscription, "enabled", lambda: False)

    reply = await playground.playground_models(SimpleNamespace(org_id=None), _Keys("openai"))

    assert "openai/gpt-4o-mini" in reply.models
    assert not any("embedding" in m or "whisper" in m or "dall-e" in m for m in reply.models)
    assert not any(m.startswith("anthropic/") for m in reply.models)


@pytest.mark.asyncio
async def test_includes_subscription_models_without_any_provider_key(monkeypatch):
    monkeypatch.setattr(claude_subscription, "enabled", lambda: True)

    reply = await playground.playground_models(SimpleNamespace(org_id=None), _Keys())

    assert any(m.startswith("anthropic/claude") for m in reply.models)
