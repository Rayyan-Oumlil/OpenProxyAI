"""The map is drawn from what is configured and what was seen in use, for the caller's organization only."""

import json

import pytest

from tests.e2e.conftest import admin_headers

pytestmark = pytest.mark.e2e

MAP = "/api/v1/dependency-map"


def _chat(client, tenant):
	body = {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": "the falcon budget"}]}
	assert client.post("/v1/chat/completions", headers=tenant.headers, json=body).status_code == 200


def test_a_call_links_the_key_to_the_model_and_the_model_to_its_provider(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers = admin_headers(e2e_client, tenant)
	_chat(e2e_client, tenant)
	data = e2e_client.get(MAP, headers=headers).json()
	nodes = {n["id"]: n for n in data["nodes"]}
	model = "model:openai/gpt-4o-mini"
	assert nodes[model]["details"]["registered"] == "no"
	key = next(n["id"] for n in data["nodes"] if n["type"] == "api_key")
	links = {(e["source"], e["target"], e["seen"]) for e in data["edges"]}
	assert (key, model, "observed") in links and (model, "provider:openai", "observed") in links
	assert e2e_client.get(MAP, headers=admin_headers(e2e_client, other)).json() == {"nodes": [], "edges": []}


def test_the_bom_downloads_without_content_or_secrets(e2e_client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(e2e_client, tenant)
	server = {"name": "crm", "url": "https://user:hunter2@crm.example.com/mcp?token=abc"}
	created = e2e_client.post("/api/v1/mcp-servers", headers=headers, json=server)
	_chat(e2e_client, tenant)
	response = e2e_client.get(f"{MAP}/bom", headers=headers)
	assert response.status_code == 200, response.text
	assert "attachment" in response.headers["content-disposition"]
	bom = response.json()
	assert (bom["bomFormat"], bom["specVersion"]) == ("CycloneDX", "1.6")
	text = json.dumps(bom)
	for secret in ("hunter2", "token=abc", "sk-good", "falcon", tenant.api_key):
		assert secret not in text
	if created.status_code == 201:
		assert "crm.example.com" in text


def test_only_an_admin_sees_the_map(e2e_client, make_tenant):
	tenant = make_tenant()
	assert e2e_client.get(MAP, headers=tenant.headers).status_code == 401
