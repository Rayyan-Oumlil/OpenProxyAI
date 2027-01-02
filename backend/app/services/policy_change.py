"""What every change to an organization's policy has to pass, whether it comes from the policy screen or the policy file."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.services import pii_detection, presidio_service
from app.services.plan_service import assert_plan_allows
from app.services.policy_service import PolicyConfig
from app.services.routing_service import load_candidates


async def check(db: AsyncSession, org_id: Any, current: PolicyConfig, updates: dict[str, Any]) -> None:
	if updates.get("routing_mode") == "enforce" and current.routing_mode != "enforce":
		# Switching to enforce with an empty registry would refuse every request. log_only exists to preview first.
		# Only the switch is checked: the console sends every field on each save, so staying in enforce must not
		# make an unrelated change fail because the registry was emptied since.
		if not any(c.enabled and c.key_id is not None and c.key_active for c in await load_candidates(db, org_id)):
			raise HTTPException(
				status_code=status.HTTP_409_CONFLICT,
				detail={
					"error": "empty_registry",
					"detail": "Register at least one enabled model with an active provider key before enforcing routing (use log_only to preview).",
				},
			)

	# Enforce plan gate: pii_detection requires a plan that supports it
	if updates.get("pii_detection_enabled") is True:
		org = await db.get(Organization, org_id)
		assert_plan_allows(org, "pii_detection")

	if updates.get("pii_entities") is not None and not presidio_service.is_enabled():
		rejected = pii_detection.rejected_names(updates["pii_entities"], current.pii_entities)
		if rejected:
			raise HTTPException(
				status_code=422,
				detail={
					"error": "unsupported_pii_entities",
					"detail": f"The built-in PII detector cannot find: {', '.join(rejected)}. "
					"Use EMAIL_ADDRESS, US_SSN or CREDIT_CARD (an empty list means all three), or install Presidio.",
				},
			)
