"""Typed-text rules sent to the extension, and what comes back: which rule matched, never what was typed."""

import uuid

import pytest

from tests.e2e.conftest import admin_headers
from tests.e2e.test_shadow_ai_e2e import _enroll

pytestmark = pytest.mark.e2e

RULE = {"name": "Project names", "kind": "words", "config": {"words": ["falcon"]}, "action": "block"}


def _rule(client, headers, **change) -> dict:
	response = client.post("/api/v1/dlp/rules", headers=headers, json={**RULE, **change})
	assert response.status_code == 201, response.text
	return response.json()


def _finding(rule_id: str, outcome: str = "stopped", **extra) -> dict:
	return {"id": str(uuid.uuid4()), "app": "chatgpt", "rule_id": rule_id, "outcome": outcome, **extra}


def _incidents(client, headers) -> list[dict]:
	return client.get("/api/v1/dlp/incidents", headers=headers).json()["items"]


def test_only_rules_turned_on_for_the_browser_are_sent(e2e_client, make_tenant):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	rule = _rule(e2e_client, headers)
	assert rule["in_browser"] is False
	assert e2e_client.get("/ext/v1/policy", headers=device).json()["text_rules"] == []
	assert e2e_client.patch(f"/api/v1/dlp/rules/{rule['id']}", headers=headers, json={"in_browser": True}).status_code == 200
	[sent] = e2e_client.get("/ext/v1/policy", headers=device).json()["text_rules"]
	assert sent == {"id": rule["id"], "name": "Project names", "kind": "words", "config": {"words": ["falcon"]}, "action": "block"}
	e2e_client.patch(f"/api/v1/dlp/rules/{rule['id']}", headers=headers, json={"enabled": False})
	assert e2e_client.get("/ext/v1/policy", headers=device).json()["text_rules"] == []


def test_a_rule_the_browser_cannot_run_is_refused(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	body = {**RULE, "kind": "regex", "config": {"pattern": "(?i)falcon"}, "in_browser": True}
	assert e2e_client.post("/api/v1/dlp/rules", headers=headers, json=body).status_code == 422
	rule = _rule(e2e_client, headers, applies_to="answers")
	assert e2e_client.patch(f"/api/v1/dlp/rules/{rule['id']}", headers=headers, json={"in_browser": True}).status_code == 422


def test_a_finding_becomes_one_incident_without_any_text(e2e_client, make_tenant):
	tenant = make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	rule = _rule(e2e_client, headers, in_browser=True)
	finding = _finding(rule["id"])
	for _ in range(2):  # sent again after a lost answer
		assert e2e_client.post("/ext/v1/findings", headers=device, json={"findings": [finding]}).status_code == 204
	[incident] = _incidents(e2e_client, headers)
	assert (incident["rule_name"], incident["channel"], incident["action_taken"], incident["severity"]) == ("Project names", "browser", "block", "high")
	assert incident["excerpt_masked"] == "Typed in ChatGPT. The text stayed on the person's computer."


def test_findings_carry_nothing_else_and_only_for_rules_sent_out(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	device, headers = _enroll(e2e_client, tenant), admin_headers(e2e_client, tenant)
	sent_out = _rule(e2e_client, headers, in_browser=True)
	kept = _rule(e2e_client, headers, name="Server only")
	theirs = _rule(e2e_client, admin_headers(e2e_client, other), in_browser=True)
	post = lambda finding: e2e_client.post("/ext/v1/findings", headers=device, json={"findings": [finding]}).status_code  # noqa: E731
	assert post(_finding(sent_out["id"], text="the falcon budget")) == 422
	assert post(_finding(kept["id"])) == 422
	assert post(_finding(theirs["id"])) == 422
	assert _incidents(e2e_client, headers) == []


def test_ai_extensions_of_an_editor_are_listed_and_counted(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	enrolled = e2e_client.post("/ext/v1/enroll", headers=tenant.headers, json={"channel": "vscode", "version": "0.1.0"})
	assert enrolled.status_code == 201, enrolled.text
	device = {"Authorization": f"Bearer {enrolled.json()['token']}"}
	apps = {a["app"]: a for a in e2e_client.get("/ext/v1/policy", headers=device).json()["apps"]}
	assert apps["github-copilot"]["extensions"] == ["github.copilot", "github.copilot-chat"] and apps["github-copilot"]["hosts"] == []
	event = {"app": "github-copilot", "visits": 1}
	assert e2e_client.post("/ext/v1/events", headers=device, json={"events": [event]}).status_code == 204
	[app] = e2e_client.get("/api/v1/shadow/apps", headers=headers).json()["apps"]
	assert app["name"] == "GitHub Copilot"
