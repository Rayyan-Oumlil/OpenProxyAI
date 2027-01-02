"""What a risk can point at, and how bad a likelihood and impact are together."""

from __future__ import annotations

import uuid

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.detection import Case, Detection
from app.services import posture

_RECENT = 200


def level(likelihood: int, impact: int) -> str:
	score = likelihood * impact
	return "high" if score >= 15 else "medium" if score >= 8 else "low"


async def labels(db: AsyncSession, org_id: uuid.UUID, redis: Redis) -> dict[tuple[str, str], str]:
	"""Everything a link may name today, as (kind, ref) -> what to call it."""
	found = {("asset", f"{a.asset_type}:{a.asset_id}"): a.name for a in await posture.assets(db, org_id)}
	for finding in await posture.findings(db, org_id, redis):
		ref = f"{finding.check}:{finding.asset_id}" if finding.asset_id else finding.check
		found[("finding", ref)] = f"{finding.title}: {finding.asset_name}" if finding.asset_name else finding.title
	cases = await db.execute(select(Case.id, Case.title).where(Case.org_id == org_id).order_by(Case.opened_at.desc()).limit(_RECENT))
	found |= {("case", str(case_id)): title for case_id, title in cases}
	detections = await db.execute(
		select(Detection.id, Detection.kind, Detection.subject_name)
		.where(Detection.org_id == org_id).order_by(Detection.created_at.desc()).limit(_RECENT)
	)
	found |= {("detection", str(d_id)): f"{kind.replace('_', ' ')}: {subject}" for d_id, kind, subject in detections}
	return found
