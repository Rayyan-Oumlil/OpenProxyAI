"""SCIM /Groups: teams an identity provider creates and fills. Same token, limits and audit as /Users."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.models.team import Team, team_members
from app.models.user import User
from app.routes.scim import Auth, ScimContext, json_body, scim_response
from app.services.admin_audit_service import log_admin_action
from app.services.scim_errors import ScimError
from app.services.scim_groups import (
    MANAGED,
    RELEASED,
    GroupState,
    apply_patch,
    parse_group_filter,
    parse_group_payload,
    to_scim_group,
)
from app.services.scim_resources import list_response, page_window

router = APIRouter(prefix="/scim/v2/Groups", tags=["SCIM"])


async def _member_ids(db: AsyncSession, team_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    found: dict[uuid.UUID, set[uuid.UUID]] = {team_id: set() for team_id in team_ids}
    rows = await db.execute(select(team_members.c.team_id, team_members.c.user_id).where(team_members.c.team_id.in_(team_ids)))
    for team_id, user_id in rows.all():
        found[team_id].add(user_id)
    return found


def _wants_members(request: Request) -> bool:
    return "members" not in (request.query_params.get("excludedAttributes") or "").split(",")


async def _load(db: AsyncSession, ctx: ScimContext, group_id: str) -> Team:
    try:
        wanted = uuid.UUID(group_id)
    except ValueError:
        wanted = None
    team = await db.scalar(select(Team).where(Team.id == wanted, Team.org_id == ctx.org_id, Team.scim_state == MANAGED)) if wanted else None
    if team is None:
        raise ScimError(404, "Group not found")
    return team


async def _serialize_writes(db: AsyncSession, ctx: ScimContext) -> None:
    """One group write per organization at a time: names are checked for uniqueness here, not by the database."""
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": f"scim-groups:{ctx.org_id}"})


async def _same_name(db: AsyncSession, ctx: ScimContext, name: str, current: Team | None) -> list[Team]:
    query = select(Team).where(Team.org_id == ctx.org_id, func.lower(Team.name) == name.lower())
    if current is not None:
        query = query.where(Team.id != current.id)
    return list(await db.scalars(query))


async def _save(db: AsyncSession, ctx: ScimContext, team: Team | None, state: GroupState) -> tuple[Team, set[uuid.UUID]]:
    before = None
    current: set[uuid.UUID] = set()
    if team is not None:
        current = (await _member_ids(db, [team.id]))[team.id]
        before = _audit_view(team, current)

    if team is None or state.name != team.name:
        taken = await _same_name(db, ctx, state.name, team)
        # A group the provider deleted and pushes again gets its old team back; any other team of that name is left alone.
        if team is None and len(taken) == 1 and taken[0].scim_state == RELEASED:
            team = taken[0]
            current = (await _member_ids(db, [team.id]))[team.id]
            before = _audit_view(team, current)
        elif taken:
            raise ScimError(409, "A team with this displayName already exists", "uniqueness")

    if state.members:
        known = set(await db.scalars(select(User.id).where(User.org_id == ctx.org_id, User.id.in_(state.members))))
        if known != state.members:
            raise ScimError(400, "Every member must be a user of this organization", "invalidValue")

    action = "team.scim_created" if before is None else "team.scim_updated"
    if team is None:
        team = Team(org_id=ctx.org_id, name=state.name)
        db.add(team)
    team.name, team.external_id, team.scim_state = state.name, state.external_id, MANAGED
    try:
        await db.flush()
        await _write_members(db, team.id, current, set(state.members))
        await _audit(db, ctx, action, team, before, _audit_view(team, set(state.members)))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ScimError(409, "externalId is already in use", "uniqueness") from exc
    return team, set(state.members)


async def _write_members(db: AsyncSession, team_id: uuid.UUID, current: set[uuid.UUID], wanted: set[uuid.UUID]) -> None:
    if removed := current - wanted:
        await db.execute(delete(team_members).where(team_members.c.team_id == team_id, team_members.c.user_id.in_(removed)))
    if added := wanted - current:
        await db.execute(insert(team_members), [{"team_id": team_id, "user_id": user_id} for user_id in added])


def _audit_view(team: Team, members: set[uuid.UUID]) -> dict:
    return {"id": str(team.id), "name": team.name, "external_id": team.external_id, "members": sorted(str(m) for m in members)}


async def _audit(db: AsyncSession, ctx: ScimContext, action: str, team: Team, before: dict | None, after: dict | None) -> None:
    await log_admin_action(
        db, org_id=ctx.org_id, actor_id=None, actor_email=ctx.actor, action=action, resource_type="team",
        resource_id=str(team.id), before=before, after=after, ip_address=ctx.ip,
    )


@router.get("")
async def list_groups(request: Request, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    wanted = parse_group_filter(request.query_params.get("filter"))
    offset, limit = page_window(request.query_params.get("startIndex"), request.query_params.get("count"))
    query = select(Team).where(Team.org_id == ctx.org_id, Team.scim_state == MANAGED)
    if wanted is not None:
        attribute, value = wanted
        if attribute == "displayName":
            query = query.where(func.lower(Team.name) == value.lower())
        elif attribute == "externalId":
            query = query.where(Team.external_id == value)
        else:
            try:
                query = query.where(Team.id == uuid.UUID(value))
            except ValueError:
                query = query.where(Team.id.is_(None))
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    teams = list(await db.scalars(query.order_by(Team.created_at, Team.id).offset(offset).limit(limit)))
    members = await _member_ids(db, [t.id for t in teams]) if _wants_members(request) else {}
    resources = [to_scim_group(t, members.get(t.id), ctx.base_url) for t in teams]
    return scim_response(list_response(resources, int(total), offset + 1))


@router.post("")
async def create_group(request: Request, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    state = parse_group_payload(await json_body(request))
    await _serialize_writes(db, ctx)
    body = to_scim_group(*await _save(db, ctx, None, state), ctx.base_url)
    return scim_response(body, 201, {"Location": body["meta"]["location"]})


@router.get("/{group_id}")
async def get_group(group_id: str, request: Request, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    team = await _load(db, ctx, group_id)
    members = (await _member_ids(db, [team.id]))[team.id] if _wants_members(request) else None
    return scim_response(to_scim_group(team, members, ctx.base_url))


@router.put("/{group_id}")
async def replace_group(group_id: str, request: Request, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    state = parse_group_payload(await json_body(request))
    await _serialize_writes(db, ctx)
    team = await _load(db, ctx, group_id)
    return scim_response(to_scim_group(*await _save(db, ctx, team, state), ctx.base_url))


@router.patch("/{group_id}")
async def patch_group(group_id: str, request: Request, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    payload = await json_body(request)
    await _serialize_writes(db, ctx)
    team = await _load(db, ctx, group_id)
    members = (await _member_ids(db, [team.id]))[team.id]
    state = apply_patch(payload, GroupState(team.name, team.external_id, frozenset(members)))
    return scim_response(to_scim_group(*await _save(db, ctx, team, state), ctx.base_url))


@router.delete("/{group_id}")
async def delete_group(group_id: str, ctx: ScimContext = Auth, db: AsyncSession = Depends(get_db)) -> Response:
    """Removes every member and stops managing the team. The team stays: deleting it would lift its API keys' budget."""
    await _serialize_writes(db, ctx)
    team = await _load(db, ctx, group_id)
    members = (await _member_ids(db, [team.id]))[team.id]
    before = _audit_view(team, members)
    await _write_members(db, team.id, members, set())
    team.scim_state, team.external_id = RELEASED, None
    await _audit(db, ctx, "team.scim_released", team, before, _audit_view(team, set()))
    await db.commit()
    return scim_response(None, 204)
