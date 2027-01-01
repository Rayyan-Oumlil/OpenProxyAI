"""Product modules: what exists, which plan includes it, and the gate on the console's management APIs.

A module is a label on existing code. The gate never goes on gateway traffic, guardrail enforcement, budgets, rate limits
or audit logging: an organization that loses a module keeps the protections it already configured.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import CurrentUser, get_db
from app.models.organization import Organization


@dataclass(frozen=True)
class Module:
	key: str
	name: str
	status: Literal["available", "in_progress", "planned"]
	requires: tuple[str, ...] = ()


MODULES: dict[str, Module] = {
	module.key: module
	for module in (
		Module("governance", "Workforce Governance", "available"),
		Module("dlp", "Omni DLP", "in_progress"),
		Module("observability", "360 Observability", "available"),
		Module("conversation_intelligence", "Conversation Intelligence", "in_progress"),
		Module("knowledge_foundry", "Knowledge Foundry", "in_progress"),
		Module("assurance", "Assurance and Investigation", "in_progress", ("knowledge_foundry", "conversation_intelligence")),
		Module("aidr", "AI Detection and Response", "planned"),
		Module("ai_factory", "AI Factory", "in_progress"),
	)
}

_COMMUNITY = frozenset({"governance", "observability"})
_TEAM = _COMMUNITY | {"dlp", "conversation_intelligence"}

PLAN_MODULES: dict[str, frozenset[str]] = {
	"community": _COMMUNITY,
	"team": _TEAM,
	"metered": _TEAM,
	"business": _TEAM | {"knowledge_foundry", "assurance", "aidr"},
	"enterprise": frozenset(MODULES),
}


def enabled_modules(plan: str | None, extra: list[str] | None) -> frozenset[str]:
	"""The plan's modules plus the organization's extras, with what each requires. Unknown keys are ignored."""
	if not settings.MODULES_ENFORCED:
		return frozenset(MODULES)
	pending = [*PLAN_MODULES.get((plan or "community").lower(), _COMMUNITY), *(extra or [])]
	enabled: set[str] = set()
	while pending:
		key = pending.pop()
		if key in MODULES and key not in enabled:
			enabled.add(key)
			pending.extend(MODULES[key].requires)
	return frozenset(enabled)


def require_module(key: str) -> Callable[..., Awaitable[None]]:
	"""Router dependency: 402 unless the caller's organization has the module. JWT only, so API-key traffic never meets it."""
	if key not in MODULES:
		raise ValueError(f"Unknown module: {key}")

	async def gate(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
		if not settings.MODULES_ENFORCED:
			return
		org = await db.scalar(select(Organization).where(Organization.id == current_user.org_id))
		if org is None:
			raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
		if key not in enabled_modules(org.plan, org.extra_modules):
			raise HTTPException(
				status_code=status.HTTP_402_PAYMENT_REQUIRED, detail={"error": "module_not_enabled", "module": key}
			)

	gate.module_key = key
	return gate
