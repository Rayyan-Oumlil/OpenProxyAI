"""Attribute rules and credential scopes, applied to one caller. Used by admission, realtime and the MCP gateway."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.team import team_members
from app.services.attribute_rules import AttributeRule, Attributes, verdict
from app.services.principal import principal_of


@dataclass(frozen=True)
class Refusal:
	reason_code: str
	detail: str
	rule_id: str


async def attributes(db: AsyncSession, user: Any, rules: Iterable[AttributeRule], team_id: uuid.UUID | None) -> Attributes:
	"""Looked up only as far as the rules need. A person's teams are all of theirs, plus the one this request names: a rule
	about a team cannot be dodged by leaving the team out of the request."""
	teams: set[str] = {str(team_id)} if team_id else set()
	agent_id = None
	if any(r.teams for r in rules):
		rows = await db.execute(select(team_members.c.team_id).where(team_members.c.user_id == user.id))
		teams |= {str(row[0]) for row in rows}
	principal = principal_of(user.id)
	if principal is not None and any(r.agents for r in rules):
		found = await db.scalar(select(Agent.id).where(Agent.api_key_id == principal.api_key_id))
		agent_id = str(found) if found else None
	return Attributes(role=user.role, team_ids=frozenset(teams), agent_id=agent_id)


def refusal_for_model(rules: list[AttributeRule], who: Attributes, user_id: uuid.UUID, model: str, data_class: str | None) -> tuple[Refusal | None, str | None]:
	"""(why this model is refused, or None; the id of a rule that only records)."""
	principal = principal_of(user_id)
	if principal and principal.scope and principal.scope.models and not any(fnmatchcase(model, p) for p in principal.scope.models):
		return Refusal("credential_scope", "This credential does not cover the requested model.", "credential_scope"), None
	hit = verdict(rules, replace(who, model=model, data_class=data_class))
	if hit is None:
		return None, None
	if hit.effect == "log":
		return None, hit.id
	return Refusal("attribute_rule", f"Stopped by the access rule {hit.id}", hit.id), None
