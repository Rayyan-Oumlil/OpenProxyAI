"""A budget must see spend that is still in flight, or answered but not yet logged."""

import threading
import time

import httpx
import pytest

from app.config import settings
from app.services import llm_service
from tests.e2e.conftest import upstream_calls

pytestmark = pytest.mark.e2e

CHAT = "/v1/chat/completions"
IMAGES = "/v1/images/generations"
TINY_BUDGET = "0.01"


# gpt-4o-mini at this max_tokens is held at about $0.0096: just under TINY_BUDGET, so two requests in flight fill it.
LONG_ANSWER = 16_000


def _chat(content: str, stream: bool = False) -> dict:
    return {
        "model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}], "stream": stream,
        "max_tokens": LONG_ANSWER,
    }


def _wait_for_upstream(upstream, count: int) -> None:
    deadline = time.time() + 60
    while len(upstream_calls(upstream)) < count:
        assert time.time() < deadline, f"request {count} never reached the provider"
        time.sleep(0.02)


@pytest.fixture
def unlogged(monkeypatch):
    """The background audit write never gets to run: what a follow-up sent right away can see."""

    async def never(**_kwargs):
        return None

    monkeypatch.setattr(llm_service, "log_request", never)


@pytest.mark.parametrize("stream", [False, True])
def test_chat_spend_counts_before_the_log_is_written(e2e_client, upstream, make_tenant, unlogged, stream):
    tenant = make_tenant(user_budget_daily_usd=TINY_BUDGET)

    first = e2e_client.post(CHAT, json=_chat("[big-usage] spend it", stream), headers=tenant.headers)
    second = e2e_client.post(CHAT, json=_chat("one more", stream), headers=tenant.headers)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["limit_type"] == "user_budget_daily_usd"
    assert len(upstream_calls(upstream)) == 1


def test_non_chat_spend_counts_before_the_log_is_written(e2e_client, upstream, make_tenant, unlogged):
    tenant = make_tenant(user_budget_daily_usd=TINY_BUDGET)
    body = {"model": "openai/dall-e-3", "prompt": "a lighthouse"}

    first = e2e_client.post(IMAGES, json=body, headers=tenant.headers)
    second = e2e_client.post(IMAGES, json=body, headers=tenant.headers)

    assert first.status_code == 200, first.text
    assert second.status_code == 429
    assert len(upstream_calls(upstream)) == 1


@pytest.mark.parametrize("stream", [False, True])
def test_requests_in_flight_fill_the_budget(e2e_client, upstream, make_tenant, stream):
    """Two unanswered requests hold about $0.019 of a $0.01 budget, so a third is not forwarded."""
    tenant = make_tenant(user_budget_daily_usd=TINY_BUDGET)
    statuses: list[int] = []

    def send(content: str) -> None:
        statuses.append(e2e_client.post(CHAT, json=_chat(content, stream), headers=tenant.headers).status_code)

    in_flight = [threading.Thread(target=send, args=(f"[hold] {i}",)) for i in range(2)]
    try:
        for count, thread in enumerate(in_flight, start=1):
            thread.start()
            _wait_for_upstream(upstream, count)
        third = e2e_client.post(CHAT, json=_chat("third", stream), headers=tenant.headers)
    finally:
        httpx.post(f"{upstream.base_url.removesuffix('/v1')}/__release")
        for thread in in_flight:
            thread.join()

    assert third.status_code == 429, third.text
    assert third.json()["retry_after"] == 1
    assert "in progress" in third.json()["detail"]
    assert statuses == [200, 200]
    assert len(upstream_calls(upstream)) == 2


@pytest.mark.parametrize("stream", [False, True])
def test_a_failed_call_gives_its_hold_back(e2e_client, make_tenant, monkeypatch, stream):
    monkeypatch.setattr(settings, "UNPRICED_CALL_COST_USD", 1.0)  # the unknown model below is held at $1
    tenant = make_tenant(user_budget_daily_usd=TINY_BUDGET)

    failed = e2e_client.post(CHAT, json={**_chat("x", stream), "model": "openai/fail-500"}, headers=tenant.headers)
    after = e2e_client.post(CHAT, json=_chat("y", stream), headers=tenant.headers)

    assert failed.status_code == 502
    assert after.status_code == 200, after.text
