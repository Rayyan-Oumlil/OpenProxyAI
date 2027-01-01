"""The review queue: captured conversations worth reusing wait for a named person, and only what one approves is kept."""

import time
import uuid

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers

pytestmark = pytest.mark.e2e

CAPTURE = {"policy": {"payload_capture_sample_rate": 1.0}}


def _sql(statement: str, **values) -> list:
	async def query(session):
		result = await session.execute(text(statement), values)
		rows = [dict(r._mapping) for r in result] if result.returns_rows else []
		await session.commit()
		return rows

	return _run(query)


def _asked(client, tenant, content: str, score: float | None, source: str = "judge") -> str:
	"""One captured request, optionally scored. Returns its request id."""
	known = {r["request_id"] for r in _sql("SELECT request_id FROM request_payloads WHERE org_id = :o", o=tenant.org_id)}
	body = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}]}
	assert client.post("/v1/chat/completions", headers=tenant.headers, json=body).status_code == 200
	for _ in range(100):  # capture is written after the answer
		new = [r["request_id"] for r in _sql("SELECT request_id FROM request_payloads WHERE org_id = :o", o=tenant.org_id) if r["request_id"] not in known]
		if new:
			break
		time.sleep(0.05)
	if score is not None:
		_sql(
			"INSERT INTO request_scores (id, org_id, request_id, score_name, value, source) VALUES (:i, :o, :r, 'helpful', :v, :s)",
			i=uuid.uuid4(), o=tenant.org_id, r=new[0], v=score, s=source,
		)
	return str(new[0])


def _queue(client, headers) -> list[dict]:
	response = client.get("/api/v1/review-queue", headers=headers)
	assert response.status_code == 200, response.text
	return response.json()


def _decide(client, headers, ids: list[str], approve: bool) -> int:
	response = client.post("/api/v1/review-queue/decide", headers=headers, json={"request_ids": ids, "approve": approve})
	assert response.status_code == 200, response.text
	return response.json()["decided"]


def test_only_well_graded_or_marked_conversations_wait(e2e_client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	good = _asked(e2e_client, tenant, "reset a password", 0.75)
	down = _asked(e2e_client, tenant, "refund", 0, source="console")
	_asked(e2e_client, tenant, "poorly graded", 0.5)
	_asked(e2e_client, tenant, "never scored", None)

	waiting = {item["request_id"]: item for item in _queue(e2e_client, headers)}

	assert set(waiting) == {good, down}
	assert (waiting[good]["reason"], waiting[down]["reason"]) == ("Graded well", "Marked down")
	assert (waiting[good]["question"], waiting[good]["answer"]) == ("reset a password", "echo: reset a password")


def test_a_gold_item_needs_an_approver_and_outlives_the_capture(e2e_client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	kept = _asked(e2e_client, tenant, "keep me", 1)
	dropped = _asked(e2e_client, tenant, "drop me", 1)
	assert e2e_client.get("/api/v1/knowledge", headers=headers).json() == []

	assert _decide(e2e_client, headers, [kept], True) == 1
	assert _decide(e2e_client, headers, [dropped], False) == 1
	assert _decide(e2e_client, headers, [kept, dropped], True) == 0, "decided once"
	_sql("DELETE FROM request_payloads WHERE org_id = :o", o=tenant.org_id)

	[item] = e2e_client.get("/api/v1/knowledge", headers=headers).json()
	assert (item["question"], item["answer"], item["approved_by"]) == ("keep me", "echo: keep me", tenant.admin_email)
	assert _queue(e2e_client, headers) == []
	refused = _sql("SELECT question, answer FROM knowledge_items WHERE org_id = :o AND state = 'rejected'", o=tenant.org_id)
	assert refused == [{"question": None, "answer": None}]

	assert e2e_client.delete(f"/api/v1/knowledge/{item['id']}", headers=headers).status_code == 204
	assert e2e_client.get("/api/v1/knowledge", headers=headers).json() == []
	assert _sql("SELECT question FROM knowledge_items WHERE org_id = :o AND question IS NOT NULL", o=tenant.org_id) == []


def test_another_org_sees_and_decides_nothing(e2e_client, make_tenant):
	tenant, other = make_tenant(org_settings=CAPTURE), make_tenant()
	mine = _asked(e2e_client, tenant, "private", 1)
	theirs = admin_headers(e2e_client, other)

	assert _queue(e2e_client, theirs) == []
	assert _decide(e2e_client, theirs, [mine], True) == 0
