"""Knowledge sources: where documents are read from, what was found in them, and who may be quoted each."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.assistant import Assistant
from app.models.knowledge_source import KnowledgeSource, SourceDocument
from app.models.team import Team
from app.services import connectors, crypto_service, knowledge_sync
from app.services.admin_audit_service import get_ip, log_admin_action


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")


router = APIRouter(prefix="/api/v1/sources", tags=["Knowledge sources"], dependencies=[Depends(_admins_only)])

MAX_SOURCES = 50
MAX_LISTED = 2000


class SourceIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	kind: Literal["folder", "s3", "web"]
	config: dict
	secret: dict = Field(default_factory=dict)
	team_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class SourceChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=120)
	config: dict | None = None
	secret: dict | None = None
	team_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)


class SyncIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	full: bool = False  # read and check every document again, after a change of rules


class Access(BaseModel):
	model_config = ConfigDict(extra="forbid")

	team_ids: list[uuid.UUID] | None = Field(max_length=100)  # null: the same readers as the source


class Counts(BaseModel):
	indexed: int = 0
	duplicate: int = 0
	held: int = 0
	failed: int = 0
	low: int = 0
	medium: int = 0
	high: int = 0


class SourceOut(BaseModel):
	id: uuid.UUID
	name: str
	kind: str
	config: dict
	has_secret: bool  # the secret itself is never sent back
	team_ids: list[uuid.UUID]
	status: str
	error: str | None
	synced_at: datetime | None
	documents: Counts
	sensitive: dict[str, int]  # how many documents each kind of sensitive data was found in


class DocumentOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	name: str
	status: str
	reason: str
	risk: str
	sensitive_types: list[str]
	team_ids: list[uuid.UUID] | None
	synced_at: datetime


async def _found(db: AsyncSession, org_id: uuid.UUID, source_id: uuid.UUID) -> KnowledgeSource:
	row = await db.scalar(select(KnowledgeSource).where(KnowledgeSource.id == source_id, KnowledgeSource.org_id == org_id))
	if row is None:
		raise HTTPException(status_code=404, detail="Source not found")
	return row


async def _teams_exist(db: AsyncSession, org_id: uuid.UUID, team_ids: list[uuid.UUID]) -> list[str]:
	wanted = set(team_ids)
	found = await db.scalar(select(func.count()).select_from(Team).where(Team.org_id == org_id, Team.id.in_(wanted)))
	if found != len(wanted):
		raise HTTPException(status_code=404, detail="Team not found")
	return sorted(str(t) for t in wanted)


def _checked(kind: str, config: dict, secret: dict) -> tuple[dict, dict]:
	try:
		return connectors.validate(kind, config, secret)
	except ValueError as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_source", "detail": str(exc)}) from exc


async def _out(db: AsyncSession, source: KnowledgeSource) -> SourceOut:
	counts: dict[str, int] = {}
	sensitive: dict[str, int] = {}
	rows = await db.execute(
		select(SourceDocument.status, SourceDocument.risk, SourceDocument.sensitive_types).where(SourceDocument.source_id == source.id)
	)
	for state, risk, types in rows.all():
		for key in (state, risk):
			counts[key] = counts.get(key, 0) + 1
		for kind in types:
			sensitive[kind] = sensitive.get(kind, 0) + 1
	state, error = source.status, source.error
	# A run that died for good leaves "syncing" behind; with nothing left to run, say so.
	if state == "syncing" and not await knowledge_sync.pending(db, source):
		state, error = "failed", "The sync stopped before it finished. Sync again."
	return SourceOut(
		**{name: getattr(source, name) for name in ("id", "name", "kind", "config", "team_ids", "synced_at")},
		has_secret=bool(source.secret_encrypted), status=state, error=error, documents=Counts(**counts), sensitive=sensitive,
	)


async def _done(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, source: KnowledgeSource, after: dict) -> SourceOut:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action,
		resource_type="knowledge_source", resource_id=str(source.id), after=after, ip_address=get_ip(request),
	)
	await db.flush()
	out = await _out(db, source)
	await db.commit()
	return out


@router.get("", response_model=list[SourceOut])
async def list_sources(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[SourceOut]:
	rows = await db.scalars(select(KnowledgeSource).where(KnowledgeSource.org_id == current_user.org_id).order_by(KnowledgeSource.created_at))
	return [await _out(db, row) for row in rows.all()]


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
async def create(body: SourceIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> SourceOut:
	"""Save a source and read it. Whether it can be reached shows on the source once that run has happened."""
	config, secret = _checked(body.kind, body.config, body.secret)
	held = await db.scalar(select(func.count()).select_from(KnowledgeSource).where(KnowledgeSource.org_id == current_user.org_id))
	if held >= MAX_SOURCES:
		raise HTTPException(status_code=422, detail={"error": "too_many_sources", "detail": f"At most {MAX_SOURCES} sources"})
	source = KnowledgeSource(
		id=uuid.uuid4(), org_id=current_user.org_id, name=body.name, kind=body.kind, config=config,
		secret_encrypted=crypto_service.encrypt(json.dumps(secret)) if secret else None,
		team_ids=await _teams_exist(db, current_user.org_id, body.team_ids), status="new", created_by=current_user.id,
	)
	db.add(source)
	await db.flush()
	await knowledge_sync.request_sync(db, source)
	return await _done(db, request, current_user, "knowledge_source.create", source, {"name": body.name, "kind": body.kind})


@router.patch("/{source_id}", response_model=SourceOut)
async def change(
	source_id: uuid.UUID, body: SourceChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> SourceOut:
	source = await _found(db, current_user.org_id, source_id)
	if body.name is not None:
		source.name = body.name
	reread = False
	if body.config is not None or body.secret is not None:
		old = knowledge_sync.secret_of(source)
		config, secret = _checked(source.kind, body.config or source.config, old if body.secret is None else body.secret)
		# A stored key is for the address it was given for: a new address needs the key typed again.
		if body.secret is None and old and config.get("endpoint") != source.config.get("endpoint"):
			raise HTTPException(status_code=422, detail={"error": "invalid_source", "detail": "Enter the keys again for a new endpoint"})
		source.config = config
		source.secret_encrypted = crypto_service.encrypt(json.dumps(secret)) if secret else None
		reread = True
	if body.team_ids is not None:
		source.team_ids = await _teams_exist(db, current_user.org_id, body.team_ids)
		await db.flush()
		await knowledge_sync.apply_readers(db, source)
	if reread:
		await knowledge_sync.request_sync(db, source, changed=True)
	return await _done(db, request, current_user, "knowledge_source.update", source, {"fields": sorted(body.model_fields_set)})


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(source_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	"""Forget the source and everything read from it. The source system is not touched."""
	source = await _found(db, current_user.org_id, source_id)
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="knowledge_source.delete",
		resource_type="knowledge_source", resource_id=str(source.id), after={"name": source.name}, ip_address=get_ip(request),
	)
	# Assistants that read it stop doing so; left in their drafts, it would stop them from being saved.
	for assistant in await db.scalars(select(Assistant).where(Assistant.org_id == current_user.org_id)):
		assistant.source_ids = [i for i in assistant.source_ids if i != str(source.id)]
	await db.delete(source)
	await db.commit()


@router.post("/{source_id}/sync", response_model=SourceOut)
async def sync_now(
	source_id: uuid.UUID, body: SyncIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> SourceOut:
	source = await _found(db, current_user.org_id, source_id)
	if not await knowledge_sync.request_sync(db, source, full=body.full):
		raise HTTPException(status_code=409, detail={"error": "already_syncing", "detail": "A sync of this source is already under way"})
	return await _done(db, request, current_user, "knowledge_source.sync", source, {"full": body.full})


@router.get("/{source_id}/documents", response_model=list[DocumentOut])
async def documents(source_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[SourceDocument]:
	source = await _found(db, current_user.org_id, source_id)
	rows = await db.scalars(
		select(SourceDocument).where(SourceDocument.source_id == source.id).order_by(SourceDocument.name).limit(MAX_LISTED)
	)
	return list(rows.all())


@router.put("/{source_id}/documents/{document_id}/access", response_model=DocumentOut)
async def set_access(
	source_id: uuid.UUID, document_id: uuid.UUID, body: Access, request: Request, current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> DocumentOut:
	source = await _found(db, current_user.org_id, source_id)
	document = await db.scalar(select(SourceDocument).where(SourceDocument.id == document_id, SourceDocument.source_id == source.id))
	if document is None:
		raise HTTPException(status_code=404, detail="Document not found")
	document.team_ids = None if body.team_ids is None else await _teams_exist(db, current_user.org_id, body.team_ids)
	await db.flush()
	await knowledge_sync.apply_readers(db, source)
	await db.refresh(document)
	out = DocumentOut.model_validate(document)
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="knowledge_source.document_access",
		resource_type="knowledge_source", resource_id=str(source.id), after={"document": out.name, "team_ids": document.team_ids},
		ip_address=get_ip(request),
	)
	await db.commit()
	return out
