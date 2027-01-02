"""API key management — list, create, revoke keys."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import CurrentUser, get_db
from app.models.api_key import ApiKey
from app.models.organization import Organization
from app.models.team import Team, team_members
from app.schemas.auth import APIKeyCreateRequest, APIKeyCreatedResponse, APIKeyResponse
from app.services.auth_service import create_api_key
from app.models.request_log import RequestLog
from app.services.plan_service import check_api_key_limit
from app.services.usage_stats import Usage, usage_by

router = APIRouter(prefix="/api/v1/api-keys", tags=["API Keys"])
_CREATE_ROLES = frozenset({"admin", "developer"})


@router.get("", response_model=list[APIKeyResponse])
async def list_api_keys(
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> list[APIKeyResponse]:
	rows = await db.scalars(
		select(ApiKey)
		.where(ApiKey.org_id == current_user.org_id, ApiKey.user_id == current_user.id)
		.order_by(ApiKey.created_at.desc())
	)
	usage = await usage_by(db, current_user.org_id, RequestLog.api_key_id)
	return [APIKeyResponse.model_validate(row).model_copy(update=usage.get(str(row.id), Usage()).model_dump()) for row in rows]


@router.post("", response_model=APIKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key_route(
	payload: APIKeyCreateRequest,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> APIKeyCreatedResponse:
	if current_user.role not in _CREATE_ROLES:  # a key spends money on models, and a viewer only reads
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create API keys")

	org = await db.get(Organization, current_user.org_id)
	if org is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

	# If team_id provided, validate user is a member of that team
	if payload.team_id is not None:
		team = await db.scalar(
			select(Team).where(
				Team.id == payload.team_id,
				Team.org_id == current_user.org_id,
			)
		)
		if team is None:
			raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
		is_member = (
			await db.scalar(
				select(1)
				.select_from(team_members)
				.where(
					team_members.c.team_id == payload.team_id,
					team_members.c.user_id == current_user.id,
				)
			)
		) is not None
		if not is_member:
			raise HTTPException(
				status_code=status.HTTP_403_FORBIDDEN,
				detail="You must be a member of the team to create a key for it",
			)

	# Reject duplicate active key names per user
	if payload.name:
		duplicate = await db.scalar(
			select(ApiKey).where(
				ApiKey.user_id == current_user.id,
				ApiKey.name == payload.name,
				ApiKey.is_active == True,  # noqa: E712
			)
		)
		if duplicate is not None:
			raise HTTPException(
				status_code=status.HTTP_409_CONFLICT,
				detail="An active API key with this name already exists.",
			)

	result = await db.execute(
		select(func.count()).where(
			ApiKey.org_id == current_user.org_id,
			ApiKey.is_active == True,  # noqa: E712
		)
	)
	key_count = result.scalar_one()
	check_api_key_limit(org, key_count)

	model, full_key = await create_api_key(
		db=db,
		user_id=current_user.id,
		org_id=current_user.org_id,
		name=payload.name,
		permissions=payload.permissions,
		expires_at=payload.expires_at,
		env=settings.APP_ENV if settings.APP_ENV in {"dev", "prod"} else "dev",
		team_id=payload.team_id,
	)
	return APIKeyCreatedResponse(
		**APIKeyResponse.model_validate(model).model_dump(),
		key=full_key,
	)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
	key_id: uuid.UUID,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> None:
	model = await db.scalar(
		select(ApiKey).where(ApiKey.id == key_id, ApiKey.org_id == current_user.org_id)
	)
	# Anyone may revoke their own key; revoking someone else's takes an admin. 404, not 403, so an id does not confirm a key.
	if model is None or (current_user.role != "admin" and model.user_id != current_user.id):
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

	model.is_active = False
	await db.commit()
