"""Unusual behaviour by keys and agents, found in what the gateway already recorded.

Each detector is a query over decisions or agent actions. A finding is written once per subject and period, and announced
once. Nothing is blocked here: a person decides what to do from a case.
"""

from __future__ import annotations

import logging
import statistics
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.models.agent import Agent, AgentAction
from app.models.api_key import ApiKey
from app.models.detection import Case, Detection
from app.models.key_network import KeyNetwork
from app.models.organization import Organization
from app.models.request_decision import RequestDecision
from app.services.notify import notify

logger = logging.getLogger(__name__)

BLOCKS, BLOCK_WINDOW = 5, timedelta(minutes=10)
HISTORY = timedelta(days=14)
MIN_ACTIVE_HOURS = 5  # less history than this is not a baseline
MIN_BURST = 50  # a small number is never a burst, whatever the baseline
DEVIATIONS = 3


@dataclass(frozen=True)
class Thresholds:
	blocks: int
	burst: int
	deviations: int


SENSITIVITY = {"low": Thresholds(10, 100, 4), "medium": Thresholds(BLOCKS, MIN_BURST, DEVIATIONS), "high": Thresholds(3, 25, 2)}


def settings_of(org: Organization) -> dict:
	stored = (org.settings or {}).get("detection") or {}
	sensitivity = stored.get("sensitivity")
	return {"sensitivity": sensitivity if sensitivity in SENSITIVITY else "medium", "weekly_report": stored.get("weekly_report") is True}


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


def is_burst(last_hour: int, earlier_hours: list[int], limits: Thresholds = SENSITIVITY["medium"]) -> bool:
	"""Far above the hours this key is normally busy. Idle hours are left out, so a nightly job is not a burst."""
	if last_hour < limits.burst or len(earlier_hours) < MIN_ACTIVE_HOURS:
		return False
	return last_hour > statistics.fmean(earlier_hours) + limits.deviations * max(statistics.pstdev(earlier_hours), 1.0)


async def _repeated_blocks(db: AsyncSession, org_id: uuid.UUID, now: datetime, limits: Thresholds) -> list[dict]:
	rows = await db.execute(
		select(RequestDecision.api_key_id, func.count())
		.where(
			RequestDecision.org_id == org_id, RequestDecision.outcome == "stopped", RequestDecision.api_key_id.is_not(None),
			RequestDecision.created_at >= now - BLOCK_WINDOW,
		)
		.group_by(RequestDecision.api_key_id)
		.having(func.count() >= limits.blocks)
	)
	return [
		{"kind": "repeated_blocks", "severity": "high", "subject_type": "api_key", "subject_id": key, "evidence": {"count": n, "minutes": 10},
		 "period": f"{now:%Y%m%d%H}"}
		for key, n in rows
	]


async def _unusual_volume(db: AsyncSession, org_id: uuid.UUID, now: datetime, limits: Thresholds) -> list[dict]:
	hour_ago = now - timedelta(hours=1)
	recent = dict((await db.execute(
		select(RequestDecision.api_key_id, func.count())
		.where(RequestDecision.org_id == org_id, RequestDecision.api_key_id.is_not(None), RequestDecision.created_at >= hour_ago)
		.group_by(RequestDecision.api_key_id)
		.having(func.count() >= limits.burst)
	)).all())
	if not recent:
		return []
	hour = func.date_trunc("hour", RequestDecision.created_at)
	earlier: dict[uuid.UUID, list[int]] = {}
	for key, _, n in await db.execute(
		select(RequestDecision.api_key_id, hour, func.count())
		.where(RequestDecision.org_id == org_id, RequestDecision.api_key_id.in_(recent), RequestDecision.created_at >= now - HISTORY, RequestDecision.created_at < hour_ago)
		.group_by(RequestDecision.api_key_id, hour)
	):
		earlier.setdefault(key, []).append(n)
	return [
		{"kind": "unusual_volume", "severity": "medium", "subject_type": "api_key", "subject_id": key,
		 "evidence": {"count": n, "usual_per_hour": round(statistics.fmean(earlier[key]), 1)}, "period": f"{now:%Y%m%d%H}"}
		for key, n in recent.items()
		if is_burst(n, earlier.get(key, []), limits)
	]


async def _new_tools(db: AsyncSession, org_id: uuid.UUID, now: datetime, limits: Thresholds) -> list[dict]:
	"""A tool an agent with at least a day of history calls for the first time."""
	first = func.min(AgentAction.created_at)
	rows = await db.execute(
		select(AgentAction.agent_id, AgentAction.tool)
		.where(AgentAction.org_id == org_id)
		.group_by(AgentAction.agent_id, AgentAction.tool)
		.having(first >= now - BLOCK_WINDOW)
	)
	fresh = list(rows.all())
	if not fresh:
		return []
	known = set(await db.scalars(
		select(AgentAction.agent_id).where(AgentAction.org_id == org_id, AgentAction.created_at < now - timedelta(days=1)).distinct()
	))
	return [
		{"kind": "new_tool", "severity": "medium", "subject_type": "agent", "subject_id": agent, "evidence": {"tool": tool}, "period": tool}
		for agent, tool in fresh
		if agent in known
	]


