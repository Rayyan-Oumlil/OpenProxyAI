"""Each person's monthly budget stops every route that spends money, and the budgets list says where everyone stands."""

import uuid

import pytest
from sqlalchemy import text

from tests.e2e.conftest import _run, admin_headers, upstream_calls

pytestmark = pytest.mark.e2e

CHAT = "/v1/chat/completions"
LIMIT = "user_budget_monthly_usd"
URL = "/api/v1/budgets"


def _sql(statement: str, **params) -> list:
	async def query(session):
		result = await session.execute(text(statement), params)
		rows = result.all() if result.returns_rows else []
		await session.commit()
		return rows

	return _run(query)


def _person(tenant, budget: str) -> None:
	_sql("UPDATE users SET budget_monthly_usd = CAST(:b AS numeric) WHERE org_id = :o", b=budget, o=tenant.org_id)


def _log_spend(org_id: uuid.UUID, cost_usd: str) -> None:
	_sql(
		"INSERT INTO request_logs (request_id, org_id, user_id, model, provider, status_code, cost_usd) "
		"SELECT gen_random_uuid(), :o, id, 'openai/gpt-4o-mini', 'openai', 200, CAST(:c AS numeric) FROM users WHERE org_id = :o LIMIT 1",
		o=org_id, c=cost_usd,
	)


def _chat(content: str) -> dict:
	return {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}], "max_tokens": 16_000}


@pytest.mark.parametrize(("path", "body"), [
	(CHAT, _chat("hello")),
	("/v1/embeddings", {"model": "openai/text-embedding-3-small", "input": "a lighthouse"}),
	("/v1/images/generations", {"model": "openai/dall-e-3", "prompt": "a lighthouse"}),
])
def test_a_user_over_the_month_is_refused_on_every_route(e2e_client, upstream, make_tenant, path, body):
	tenant = make_tenant()
	_person(tenant, "0")

	response = e2e_client.post(path, json=body, headers=tenant.headers)

	assert response.status_code == 429, response.text
	assert response.json()["limit_type"] == LIMIT
	assert upstream_calls(upstream) == []


def test_the_playground_and_conversations_stop_too(e2e_client, upstream, make_tenant):
	tenant = make_tenant(org_settings={"policy": {"conversations_enabled": True}})
	_person(tenant, "0")
	headers = admin_headers(e2e_client, tenant)
	compare = {"models": ["openai/gpt-4o-mini", "openai/gpt-4o"], "messages": [{"role": "user", "content": "hello"}]}
	conversation = e2e_client.post("/api/v1/conversations", json={"title": "t"}, headers=headers).json()["id"]

	refused = [
		e2e_client.post("/api/v1/playground/compare", json=compare, headers=headers),
		e2e_client.post(f"/api/v1/conversations/{conversation}/turns", json={"model": "openai/gpt-4o-mini", "content": "hi"}, headers=headers),
	]

	assert [(r.status_code, r.json()["detail"]["limit_type"]) for r in refused] == [(429, LIMIT), (429, LIMIT)]
	assert upstream_calls(upstream) == []


def test_spend_only_in_the_log_counts_and_a_person_under_budget_is_served(e2e_client, upstream, make_tenant):
	over, under = make_tenant(), make_tenant()
	for tenant in (over, under):
		_person(tenant, "5")
	_log_spend(over.org_id, "6")
	_log_spend(under.org_id, "1")

	assert e2e_client.post(CHAT, json=_chat("hello"), headers=over.headers).status_code == 429
	assert e2e_client.post(CHAT, json=_chat("hello"), headers=under.headers).status_code == 200


def test_budgets_list_where_everyone_stands(e2e_client, make_tenant):
	tenant, other = make_tenant(org_budget_monthly_usd="100"), make_tenant(org_budget_monthly_usd="1")
	_person(tenant, "10")
	_log_spend(tenant.org_id, "9")
	_log_spend(other.org_id, "1")

	found = e2e_client.get(URL, headers=admin_headers(e2e_client, tenant)).json()

	assert (found["company"]["spent_usd"], found["company"]["limit_usd"], found["company"]["state"]) == (9, 100, "ok")
	[person] = found["people"]
	assert (person["name"], person["spent_usd"], person["share"], person["state"]) == (tenant.admin_email, 9, 0.9, "warning")
	assert found["teams"] == []


def test_a_budget_is_set_and_removed_and_only_in_your_own_organization(e2e_client, make_tenant):
	tenant, other = make_tenant(), make_tenant()
	headers = admin_headers(e2e_client, tenant)
	[(user_id,)] = _sql("SELECT id FROM users WHERE org_id = :o", o=tenant.org_id)

	assert e2e_client.put(f"{URL}/company/{tenant.org_id}", json={"limit_usd": 50}, headers=headers).status_code == 200
	assert e2e_client.put(f"{URL}/person/{user_id}", json={"limit_usd": 5}, headers=headers).status_code == 200
	found = e2e_client.get(URL, headers=headers).json()
	assert (found["company"]["limit_usd"], found["people"][0]["limit_usd"]) == (50, 5)
	assert e2e_client.put(f"{URL}/person/{user_id}", json={"limit_usd": None}, headers=headers).json()["limit_usd"] is None
	assert e2e_client.put(f"{URL}/person/{user_id}", json={"limit_usd": 1}, headers=admin_headers(e2e_client, other)).status_code == 404
	assert e2e_client.put(f"{URL}/company/{other.org_id}", json={"limit_usd": 1}, headers=headers).status_code == 404
	assert e2e_client.put(f"{URL}/person/{user_id}", json={"limit_usd": -1}, headers=headers).status_code == 422
