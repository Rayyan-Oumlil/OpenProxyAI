"""A protected document is caught when somebody puts it in their own words."""

import uuid

import pytest
from sqlalchemy import text

from app.config import settings
from app.services import dlp_engine
from app.services.dlp_engine import Rule
from tests import fake_embeddings
from tests.e2e.conftest import _run, admin_headers, upstream_calls

pytestmark = pytest.mark.e2e

SECRET = b"The merger with the northern supplier will be announced in March. The board approves the price first."
REWORDED = "We reveal in March that we combine with our northern vendor, once directors approve the figure."


def _rule(client, headers, **config) -> str:
	body = {"name": "Deal papers", "kind": "documents", "config": {"match_reworded": True, "threshold": 0.5, **config}, "action": "block"}
	response = client.post("/api/v1/dlp/rules", headers=headers, json=body)
	assert response.status_code == 201, response.text
	return response.json()["id"]


def _upload(client, headers, rule: str):
	return client.post(f"/api/v1/dlp/rules/{rule}/documents", headers=headers, files={"file": ("deal.txt", SECRET, "text/plain")})


def _test(client, headers, sentence: str, direction: str = "prompts") -> dict:
	return client.post("/api/v1/dlp/test-sentence", headers=headers, json={"text": sentence, "direction": direction}).json()


def test_a_rewording_of_a_protected_document_is_stopped_and_no_text_of_it_is_kept(e2e_client, make_tenant, upstream, monkeypatch):
	fake_embeddings.install(monkeypatch)
	tenant = make_tenant(org_settings={"policy": {"enforcement_mode": "enforce"}})
	headers = admin_headers(e2e_client, tenant)
	rule = _rule(e2e_client, headers)
	uploaded = _upload(e2e_client, headers, rule)
	assert uploaded.status_code == 200, uploaded.text
	assert uploaded.json()["config"]["reworded_documents"] == ["deal.txt"]

	blocked = e2e_client.post(
		"/v1/chat/completions", headers=tenant.headers, json={"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": REWORDED}]},
	)
	assert blocked.status_code == 446, blocked.text
	assert upstream_calls(upstream) == []
	assert _test(e2e_client, headers, "Please write a birthday note for a colleague who gardens.")["action"] is None
	assert _test(e2e_client, headers, REWORDED, "answers")["action"] is None  # prompts only

	async def stored(session):
		rows = await session.execute(text("SELECT * FROM dlp_passages WHERE org_id = :o"), {"o": tenant.org_id})
		return [dict(r._mapping) for r in rows]

	rows = _run(stored)
	assert rows and all("merger" not in str({k: v for k, v in row.items() if k != "embedding"}) for row in rows)

	# Turned off afterwards: what was covered cannot be checked, so a blocking rule blocks.
	monkeypatch.setattr(settings, "EMBEDDINGS_ENABLED", False)
	off = _test(e2e_client, headers, "Please write a birthday note for a colleague who gardens.")
	assert off["action"] == "block"


def test_reworded_matching_cannot_be_asked_for_while_embeddings_are_off(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	body = {"name": "x", "kind": "documents", "config": {"match_reworded": True}, "action": "block"}
	refused = e2e_client.post("/api/v1/dlp/rules", headers=headers, json=body)
	assert refused.status_code == 422 and refused.json()["detail"]["error"] == "embeddings_off"


def test_the_setting_can_be_changed_but_not_the_fingerprints(e2e_client, make_tenant, monkeypatch):
	fake_embeddings.install(monkeypatch)
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	rule = _rule(e2e_client, headers)
	changed = e2e_client.patch(f"/api/v1/dlp/rules/{rule}", headers=headers, json={"config": {"threshold": 0.9}})
	assert changed.status_code == 200 and changed.json()["config"]["threshold"] == 0.9 and changed.json()["config"]["match_reworded"] is True
	assert e2e_client.patch(f"/api/v1/dlp/rules/{rule}", headers=headers, json={"config": {"hashes": []}}).status_code == 422
	assert e2e_client.patch(f"/api/v1/dlp/rules/{rule}", headers=headers, json={"config": {"threshold": 0.2}}).status_code == 422
