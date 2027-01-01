"""The enabled rules of one organization, cached like its policy."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, replace

import numpy as np
from cachetools import LRUCache
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dlp import DlpPassage, DlpRule, ToolRuleRow
from app.services import embeddings
from app.services.dlp_engine import Rule
from app.services.tool_rules import ToolRule

_KEY = "dlp:rules:{org_id}"
_TOOL_KEY = "dlp:tool-rules:{org_id}"
_TTL_SECONDS = 60
# The vectors of a rule, by (rule, version, model). A version never changes what it holds.
_passages: LRUCache = LRUCache(maxsize=128)


def as_rule(row: DlpRule) -> Rule:
	return Rule(
		id=str(row.id), name=row.name, kind=row.kind, config=row.config, action=row.action, applies_to=row.applies_to,
		version=row.version,
	)


def _plain(rule: Rule) -> dict:
	return {name: value for name, value in asdict(replace(rule, passages=None)).items() if name not in ("passages", "stale")}


async def load(org_id: uuid.UUID, db: AsyncSession, redis: Redis) -> list[Rule]:
	"""A read that fails raises: a request is never let through because its rules could not be read."""
	return [await _with_passages(org_id, db, rule) for rule in await _rules(org_id, db, redis)]


async def _with_passages(org_id: uuid.UUID, db: AsyncSession, rule: Rule) -> Rule:
	if rule.kind != "documents" or not rule.config.get("match_reworded"):
		return rule
	model = embeddings.model_id() if embeddings.enabled() else ""
	key = (rule.id, rule.version, model)
	if key not in _passages:
		rows = (await db.execute(
			select(DlpPassage.embedding, DlpPassage.embedding_model).where(DlpPassage.org_id == org_id, DlpPassage.rule_id == uuid.UUID(rule.id))
		)).all()
		vectors = [vector for vector, made_by in rows if made_by == model]
		# Vectors of another model cannot be compared: the rule says it was not checked instead of passing everything.
		_passages[key] = (np.array(vectors, dtype=np.float32) if vectors else None, len(vectors) < len(rows))
	passages, stale = _passages[key]
	return replace(rule, passages=passages, stale=stale)


async def _rules(org_id: uuid.UUID, db: AsyncSession, redis: Redis) -> list[Rule]:
	key = _KEY.format(org_id=org_id)
	cached = await redis.get(key)
	if isinstance(cached, (str, bytes)):
		return [Rule(**item) for item in json.loads(cached)]
	rows = await db.scalars(select(DlpRule).where(DlpRule.org_id == org_id, DlpRule.enabled.is_(True)).order_by(DlpRule.created_at))
	rules = [as_rule(row) for row in rows.all()]
	await redis.setex(key, _TTL_SECONDS, json.dumps([_plain(rule) for rule in rules]))
	return rules


async def load_tool_rules(org_id: uuid.UUID, db: AsyncSession, redis: Redis) -> list[ToolRule]:
	"""Like ``load``: a read that fails raises."""
	key = _TOOL_KEY.format(org_id=org_id)
	cached = await redis.get(key)
	if isinstance(cached, (str, bytes)):
		return [ToolRule(**item) for item in json.loads(cached)]
	rows = await db.scalars(select(ToolRuleRow).where(ToolRuleRow.org_id == org_id, ToolRuleRow.enabled.is_(True)).order_by(ToolRuleRow.created_at))
	rules = [
		ToolRule(id=str(r.id), name=r.name, tool_pattern=r.tool_pattern, argument_pattern=r.argument_pattern, action=r.action, version=r.version)
		for r in rows.all()
	]
	await redis.setex(key, _TTL_SECONDS, json.dumps([asdict(rule) for rule in rules]))
	return rules


async def forget(redis: Redis, org_id: uuid.UUID) -> None:
	await redis.delete(_KEY.format(org_id=org_id), _TOOL_KEY.format(org_id=org_id))
