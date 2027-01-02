"""The data protection screens: rules, a sentence to try them on, incidents and their review."""

import asyncio
import csv
import hashlib
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.dlp import DiscoveredFile, DlpIncident, DlpPassage, DlpRule, GuardEvent
from app.models.request_log import RequestLog
from app.models.user import User
from app.modules import require_module
from app.routes.uploads import read_upload
from app.schemas.paging import CursorPage, ListParams, list_params, paginate
from app.services import corpus, dlp_engine, dlp_store, embeddings, pii_detection, reworded
from app.services.browser_check import why_not_in_browser
from app.services.admin_audit_service import get_ip, log_admin_action

MAX_LIST_BYTES = 1_000_000


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


router = APIRouter(prefix="/api/v1/dlp", tags=["Data protection"], dependencies=[Depends(require_module("dlp")), Depends(_admins_only)])

Action = Literal["monitor", "warn", "mask", "block"]
AppliesTo = Literal["prompts", "answers", "both"]
State = Literal["open", "review", "closed", "false_positive"]


class RuleIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	kind: Literal["builtin", "words", "regex", "documents"]
	config: dict
	applies_to: AppliesTo = "prompts"
	action: Action = "monitor"
	enabled: bool = True
	in_browser: bool = False


class RuleChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=120)
	config: dict | None = None
	applies_to: AppliesTo | None = None
	action: Action | None = None
	enabled: bool | None = None
	in_browser: bool | None = None


class RuleOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	name: str
	kind: str
	config: dict
	applies_to: str
	action: str
	enabled: bool
	in_browser: bool
	version: int

	@field_validator("config")
	@classmethod
	def _without_fingerprints(cls, config: dict) -> dict:
		"""They are only for matching, and there can be tens of thousands."""
		return {**config, "hashes": [], "fingerprints": len(config["hashes"])} if config.get("hashes") else config


class Sentence(BaseModel):
	text: str = Field(min_length=1, max_length=10_000)
	direction: Literal["prompts", "answers"] = "prompts"


class SentenceResult(BaseModel):
	action: str | None
	rules: list[str]
	masked: str


class IncidentOut(BaseModel):
	id: uuid.UUID
	request_id: uuid.UUID
	log_id: uuid.UUID | None  # the request log row, for its full trace
	rule_id: str
	rule_name: str
	rule_version: int
	severity: str
	person: str | None
	channel: str
	action_taken: str
	state: str
	assignee_id: uuid.UUID | None
	note: str | None
	excerpt_masked: str
	created_at: datetime
	closed_at: datetime | None


class IncidentChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	state: State | None = None
	assignee_id: uuid.UUID | None = None
	note: str | None = Field(default=None, max_length=2000)


class PersonCount(BaseModel):
	person: str
	incidents: int


class Overview(BaseModel):
	incidents: int
	blocked: int
	masked: int
	open: int
	top_people: list[PersonCount]


def _check(kind: str, config: dict) -> None:
	if kind == "documents" and config.get("match_reworded") is True and not embeddings.enabled():
		raise HTTPException(
			status_code=422,
			detail={"error": "embeddings_off", "detail": "Matching reworded text needs embeddings, which are off on this installation"},
		)
	try:
		dlp_engine.check_config(kind, config)
	except ValueError as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_rule", "detail": str(exc)}) from exc


def _check_browser(kind: str, config: dict, applies_to: str) -> None:
	if why := why_not_in_browser(kind, config, applies_to):
		raise HTTPException(status_code=422, detail={"error": "invalid_rule", "detail": why})


async def _rule(db: AsyncSession, org_id: uuid.UUID, rule_id: uuid.UUID) -> DlpRule:
	rule = await db.scalar(select(DlpRule).where(DlpRule.id == rule_id, DlpRule.org_id == org_id))
	if rule is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
	return rule


async def _saved(db: AsyncSession, redis: Redis, request: Request, current_user: CurrentUser, action: str, rule: DlpRule) -> RuleOut:
	"""Audit the change, commit it, and make the next request read it."""
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="dlp_rule", resource_id=str(rule.id),
		after={"name": rule.name, "action": rule.action, "enabled": rule.enabled, "in_browser": rule.in_browser, "version": rule.version}, ip_address=get_ip(request),
	)
	out = RuleOut.model_validate(rule)
	await db.commit()
	await dlp_store.forget(redis, current_user.org_id)
	return out


