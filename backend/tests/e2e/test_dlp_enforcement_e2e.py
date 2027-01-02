"""Data protection rules on real requests: what reaches the provider, what the caller gets, and what is recorded."""

import json
import time
import uuid

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, upstream_calls

pytestmark = pytest.mark.e2e

MODEL = "openai/gpt-4o-mini"


def _sql(statement: str, **params) -> list:
	async def query(session):
		result = await session.execute(text(statement), params)
		rows = result.all() if result.returns_rows else []
		await session.commit()
		return rows

	return _run(query)


def _rule(tenant, action: str, applies_to: str = "prompts", word: str = "falcon") -> str:
	rule_id = uuid.uuid4()
	_sql(
		"INSERT INTO dlp_rules (id, org_id, name, kind, config, action, applies_to) VALUES (:i, :o, 'Code names', 'words', CAST(:c AS jsonb), :a, :d)",
		i=rule_id, o=tenant.org_id, c=json.dumps({"words": [word]}), a=action, d=applies_to,
	)
	return str(rule_id)


def _chat(client, tenant, content: str, **extra):
	return client.post(
		"/v1/chat/completions", headers={"Authorization": f"Bearer {tenant.api_key}"},
		json={"model": MODEL, "messages": [{"role": "user", "content": content}], **extra},
	)


def _incidents(tenant) -> list:
	return _sql("SELECT action_taken, channel, excerpt_masked, rule_name FROM dlp_incidents WHERE org_id = :o ORDER BY created_at", o=tenant.org_id)


def _incidents_once_written(tenant) -> list:
	"""A refused answer and a passed-through stream are recorded just after the response, so the first read can come too early."""
	deadline = time.monotonic() + 5
	while not (rows := _incidents(tenant)) and time.monotonic() < deadline:
		time.sleep(0.05)
	return rows


def test_block_stops_before_the_provider(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	_rule(tenant, "block")
	before = len(upstream_calls(upstream))

	response = _chat(e2e_client, tenant, "ship falcon today")

	assert response.status_code == 446, response.text
	assert len(upstream_calls(upstream)) == before
	[(action, channel, excerpt, name)] = _incidents_once_written(tenant)
	assert (action, channel, name) == ("block", "api", "Code names")
	assert "falcon" not in excerpt and "[REDACTED]" in excerpt


def test_mask_sends_the_placeholder_and_restores_nothing(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	_rule(tenant, "mask")

	response = _chat(e2e_client, tenant, "ship falcon today")

	assert response.status_code == 200, response.text
	sent = json.dumps(upstream_calls(upstream)[-1])
	assert "falcon" not in sent and "ship [REDACTED] today" in sent
	assert [row[0] for row in _incidents_once_written(tenant)] == ["mask"]


def test_monitor_records_an_incident_and_sends(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	_rule(tenant, "monitor")

	assert _chat(e2e_client, tenant, "ship falcon today").status_code == 200

	assert "ship falcon today" in json.dumps(upstream_calls(upstream)[-1])
	assert [row[0] for row in _incidents_once_written(tenant)] == ["monitor"]


def test_a_rule_for_answers_holds_whatever_the_enforcement_mode(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "block", applies_to="answers", word="echo")  # the fake provider answers "echo: <what was sent>"

	response = _chat(e2e_client, tenant, "hi")

	assert response.status_code == 446, response.text
	assert [row[0] for row in _incidents_once_written(tenant)] == ["block"]


def test_a_streamed_answer_is_checked(e2e_client, make_tenant):
	tenant = make_tenant()
	_rule(tenant, "block", applies_to="answers", word="echo")

	response = _chat(e2e_client, tenant, "hi", stream=True)

	assert "response_policy_violation" in response.text or "dlp_blocked" in response.text
	assert "echo: hi" not in response.text
	assert [row[0] for row in _incidents_once_written(tenant)] == ["block"]


def test_every_modality_is_covered(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	_rule(tenant, "block")
	headers = {"Authorization": f"Bearer {tenant.api_key}"}
	before = len(upstream_calls(upstream))
	calls = {
		"/v1/embeddings": {"model": "openai/text-embedding-3-small", "input": "falcon"},
		"/v1/images/generations": {"model": "openai/dall-e-3", "prompt": "a falcon"},
		"/v1/audio/speech": {"model": "openai/tts-1", "input": "falcon", "voice": "alloy"},
		"/v1/responses": {"model": MODEL, "input": "falcon"},
		"/v1/rerank": {"model": "cohere/rerank-v3.5", "query": "falcon", "documents": ["a"]},
	}

	answers = {path: e2e_client.post(path, headers=headers, json=body).status_code for path, body in calls.items()}

	assert answers == {path: 446 for path in calls}
	assert len(upstream_calls(upstream)) == before
