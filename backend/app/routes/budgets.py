"""The budgets screen: where everyone stands, and setting a limit."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.services import budgets
from app.services.admin_audit_service import get_ip, log_admin_action

router = APIRouter(prefix="/api/v1/budgets", tags=["Budgets"])


class BudgetIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	limit_usd: Decimal | None = Field(ge=0, max_digits=10, decimal_places=2)  # None removes the budget


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


@router.get("", response_model=budgets.Budgets)
async def get_budgets(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> budgets.Budgets:
	_admins_only(current_user)
	return await budgets.overview(db, current_user.org_id)


@router.put("/{scope}/{owner_id}", response_model=budgets.BudgetLine)
async def set_budget(
	scope: budgets.Scope, owner_id: uuid.UUID, body: BudgetIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> budgets.BudgetLine:
	_admins_only(current_user)
	row = await budgets.owner(db, current_user.org_id, scope, owner_id)
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget owner not found")
	before = None if row.budget_monthly_usd is None else str(row.budget_monthly_usd)
	row.budget_monthly_usd = body.limit_usd
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="budget.updated",
		resource_type=scope, resource_id=str(owner_id), before={"limit_usd": before},
		after={"limit_usd": None if body.limit_usd is None else str(body.limit_usd)}, ip_address=get_ip(request),
	)
	name = budgets.name_of(scope, row)
	await db.commit()
	found = await budgets.overview(db, current_user.org_id)
	lines = [found.company, *found.teams, *found.people]
	return next((item for item in lines if item.id == owner_id), budgets.line(scope, owner_id, name, Decimal("0"), body.limit_usd))