@router.get("/rules", response_model=list[RuleOut])
async def list_rules(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[DlpRule]:
	rows = await db.scalars(select(DlpRule).where(DlpRule.org_id == current_user.org_id).order_by(DlpRule.created_at))
	return list(rows.all())


@router.post("/rules", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
async def create_rule(
	body: RuleIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> RuleOut:
	_check(body.kind, body.config)
	if body.in_browser:
		_check_browser(body.kind, body.config, body.applies_to)
	rule = DlpRule(id=uuid.uuid4(), org_id=current_user.org_id, created_by=current_user.id, version=1, **body.model_dump())
	db.add(rule)
	return await _saved(db, redis, request, current_user, "dlp_rule.created", rule)


@router.patch("/rules/{rule_id}", response_model=RuleOut)
async def change_rule(
	rule_id: uuid.UUID, body: RuleChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> RuleOut:
	rule = await _rule(db, current_user.org_id, rule_id)
	changes = body.model_dump(exclude_none=True)
	if rule.kind == "documents" and "config" in changes:
		if set(changes["config"]) - {"match_reworded", "threshold"}:
			raise HTTPException(status_code=422, detail={"error": "invalid_rule", "detail": "Add documents to this rule by uploading them"})
		changes["config"] = {**rule.config, **changes["config"]}
	_check(rule.kind, changes.get("config", rule.config))
	if changes.get("in_browser", rule.in_browser):
		_check_browser(rule.kind, changes.get("config", rule.config), changes.get("applies_to", rule.applies_to))
	for name, value in changes.items():
		setattr(rule, name, value)
	rule.version += 1  # an incident names the version that caught it
	return await _saved(db, redis, request, current_user, "dlp_rule.updated", rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
	rule_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> None:
	rule = await _rule(db, current_user.org_id, rule_id)
	await db.delete(rule)
	await _saved(db, redis, request, current_user, "dlp_rule.deleted", rule)


@router.post("/rules/{rule_id}/list", response_model=RuleOut)
async def upload_list(
	rule_id: uuid.UUID, request: Request, current_user: CurrentUser, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> RuleOut:
	"""Replace a word rule's list with the cells of a CSV file."""
	rule = await _rule(db, current_user.org_id, rule_id)
	if rule.kind != "words":
		raise HTTPException(status_code=422, detail={"error": "invalid_rule", "detail": "Only a word list takes a file"})
	data = await file.read(MAX_LIST_BYTES + 1)
	if len(data) > MAX_LIST_BYTES:
		raise HTTPException(status_code=413, detail={"error": "file_too_large", "detail": "The list must be 1 MB or smaller"})
	try:
		rows = csv.reader(io.StringIO(data.decode("utf-8-sig")))
		words = list(dict.fromkeys(cell.strip() for row in rows for cell in row if cell.strip()))
	except (UnicodeDecodeError, csv.Error) as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_file", "detail": "The file must be a UTF-8 CSV"}) from exc
	config = {**rule.config, "words": words}
	_check(rule.kind, config)
	rule.config = config
	rule.version += 1
	return await _saved(db, redis, request, current_user, "dlp_rule.updated", rule)


@router.post("/rules/{rule_id}/documents", response_model=RuleOut)
async def add_document(
	rule_id: uuid.UUID, request: Request, current_user: CurrentUser, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> RuleOut:
	"""Fingerprint a text, PDF or Word file into a rule. The text is read, hashed and dropped."""
	rule = await _rule(db, current_user.org_id, rule_id)
	if rule.kind != "documents":
		raise HTTPException(status_code=422, detail={"error": "invalid_rule", "detail": "Only a protected documents rule takes a document"})
	name, _, content = await read_upload(file)
	added = await asyncio.to_thread(dlp_engine.fingerprints, content)
	if not added:
		raise HTTPException(status_code=422, detail={"error": "invalid_file", "detail": "The document is too short to recognise"})
	config = {
		**rule.config,
		"hashes": sorted(added | set(rule.config.get("hashes", []))),
		"documents": list(dict.fromkeys([*rule.config.get("documents", []), name])),
	}
	_check(rule.kind, config)
	if config.get("match_reworded"):
		config["reworded_documents"] = await _keep_passages(db, current_user.org_id, rule, name, content)
	rule.config = config
	rule.version += 1
	return await _saved(db, redis, request, current_user, "dlp_rule.updated", rule)


async def _keep_passages(db: AsyncSession, org_id: uuid.UUID, rule: DlpRule, name: str, content: str) -> list[str]:
	"""Store the vectors of a document's windows, and say which documents the rule now holds them for."""
	normalized = pii_detection.normalize(content)
	pieces = [normalized[start:end] for start, end in reworded.windows(normalized)]
	of_rule = (DlpPassage.org_id == org_id, DlpPassage.rule_id == rule.id)
	model = embeddings.model_id()
	# The same document sent again is replaced; vectors of a model no longer in use are dropped.
	await db.execute(delete(DlpPassage).where(*of_rule, or_(DlpPassage.document == name, DlpPassage.embedding_model != model)))
	held = await db.scalar(select(func.count()).select_from(DlpPassage).where(*of_rule))
	if held + len(pieces) > reworded.MAX_PASSAGES:
		raise HTTPException(
			status_code=422, detail={"error": "invalid_rule", "detail": "This rule holds as much as it can match by meaning: use another rule"},
		)
	try:
		made = await asyncio.to_thread(embeddings.embed, pieces)
	except embeddings.Unavailable as exc:
		raise HTTPException(status_code=503, detail={"error": "embeddings_unavailable", "detail": str(exc)}) from exc
	db.add_all(
		DlpPassage(id=uuid.uuid4(), org_id=org_id, rule_id=rule.id, document=name, embedding=vector, embedding_model=model) for vector in made
	)
	await db.flush()
	documents = await db.scalars(select(DlpPassage.document).where(*of_rule).distinct().order_by(DlpPassage.document))
	return list(documents.all())


@router.post("/test-sentence", response_model=SentenceResult)
async def test_sentence(
	body: Sentence, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> SentenceResult:
	"""What the rules would do with a sentence. Nothing is sent or recorded."""
	rules = await dlp_store.load(current_user.org_id, db, redis)
	normalized, findings = await asyncio.to_thread(dlp_engine.scan, body.text, rules, body.direction)
	return SentenceResult(
		action=dlp_engine.strongest(findings),
		rules=list(dict.fromkeys(f.rule_name for f in findings)),
		masked=dlp_engine.mask(normalized, findings),
	)


def _incidents(org_id: uuid.UUID):
	return select(DlpIncident).where(DlpIncident.org_id == org_id)


async def _out(db: AsyncSession, rows: list[DlpIncident]) -> list[IncidentOut]:
	ids = {row.user_id for row in rows if row.user_id}
	emails = dict((await db.execute(select(User.id, User.email).where(User.id.in_(ids)))).all()) if ids else {}
	requests = [row.request_id for row in rows]
	logs = dict((await db.execute(select(RequestLog.request_id, RequestLog.id).where(RequestLog.request_id.in_(requests)))).all()) if rows else {}
	joined = {"person", "log_id"}
	return [
		IncidentOut(
			person=emails.get(row.user_id), log_id=logs.get(row.request_id),
			**{n: getattr(row, n) for n in IncidentOut.model_fields if n not in joined},
		)
		for row in rows
	]


async def _incident(db: AsyncSession, org_id: uuid.UUID, incident_id: uuid.UUID) -> DlpIncident:
	row = await db.scalar(_incidents(org_id).where(DlpIncident.id == incident_id))
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
	return row


@router.get("/incidents", response_model=CursorPage[IncidentOut])
async def list_incidents(
	current_user: CurrentUser, params: ListParams = Depends(list_params), state: State | None = None, db: AsyncSession = Depends(get_db),
) -> CursorPage[IncidentOut]:
	query = _incidents(current_user.org_id)
	if state:
		query = query.where(DlpIncident.state == state)
	if params.q:
		query = query.where(DlpIncident.rule_name.icontains(params.q, autoescape=True))
	if params.range.start:
		query = query.where(DlpIncident.created_at >= params.range.start)
	if params.range.end:
		query = query.where(DlpIncident.created_at < params.range.end)
	rows, cursor, total = await paginate(db, query, DlpIncident, cursor=params.cursor, limit=params.limit)
	return CursorPage(items=await _out(db, rows), next_cursor=cursor, total=total)


@router.get("/incidents/{incident_id}", response_model=IncidentOut)
async def get_incident(incident_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> IncidentOut:
	return (await _out(db, [await _incident(db, current_user.org_id, incident_id)]))[0]


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
async def review_incident(
	incident_id: uuid.UUID, body: IncidentChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> IncidentOut:
	row = await _incident(db, current_user.org_id, incident_id)
	changes = body.model_dump(exclude_unset=True)
	assignee = changes.get("assignee_id")
	if assignee and await db.scalar(select(User.id).where(User.id == assignee, User.org_id == current_user.org_id)) is None:
		raise HTTPException(status_code=422, detail={"error": "invalid_assignee", "detail": "That person is not in your organization"})
	if changes.get("state"):
		row.state = changes["state"]
		row.closed_at = datetime.now(UTC).replace(tzinfo=None) if row.state in ("closed", "false_positive") else None
	for name in ("assignee_id", "note"):
		if name in changes:
			setattr(row, name, changes[name])
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="dlp_incident.reviewed",
		resource_type="dlp_incident", resource_id=str(row.id), after={"state": row.state}, ip_address=get_ip(request),
	)
	out = (await _out(db, [row]))[0]
	await db.commit()
	return out


@router.get("/overview", response_model=Overview)
async def overview(
	current_user: CurrentUser, period_days: int = Query(default=30, ge=1, le=365), db: AsyncSession = Depends(get_db),
) -> Overview:
	since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=period_days)
	mine = (DlpIncident.org_id == current_user.org_id, DlpIncident.created_at >= since)
	totals = (await db.execute(select(
		func.count(),
		func.count().filter(DlpIncident.action_taken == "block"),
		func.count().filter(DlpIncident.action_taken == "mask"),
		func.count().filter(DlpIncident.state.in_(("open", "review"))),
	).where(*mine))).one()
	people = await db.execute(
		select(User.email, func.count()).join(DlpIncident, DlpIncident.user_id == User.id).where(*mine)
		.group_by(User.email).order_by(func.count().desc(), User.email).limit(5),
	)
	return Overview(
		incidents=totals[0], blocked=totals[1], masked=totals[2], open=totals[3],
		top_people=[PersonCount(person=email, incidents=count) for email, count in people.all()],
	)


class FileOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	name: str
	source: str
	sensitive_types: list[str]
	risk: str
	scanned_at: datetime


class GuardReport(BaseModel):
	days: int
	by_reason: dict[str, int]
	recent: list[dict]


@router.post("/discovery/files", response_model=FileOut, status_code=status.HTTP_201_CREATED)
async def scan_file(
	request: Request, current_user: CurrentUser, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> DiscoveredFile:
	"""Say what is sensitive in a text, PDF or Word file. The text is read, scanned and dropped."""
	name, data, content = await read_upload(file)
	risk, types = await asyncio.to_thread(corpus.classify, content, await dlp_store.load(current_user.org_id, db, redis))
	digest = hashlib.sha256(data).hexdigest()
	row = await db.scalar(select(DiscoveredFile).where(DiscoveredFile.org_id == current_user.org_id, DiscoveredFile.digest == digest))
	if row is None:
		row = DiscoveredFile(id=uuid.uuid4(), org_id=current_user.org_id, digest=digest, source="upload")
		db.add(row)
	row.name = name
	row.sensitive_types, row.risk = types, risk
	row.scanned_at = datetime.now(UTC).replace(tzinfo=None)
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="discovery.file_scanned",
		resource_type="discovered_file", resource_id=str(row.id), after={"name": row.name, "risk": row.risk}, ip_address=get_ip(request),
	)
	out = FileOut.model_validate(row)
	await db.commit()
	return out


@router.get("/discovery/files", response_model=list[FileOut])
async def discovered(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[DiscoveredFile]:
	rows = await db.scalars(
		select(DiscoveredFile).where(DiscoveredFile.org_id == current_user.org_id).order_by(DiscoveredFile.scanned_at.desc()).limit(500)
	)
	return list(rows.all())


@router.delete("/discovery/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def forget_file(file_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	row = await db.scalar(select(DiscoveredFile).where(DiscoveredFile.id == file_id, DiscoveredFile.org_id == current_user.org_id))
	if row is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="discovery.file_removed",
		resource_type="discovered_file", resource_id=str(row.id), after={"name": row.name}, ip_address=get_ip(request),
	)
	await db.delete(row)
	await db.commit()


@router.get("/retrieval-checks", response_model=GuardReport)
async def retrieval_checks(
	current_user: CurrentUser, days: int = Query(default=30, ge=1, le=90), db: AsyncSession = Depends(get_db),
) -> GuardReport:
	"""What the retrieval check kept out of prompts."""
	mine = (GuardEvent.org_id == current_user.org_id, GuardEvent.created_at >= datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days))
	counts = (await db.execute(select(GuardEvent.reason, func.count()).where(*mine).group_by(GuardEvent.reason))).all()
	recent = await db.scalars(select(GuardEvent).where(*mine).order_by(GuardEvent.created_at.desc()).limit(50))
	return GuardReport(
		days=days, by_reason=dict(counts),
		recent=[{"chunk_id": e.chunk_id, "reason": e.reason, "created_at": e.created_at.isoformat()} for e in recent],
	)
