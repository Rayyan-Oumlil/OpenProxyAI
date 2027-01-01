"""Rules over the tool calls a model asks for."""

import uuid
from typing import Literal

import regex
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.dlp import ToolRuleRow
from app.modules import require_module
from app.routes.dlp import _admins_only
from app.services import dlp_store
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/tool-rules", tags=["Data protection"], dependencies=[Depends(require_module("dlp")), Depends(_admins_only)])

Action = Literal["monitor", "block"]


def _compiles(pattern: str | None) -> str | None:
	if pattern:
		try:
			regex.compile(pattern)
		except regex.error as exc:
			raise ValueError(f"The pattern is not valid: {exc}") from exc
	return pattern


class ToolRuleIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	tool_pattern: str = Field(min_length=1, max_length=200)
	argument_pattern: str = Field(default="", max_length=500)
	action: Action = "monitor"
	enabled: bool = True

	_pattern = field_validator("argument_pattern")(_compiles)


class ToolRuleChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=120)
	tool_pattern: str | None = Field(default=None, min_length=1, max_length=200)
	argument_pattern: str | None = Field(default=None, max_length=500)
	action: Action | None = None
	enabled: bool | None = None

	_pattern = field_validator("argument_pattern")(_compiles)


class ToolRuleOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	name: str
	tool_pattern: str
	argument_pattern: str
	action: str
	enabled: bool
	version: int


async def _rule(db: AsyncSession, org_id: uuid.UUID, rule_id: uuid.UUID) -> ToolRuleRow:
	rule = await db.scalar(select(ToolRuleRow).where(ToolRuleRow.id == rule_id, ToolRuleRow.org_id == org_id))
	if rule is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
	return rule


async def _commit(db: AsyncSession, redis: Redis, request: Request, current_user: CurrentUser, action: str, rule: ToolRuleRow) -> None:
	"""Audit the change, commit it, and make the next request read it."""
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="tool_rule", resource_id=str(rule.id),
		after={"name": rule.name, "action": rule.action, "enabled": rule.enabled, "version": rule.version}, ip_address=get_ip(request),
	)
	await db.commit()
	await dlp_store.forget(redis, current_user.org_id)


@router.get("", response_model=list[ToolRuleOut])
async def list_rules(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[ToolRuleRow]:
	rows = await db.scalars(select(ToolRuleRow).where(ToolRuleRow.org_id == current_user.org_id).order_by(ToolRuleRow.created_at))
	return list(rows.all())


@router.post("", response_model=ToolRuleOut, status_code=status.HTTP_201_CREATED)
async def create_rule(
	body: ToolRuleIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> ToolRuleOut:
	rule = ToolRuleRow(id=uuid.uuid4(), org_id=current_user.org_id, created_by=current_user.id, version=1, **body.model_dump())
	db.add(rule)
	await db.flush()
	out = ToolRuleOut.model_validate(rule)
	await _commit(db, redis, request, current_user, "tool_rule.create", rule)
	return out


@router.patch("/{rule_id}", response_model=ToolRuleOut)
async def change_rule(
	rule_id: uuid.UUID, body: ToolRuleChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> ToolRuleOut:
	rule = await _rule(db, current_user.org_id, rule_id)
	for key, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
		setattr(rule, key, value)
	rule.version += 1
	await db.flush()
	out = ToolRuleOut.model_validate(rule)
	await _commit(db, redis, request, current_user, "tool_rule.update", rule)
	return out


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
	rule_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> None:
	rule = await _rule(db, current_user.org_id, rule_id)
	await db.delete(rule)
	await _commit(db, redis, request, current_user, "tool_rule.delete", rule)
