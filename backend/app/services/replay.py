"""Run one rule over the captured text of past requests. It writes the replay's own counts and nothing else.

Captured text is all there is to read: capture is opt-in and sampled, skips sensitive data classes, drops tool calls, and
already has personal data replaced. The result says how many requests it could read out of how many there were.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.replay import Replay
from app.models.request_decision import RequestDecision
from app.models.request_payload import RequestPayload
from app.services import dlp_engine, jobs
from app.services.policy_service import collect_strings

KIND = "dlp.replay"
MAX_SCANNED = 10_000  # newest first, so one run stays well inside a job's time limit
MAX_SAMPLES = 20
_BATCH = 200
NO_TEAM = ""


def _rule(spec: dict) -> dlp_engine.Rule:
	return dlp_engine.Rule(
		id="replay", name=spec["name"], kind=spec["kind"], config=spec["config"], action=spec["action"], applies_to=spec["applies_to"],
	)


def _texts(messages: list, output: str, applies_to: str) -> list[tuple[str, str]]:
	"""(direction, text) for what the rule would have been asked to read."""
	texts = []
	if applies_to in ("prompts", "both"):
		parts: list[str] = []
		collect_strings([m.get("content") for m in messages], parts)
		texts.append(("prompts", "\n".join(parts)))
	if applies_to in ("answers", "both"):
		texts.append(("answers", output))
	return texts


def excerpt_of(messages: list, output: str, spec: dict) -> str | None:
	"""A masked excerpt around the first match, or None when the rule matches nothing."""
	rule = _rule(spec)
	for direction, text in _texts(messages, output, rule.applies_to):
		normalized, findings = dlp_engine.scan(text, [rule], direction)
		if findings:
			return dlp_engine.excerpt(normalized, findings, findings[0]) if findings[0].label not in ("timed_out", "not_checked") else ""
	return None


def _matching(rows: list, spec: dict) -> list:
	return [row for row in rows if excerpt_of(row.messages, row.output, spec) is not None]


@jobs.handler(KIND)
async def run_replay(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	replay = await db.get(Replay, uuid.UUID(payload["replay_id"]))
	if replay is None or replay.org_id != org_id:
		return
	in_period = (RequestDecision.org_id == org_id, RequestDecision.created_at >= replay.period_start, RequestDecision.created_at < replay.period_end)
	eligible = await db.scalar(select(func.count(func.distinct(RequestDecision.request_id))).where(*in_period))
	captured = (
		select(RequestPayload.request_id, RequestPayload.messages, RequestPayload.output)
		.where(
			RequestPayload.org_id == org_id, RequestPayload.created_at >= replay.period_start, RequestPayload.created_at < replay.period_end,
			RequestPayload.expires_at > datetime.now(UTC),
		)
		.order_by(RequestPayload.created_at.desc(), RequestPayload.id)
		.limit(MAX_SCANNED)
	)
	scanned = 0
	matched: list[uuid.UUID] = []
	for offset in range(0, MAX_SCANNED, _BATCH):
		rows = (await db.execute(captured.offset(offset).limit(_BATCH))).all()
		if not rows:
			break
		scanned += len(rows)
		matched += [row.request_id for row in await asyncio.to_thread(_matching, rows, replay.rule)]  # patterns can be slow
	teams = dict((await db.execute(
		select(RequestDecision.request_id, RequestDecision.team_id).where(RequestDecision.org_id == org_id, RequestDecision.request_id.in_(matched))
	)).all()) if matched else {}
	by_team: dict[str, int] = {}
	for request_id in matched:
		key = str(teams.get(request_id) or NO_TEAM)
		by_team[key] = by_team.get(key, 0) + 1
	replay.eligible, replay.scanned, replay.matched = max(eligible or 0, scanned), scanned, len(matched)
	replay.by_team, replay.samples = by_team, [str(request_id) for request_id in matched[:MAX_SAMPLES]]
	replay.state = "done"
