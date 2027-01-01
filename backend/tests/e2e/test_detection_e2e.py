"""Detection over what the gateway already recorded, and the cases people open from it."""

import asyncio
import uuid

import pytest
from sqlalchemy import text

from app.services import detection
from tests.e2e.conftest import _run, admin_headers

pytestmark = pytest.mark.e2e


@pytest.fixture(autouse=True)
def _passes_run_as_the_app_role(app_role_sessions) -> None:
	"""The detection pass has its own event loop, and row-level security must apply to it."""


def _decisions(tenant, count: int, outcome: str, minutes_ago: float = 1, key_id=None) -> None:
	key = key_id or _key_id(tenant)

	async def insert(session):
		for _ in range(count):
			await session.execute(
				text(
					"INSERT INTO request_decisions (id, org_id, request_id, api_key_id, channel, outcome, stage, reason_code, created_at) "
					"VALUES (gen_random_uuid(), :o, gen_random_uuid(), :k, 'proxy', :outcome, 'policy', 'blocked_keyword', "
					"(now() AT TIME ZONE 'utc') - make_interval(secs => :ago))"
				),
				{"o": tenant.org_id, "k": key, "outcome": outcome, "ago": minutes_ago * 60},
			)
		await session.commit()

	_run(insert)


def _key_id(tenant) -> uuid.UUID:
	async def query(session):
		return await session.scalar(text("SELECT id FROM api_keys WHERE org_id = :o"), {"o": tenant.org_id})

	return _run(query)


def _detect() -> None:
	asyncio.run(detection.run_detections())


def _found(client, headers) -> list[dict]:
	return client.get("/api/v1/detections", headers=headers).json()["detections"]


def test_five_blocks_in_ten_minutes_raise_one_alert(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	_decisions(tenant, 4, "stopped")
	_detect()
	assert _found(e2e_client, headers) == []
	_decisions(tenant, 1, "stopped")
	_detect()
	_detect()
	[alert] = _found(e2e_client, headers)
	assert (alert["kind"], alert["severity"], alert["evidence"]["count"]) == ("repeated_blocks", "high", 5)
	assert alert["subject_type"] == "api_key"


def test_a_quiet_subject_has_no_baseline_and_no_alert(e2e_client, make_tenant):
	tenant = make_tenant()
	_decisions(tenant, 80, "passed")
	_detect()
	assert _found(e2e_client, admin_headers(e2e_client, tenant)) == []


def test_a_burst_far_above_the_usual_hours_is_an_alert(e2e_client, make_tenant):
	tenant = make_tenant()
	for day in range(1, 8):
		_decisions(tenant, 3, "passed", minutes_ago=day * 24 * 60)
	_decisions(tenant, 80, "passed")
	_detect()
	[alert] = _found(e2e_client, admin_headers(e2e_client, tenant))
	assert (alert["kind"], alert["evidence"]["count"]) == ("unusual_volume", 80)


def test_a_case_revokes_the_key_and_keeps_the_timeline(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	_decisions(tenant, 6, "stopped")
	_detect()
	[alert] = _found(e2e_client, headers)

	opened = e2e_client.post("/api/v1/cases", headers=headers, json={"title": "Blocked over and over", "severity": "high", "detection_ids": [alert["id"]]})
	assert opened.status_code == 201, opened.text
	case = opened.json()["id"]
	acted = e2e_client.post(f"/api/v1/cases/{case}/respond", headers=headers, json={"action": "revoke_key", "subject_id": alert["subject_id"]})
	assert acted.status_code == 200, acted.text

	chat = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]}
	assert e2e_client.post("/v1/chat/completions", headers=tenant.headers, json=chat).status_code == 401
	detail = e2e_client.get(f"/api/v1/cases/{case}", headers=headers).json()
	assert [e["text"] for e in detail["events"]] == ["Case opened", "Key revoked"]
	assert len([row for row in detail["timeline"] if row["outcome"] == "stopped"]) == 6

	closed = e2e_client.patch(f"/api/v1/cases/{case}", headers=headers, json={"state": "closed"}).json()
	assert closed["state"] == "closed" and closed["closed_at"]


def test_only_a_subject_of_the_case_can_be_acted_on_and_other_orgs_see_nothing(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers, outsider = admin_headers(e2e_client, tenant), admin_headers(e2e_client, other)
	_decisions(tenant, 5, "stopped")
	_detect()
	[alert] = _found(e2e_client, headers)
	case = e2e_client.post("/api/v1/cases", headers=headers, json={"title": "One", "severity": "low", "detection_ids": [alert["id"]]}).json()["id"]

	wrong = e2e_client.post(f"/api/v1/cases/{case}/respond", headers=headers, json={"action": "revoke_key", "subject_id": str(_key_id(other))})
	assert wrong.status_code == 409
	assert _found(e2e_client, outsider) == []
	assert e2e_client.get(f"/api/v1/cases/{case}", headers=outsider).status_code == 404
	assert e2e_client.post("/api/v1/cases", headers=outsider, json={"title": "x", "severity": "low", "detection_ids": [alert["id"]]}).status_code == 404


def test_baselines_give_a_value_for_each_of_thirty_days(e2e_client, make_tenant):
	tenant = make_tenant()
	_decisions(tenant, 3, "passed")
	_decisions(tenant, 2, "stopped")
	series = e2e_client.get("/api/v1/detections/baselines", headers=admin_headers(e2e_client, tenant)).json()
	by_name = {s["metric"]: s["values"] for s in series}
	assert len(by_name["requests"]) == 30 and by_name["requests"][-1] == 5 and by_name["stopped"][-1] == 2
