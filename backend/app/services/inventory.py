"""One record per AI asset: who answers for it, what it is for, how risky it is, and whether somebody checked it.

The record is ``asset_reviews``. Where an asset already has a field of its own that something else acts on (an agent's
purpose and owner, a model's risk rating, which routing reads), that field stays the one that counts and is written too.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.asset_review import AssetReview
from app.models.model_registry import ModelRegistryEntry
from app.models.user import User
from app.services import posture


@dataclass(frozen=True)
class Entry:
	asset_type: str
	asset_id: uuid.UUID
	name: str
	owner: str | None
	review_by: date | None
	purpose: str
	risk_rating: str | None
	risk_assessed: bool
	validation_state: str
	validated_by: str | None
	validated_at: datetime | None
	owner_id: uuid.UUID | None


async def entries(db: AsyncSession, org_id: uuid.UUID) -> list[Entry]:
	records = {(r.asset_type, r.asset_id): r for r in await db.scalars(select(AssetReview).where(AssetReview.org_id == org_id))}
	emails = dict((await db.execute(select(User.id, User.email).where(User.org_id == org_id))).all())
	agents = {a.id: a for a in await db.scalars(select(Agent).where(Agent.org_id == org_id))}
	ratings = dict((await db.execute(
		select(ModelRegistryEntry.id, ModelRegistryEntry.risk_rating).where(ModelRegistryEntry.org_id == org_id)
	)).all())
	out = []
	for asset in await posture.assets(db, org_id):
		record = records.get((asset.asset_type, asset.asset_id))
		agent = agents.get(asset.asset_id) if asset.asset_type == "agent" else None
		owner_id = agent.owner_id if agent else record.owner_id if record else None
		assessed = record.risk_rating if record else None
		out.append(Entry(
			asset_type=asset.asset_type, asset_id=asset.asset_id, name=asset.name, owner_id=owner_id, owner=emails.get(owner_id),
			review_by=record.review_by if record else None,
			purpose=agent.purpose if agent else record.purpose if record else "",
			risk_rating=ratings.get(asset.asset_id, assessed), risk_assessed=assessed is not None,
			validation_state=record.validation_state if record else "not_validated",
			validated_by=emails.get(record.validated_by) if record else None,
			validated_at=record.validated_at if record else None,
		))
	return out


async def save(
	db: AsyncSession, org_id: uuid.UUID, actor_id: uuid.UUID, asset_type: str, asset_id: uuid.UUID, fields: dict[str, Any],
) -> uuid.UUID | None:
	"""Write what was given and keep the rest; returns the owner. Does not commit."""
	now = datetime.now(UTC).replace(tzinfo=None)
	record = await db.scalar(select(AssetReview).where(
		AssetReview.org_id == org_id, AssetReview.asset_type == asset_type, AssetReview.asset_id == asset_id,
	))
	agent = None
	if asset_type == "agent":
		agent = await db.scalar(select(Agent).where(Agent.id == asset_id, Agent.org_id == org_id))
	current = agent.owner_id if agent else record.owner_id if record else None
	owner = fields.get("owner_id") or current or actor_id

	values = {k: fields[k] for k in ("review_by", "purpose", "risk_rating", "validation_state") if k in fields}
	values |= {"owner_id": owner, "updated_at": now}
	if "validation_state" in values:
		validated = values["validation_state"] == "validated"
		values |= {"validated_by": actor_id if validated else None, "validated_at": now if validated else None}
	await db.execute(
		insert(AssetReview)
		.values(id=uuid.uuid4(), org_id=org_id, asset_type=asset_type, asset_id=asset_id, **values)
		.on_conflict_do_update(index_elements=["org_id", "asset_type", "asset_id"], set_=values)
	)
	if agent:
		agent.owner_id = owner
		if "purpose" in fields:
			agent.purpose = fields["purpose"]
	if asset_type == "model" and "risk_rating" in fields:
		await db.execute(update(ModelRegistryEntry).where(
			ModelRegistryEntry.id == asset_id, ModelRegistryEntry.org_id == org_id,
		).values(risk_rating=fields["risk_rating"]))
	return owner
