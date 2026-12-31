"""The company's monthly budget stops every route that spends money, against real Postgres and Redis."""

import uuid

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers, upstream_calls

pytestmark = pytest.mark.e2e

CHAT = "/v1/chat/completions"
LIMIT = "org_budget_monthly_usd"


def _chat(content: str, stream: bool = False) -> dict:
    return {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}], "stream": stream, "max_tokens": 16_000}


def _log_spend(org_id: uuid.UUID, cost_usd: str) -> None:
    """A request answered earlier this month that the Redis counter never saw (before the deploy, or lost with Redis)."""

    async def insert(session):
        await session.execute(
            text(
                "INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, cost_usd) "
                "SELECT gen_random_uuid(), :org, id, 'openai/gpt-4o-mini', 'openai', 200, :cost FROM users WHERE org_id = :org LIMIT 1"
            ),
            {"org": org_id, "cost": cost_usd},
        )
        await session.commit()

    _run(insert)


@pytest.mark.parametrize("stream", [False, True])
def test_chat_stops_once_the_company_budget_is_spent(e2e_client, upstream, make_tenant, stream):
    tenant = make_tenant(org_budget_monthly_usd="0.01")

    first = e2e_client.post(CHAT, json=_chat("[big-usage] spend it", stream), headers=tenant.headers)
    second = e2e_client.post(CHAT, json=_chat("one more", stream), headers=tenant.headers)

    assert first.status_code == 200, first.text
    assert second.status_code == 429, second.text
    assert second.json()["limit_type"] == LIMIT
    assert len(upstream_calls(upstream)) == 1


@pytest.mark.parametrize(("path", "body"), [
    ("/v1/embeddings", {"model": "openai/text-embedding-3-small", "input": "a lighthouse"}),
    ("/v1/images/generations", {"model": "openai/dall-e-3", "prompt": "a lighthouse"}),
])
def test_the_other_model_endpoints_stop_too(e2e_client, upstream, make_tenant, path, body):
    tenant = make_tenant(org_budget_monthly_usd="0")

    response = e2e_client.post(path, json=body, headers=tenant.headers)

    assert response.status_code == 429, response.text
    assert response.json()["limit_type"] == LIMIT
    assert upstream_calls(upstream) == []


def test_the_playground_stops_too(e2e_client, upstream, make_tenant):
    tenant = make_tenant(org_budget_monthly_usd="0")
    body = {"models": ["openai/gpt-4o-mini", "openai/gpt-4o"], "messages": [{"role": "user", "content": "hello"}]}

    response = e2e_client.post("/api/v1/playground/compare", json=body, headers=admin_headers(e2e_client, tenant))

    assert response.status_code == 429, response.text
    assert response.json()["detail"]["limit_type"] == LIMIT
    assert upstream_calls(upstream) == []


def test_conversations_stop_too(e2e_client, upstream, make_tenant):
    tenant = make_tenant(org_budget_monthly_usd="0", org_settings={"policy": {"conversations_enabled": True}})
    headers = admin_headers(e2e_client, tenant)
    created = e2e_client.post("/api/v1/conversations", json={"title": "t"}, headers=headers)
    assert created.status_code == 201, created.text

    turn = e2e_client.post(
        f"/api/v1/conversations/{created.json()['id']}/turns", json={"model": "openai/gpt-4o-mini", "content": "hi"}, headers=headers,
    )

    assert turn.status_code == 429, turn.text
    assert turn.json()["detail"]["limit_type"] == LIMIT
    assert upstream_calls(upstream) == []


def test_spend_that_is_only_in_the_request_log_still_counts(e2e_client, upstream, make_tenant):
    tenant = make_tenant(org_budget_monthly_usd="5")
    _log_spend(tenant.org_id, "6")

    response = e2e_client.post(CHAT, json=_chat("hello"), headers=tenant.headers)

    assert response.status_code == 429, response.text
    assert response.json()["limit_type"] == LIMIT
    assert upstream_calls(upstream) == []


def test_an_organization_without_a_budget_is_not_capped(e2e_client, make_tenant):
    tenant = make_tenant()
    _log_spend(tenant.org_id, "6")

    assert e2e_client.post(CHAT, json=_chat("hello"), headers=tenant.headers).status_code == 200
