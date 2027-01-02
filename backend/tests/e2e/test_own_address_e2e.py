"""A client adds its user's own address to what it sends; that alone must not flag the request."""

import time

import pytest

from tests.e2e.test_dlp_enforcement_e2e import _sql

pytestmark = pytest.mark.e2e


def _send(client, tenant, text: str) -> None:
	body = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": text}]}
	response = client.post("/v1/chat/completions", json=body, headers=tenant.headers)
	assert response.status_code == 200, response.text


def test_only_someone_elses_address_flags_a_request(e2e_client, upstream, make_tenant):
	tenant = make_tenant(org_settings={"policy": {"pii_detection_enabled": True, "enforcement_mode": "log_only"}})
	[(own,)] = _sql("SELECT email FROM users WHERE org_id = :o", o=tenant.org_id)

	for text in (f"signed in as {own}", "write to grace@acme.io"):
		_send(e2e_client, tenant, text)

	rows = []
	for _ in range(100):
		rows = _sql("SELECT request_metadata->'policy'->>'reason_code' FROM request_logs WHERE org_id = :o ORDER BY created_at", o=tenant.org_id)
		if len(rows) == 2:
			break
		time.sleep(0.05)
	assert [row[0] for row in rows] == [None, "pii_detected"]
