"""What is at risk in an organization's AI setup, read from what the gateway already knows."""

import datetime

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers

pytestmark = pytest.mark.e2e


def _sql(statement: str, **values) -> None:
	async def run(session):
		await session.execute(text(statement), values)
		await session.commit()

	_run(run)


def _findings(client, headers) -> dict[str, list[dict]]:
	response = client.get("/api/v1/posture", headers=headers)
	assert response.status_code == 200, response.text
	found: dict[str, list[dict]] = {}
	for finding in response.json()["findings"]:
		found.setdefault(finding["check"], []).append(finding)
	return found


def test_a_fixed_finding_disappears(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	[key] = _findings(e2e_client, headers)["key_never_expires"]
	assert key["severity"] == "medium" and key["fix"] == "/keys"
	_sql("UPDATE api_keys SET expires_at = now() + interval '30 days' WHERE org_id = :o", o=tenant.org_id)
	assert "key_never_expires" not in _findings(e2e_client, headers)


def test_protection_left_off_and_an_unused_key_are_listed(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	found = _findings(e2e_client, headers)
	assert "injection_detection_off" in found and "answers_unchecked" in found
	assert "key_unused" not in found  # a new key has not had the time to be used
	_sql("UPDATE api_keys SET created_at = now() - interval '200 days' WHERE org_id = :o", o=tenant.org_id)
	assert len(_findings(e2e_client, headers)["key_unused"]) == 1


def test_an_overdue_review_is_listed_until_a_new_date_is_set(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	[asset] = [a for a in e2e_client.get("/api/v1/governance/assets", headers=headers).json() if a["asset_type"] == "api_key"]
	me = asset["asset_id"]
	past = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
	body = {"asset_type": "api_key", "asset_id": me, "review_by": past}
	assert e2e_client.put("/api/v1/governance/reviews", headers=headers, json=body).status_code == 200
	[overdue] = _findings(e2e_client, headers)["review_overdue"]
	assert overdue["asset_id"] == me

	body["review_by"] = (datetime.date.today() + datetime.timedelta(days=90)).isoformat()
	assert e2e_client.put("/api/v1/governance/reviews", headers=headers, json=body).status_code == 200
	assert "review_overdue" not in _findings(e2e_client, headers)
	[asset] = [a for a in e2e_client.get("/api/v1/governance/assets", headers=headers).json() if a["asset_id"] == me]
	assert asset["review_by"] == body["review_by"] and asset["owner"] == tenant.admin_email


def test_posture_never_reads_another_org(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	mine = _findings(e2e_client, admin_headers(e2e_client, tenant))
	outsider = admin_headers(e2e_client, other)
	theirs = _findings(e2e_client, outsider)
	assert {f["asset_id"] for f in mine["key_never_expires"]}.isdisjoint({f["asset_id"] for f in theirs["key_never_expires"]})
	body = {"asset_type": "api_key", "asset_id": mine["key_never_expires"][0]["asset_id"], "review_by": "2027-01-01"}
	assert e2e_client.put("/api/v1/governance/reviews", headers=outsider, json=body).status_code == 404


def test_the_analytics_numbers_match_the_records(e2e_client, make_tenant):
	tenant = make_tenant()
	for reason, count in (("blocked_keyword", 3), ("pii_detected", 1)):
		for _ in range(count):
			_sql(
				"INSERT INTO request_decisions (id, org_id, request_id, channel, outcome, stage, reason_code) "
				"VALUES (gen_random_uuid(), :o, gen_random_uuid(), 'proxy', 'stopped', 'policy', :r)",
				o=tenant.org_id, r=reason,
			)
	data = e2e_client.get("/api/v1/posture/analytics", headers=admin_headers(e2e_client, tenant)).json()
	assert data["stopped_by_reason"] == [{"reason": "blocked_keyword", "count": 3}, {"reason": "pii_detected", "count": 1}]
	assert data["stopped_per_day"][-1] == 4 and len(data["stopped_per_day"]) == 30
