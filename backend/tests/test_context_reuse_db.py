# ruff: noqa: F811  (imported fixtures are meant to be shadowed by test parameters)
"""Context reuse inside a project space. The question every test asks: could someone read, through a model's answer,
a conversation they cannot read themselves? Requires DATABASE_URL.
"""

from __future__ import annotations

import uuid

from tests.test_conversations_db import PATH, as_user, team_of
from tests.test_conversation_turns_db import configure, org, say, start, upstream  # noqa: F401
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401

SPACES = "/api/v1/spaces"
FACT = "The launch codeword is heron."


async def space(api, *, reuse=True, **body) -> str:
	created = await api.http.post(SPACES, json={"name": f"S {uuid.uuid4().hex[:6]}", "reuse_context": reuse, **body})
	assert created.status_code == 201, created.text
	assert created.json()["reuse_context"] is reuse
	return created.json()["id"]


async def told(api, fact=FACT, **body) -> str:
	conversation = await start(api, **body)
	assert (await say(api, conversation, fact)).status_code == 201
	return conversation


async def ask(api, upstream, conversation) -> str:
	upstream.calls.clear()
	assert (await say(api, conversation, "What is the codeword?")).status_code == 201
	return upstream.everything_sent()


async def test_it_is_off_unless_the_space_owner_turns_it_on(org, upstream):
	async with as_user(org.id, org.alice) as api:
		off = await space(api, reuse=False)
		await told(api, space_id=off)
		later = await start(api, space_id=off)
		assert "heron" not in await ask(api, upstream, later)

		assert (await api.http.patch(f"{SPACES}/{off}", json={"reuse_context": True})).json()["reuse_context"] is True
		assert "heron" in await ask(api, upstream, later)


async def test_only_conversations_in_the_same_space_are_reused(org, upstream):
	async with as_user(org.id, org.alice) as api:
		mine, other = await space(api), await space(api)
		await told(api, space_id=other)
		await told(api, "Unfiled: the codeword is stork.")
		sent = await ask(api, upstream, await start(api, space_id=mine))
		assert "heron" not in sent and "stork" not in sent


async def test_a_shared_conversation_never_receives_a_private_one(org, upstream):
	team = str(await team_of(org.id, org.alice, org.bob))
	async with as_user(org.id, org.alice) as api:
		here = await space(api, team_id=team)
		await told(api, space_id=here)
		shared = await start(api, space_id=here, visibility="team", team_id=team)
		assert "heron" not in await ask(api, upstream, shared)


async def test_a_shared_source_is_reused_by_readers_of_the_same_team_only(org, upstream):
	team = str(await team_of(org.id, org.alice, org.bob))
	async with as_user(org.id, org.alice) as api:
		here = await space(api, team_id=team)
		await told(api, space_id=here, visibility="team", team_id=team)
		assert "heron" in await ask(api, upstream, await start(api, space_id=here, visibility="team", team_id=team))
	async with as_user(org.id, org.bob) as api:
		assert "heron" in await ask(api, upstream, await start(api, space_id=here))


async def test_a_teammates_private_conversation_is_never_reused(org, upstream):
	team = str(await team_of(org.id, org.alice, org.bob))
	async with as_user(org.id, org.alice) as api:
		here = await space(api, team_id=team)
		await told(api, space_id=here)
	async with as_user(org.id, org.bob) as api:
		assert "heron" not in await ask(api, upstream, await start(api, space_id=here))


async def test_sharing_is_refused_once_a_private_source_was_used(org, upstream):
	team = str(await team_of(org.id, org.alice, org.bob))
	async with as_user(org.id, org.alice) as api:
		here = await space(api, team_id=team)
		source = await told(api, space_id=here)
		later = await start(api, space_id=here)
		assert "heron" in await ask(api, upstream, later)

		share = {"visibility": "team", "team_id": team}
		refused = await api.http.patch(f"{PATH}/{later}", json=share)
		assert refused.status_code == 409 and refused.json()["detail"]["error"] == "reused_context", refused.text

		assert (await api.http.patch(f"{PATH}/{source}", json=share)).status_code == 200
		assert (await api.http.patch(f"{PATH}/{later}", json=share)).status_code == 200


async def test_sharing_is_refused_when_a_used_source_no_longer_exists(org, upstream):
	team = str(await team_of(org.id, org.alice, org.bob))
	async with as_user(org.id, org.alice) as api:
		here = await space(api, team_id=team)
		source = await told(api, space_id=here)
		later = await start(api, space_id=here)
		await ask(api, upstream, later)
		assert (await api.http.delete(f"{PATH}/{source}")).status_code == 204
		refused = await api.http.patch(f"{PATH}/{later}", json={"visibility": "team", "team_id": team})
		assert refused.status_code == 409


async def test_reused_turns_obey_clearance_and_are_recorded(org, upstream):
	internal_only = "anthropic/claude-3-5-sonnet"
	async with as_user(org.id, org.alice) as api:
		here = await space(api)
		source = await start(api, space_id=here)
		assert (await say(api, source, FACT, data_class="confidential")).status_code == 201
		later = await start(api, space_id=here)

		upstream.calls.clear()
		answer = await say(api, later, "What is the codeword?", model=internal_only)
		assert answer.status_code == 201 and "heron" not in upstream.everything_sent()
		assert answer.json()["context"]["withheld"]

		sent = await say(api, later, "And again?")
		assert "heron" in upstream.everything_sent() and sent.json()["context"]["included_turn_ids"]
