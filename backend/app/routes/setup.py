"""How far an organization is from its first request."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.api_key import ApiKey
from app.models.llm_provider_key import LLMProviderKey
from app.models.request_log import RequestLog

router = APIRouter(prefix="/api/v1/setup", tags=["Setup"])


class SetupProgress(BaseModel):
	has_provider_key: bool
	has_api_key: bool
	has_request: bool


@router.get("/progress", response_model=SetupProgress)
async def setup_progress(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> SetupProgress:
	org_id = current_user.org_id
	row = (
		await db.execute(
			select(
				exists().where(LLMProviderKey.org_id == org_id, LLMProviderKey.is_active.is_(True)),
				exists().where(ApiKey.org_id == org_id, ApiKey.is_active.is_(True)),
				exists().where(RequestLog.org_id == org_id),
			)
		)
	).one()
	return SetupProgress(has_provider_key=row[0], has_api_key=row[1], has_request=row[2])
