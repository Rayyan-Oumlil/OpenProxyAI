"""What people ask about, synthetic knowledge labelled as such, and the context a person keeps about themself."""

import asyncio
import json

import pytest

from app.services import jobs
from tests.e2e.conftest import admin_headers, upstream_calls
from tests.e2e.test_review_queue_e2e import CAPTURE, _asked, _decide

pytestmark = pytest.mark.e2e

MODEL = "openai/gpt-4o-mini"


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


def test_captured_questions_are_labelled_once_with_the_organizations_topics(client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(client, tenant)
	_asked(client, tenant, "reset a password", None)
	assert client.post("/api/v1/intelligence/label", headers=headers, json={"model": MODEL}).status_code == 409
	assert client.put("/api/v1/intelligence/topics", headers=headers, json={"topics": ["Claims", "Accounts"]}).status_code == 200

	assert client.post("/api/v1/intelligence/label", headers=headers, json={"model": MODEL}).json() == {"queued": 1}
	asyncio.run(jobs.run_due_jobs())
	found = client.get("/api/v1/intelligence/insights", headers=headers).json()
	assert found["labelled"] == 1 and found["unlabelled"] == 0
	# The fake model answers with none of the topics, so it is counted as Other rather than invented.
	assert found["topics"] == [{"topic": "Other", "count": 1, "share": 1.0}]
	assert client.post("/api/v1/intelligence/label", headers=headers, json={"model": MODEL}).json() == {"queued": 0}


def test_synthetic_items_wait_for_a_person_and_stay_labelled(client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(client, tenant)
	_decide(client, headers, [_asked(client, tenant, "reset a password", 1)], True)
	[item] = client.get("/api/v1/knowledge", headers=headers).json()
	made = client.post(f"/api/v1/knowledge/{item['id']}/synthetic", headers=headers, json={"model": MODEL})
	assert made.status_code == 201, made.text
	assert made.json()["synthetic"] is True and made.json()["state"] == "draft"
	kept = client.post(f"/api/v1/knowledge/{made.json()['id']}/keep", headers=headers)
	assert kept.json()["state"] == "approved" and kept.json()["synthetic"] is True


def test_a_deleted_context_is_no_longer_added_to_prompts(client, make_tenant, upstream):
	tenant = make_tenant()
	headers = admin_headers(client, tenant)
	assistant = client.post("/api/v1/assistants", headers=headers, json={"name": "a", "instructions": "Help.", "model": MODEL}).json()["id"]
	client.post(f"/api/v1/assistants/{assistant}/publish", headers=headers, json={})

	def ask() -> str:
		before = len(upstream_calls(upstream))
		response = client.post(f"/api/v1/assistants/{assistant}/chat", headers=headers, json={"messages": [{"role": "user", "content": "hi"}]})
		assert response.status_code == 200, response.text
		return json.dumps(upstream_calls(upstream)[before:])

	assert client.get("/api/v1/me/context", headers=headers).json()["enabled"] is False
	body = {"enabled": True, "style": "Short, tables first", "tasks": "SQL", "language": "French"}
	assert client.put("/api/v1/me/context", headers=headers, json=body).status_code == 200
	assert "Short, tables first" in ask()
	assert client.delete("/api/v1/me/context", headers=headers).status_code == 204
	assert "Short, tables first" not in ask()
