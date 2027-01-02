"""Attribute rules, and the policy as a versioned file. Admins only; part of the base gateway, like the policy itself."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.policy_version import PolicyVersion
from app.models.user import User
from app.routes.dlp import _admins_only
from app.services import policy_change, policy_file
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.attribute_rules import AttributeRule
from app.services.policy_service import PolicyConfig, policy_store

router = APIRouter(prefix="/api/v1", tags=["Policy"], dependencies=[Depends(_admins_only)])


class Rules(BaseModel):
	model_config = ConfigDict(extra="forbid")

	rules: list[dict[str, Any]] = Field(max_length=100)


class Document(BaseModel):
	model_config = ConfigDict(extra="forbid")

	document: str = Field(max_length=policy_file.MAX_CHARS)
	note: str = Field(default="", max_length=300)


class Change(BaseModel):
	field: str
	from_: Any = Field(serialization_alias="from")
	to: Any


class VersionOut(BaseModel):
	number: int
	note: str
	by: str | None
	created_at: datetime


class Versions(BaseModel):
	versions: list[VersionOut]
	current_matches_latest: bool  # false after a change made outside the file


def _invalid(detail: str) -> HTTPException:
	return HTTPException(status_code=422, detail={"error": "invalid_policy_file", "detail": detail})


def _read(document: str, current: PolicyConfig) -> tuple[dict[str, Any], PolicyConfig]:
	try:
		updates, rules = policy_file.parse(document, current)
	except policy_file.Invalid as exc:
		raise _invalid(str(exc)) from exc
	return updates, policy_file.apply(current, updates, rules)


async def _save(db: AsyncSession, redis: Redis, request: Request, user, action: str, before: PolicyConfig, after: PolicyConfig) -> None:
	after.updated_at = datetime.now(UTC)
	await log_admin_action(
		db, org_id=user.org_id, actor_id=user.id, actor_email=user.email, action=action, resource_type="policy",
		resource_id=str(user.org_id), before=before.to_dict(), after=after.to_dict(), ip_address=get_ip(request),
	)
	await policy_store.save(user.org_id, after, db, redis)


@router.get("/attribute-rules")
async def read_rules(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> dict[str, Any]:
	config = await policy_store.load(current_user.org_id, db, redis)
	return {"rules": [r.stored() for r in config.attribute_rules]}


@router.put("/attribute-rules")
async def write_rules(
	body: Rules, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> dict[str, Any]:
	try:
		rules: list[AttributeRule] = policy_file.parse_rules(body.rules)
	except ValueError as exc:  # pydantic's ValidationError is one
		raise _invalid(str(exc)) from exc
	current = await policy_store.load(current_user.org_id, db, redis)
	await _save(db, redis, request, current_user, "policy.rules_updated", current, policy_file.apply(current, {}, rules))
	return {"rules": [r.stored() for r in rules]}


@router.get("/policy-file")
async def export(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> dict[str, str]:
	return {"document": policy_file.dump(await policy_store.load(current_user.org_id, db, redis))}


@router.post("/policy-file/preview")
async def preview(
	body: Document, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> dict[str, list[Change]]:
	current = await policy_store.load(current_user.org_id, db, redis)
	_, after = _read(body.document, current)
	return {"changes": [Change(from_=c["from"], field=c["field"], to=c["to"]) for c in policy_file.changes(current, after)]}


async def _latest(db: AsyncSession, org_id: uuid.UUID) -> PolicyVersion | None:
	return await db.scalar(select(PolicyVersion).where(PolicyVersion.org_id == org_id).order_by(PolicyVersion.number.desc()).limit(1))


@router.post("/policy-file/apply")
async def apply_file(
	body: Document, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> dict[str, int]:
	org = current_user.org_id
	current = await policy_store.load(org, db, redis)
	updates, after = _read(body.document, current)
	# Only what differs is checked, as a value that stays cannot newly break anything.
	differs = {c["field"] for c in policy_file.changes(current, after)}
	await policy_change.check(db, org, current, {k: v for k, v in updates.items() if k in differs})

	latest = await _latest(db, org)
	number = latest.number if latest else 0
	before_text = policy_file.dump(current)
	if latest is None or latest.document != before_text:
		number += 1  # keep what is about to be replaced, so there is always a way back
		db.add(PolicyVersion(org_id=org, number=number, document=before_text, note="Before a change", created_by=current_user.id))
	after_text = policy_file.dump(after)
	if after_text != before_text:
		number += 1
		db.add(PolicyVersion(org_id=org, number=number, document=after_text, note=body.note, created_by=current_user.id))
	try:
		await db.flush()
	except IntegrityError as exc:
		raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The policy was changed at the same moment. Try again.") from exc
	await _save(db, redis, request, current_user, "policy.file_applied", current, after)
	return {"version": number}


@router.get("/policy-file/versions", response_model=Versions)
async def versions(current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> Versions:
	org = current_user.org_id
	rows = list(await db.scalars(
		select(PolicyVersion).where(PolicyVersion.org_id == org).order_by(PolicyVersion.number.desc()).limit(50)
	))
	emails = dict((await db.execute(select(User.id, User.email).where(User.org_id == org))).all())
	current = policy_file.dump(await policy_store.load(org, db, redis))
	return Versions(
		versions=[VersionOut(number=r.number, note=r.note, by=emails.get(r.created_by), created_at=r.created_at) for r in rows],
		current_matches_latest=bool(rows) and rows[0].document == current,
	)


@router.get("/policy-file/versions/{number}")
async def version(number: int, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
	row = await db.scalar(select(PolicyVersion).where(PolicyVersion.org_id == current_user.org_id, PolicyVersion.number == number))
	if row is None:
		raise HTTPException(status_code=404, detail="Version not found")
	return {"document": row.document}
