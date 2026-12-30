from types import SimpleNamespace

import pytest

from app.routes import proxy
from app.services import claude_subscription


class _NoKeys:
	async def scalars(self, statement):
		return SimpleNamespace(all=lambda: [])


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled, listed", [(True, True), (False, False)])
async def test_claude_models_are_listed_when_the_subscription_serves_them(monkeypatch, enabled, listed):
	monkeypatch.setattr(claude_subscription, "enabled", lambda: enabled)
	reply = await proxy.list_models((None, SimpleNamespace(org_id=None)), _NoKeys())
	assert any(model.id.startswith("anthropic/claude") for model in reply.data) is listed
