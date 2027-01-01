"""Findings about an organization's AI setup, worked out on demand from its records. Nothing is scanned or changed."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.api_key import ApiKey
from app.models.asset_review import AssetReview
from app.models.mcp_server import McpServer
from app.models.mcp_tool import McpTool
from app.models.model_registry import ModelRegistryEntry
from app.services.policy_service import PolicyConfig, policy_store

UNUSED_AFTER = timedelta(days=90)
RANK = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class Finding:
	check: str
	severity: str
	title: str
	fix: str  # the console screen that fixes it
	asset_type: str | None = None
	asset_id: uuid.UUID | None = None
	asset_name: str | None = None


@dataclass(frozen=True)
class Asset:
	asset_type: str
	asset_id: uuid.UUID
	name: str


async def assets(db: AsyncSession, org_id: uuid.UUID) -> list[Asset]:
	"""Everything in use that somebody should answer for."""
	found: list[Asset] = []
	for kind, model, name, active in (
		("model", ModelRegistryEntry, ModelRegistryEntry.model_id, ModelRegistryEntry.enabled.is_(True)),
		("agent", Agent, Agent.name, Agent.id.is_not(None)),
		("mcp_server", McpServer, McpServer.name, McpServer.is_active.is_(True)),
		("api_key", ApiKey, ApiKey.name, ApiKey.is_active.is_(True)),
	):
		rows = await db.execute(select(model.id, name).where(model.org_id == org_id, active).order_by(name).limit(1000))
		found += [Asset(kind, asset_id, label or "Unnamed") for asset_id, label in rows]
	return found


def _policy_findings(config: PolicyConfig) -> list[Finding]:
	found = []
	if not config.prompt_injection_detection_enabled:
		found.append(Finding("injection_detection_off", "high", "Prompt injection detection is off", "/policy"))
	if not config.response_guardrails_enabled:
		found.append(Finding("answers_unchecked", "medium", "Answers are not checked", "/policy"))
	if not config.pii_detection_enabled:
		found.append(Finding("personal_data_unchecked", "high", "Personal data detection is off", "/policy"))
	return found


async def findings(db: AsyncSession, org_id: uuid.UUID, redis: Redis) -> list[Finding]:
	now = datetime.now(UTC).replace(tzinfo=None)
	found = _policy_findings(await policy_store.load(org_id, db, redis))

	for key in await db.scalars(select(ApiKey).where(ApiKey.org_id == org_id, ApiKey.is_active.is_(True))):
		about = {"asset_type": "api_key", "asset_id": key.id, "asset_name": key.name or key.key_prefix}
		if key.expires_at is None:
			found.append(Finding("key_never_expires", "medium", "This key never expires", "/keys", **about))
		if (key.last_used_at or key.created_at) < now - UNUSED_AFTER:
			found.append(Finding("key_unused", "medium", "This key has not been used for 90 days", "/keys", **about))

	for agent in await db.scalars(select(Agent).where(Agent.org_id == org_id)):
		about = {"asset_type": "agent", "asset_id": agent.id, "asset_name": agent.name}
		if agent.owner_id is None:
			found.append(Finding("agent_without_owner", "medium", "Nobody owns this agent", "/agents", **about))
		if not any(agent.limits.values()):
			found.append(Finding("agent_without_limits", "medium", "This agent has no limits", "/agents", **about))

	drifted = await db.execute(
		select(McpServer.id, McpServer.name, McpTool.name, McpTool.status)
		.join(McpTool, McpTool.server_id == McpServer.id)
		.where(McpServer.org_id == org_id, McpServer.is_active.is_(True), McpTool.status.in_(("pending", "drifted")))
	)
	for server_id, server, tool, state in drifted:
		title = f"The tool {tool} changed after it was approved" if state == "drifted" else f"The tool {tool} was never approved"
		found.append(Finding(f"tool_{state}", "high" if state == "drifted" else "low", title, "/tools", "mcp_server", server_id, server))

	for model in await db.scalars(select(ModelRegistryEntry).where(ModelRegistryEntry.org_id == org_id, ModelRegistryEntry.enabled.is_(True))):
		if model.trains_on_data:
			found.append(Finding("model_trains_on_data", "high", "This provider trains on what is sent to it", "/models", "model", model.id, model.model_id))

	names = {(a.asset_type, a.asset_id): a.name for a in await assets(db, org_id)}
	overdue = await db.scalars(select(AssetReview).where(AssetReview.org_id == org_id, AssetReview.review_by < date.today()))
	for review in overdue:
		name = names.get((review.asset_type, review.asset_id))
		if name:  # a removed asset needs no review
			found.append(Finding("review_overdue", "medium", "Its review date has passed", "/governance-center", review.asset_type, review.asset_id, name))

	return sorted(found, key=lambda f: (RANK[f.severity], f.check))