async def _new_networks(db: AsyncSession, org_id: uuid.UUID, now: datetime, limits: Thresholds) -> list[dict]:
	"""A key used for at least a day calls from a network it never called from."""
	rows = await db.execute(
		select(KeyNetwork.api_key_id, KeyNetwork.network)
		.where(KeyNetwork.org_id == org_id, KeyNetwork.first_seen >= now - BLOCK_WINDOW)
	)
	fresh = list(rows.all())
	if not fresh:
		return []
	known = set(await db.scalars(
		select(KeyNetwork.api_key_id).where(KeyNetwork.org_id == org_id, KeyNetwork.first_seen < now - timedelta(days=1)).distinct()
	))
	return [
		{"kind": "new_network", "severity": "medium", "subject_type": "api_key", "subject_id": key, "evidence": {"network": network}, "period": network}
		for key, network in fresh
		if key in known
	]


async def _weekly_report(db: AsyncSession, org_id: uuid.UUID, now: datetime) -> None:
	"""Once a week, the last seven days in one message."""
	year, week, _ = now.isocalendar()
	since = now - timedelta(days=7)
	alerts = await db.scalar(select(func.count()).select_from(Detection).where(Detection.org_id == org_id, Detection.created_at >= since))
	stopped = await db.scalar(
		select(func.count()).select_from(RequestDecision)
		.where(RequestDecision.org_id == org_id, RequestDecision.outcome == "stopped", RequestDecision.created_at >= since)
	)
	open_cases = await db.scalar(select(func.count()).select_from(Case).where(Case.org_id == org_id, Case.state != "closed"))
	text = f"Last 7 days: {alerts} alerts, {stopped} requests stopped. {open_cases} cases still open."
	await notify(db, org_id, "alert.firing", {"title": "Weekly security report", "text": text}, f"security-week:{year}-{week}")


async def _names(db: AsyncSession, org_id: uuid.UUID) -> dict[uuid.UUID, str]:
	names = dict((await db.execute(select(ApiKey.id, ApiKey.name).where(ApiKey.org_id == org_id))).all())
	names.update((await db.execute(select(Agent.id, Agent.name).where(Agent.org_id == org_id))).all())
	return names


SENTENCES = {
	"repeated_blocks": "{name}: {count} requests were stopped in {minutes} minutes",
	"unusual_volume": "{name}: {count} requests in an hour, usually {usual_per_hour}",
	"new_tool": "{name} used the tool {tool} for the first time",
	"new_network": "{name} was used from a new network, {network}",
}


async def detect(db: AsyncSession, org_id: uuid.UUID) -> None:
	now = _now()
	chosen = settings_of(await db.get(Organization, org_id))
	limits = SENSITIVITY[chosen["sensitivity"]]
	detectors = (_repeated_blocks, _unusual_volume, _new_tools, _new_networks)
	found = [f for detector in detectors for f in await detector(db, org_id, now, limits)]
	if not found:
		if chosen["weekly_report"]:
			await _weekly_report(db, org_id, now)
		return
	names = await _names(db, org_id)
	for finding in found:
		period = finding.pop("period")
		name = names.get(finding["subject_id"]) or "A deleted key"
		key = f"{finding['kind']}:{finding['subject_id']}:{period}"[:255]
		added = await db.scalar(
			insert(Detection)
			.values(id=uuid.uuid4(), org_id=org_id, subject_name=name[:255], dedupe_key=key, created_at=now, **finding)
			.on_conflict_do_nothing(index_elements=["org_id", "dedupe_key"])
			.returning(Detection.id)
		)
		if added:
			text = SENTENCES[finding["kind"]].format(name=name, **finding["evidence"])
			await notify(db, org_id, "alert.firing", {"title": "Unusual activity", "text": text}, f"detection:{key}")
	if chosen["weekly_report"]:
		await _weekly_report(db, org_id, now)


async def run_detections() -> None:
	async with database.AsyncSessionLocal() as db:
		org_ids = list((await db.scalars(select(Organization.id).where(Organization.is_active.is_(True)))).all())
	for org_id in org_ids:
		try:
			async with database.org_scoped_session(org_id) as db:
				await detect(db, org_id)
				await db.commit()
		except Exception:
			logger.exception("detection failed for organization %s", org_id)
