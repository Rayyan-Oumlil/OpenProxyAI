"""A streamed answer must pass the same response guardrails as a plain one, before the client sees it."""
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks

from app.services import llm_service as llm_module
from app.services import policy_service as policy_module
from tests.conftest import FakeDB
from tests.test_provider_fallback import _patch_common
from tests.test_streaming_usage import USAGE_CHUNK, _delta, _Stream

SSN = "123-45-6789"
FINISH = {"id": "x", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}


async def _stream_body(monkeypatch, fake_redis, chunks, **policy) -> str:
    _patch_common(monkeypatch)
    config = policy_module.PolicyConfig(response_guardrails_enabled=True, **policy)

    async def load(*a, **kw):
        return config

    async def keys(*a, **kw):
        return [(None, "sk-test")]

    async def acompletion(**kw):
        return _Stream(chunks)

    monkeypatch.setattr(policy_module.policy_store, "load", load)
    monkeypatch.setattr(llm_module.llm_service, "_select_provider_keys", keys)
    monkeypatch.setattr(llm_module, "acompletion", acompletion)
    response = await llm_module.llm_service.chat_completion(
        request=llm_module.ChatCompletionRequest(
            model="openai/gpt-4o", messages=[{"role": "user", "content": "hello"}], stream=True,
        ),
        db=FakeDB(), redis=fake_redis,
        user=SimpleNamespace(id=uuid4(), org_id=uuid4(), budget_daily_usd=None),
        api_key=SimpleNamespace(id=uuid4()), request_id=uuid4(),
        background_tasks=BackgroundTasks(), http_request=None,
    )
    return "".join([part async for part in response.body_iterator])


def _text(body: str) -> str:
    events = [line[6:] for line in body.splitlines() if line.startswith("data: ") and line != "data: [DONE]"]
    return "".join(c.get("delta", {}).get("content") or "" for e in events for c in json.loads(e).get("choices", []))


SPLIT_SSN = [_delta("Your SSN is 123-"), _delta("45-6789."), FINISH, USAGE_CHUNK]


@pytest.mark.asyncio
async def test_stream_redacts_pii_split_across_chunks(monkeypatch, fake_redis):
    body = await _stream_body(monkeypatch, fake_redis, list(SPLIT_SSN), enforcement_mode="enforce", response_pii_redact=True)
    assert "45-6789" not in body
    assert _text(body) == "Your SSN is [REDACTED]."
    assert '"finish_reason": "stop"' in body and body.endswith("data: [DONE]\n\n")


@pytest.mark.asyncio
async def test_stream_blocks_pii_before_any_of_it_is_sent(monkeypatch, fake_redis):
    body = await _stream_body(monkeypatch, fake_redis, list(SPLIT_SSN), enforcement_mode="enforce")
    assert "SSN is" not in body
    assert "response_policy_violation" in body


@pytest.mark.asyncio
async def test_stream_blocks_a_keyword(monkeypatch, fake_redis):
    chunks = [_delta("about project-"), _delta("phoenix"), FINISH]
    body = await _stream_body(monkeypatch, fake_redis, chunks, enforcement_mode="enforce", blocked_keywords=["project-phoenix"])
    assert "phoenix" not in body
    assert "response_policy_violation" in body


@pytest.mark.asyncio
async def test_stream_passes_through_in_log_only(monkeypatch, fake_redis):
    body = await _stream_body(monkeypatch, fake_redis, list(SPLIT_SSN), enforcement_mode="log_only")
    assert _text(body) == f"Your SSN is {SSN}."
