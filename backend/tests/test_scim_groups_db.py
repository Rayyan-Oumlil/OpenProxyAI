# ruff: noqa: F811  (imported fixtures are meant to be shadowed by test parameters)
"""SCIM Groups: a group is a team, membership is all it can change.

Requires DATABASE_URL, like the SCIM user tests.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database import org_scoped_session
from app.models.team import Team, team_members
from app.services.scim_resources import PATCH_SCHEMA
from tests.test_mcp_pinning_db import _dispose_app_engines  # noqa: F401
from tests.test_scim_db import audit_actions, new_user, pytestmark, scim, scim_error  # noqa: F401

GROUP = "urn:ietf:params:scim:schemas:core:2.0:Group"


def group(name: str, *members: str, **extra) -> dict:
    return {"schemas": [GROUP], "displayName": name, "members": [{"value": m} for m in members], **extra}


def patch(*operations: dict) -> dict:
    return {"schemas": [PATCH_SCHEMA], "Operations": list(operations)}


async def user_id(send) -> str:
    return (await send("POST", "/Users", new_user())).json()["id"]


async def members_of(org_id, team_id) -> set[str]:
    async with org_scoped_session(org_id) as db:
        rows = await db.scalars(select(team_members.c.user_id).where(team_members.c.team_id == uuid.UUID(team_id)))
        return {str(r) for r in rows}


async def test_group_lifecycle_maps_to_a_team(scim):
    ada, bob = await user_id(scim.a), await user_id(scim.a)
    name = f"Risk {uuid.uuid4().hex[:6]}"

    created = await scim.a("POST", "/Groups", group(name, ada, externalId="okta-1"))
    assert created.status_code == 201, created.text
    gid = created.json()["id"]
    assert created.json()["members"] == [{"value": ada}] and created.json()["externalId"] == "okta-1"
    assert await members_of(scim.tenants.a, gid) == {ada}

    listed = (await scim.a("GET", "/Groups", params={"filter": f'displayName eq "{name}"'})).json()
    assert listed["totalResults"] == 1 and listed["Resources"][0]["id"] == gid

    added = await scim.a("PATCH", f"/Groups/{gid}", patch({"op": "Add", "path": "members", "value": [{"value": bob}]}))
    assert added.status_code == 200, added.text
    assert await members_of(scim.tenants.a, gid) == {ada, bob}

    await scim.a("PATCH", f"/Groups/{gid}", patch({"op": "remove", "path": f'members[value eq "{ada}"]'}))
    assert await members_of(scim.tenants.a, gid) == {bob}

    renamed = await scim.a("PATCH", f"/Groups/{gid}", patch({"op": "replace", "value": {"displayName": f"{name} 2"}}))
    assert renamed.json()["displayName"] == f"{name} 2"

    replaced = await scim.a("PUT", f"/Groups/{gid}", group(f"{name} 2", ada))
    assert replaced.status_code == 200 and await members_of(scim.tenants.a, gid) == {ada}

    assert (await scim.a("DELETE", f"/Groups/{gid}")).status_code == 204
    scim_error(await scim.a("GET", f"/Groups/{gid}"), 404)
    async with org_scoped_session(scim.tenants.a) as db:
        kept = await db.get(Team, uuid.UUID(gid))
    assert kept is not None and await members_of(scim.tenants.a, gid) == set()
    assert {"team.scim_created", "team.scim_updated", "team.scim_released"} <= set(await audit_actions(scim.tenants.a))


async def test_groups_stay_inside_the_organization(scim):
    theirs = await user_id(scim.b)
    gid = (await scim.a("POST", "/Groups", group(f"A {uuid.uuid4().hex[:6]}"))).json()["id"]

    scim_error(await scim.a("POST", "/Groups", group(f"B {uuid.uuid4().hex[:6]}", theirs)), 400, "invalidValue")
    scim_error(await scim.a("PATCH", f"/Groups/{gid}", patch({"op": "add", "path": "members", "value": [{"value": theirs}]})), 400, "invalidValue")
    scim_error(await scim.b("GET", f"/Groups/{gid}"), 404)
    scim_error(await scim.b("DELETE", f"/Groups/{gid}"), 404)


async def test_console_teams_are_not_visible_or_adopted(scim):
    name = f"Console {uuid.uuid4().hex[:6]}"
    async with org_scoped_session(scim.tenants.a) as db:
        team = Team(org_id=scim.tenants.a, name=name)
        db.add(team)
        await db.commit()
        team_id = str(team.id)

    scim_error(await scim.a("POST", "/Groups", group(name)), 409, "uniqueness")
    scim_error(await scim.a("GET", f"/Groups/{team_id}"), 404)
    assert (await scim.a("GET", "/Groups", params={"filter": f'displayName eq "{name}"'})).json()["totalResults"] == 0


async def test_a_group_cannot_carry_roles(scim):
    scim_error(await scim.a("POST", "/Groups", group("x", roles=["admin"])), 400, "invalidValue")
    gid = (await scim.a("POST", "/Groups", group(f"R {uuid.uuid4().hex[:6]}"))).json()["id"]
    scim_error(await scim.a("PATCH", f"/Groups/{gid}", patch({"op": "replace", "path": "roles", "value": ["admin"]})), 400, "invalidPath")
