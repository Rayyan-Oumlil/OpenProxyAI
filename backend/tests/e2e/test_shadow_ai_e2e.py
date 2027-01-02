"""The browser extension's API: which AI services people use, as domains and counts only, and the rules sent back."""

import pytest
from sqlalchemy import text

from app.services import shadow_ai
from tests.e2e.conftest import _run, admin_headers

pytestmark = pytest.mark.e2e


def _enroll(client, tenant) -> dict[str, str]:
	response = client.post("/ext/v1/enroll", headers=tenant.headers, json={"channel": "chrome", "version": "0.1.0"})
	assert response.status_code == 201, response.text
	return {"Authorization": f"Bearer {response.json()['token']}"}


def _events(client, device, visits: int, app: str = "chatgpt", account: str = "personal", day: str | None = None) -> None:
	event = {"app": app, "account_kind": account, "visits": visits, **({"day": day} if day else {})}
	response = client.post("/ext/v1/events", headers=device, json={"events": [event]})
	assert response.status_code == 204, response.text


def _apps(client, headers) -> dict:
	response = client.get("/api/v1/shadow/apps", headers=headers)
	assert response.status_code == 200, response.text
	return response.json()


def test_a_device_token_only_reaches_ext_routes(e2e_client, make_tenant):
	tenant = make_tenant()
	device = _enroll(e2e_client, tenant)
	assert e2e_client.get("/ext/v1/policy", headers=device).status_code == 200
	assert e2e_client.get("/api/v1/shadow/apps", headers=device).status_code == 401
	chat = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]}
	assert e2e_client.post("/v1/chat/completions", headers=device, json=chat).status_code == 401
	# And the other way round: a gateway key is not a device.
	assert e2e_client.get("/ext/v1/policy", headers=tenant.headers).status_code == 401


def test_replayed_events_count_once(e2e_client, make_tenant):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	for visits in (3, 3, 5, 4):  # the day's total so far, sent again and out of order
		_events(e2e_client, device, visits)
	data = _apps(e2e_client, headers)
	[app] = data["apps"]
	assert (app["app"], app["people"], app["visits"], app["personal_accounts"], app["status"]) == ("chatgpt", 1, 5, 1, "not_reviewed")
	assert (data["people_covered"], data["apps_found"]) == (1, 1)


def test_the_first_matching_rule_wins(e2e_client, make_tenant):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	rules = [{"app": "claude", "action": "allow", "note": ""}, {"app": "*", "action": "block", "note": "Use the company assistant."}]
	assert e2e_client.put("/api/v1/access-rules", headers=headers, json={"rules": rules}).status_code == 200
	policy = e2e_client.get("/ext/v1/policy", headers=device)
	actions = {a["app"]: a["action"] for a in policy.json()["apps"]}
	assert actions["claude"] == "allow" and actions["chatgpt"] == "block"
	again = e2e_client.get("/ext/v1/policy", headers={**device, "If-None-Match": policy.headers["etag"]})
	assert again.status_code == 304


def test_unknown_services_and_page_content_are_refused(e2e_client, make_tenant):
	tenant = make_tenant()
	device = _enroll(e2e_client, tenant)
	unknown = {"events": [{"app": "my-bank", "account_kind": "unknown", "visits": 1}]}
	assert e2e_client.post("/ext/v1/events", headers=device, json=unknown).status_code == 422
	content = {"events": [{"app": "chatgpt", "account_kind": "unknown", "visits": 1, "prompt": "secret"}]}
	assert e2e_client.post("/ext/v1/events", headers=device, json=content).status_code == 422


def test_a_removed_device_is_shut_out_and_old_sightings_are_deleted(e2e_client, make_tenant, app_role_sessions):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	_events(e2e_client, device, 2)

	async def age(session):
		await session.execute(text("UPDATE app_sightings SET day = day - 100 WHERE org_id = :o"), {"o": tenant.org_id})
		await session.commit()

	_run(age)
	import asyncio

	asyncio.run(shadow_ai.delete_old_sightings())

	async def left(session):
		return await session.scalar(text("SELECT count(*) FROM app_sightings WHERE org_id = :o"), {"o": tenant.org_id})

	assert _run(left) == 0
	[enrolled] = e2e_client.get("/api/v1/shadow/devices", headers=headers).json()
	assert e2e_client.delete(f"/api/v1/shadow/devices/{enrolled['id']}", headers=headers).status_code == 204
	assert e2e_client.get("/ext/v1/policy", headers=device).status_code == 401


def test_another_org_sees_none_of_it(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	_events(e2e_client, _enroll(e2e_client, tenant), 1)
	assert _apps(e2e_client, admin_headers(e2e_client, other))["apps"] == []


def test_the_browser_is_told_which_domains_are_the_companys(e2e_client, make_tenant):
	tenant = make_tenant()
	device = _enroll(e2e_client, tenant)
	assert e2e_client.get("/ext/v1/policy", headers=device).json()["company_domains"] == [tenant.admin_email.split("@")[1]]


def test_learning_the_kind_of_account_does_not_count_the_day_twice(e2e_client, make_tenant):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	_events(e2e_client, device, 3, account="unknown")
	_events(e2e_client, device, 4, account="personal")  # the same visits, now that the account was seen
	[app] = _apps(e2e_client, headers)["apps"]
	assert (app["visits"], app["personal_accounts"]) == (4, 1)
