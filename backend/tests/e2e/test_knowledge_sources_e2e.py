"""Reading a whole source: what is indexed, held or a duplicate, what changes at the next sync, and who may be quoted it."""

import asyncio
import json

import pytest

from app.config import settings
from app.services import jobs, knowledge_sync
from tests.e2e.conftest import admin_headers, upstream_calls
from tests.e2e.test_assistants_e2e import _ask, _create, _publish
from tests.e2e.test_knowledge_search_e2e import _team

pytestmark = pytest.mark.e2e

LONG = " ".join(f"Clause {n}: the claimant sends form {n} to the claims desk within thirty days." for n in range(30))


@pytest.fixture
def folder(monkeypatch, tmp_path):
	monkeypatch.setattr(settings, "KNOWLEDGE_FOLDER_ROOT", str(tmp_path))

	def of(tenant):
		path = tmp_path / str(tenant.org_id)
		path.mkdir(exist_ok=True)
		return path

	return of


def _source(client, headers, **body) -> str:
	response = client.post("/api/v1/sources", headers=headers, json={"name": "Policies", "kind": "folder", "config": {}, **body})
	assert response.status_code == 201, response.text
	assert response.json()["status"] == "syncing" and response.json()["has_secret"] is False
	return response.json()["id"]


def _run_jobs(times: int = 3) -> None:
	for _ in range(times):
		asyncio.run(jobs.run_due_jobs())


def _get(client, headers, source: str) -> dict:
	return next(s for s in client.get("/api/v1/sources", headers=headers).json() if s["id"] == source)


def _documents(client, headers, source: str) -> dict[str, dict]:
	return {d["name"]: d for d in client.get(f"/api/v1/sources/{source}/documents", headers=headers).json()}


def _sync(client, headers, source: str, full: bool = False) -> None:
	assert client.post(f"/api/v1/sources/{source}/sync", headers=headers, json={"full": full}).status_code == 200
	_run_jobs()


def test_a_source_is_classified_deduplicated_answered_from_and_kept_current(
	e2e_client, make_tenant, upstream, folder, monkeypatch, app_role_sessions,
):
	monkeypatch.setattr(knowledge_sync, "PER_RUN", 2)  # the sync has to continue over several runs
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	rule = {"name": "Code names", "kind": "words", "config": {"words": ["atlas"]}, "action": "block"}
	assert e2e_client.post("/api/v1/dlp/rules", headers=headers, json=rule).status_code == 201
	files = folder(tenant)
	(files / "claims.txt").write_text(LONG)
	(files / "claims-copy.txt").write_text(LONG.replace("form 7 ", "form seven "))
	(files / "contacts.txt").write_text("Refunds: write to ada@example.com about water damage.")
	(files / "plan.txt").write_text("Project Atlas starts in May.")
	(files / "broken.pdf").write_bytes(b"not a pdf")

	source = _source(e2e_client, headers)
	_run_jobs(5)
	got = _get(e2e_client, headers, source)
	assert got["status"] == "ok" and got["synced_at"], got
	assert {k: got["documents"][k] for k in ("indexed", "duplicate", "held", "failed")} == {"indexed": 2, "duplicate": 1, "held": 1, "failed": 1}
	listed = _documents(e2e_client, headers, source)
	assert listed["claims.txt"]["status"] == "duplicate" and "claims-copy.txt" in listed["claims.txt"]["reason"]
	assert listed["plan.txt"]["status"] == "held" and listed["plan.txt"]["risk"] == "high"
	assert listed["contacts.txt"]["risk"] == "medium" and listed["contacts.txt"]["sensitive_types"]

	assistant = _create(e2e_client, headers, source_ids=[source])
	_publish(e2e_client, headers, assistant)
	answer = _ask(e2e_client, headers, assistant, "Who handles water damage refunds?")
	assert answer.json()["sources"] == ["contacts.txt"], answer.text
	assert "Atlas" not in json.dumps(upstream_calls(upstream)[-1])

	# A file that goes is forgotten, and what stood for its copies is read again.
	(files / "claims-copy.txt").unlink()
	(files / "contacts.txt").write_text("Refunds: the finance desk handles water damage.")
	_sync(e2e_client, headers, source)
	_sync(e2e_client, headers, source)
	listed = _documents(e2e_client, headers, source)
	assert "claims-copy.txt" not in listed and listed["claims.txt"]["status"] == "indexed"
	assert listed["contacts.txt"]["risk"] == "low"
	assert "finance desk" in _ask(e2e_client, headers, assistant, "water damage refunds desk").text or "finance desk" in json.dumps(upstream_calls(upstream)[-1])


