"""Where the company, each team and each person stand against this month's budget."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.request_log import RequestLog
from app.models.team import Team
from app.models.user import User

Scope = Literal["company", "team", "person"]
WARNING_SHARE = 0.8
_OWNERS = {"company": (Organization, "name"), "team": (Team, "name"), "person": (User, "email")}


class BudgetLine(BaseModel):
	scope: Scope
	id: uuid.UUID
	name: str
	spent_usd: float
	limit_usd: float | None
	share: float | None
	state: Literal["none", "ok", "warning", "over"]


class Budgets(BaseModel):
	company: BudgetLine
	teams: list[BudgetLine]
	people: list[BudgetLine]


def line(scope: Scope, owner_id: uuid.UUID, name: str, spent: Decimal, limit: Decimal | None) -> BudgetLine:
	share = None if limit is None else 1.0 if limit == 0 else round(float(spent / limit), 4)
	state = "none" if share is None else "over" if share >= 1 else "warning" if share >= WARNING_SHARE else "ok"
	return BudgetLine(scope=scope, id=owner_id, name=name, spent_usd=float(spent), limit_usd=None if limit is None else float(limit), share=share, state=state)


async def _spent_by(db: AsyncSession, org_id: uuid.UUID, column) -> dict:
	month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
	rows = await db.execute(
		# Archived rows still cost money, so they are counted.
		select(column, func.coalesce(func.sum(RequestLog.cost_usd), 0))
		.where(RequestLog.org_id == org_id, RequestLog.created_at >= month_start)
		.group_by(column)
	)
	return dict(rows.all())


async def overview(db: AsyncSession, org_id: uuid.UUID) -> Budgets:
	org = await db.get(Organization, org_id)
	by_person = await _spent_by(db, org_id, RequestLog.user_id)
	# A request records its team in its metadata. The key is written into the SQL so SELECT and GROUP BY match.
	by_team = await _spent_by(db, org_id, literal_column("request_logs.request_metadata->>'team_id'"))
	teams = (await db.scalars(select(Team).where(Team.org_id == org_id).order_by(Team.name))).all()
	people = (await db.scalars(select(User).where(User.org_id == org_id).order_by(User.email))).all()
	return Budgets(
		company=line("company", org_id, org.name, sum(by_person.values(), Decimal("0")), org.budget_monthly_usd),
		teams=[line("team", t.id, t.name, by_team.get(str(t.id), Decimal("0")), t.budget_monthly_usd) for t in teams],
		people=[line("person", u.id, u.email, by_person.get(u.id, Decimal("0")), u.budget_monthly_usd) for u in people],
	)


async def owner(db: AsyncSession, org_id: uuid.UUID, scope: Scope, owner_id: uuid.UUID):
	"""The row whose budget this is, only if it belongs to ``org_id``."""
	model, _ = _OWNERS[scope]
	column = model.id if scope == "company" else model.org_id
	if scope == "company" and owner_id != org_id:
		return None
	return await db.scalar(select(model).where(model.id == owner_id, column == (owner_id if scope == "company" else org_id)))


def name_of(scope: Scope, row) -> str:
	return getattr(row, _OWNERS[scope][1])
