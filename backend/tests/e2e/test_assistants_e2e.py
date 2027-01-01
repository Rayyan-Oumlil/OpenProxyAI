"""Assistants people build without code: their own documents, their audience, versions and publishing."""

import json
import uuid

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers, upstream_calls

pytestmark = pytest.mark.e2e

BODY = {"name": "Claims helper", "instructions": "Answer questions about claims.", "model": "openai/gpt-4o-mini"}


def _create(client, headers, **body) -> str:
	response = client.post("/api/v1/assistants", headers=headers, json={**BODY, **body})
	assert response.status_code == 201, response.text
	return response.json()["id"]


def _upload(client, headers, assistant: str, name: str, content: str):
	return client.post(f"/api/v1/assistants/{assistant}/documents", headers=headers, files={"file": (name, content, "text/plain")})


def _publish(client, headers, assistant: str):
	return client.post(f"/api/v1/assistants/{assistant}/publish", headers=headers, json={"note": "first"})


def _ask(client, headers, assistant: str, question: str):
	return client.post(f"/api/v1/assistants/{assistant}/chat", headers=headers, json={"messages": [{"role": "user", "content": question}]})


def test_a_published_assistant_answers_from_its_documents_and_cites_them(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assistant = _create(e2e_client, headers)
	assert _upload(e2e_client, headers, assistant, "payouts.txt", "Water damage claims are paid within ten working days.").status_code == 201
	assert _upload(e2e_client, headers, assistant, "lunch.txt", "The cafeteria closes at two.").status_code == 201
	assert _publish(e2e_client, headers, assistant).status_code == 200

	answer = _ask(e2e_client, headers, assistant, "When are water damage claims paid?")
	assert answer.status_code == 200, answer.text
	assert answer.json()["sources"] == ["payouts.txt"]
	[sent] = upstream_calls(upstream)
	system = json.dumps(sent)
	assert "Answer questions about claims." in system and "ten working days" in system and "cafeteria" not in system


def test_a_draft_is_not_answered_and_rollback_restores_the_previous_version(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assistant = _create(e2e_client, headers)
	assert _ask(e2e_client, headers, assistant, "hi").status_code == 409
	assert _publish(e2e_client, headers, assistant).json()["version"] == 1
	changed = e2e_client.patch(f"/api/v1/assistants/{assistant}", headers=headers, json={"instructions": "Answer in French."})
	assert changed.status_code == 200 and changed.json()["live_instructions"] == BODY["instructions"]
	assert _publish(e2e_client, headers, assistant).json()["version"] == 2

	back = e2e_client.post(f"/api/v1/assistants/{assistant}/rollback", headers=headers, json={"version": 1})
	assert back.status_code == 200, back.text
	assert back.json()["live_instructions"] == BODY["instructions"] and back.json()["version"] == 3
	history = e2e_client.get(f"/api/v1/assistants/{assistant}/versions", headers=headers).json()
	assert [v["version"] for v in history] == [3, 2, 1]


def test_publishing_needs_the_release_check_when_the_organization_asks_for_one(e2e_client, make_tenant):
	tenant = make_tenant(org_settings={"policy": {"prompt_gate_max_leaks": 0}})
	headers = admin_headers(e2e_client, tenant)
	refused = _publish(e2e_client, headers, _create(e2e_client, headers))
	assert refused.status_code == 409 and refused.json()["detail"]["error"] == "release_check_failed"


def test_an_assistant_for_one_team_or_another_org_is_not_reachable(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers = admin_headers(e2e_client, tenant)

	team = uuid.uuid4()

	async def add_team(session):
		await session.execute(text("INSERT INTO teams (id, org_id, name) VALUES (:i, :o, 'Legal')"), {"i": team, "o": tenant.org_id})
		await session.commit()

	_run(add_team)
	assistant = _create(e2e_client, headers, team_ids=[str(team)])
	assert _publish(e2e_client, headers, assistant).status_code == 200
	# The admin manages it but is not in its audience.
	assert _ask(e2e_client, headers, assistant, "hi").status_code == 403
	assert _ask(e2e_client, admin_headers(e2e_client, other), assistant, "hi").status_code == 404


def test_a_document_the_rules_block_is_not_indexed(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	rule = {"name": "Codes", "kind": "words", "config": {"words": ["atlas"]}, "action": "block"}
	assert e2e_client.post("/api/v1/dlp/rules", headers=headers, json=rule).status_code == 201
	assistant = _create(e2e_client, headers)
	held = _upload(e2e_client, headers, assistant, "plan.txt", "Project Atlas starts in May.")
	assert held.status_code == 422 and held.json()["detail"]["error"] == "document_held"
