"""Inventory fields, the risk register, framework status and the evidence pack against the real schema."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, timedelta
from hashlib import sha256

import pytest

from tests.db_helpers import Api, make_user, remove_seeded_logs  # noqa: F401  (an autouse fixture)
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401  (shared DB test setup)

INVENTORY = "/api/v1/governance/assets"
REVIEWS = "/api/v1/governance/reviews"
RISKS = "/api/v1/governance/risks"
FRAMEWORKS = "/api/v1/governance/frameworks"
EVIDENCE = "/api/v1/governance/evidence"
SOON = (date.today() + timedelta(days=90)).isoformat()
PAST = (date.today() - timedelta(days=1)).isoformat()


async def add_model(api, model_id="openai/gpt-4o-mini"):
	made = await api.http.post("/api/v1/model-registry", json={"model_id": model_id, "regions": ["us"]})
	assert made.status_code == 201, made.text
	return made.json()["id"]


async def asset(api, asset_id):
	[found] = [a for a in (await api.http.get(INVENTORY)).json() if a["asset_id"] == asset_id]
	return found


async def test_inventory_fields_are_kept_and_the_risk_rating_reaches_the_model_registry(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		model = await add_model(api)
		before = await asset(api, model)
		assert (before["validation_state"], before["risk_assessed"], before["purpose"]) == ("not_validated", False, "")

		saved = await api.http.put(REVIEWS, json={
			"asset_type": "model", "asset_id": model, "purpose": "Draft support replies", "risk_rating": "high",
			"validation_state": "validated", "review_by": SOON,
		})
		assert saved.status_code == 200, saved.text
		after = await asset(api, model)
		registry = (await api.http.get(f"/api/v1/model-registry/{model}")).json()

	assert after["purpose"] == "Draft support replies"
	assert (after["risk_rating"], after["risk_assessed"], after["validation_state"], after["review_by"]) == ("high", True, "validated", SOON)
	assert after["validated_by"] == tenants.user_a.email
	assert registry["risk_rating"] == "high"


async def test_saving_one_field_leaves_the_others_and_the_owner_alone(tenants):
	other = await make_user(tenants.a)
	async with Api(tenants.a, tenants.user_a) as api:
		model = await add_model(api)
		await api.http.put(REVIEWS, json={"asset_type": "model", "asset_id": model, "owner_id": str(other.id), "purpose": "Search"})
		await api.http.put(REVIEWS, json={"asset_type": "model", "asset_id": model, "review_by": SOON})
		found = await asset(api, model)
	assert (found["owner"], found["purpose"], found["review_by"]) == (other.email, "Search", SOON)


async def test_an_agents_purpose_and_owner_are_the_agents_own(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		key = (await api.http.post("/api/v1/api-keys", json={"name": "bot"})).json()
		agent = (await api.http.post("/api/v1/agents", json={"name": "Bot", "purpose": "Triage", "api_key_id": key["id"]})).json()
		assert (await asset(api, agent["id"]))["purpose"] == "Triage"
		await api.http.put(REVIEWS, json={"asset_type": "agent", "asset_id": agent["id"], "purpose": "Triage and route"})
		[listed] = (await api.http.get("/api/v1/agents")).json()["agents"]
	assert listed["purpose"] == "Triage and route"


async def test_a_risk_links_to_findings_cases_and_assets_and_shows_when_one_is_gone(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		model = await add_model(api)
		case = (await api.http.post("/api/v1/cases", json={"title": "Leak", "severity": "high"}))
		options = (await api.http.get(f"{RISKS}/link-options")).json()
		assert {"kind": "asset", "ref": f"model:{model}", "label": "openai/gpt-4o-mini"} in options
		[finding] = [o for o in options if o["kind"] == "finding" and o["ref"] == "injection_detection_off"]
		links = [{"kind": "asset", "ref": f"model:{model}"}, {"kind": "finding", "ref": finding["ref"]}]
		if case.status_code == 201:
			links.append({"kind": "case", "ref": case.json()["id"]})
		made = await api.http.post(RISKS, json={"title": "Prompt injection", "likelihood": 4, "impact": 4, "links": links})
		assert made.status_code == 201, made.text
		assert (made.json()["level"], made.json()["status"]) == ("high", "open")
		assert [link["label"] for link in made.json()["links"]][:2] == ["openai/gpt-4o-mini", "Prompt injection detection is off"]

		assert (await api.http.delete(f"/api/v1/model-registry/{model}")).status_code == 204
		[listed] = (await api.http.get(RISKS)).json()
		assert listed["links"][0]["label"] is None
		# What a risk already points at may stay when the rest of it is edited, even after it is gone.
		kept = await api.http.patch(f"{RISKS}/{listed['id']}", json={"mitigation": "Turn the check on", "links": links})
		assert kept.status_code == 200, kept.text


@pytest.mark.parametrize("body", [
	{"title": "x", "likelihood": 6, "impact": 1},
	{"title": "x", "likelihood": 1, "impact": 1, "links": [{"kind": "asset", "ref": "model:00000000-0000-0000-0000-000000000000"}]},
	{"title": "x", "likelihood": 1, "impact": 1, "status": "accepted"},  # accepting a risk needs a date to look at it again
])
async def test_a_risk_that_is_not_sound_is_refused(tenants, body):
	async with Api(tenants.a, tenants.user_a) as api:
		assert (await api.http.post(RISKS, json=body)).status_code == 422


async def test_another_organization_sees_none_of_it_and_cannot_change_it(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		risk = (await api.http.post(RISKS, json={"title": "Ours", "likelihood": 1, "impact": 1})).json()
	async with Api(tenants.b, await make_user(tenants.b)) as api:
		assert (await api.http.get(RISKS)).json() == []
		assert (await api.http.patch(f"{RISKS}/{risk['id']}", json={"title": "Theirs"})).status_code == 404
		assert (await api.http.delete(f"{RISKS}/{risk['id']}")).status_code == 404


async def test_members_cannot_reach_any_of_it(tenants):
	async with Api(tenants.a, tenants.user_a, role="member") as api:
		for path in (RISKS, FRAMEWORKS, f"{EVIDENCE}?start={PAST}&end={SOON}"):
			assert (await api.http.get(path)).status_code == 403, path


def status_of(frameworks, framework, control):
	[found] = [f for f in frameworks if f["key"] == framework]
	[row] = [c for c in found["controls"] if c["id"] == control]
	return row["status"]


async def test_framework_status_follows_the_live_data(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		before = (await api.http.get(FRAMEWORKS)).json()
		assert {f["key"] for f in before} == {"osfi_e23", "law_25", "iso_42001", "nist_ai_rmf", "owasp_llm", "owasp_agentic", "eu_ai_act"}
		assert status_of(before, "osfi_e23", "2.1") == "not_met"
		for framework in before:
			assert framework["sources"] and framework["note"]
			for control in framework["controls"]:
				assert control["status"] in ("met", "partly", "not_met") and control["your_part"] and control["evidence"]

		model = await add_model(api)
		await api.http.put(REVIEWS, json={"asset_type": "model", "asset_id": model, "purpose": "Replies", "review_by": SOON})
		after = (await api.http.get(FRAMEWORKS)).json()
	assert status_of(after, "osfi_e23", "2.1") == "met"


async def test_the_evidence_pack_holds_the_period_and_says_what_each_file_hashes_to(tenants):
	async with Api(tenants.a, tenants.user_a) as api:
		await add_model(api)
		await api.http.post(RISKS, json={"title": "=HYPERLINK(1)", "likelihood": 1, "impact": 1})
		today = date.today().isoformat()
		pack = await api.http.get(f"{EVIDENCE}?start={today}&end={today}")
		assert pack.status_code == 200, pack.text
		assert (await api.http.get(f"{EVIDENCE}?start={today}&end={PAST}")).status_code == 422
	files = zipfile.ZipFile(io.BytesIO(pack.content))
	manifest = json.loads(files.read("manifest.json"))
	assert manifest["period"] == {"start": today, "end": today}
	assert set(manifest["files"]) == set(files.namelist()) - {"manifest.json"}
	for name, digest in manifest["files"].items():
		assert sha256(files.read(name)).hexdigest() == digest, name
	[risk] = list(csv.DictReader(io.StringIO(files.read("risks.csv").decode())))
	assert risk["title"] == "'=HYPERLINK(1)"
	actions = [row["action"] for row in csv.DictReader(io.StringIO(files.read("admin_actions.csv").decode()))]
	assert "model_registry.created" in actions and "risk.created" in actions