def test_a_sources_readers_apply_to_its_documents_and_one_document_can_differ(e2e_client, make_tenant, folder, app_role_sessions):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	theirs = _team(tenant, "Executives", False)
	files = folder(tenant)
	(files / "salaries.txt").write_text("Executive salaries are paid quarterly.")
	(files / "holidays.txt").write_text("Holidays are paid in July.")
	source = _source(e2e_client, headers, team_ids=[theirs])
	_run_jobs()
	assistant = _create(e2e_client, headers, source_ids=[source])
	_publish(e2e_client, headers, assistant)
	assert _ask(e2e_client, headers, assistant, "When are salaries and holidays paid?").json()["sources"] == []

	document = _documents(e2e_client, headers, source)["holidays.txt"]["id"]
	url = f"/api/v1/sources/{source}/documents/{document}/access"
	assert e2e_client.put(url, headers=headers, json={"team_ids": []}).status_code == 200
	assert _ask(e2e_client, headers, assistant, "When are salaries and holidays paid?").json()["sources"] == ["holidays.txt"]
	_sync(e2e_client, headers, source, full=True)
	assert _ask(e2e_client, headers, assistant, "When are salaries and holidays paid?").json()["sources"] == ["holidays.txt"]


def test_a_source_that_cannot_be_read_says_why_and_keeps_what_it_had(e2e_client, make_tenant, folder, app_role_sessions):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	files = folder(tenant)
	(files / "a.txt").write_text("Claims are paid weekly.")
	source = _source(e2e_client, headers)
	_run_jobs()
	changed = e2e_client.patch(f"/api/v1/sources/{source}", headers=headers, json={"config": {"path": "gone"}})
	assert changed.status_code == 200, changed.text
	_run_jobs()
	got = _get(e2e_client, headers, source)
	assert got["status"] == "failed" and got["error"] == "There is no such folder." and got["documents"]["indexed"] == 1


def test_another_organization_sees_nothing_and_cannot_attach_the_source(e2e_client, make_tenant, folder):
	tenant, other = make_tenant(), make_tenant()
	headers, theirs = admin_headers(e2e_client, tenant), admin_headers(e2e_client, other)
	folder(tenant)
	source = _source(e2e_client, headers)
	assert e2e_client.get("/api/v1/sources", headers=theirs).json() == []
	assert e2e_client.get(f"/api/v1/sources/{source}/documents", headers=theirs).status_code == 404
	refused = e2e_client.post(
		"/api/v1/assistants", headers=theirs, json={"name": "a", "instructions": "i", "model": "openai/gpt-4o-mini", "source_ids": [source]},
	)
	assert refused.status_code == 404
	assert e2e_client.delete(f"/api/v1/sources/{source}", headers=theirs).status_code == 404
	assert e2e_client.delete(f"/api/v1/sources/{source}", headers=headers).status_code == 204


def test_removing_a_source_detaches_it_so_its_assistants_can_still_be_saved(e2e_client, make_tenant, folder, app_role_sessions):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	folder(tenant)
	source = _source(e2e_client, headers)
	assistant = _create(e2e_client, headers, source_ids=[source])
	_publish(e2e_client, headers, assistant)
	assert e2e_client.delete(f"/api/v1/sources/{source}", headers=headers).status_code == 204
	[listed] = e2e_client.get("/api/v1/assistants", headers=headers).json()
	assert listed["source_ids"] == []
	back = e2e_client.post(f"/api/v1/assistants/{assistant}/rollback", headers=headers, json={"version": 1})
	assert back.status_code == 200 and back.json()["source_ids"] == []
