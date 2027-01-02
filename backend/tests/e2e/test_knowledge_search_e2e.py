"""Finding passages by meaning as well as words, reading PDF and Word files, and who may read which document."""

import asyncio
import json
import uuid

import pytest
from sqlalchemy import text

from app.services import jobs
from tests import fake_embeddings
from tests.e2e.conftest import _run, admin_headers, upstream_calls
from tests.e2e.test_assistants_e2e import _ask, _create, _publish, _upload
from tests.test_text_extraction import docx_bytes, pdf_bytes

pytestmark = pytest.mark.e2e


def _team(tenant, name: str, member: bool) -> str:
	team = uuid.uuid4()

	async def add(session):
		await session.execute(text("INSERT INTO teams (id, org_id, name) VALUES (:i, :o, :n)"), {"i": team, "o": tenant.org_id, "n": name})
		if member:
			await session.execute(
				text("INSERT INTO team_members (team_id, user_id) SELECT :t, id FROM users WHERE org_id = :o"), {"t": team, "o": tenant.org_id},
			)
		await session.commit()

	_run(add)
	return str(team)


def _sent(upstream) -> str:
	return json.dumps(upstream_calls(upstream)[-1])


def test_a_question_worded_differently_finds_the_passage_once_it_is_indexed(e2e_client, make_tenant, upstream, monkeypatch, app_role_sessions):
	fake_embeddings.install(monkeypatch)
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assistant = _create(e2e_client, headers)
	uploaded = _upload(e2e_client, headers, assistant, "claims.txt", "Water claims are paid within ten days.")
	assert uploaded.status_code == 201, uploaded.text
	assert uploaded.json()["waiting"] == 1 and uploaded.json()["meaning_search"] is True
	_upload(e2e_client, headers, assistant, "lunch.txt", "The cafeteria closes at two.")
	_publish(e2e_client, headers, assistant)

	asyncio.run(jobs.run_due_jobs())
	listed = e2e_client.get("/api/v1/assistants", headers=headers).json()
	assert listed[0]["waiting"] == 0

	answer = _ask(e2e_client, headers, assistant, "Flood reimbursement?")  # no word in common with the passage
	assert answer.status_code == 200, answer.text
	assert answer.json()["sources"] == ["claims.txt"] and "within ten days" in _sent(upstream)


def test_without_embeddings_search_is_by_words_and_nothing_is_queued(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assistant = _create(e2e_client, headers)
	uploaded = _upload(e2e_client, headers, assistant, "claims.txt", "Water damage claims are paid within ten working days.").json()
	assert uploaded["meaning_search"] is False and uploaded["waiting"] == 0
	_publish(e2e_client, headers, assistant)
	assert _ask(e2e_client, headers, assistant, "Flood reimbursement?").json()["sources"] == []


def test_pdf_and_word_files_are_read(e2e_client, make_tenant, upstream):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assistant = _create(e2e_client, headers)
	url = f"/api/v1/assistants/{assistant}/documents"
	pdf = e2e_client.post(url, headers=headers, files={"file": ("refunds.pdf", pdf_bytes("Refunds take ten days."), "application/pdf")})
	word = e2e_client.post(url, headers=headers, files={"file": ("appeals.docx", docx_bytes("Appeals go to the Legal desk."), "application/octet-stream")})
	assert pdf.status_code == 201 and word.status_code == 201, (pdf.text, word.text)
	broken = e2e_client.post(url, headers=headers, files={"file": ("x.pdf", b"nope", "application/pdf")})
	assert broken.status_code == 422 and broken.json()["detail"]["error"] == "invalid_file"
	_publish(e2e_client, headers, assistant)
	assert _ask(e2e_client, headers, assistant, "Where do appeals go?").json()["sources"] == ["appeals.docx"]


def test_a_document_is_read_only_by_the_teams_it_is_for(e2e_client, make_tenant, upstream, monkeypatch, app_role_sessions):
	fake_embeddings.install(monkeypatch)
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	mine, theirs = _team(tenant, "Claims", True), _team(tenant, "Executives", False)
	assistant = _create(e2e_client, headers)
	url = f"/api/v1/assistants/{assistant}/documents"
	secret = e2e_client.post(
		url, headers=headers, data={"team_ids": [theirs]}, files={"file": ("salaries.txt", "Executive salaries are paid quarterly.", "text/plain")},
	)
	assert secret.status_code == 201, secret.text
	assert secret.json()["document_access"] == {"salaries.txt": [theirs]}
	_upload(e2e_client, headers, assistant, "claims.txt", "Claims are paid weekly.")
	_publish(e2e_client, headers, assistant)
	asyncio.run(jobs.run_due_jobs())

	answer = _ask(e2e_client, headers, assistant, "When are salaries paid?")
	assert answer.json()["sources"] == ["claims.txt"] and "Executive" not in _sent(upstream)

	# A new copy of the file keeps who may read it.
	again = _upload(e2e_client, headers, assistant, "salaries.txt", "Executive salaries are paid monthly.")
	assert again.json()["document_access"]["salaries.txt"] == [theirs]

	opened = e2e_client.put(f"{url}/access", headers=headers, json={"document": "salaries.txt", "team_ids": [mine]})
	assert opened.status_code == 200, opened.text
	assert "salaries.txt" in _ask(e2e_client, headers, assistant, "When are salaries paid?").json()["sources"]
	missing = e2e_client.put(f"{url}/access", headers=headers, json={"document": "nothing.txt", "team_ids": []})
	assert missing.status_code == 404
	stranger = e2e_client.put(f"{url}/access", headers=headers, json={"document": "salaries.txt", "team_ids": [str(uuid.uuid4())]})
	assert stranger.status_code == 404
