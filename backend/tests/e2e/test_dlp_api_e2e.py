"""The rules and incidents API."""

import json

import pytest

from tests.e2e.conftest import admin_headers

pytestmark = pytest.mark.e2e

URL = "/api/v1/dlp"
RULE = {"name": "Code names", "kind": "words", "config": {"words": ["falcon"]}, "action": "block"}


def _chat(client, tenant, content: str):
	return client.post(
		"/v1/chat/completions", headers={"Authorization": f"Bearer {tenant.api_key}"},
		json={"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}]},
	)


def test_a_new_rule_applies_to_the_next_request(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	assert _chat(e2e_client, tenant, "falcon").status_code == 200

	rule = e2e_client.post(f"{URL}/rules", json=RULE, headers=headers)
	assert rule.status_code == 201, rule.text
	assert rule.json()["applies_to"] == "prompts"
	assert _chat(e2e_client, tenant, "falcon").status_code == 446

	changed = e2e_client.patch(f"{URL}/rules/{rule.json()['id']}", json={"enabled": False}, headers=headers)
	assert changed.json()["version"] == 2
	assert _chat(e2e_client, tenant, "falcon").status_code == 200


def test_rules_stay_inside_their_organization(e2e_client, make_tenant):
	mine, theirs = make_tenant(), make_tenant()
	rule_id = e2e_client.post(f"{URL}/rules", json=RULE, headers=admin_headers(e2e_client, mine)).json()["id"]
	other = admin_headers(e2e_client, theirs)

	assert e2e_client.get(f"{URL}/rules", headers=other).json() == []
	assert e2e_client.patch(f"{URL}/rules/{rule_id}", json={"enabled": False}, headers=other).status_code == 404
	assert e2e_client.delete(f"{URL}/rules/{rule_id}", headers=other).status_code == 404
	assert _chat(e2e_client, theirs, "falcon").status_code == 200


@pytest.mark.parametrize("bad", [{"kind": "regex", "config": {"pattern": "("}}, {"kind": "classifier", "config": {}}, {"action": "delete"}])
def test_a_rule_that_cannot_work_is_refused(e2e_client, make_tenant, bad):
	headers = admin_headers(e2e_client, make_tenant())

	assert e2e_client.post(f"{URL}/rules", json={**RULE, **bad}, headers=headers).status_code == 422


def test_an_uploaded_list_replaces_the_words(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	rule_id = e2e_client.post(f"{URL}/rules", json=RULE, headers=headers).json()["id"]

	response = e2e_client.post(f"{URL}/rules/{rule_id}/list", files={"file": ("names.csv", b"owl\nheron,ibis\n\n", "text/csv")}, headers=headers)

	assert response.json()["config"]["words"] == ["owl", "heron", "ibis"], response.text
	assert _chat(e2e_client, tenant, "heron").status_code == 446
	assert _chat(e2e_client, tenant, "falcon").status_code == 200
	too_big = e2e_client.post(f"{URL}/rules/{rule_id}/list", files={"file": ("n.csv", b"a\n" * 600_000, "text/csv")}, headers=headers)
	assert too_big.status_code == 413


def test_a_sentence_can_be_tried_without_sending_it(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	e2e_client.post(f"{URL}/rules", json={**RULE, "action": "mask"}, headers=headers)

	found = e2e_client.post(f"{URL}/test-sentence", json={"text": "ship falcon"}, headers=headers).json()

	assert found == {"action": "mask", "rules": ["Code names"], "masked": "ship [REDACTED]"}
	assert e2e_client.get(f"{URL}/incidents", headers=headers).json()["total"] == 0


def test_incidents_are_listed_reviewed_and_counted(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	e2e_client.post(f"{URL}/rules", json=RULE, headers=headers)
	_chat(e2e_client, tenant, "falcon one")
	_chat(e2e_client, tenant, "falcon two")

	page = e2e_client.get(f"{URL}/incidents", params={"limit": 1}, headers=headers).json()
	assert (page["total"], len(page["items"])) == (2, 1)
	incident = page["items"][0]
	assert incident["state"] == "open" and incident["person"] and "falcon" not in json.dumps(incident)
	assert e2e_client.get(f"/api/v1/analytics/logs/{incident['log_id']}", headers=headers).status_code == 200

	closed = e2e_client.patch(f"{URL}/incidents/{incident['id']}", json={"state": "false_positive", "note": "a bird"}, headers=headers).json()
	assert (closed["state"], closed["note"]) == ("false_positive", "a bird") and closed["closed_at"]
	assert e2e_client.get(f"{URL}/incidents", params={"state": "open"}, headers=headers).json()["total"] == 1

	overview = e2e_client.get(f"{URL}/overview", headers=headers).json()
	assert (overview["incidents"], overview["blocked"], overview["masked"], overview["open"]) == (2, 2, 0, 1)
	assert [p["incidents"] for p in overview["top_people"]] == [2]

	other = admin_headers(e2e_client, make_tenant())
	assert e2e_client.get(f"{URL}/incidents", headers=other).json()["total"] == 0
	assert e2e_client.get(f"{URL}/incidents/{incident['id']}", headers=other).status_code == 404
