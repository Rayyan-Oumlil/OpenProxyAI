"""Every request leaves a decision record: real app, real Postgres, fake provider."""

import time
import uuid

from sqlalchemy import text

from tests.e2e.conftest import _run

CHAT = "/v1/chat/completions"


def _body(content: str = "ping") -> dict:
	return {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": content}]}


def _decisions(org_id: uuid.UUID, count: int = 1) -> list[dict]:
	async def query(session):
		rows = await session.execute(text("SELECT * FROM request_decisions WHERE org_id = :o ORDER BY created_at"), {"o": org_id})
		return [dict(row._mapping) for row in rows]

	deadline = time.monotonic() + 5
	while len(found := _run(query)) < count and time.monotonic() < deadline:
		time.sleep(0.05)
	return found


def test_a_policy_block_records_stopped_with_its_rule(e2e_client, make_tenant):
	policy = {"enforcement_mode": "enforce", "blocked_keywords": ["forbidden-word"], "pii_detection_enabled": False}
	tenant = make_tenant(org_settings={"policy": policy})

	assert e2e_client.post(CHAT, json=_body("a forbidden-word"), headers=tenant.headers).status_code == 446

	[row] = _decisions(tenant.org_id)
	assert (row["outcome"], row["stage"], row["reason_code"], row["rule_id"]) == ("stopped", "policy", "blocked_keyword", "blocked_keyword")


def test_a_budget_refusal_records_the_limit_type(e2e_client, make_tenant):
	tenant = make_tenant(org_budget_monthly_usd="0")

	assert e2e_client.post(CHAT, json=_body(), headers=tenant.headers).status_code == 429

	[row] = _decisions(tenant.org_id)
	assert (row["outcome"], row["stage"], row["reason_code"]) == ("stopped", "budget", "org_budget_monthly_usd")


def test_a_provider_retry_that_succeeds_records_recovered(e2e_client, make_tenant):
	tenant = make_tenant(provider_keys=(("sk-bad", 1_000_000), ("sk-good", 1)))

	assert e2e_client.post(CHAT, json=_body(), headers=tenant.headers).status_code == 200

	[row] = _decisions(tenant.org_id)
	assert (row["outcome"], row["stage"], row["channel"]) == ("recovered", "provider", "api")


def test_another_org_cannot_read_decisions(e2e_client, make_tenant):
	owner, other = make_tenant(), make_tenant()
	assert e2e_client.post(CHAT, json=_body(), headers=owner.headers).status_code == 200
	assert _decisions(owner.org_id)

	async def as_app_role(session):
		await session.execute(text("SET LOCAL ROLE app_user"))
		await session.execute(text("SELECT set_config('app.current_org_id', :o, true)"), {"o": str(other.org_id)})
		return (await session.execute(text("SELECT count(*) FROM request_decisions"))).scalar()

	assert _run(as_app_role) == 0


def test_no_prompt_text_is_stored(e2e_client, make_tenant):
	tenant = make_tenant()
	assert e2e_client.post(CHAT, json=_body("zebra-marker-9471"), headers=tenant.headers).status_code == 200

	[row] = _decisions(tenant.org_id)
	assert "zebra-marker-9471" not in str(row)
