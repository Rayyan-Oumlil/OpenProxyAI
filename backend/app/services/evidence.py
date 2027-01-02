"""The evidence pack for one period: a zip of records and a manifest with each file's SHA-256.

Records, never content: no prompt, answer or tool argument goes in. Inventory, risks, framework status and policy are as
they stand when the pack is made; the manifest says so.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
import zipfile
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_audit_log import AdminAuditLog
from app.models.detection import Case
from app.models.evaluation import EvalRun
from app.models.redteam import RedteamResult, RedteamRun
from app.models.request_decision import RequestDecision
from app.models.risk import Risk
from app.models.user import User
from app.services import frameworks, inventory, risk_register
from app.services.compliance_facts import gather
from app.services.policy_service import policy_store

MAX_ROWS = 50_000
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


class TooMuch(ValueError):
	"""More records than one pack holds. Nothing is cut short: the caller picks a shorter period."""


def _cell(value: Any) -> str:
	text = "" if value is None else str(value)
	if text.startswith(_FORMULA):
		text = f"'{text}"  # a spreadsheet would run it
	return text.replace("\r", " ").replace("\n", " ")


def _csv(header: tuple[str, ...], rows: Iterable[Iterable[Any]]) -> bytes:
	out = io.StringIO()
	writer = csv.writer(out)
	writer.writerow(header)
	writer.writerows([_cell(v) for v in row] for row in rows)
	return out.getvalue().encode()


async def _rows(db: AsyncSession, query) -> list:
	found = (await db.execute(query.limit(MAX_ROWS + 1))).all()
	if len(found) > MAX_ROWS:
		raise TooMuch(f"More than {MAX_ROWS} records in this period. Choose a shorter one.")
	return found


async def build(db: AsyncSession, org_id: uuid.UUID, redis: Redis, start: date, end: date, made_by: str) -> bytes:
	since, until = datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)
	emails = dict((await db.execute(select(User.id, User.email).where(User.org_id == org_id))).all())

	def within(model, column):
		return model.org_id == org_id, column >= since, column < until

	entries = await inventory.entries(db, org_id)
	labels = await risk_register.labels(db, org_id, redis)
	risks = list(await db.scalars(select(Risk).where(Risk.org_id == org_id).order_by(Risk.created_at)))
	actions = await _rows(db, select(
		AdminAuditLog.created_at, AdminAuditLog.actor_email, AdminAuditLog.action, AdminAuditLog.resource_type, AdminAuditLog.resource_id,
	).where(*within(AdminAuditLog, AdminAuditLog.created_at)).order_by(AdminAuditLog.created_at))
	day = func.date_trunc("day", RequestDecision.created_at)
	stopped = await _rows(db, select(day, RequestDecision.stage, RequestDecision.reason_code, func.count()).where(
		*within(RequestDecision, RequestDecision.created_at), RequestDecision.outcome == "stopped",
	).group_by(day, RequestDecision.stage, RequestDecision.reason_code).order_by(day))
	cases = await _rows(db, select(Case.title, Case.severity, Case.state, Case.opened_at, Case.closed_at)
		.where(*within(Case, Case.opened_at)).order_by(Case.opened_at))
	redteam = await _rows(db, select(
		RedteamRun.created_at, RedteamRun.model, RedteamRun.state, RedteamRun.total,
		func.count(RedteamResult.id).filter(RedteamResult.outcome == "failed"),
	).outerjoin(RedteamResult, RedteamResult.run_id == RedteamRun.id)
		.where(*within(RedteamRun, RedteamRun.created_at)).group_by(RedteamRun.id).order_by(RedteamRun.created_at))
	evals = await _rows(db, select(
		EvalRun.created_at, EvalRun.candidate_model, EvalRun.status, EvalRun.total_items, EvalRun.passed_items, EvalRun.failed_items,
	).where(*within(EvalRun, EvalRun.created_at)).order_by(EvalRun.created_at))
	policy = (await policy_store.load(org_id, db, redis)).to_dict()

	files = {
		"frameworks.json": json.dumps(frameworks.assess(await gather(db, org_id, redis)), indent=1).encode(),
		"inventory.csv": _csv(
			("type", "name", "owner", "purpose", "risk_rating", "assessed", "validation", "validated_by", "validated_at", "review_by"),
			((e.asset_type, e.name, e.owner, e.purpose, e.risk_rating, e.risk_assessed, e.validation_state, e.validated_by,
				e.validated_at, e.review_by) for e in entries),
		),
		"risks.csv": _csv(
			("title", "likelihood", "impact", "level", "status", "treatment", "mitigation", "owner", "review_by", "about"),
			((r.title, r.likelihood, r.impact, risk_register.level(r.likelihood, r.impact), r.status, r.treatment, r.mitigation,
				emails.get(r.owner_id), r.review_by,
				"; ".join(labels.get((link["kind"], link["ref"]), f"{link['kind']} no longer present") for link in r.links)) for r in risks),
		),
		"admin_actions.csv": _csv(("at", "by", "action", "resource_type", "resource_id"), actions),
		"stopped_requests.csv": _csv(("day", "stage", "reason", "count"), ((d.date(), s, r, n) for d, s, r, n in stopped)),
		"cases.csv": _csv(("title", "severity", "state", "opened_at", "closed_at"), cases),
		"redteam_runs.csv": _csv(("at", "model", "state", "attempts", "got_through"), redteam),
		"evaluation_runs.csv": _csv(("at", "model", "status", "items", "passed", "failed"), evals),
		"policy.json": json.dumps(policy, indent=1).encode(),
	}
	manifest = {
		"period": {"start": start.isoformat(), "end": end.isoformat()},
		"generated_at": datetime.now(UTC).isoformat(),
		"generated_by": made_by,
		"organization_id": str(org_id),
		"as_of_generation": ["frameworks.json", "inventory.csv", "risks.csv", "policy.json"],
		"note": frameworks.NOT_A_CERTIFICATE,
		"files": {name: sha256(content).hexdigest() for name, content in files.items()},
	}
	archive = io.BytesIO()
	with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as pack:
		pack.writestr("manifest.json", json.dumps(manifest, indent=1))
		for name, content in files.items():
			pack.writestr(name, content)
	return archive.getvalue()
