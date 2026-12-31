"""Tell an organization when a monthly budget reaches 80% and 100%, once per budget and month.

The notification's dedupe key is what makes it once, so there is no table of its own.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app import database
from app.models.organization import Organization
from app.services import budgets, notify

logger = logging.getLogger(__name__)

THRESHOLDS = (1.0, budgets.WARNING_SHARE)  # highest first: a budget already over is announced once, as over


def _period() -> str:
	return datetime.now(UTC).strftime("%Y-%m")


async def check(org_id: uuid.UUID) -> None:
	async with database.org_scoped_session(org_id) as db:
		found = await budgets.overview(db, org_id)
		for line in (found.company, *found.teams, *found.people):
			if not line.limit_usd:
				continue
			reached = next((t for t in THRESHOLDS if line.share >= t), None)
			if reached is None:
				continue
			percent = int(reached * 100)
			whose = "The company" if line.scope == "company" else line.name
			await notify.notify(
				db, org_id, "budget.alert",
				{
					"title": f"Budget at {percent}%",
					"text": f"{whose} has used {line.share:.0%} of its monthly budget of ${line.limit_usd:.2f}.",
					"scope": line.scope, "spend_usd": round(line.spent_usd, 4), "budget_usd": line.limit_usd,
					"percent_used": round(line.share * 100, 1),
				},
				f"budget:{line.scope}:{line.id}:{_period()}:{percent}",
			)
		await db.commit()


async def run_budget_alerts() -> None:
	"""One pass over every organization, read one at a time because the table is behind row-level security."""
	async with database.AsyncSessionLocal() as db:
		org_ids = list((await db.scalars(select(Organization.id).where(Organization.is_active.is_(True)))).all())
	for org_id in org_ids:
		try:
			await check(org_id)
		except Exception:
			logger.exception("could not check the budgets of organization %s", org_id)
