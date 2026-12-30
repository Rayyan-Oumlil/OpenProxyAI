from types import SimpleNamespace

import pytest
import stripe
from fastapi import HTTPException

from app.routes import billing

ADMIN = SimpleNamespace(role="admin", org_id="org")


class _Db:
    async def get(self, model, key):
        return SimpleNamespace(id=key)

    async def commit(self):
        raise AssertionError("nothing to commit when Stripe failed")


async def _unreachable(*args, **kwargs):
    raise stripe.APIConnectionError("Failed to resolve api.stripe.com")


@pytest.mark.asyncio
@pytest.mark.parametrize("method, call", [
    ("create_checkout_session", lambda: billing.create_checkout(SimpleNamespace(plan="team"), ADMIN, _Db())),
    ("create_portal_session", lambda: billing.create_portal(ADMIN, _Db())),
])
async def test_stripe_outage_is_a_bad_gateway(monkeypatch, method, call):
    monkeypatch.setattr(billing.billing_service, method, _unreachable)

    with pytest.raises(HTTPException) as error:
        await call()

    assert error.value.status_code == 502 and "Stripe" in error.value.detail
