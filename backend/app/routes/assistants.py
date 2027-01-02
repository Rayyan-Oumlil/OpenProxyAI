"""Building, publishing and using assistants. Admins build; the audience chats."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import delete, false, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.assistant import Assistant, AssistantChunk, AssistantMemory, AssistantVersion
from app.models.knowledge_source import KnowledgeSource
from app.models.team import Team
from app.routes.uploads import read_upload
from app.services import assistants as service
from app.services import assistant_memory, assistant_tools, dlp_engine, dlp_store, embeddings, prompt_gate, retrieval
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.policy_service import policy_store
from app.services.prompt_injection_service import injection_detector

MAX_CHUNKS = 2000

router = APIRouter(prefix="/api/v1/assistants", tags=["Assistants"])


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can build assistants")


ADMIN = [Depends(_admins_only)]


class ToolIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=3, max_length=200)
	approval: bool | None = None  # left out: only a connector's read runs without one


class ToolChoice(BaseModel):
	name: str
	approval: bool


class AssistantIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	instructions: str = Field(min_length=1, max_length=20_000)
	model: str = Field(min_length=1, max_length=200)
	team_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
	source_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
	tools: list[ToolIn] = Field(default_factory=list, max_length=30)
	memory: bool = False


class AssistantChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=120)
	instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
	model: str | None = Field(default=None, min_length=1, max_length=200)
	team_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
	source_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
	tools: list[ToolIn] | None = Field(default=None, max_length=30)
	memory: bool | None = None
	status: Literal["published", "paused"] | None = None


class AssistantOut(BaseModel):
	id: uuid.UUID
	name: str
	instructions: str
	model: str
	team_ids: list[uuid.UUID]
	source_ids: list[uuid.UUID]
	tools: list[ToolChoice]
	memory: bool
	status: str
	version: int
	live_instructions: str | None  # what people talk to; differs from instructions while a draft is edited
	documents: list[str]
	document_access: dict[str, list[str]]  # the teams of each document that is not for everyone
	meaning_search: bool
	waiting: int  # passages that can so far only be found by their words


class DocumentAccess(BaseModel):
	model_config = ConfigDict(extra="forbid")

	document: str = Field(min_length=1, max_length=200)
	team_ids: list[uuid.UUID] = Field(max_length=100)


class Mine(BaseModel):
	id: uuid.UUID
	name: str


class Note(BaseModel):
	model_config = ConfigDict(extra="forbid")

	note: str = Field(default="", max_length=300)


class Rollback(BaseModel):
	model_config = ConfigDict(extra="forbid")

	version: int = Field(ge=1)


class VersionOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	version: int
	note: str
	published_by: str
	created_at: datetime


class Message(BaseModel):
	model_config = ConfigDict(extra="forbid")

	role: Literal["user", "assistant"]
	content: str = Field(min_length=1, max_length=20_000)


class ChatIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	messages: list[Message] = Field(min_length=1, max_length=40)


class PendingOut(BaseModel):
	id: uuid.UUID
	tool: str
	arguments: dict


class ChatOut(BaseModel):
	answer: str
	sources: list[str]
	tools_used: list[str]
	pending: PendingOut | None


async def _found(db: AsyncSession, org_id: uuid.UUID, assistant_id: uuid.UUID) -> Assistant:
	row = await db.scalar(select(Assistant).where(Assistant.id == assistant_id, Assistant.org_id == org_id))
	if row is None:
		raise HTTPException(status_code=404, detail="Assistant not found")
	return row


async def _live(db: AsyncSession, assistant: Assistant) -> AssistantVersion | None:
	return await db.scalar(select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == assistant.version))


async def _out(db: AsyncSession, assistant: Assistant) -> AssistantOut:
	live = await _live(db, assistant)
	by_meaning = embeddings.enabled()
	waiting = AssistantChunk.embedding_model.is_distinct_from(embeddings.model_id()) if by_meaning else false()
	rows = (await db.execute(
		select(AssistantChunk.document, AssistantChunk.team_ids, func.count().filter(waiting))
		.where(AssistantChunk.assistant_id == assistant.id)
		.group_by(AssistantChunk.document, AssistantChunk.team_ids).order_by(AssistantChunk.document)
	)).all()
	return AssistantOut(
		**{name: getattr(assistant, name) for name in ("id", "name", "instructions", "model", "team_ids", "source_ids", "tools", "memory", "status", "version")},
		live_instructions=live.snapshot["instructions"] if live else None,
		documents=list(dict.fromkeys(row[0] for row in rows)), document_access={row[0]: row[1] for row in rows if row[1]},
		meaning_search=by_meaning, waiting=sum(row[2] for row in rows),
	)


async def _teams_exist(db: AsyncSession, org_id: uuid.UUID, team_ids: list[uuid.UUID]) -> list[str]:
	wanted = set(team_ids)
	found = await db.scalar(select(func.count()).select_from(Team).where(Team.org_id == org_id, Team.id.in_(wanted)))
	if found != len(wanted):
		raise HTTPException(status_code=404, detail="Team not found")
	return sorted(str(t) for t in wanted)


async def _sources_exist(db: AsyncSession, org_id: uuid.UUID, source_ids: list[uuid.UUID]) -> list[str]:
	wanted = set(source_ids)
	found = await db.scalar(select(func.count()).select_from(KnowledgeSource).where(KnowledgeSource.org_id == org_id, KnowledgeSource.id.in_(wanted)))
	if found != len(wanted):
		raise HTTPException(status_code=404, detail="Source not found")
	return sorted(str(s) for s in wanted)


async def _tools_exist(db: AsyncSession, redis: Redis, current_user: CurrentUser, tools: list[ToolIn]) -> list[dict]:
	"""The chosen tools as they are stored, each with whether a person must approve its calls."""
	if not tools:
		return []
	gateway = await assistant_tools.open_gateway(db, redis, current_user.org_id, current_user.id)
	found = {t.name: t for t in await gateway.tools()}
	if any(t.name not in found for t in tools):
		raise HTTPException(status_code=404, detail="Tool not found")
	return list({t.name: {"name": t.name, "approval": not found[t.name].reads_only if t.approval is None else t.approval} for t in tools}.values())


async def _done(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, assistant: Assistant, after: dict) -> AssistantOut:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action, resource_type="assistant",
		resource_id=str(assistant.id), after=after, ip_address=get_ip(request),
	)
	await db.flush()
	out = await _out(db, assistant)
	await db.commit()
	return out


@router.post("", response_model=AssistantOut, status_code=status.HTTP_201_CREATED, dependencies=ADMIN)
async def create(
	body: AssistantIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> AssistantOut:
	assistant = Assistant(
		id=uuid.uuid4(), org_id=current_user.org_id, name=body.name, instructions=body.instructions, model=body.model,
		team_ids=await _teams_exist(db, current_user.org_id, body.team_ids),
		source_ids=await _sources_exist(db, current_user.org_id, body.source_ids),
		tools=await _tools_exist(db, redis, current_user, body.tools), memory=body.memory, status="draft", version=0, created_by=current_user.id,
		created_at=datetime.now(UTC).replace(tzinfo=None),
	)
	db.add(assistant)
	await db.flush()
	return await _done(db, request, current_user, "assistant.create", assistant, {"name": body.name})


@router.get("", response_model=list[AssistantOut], dependencies=ADMIN)
async def list_all(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[AssistantOut]:
	rows = await db.scalars(select(Assistant).where(Assistant.org_id == current_user.org_id).order_by(Assistant.created_at.desc()).limit(200))
	return [await _out(db, row) for row in rows.all()]


def _in_audience(mine: set[str], team_ids: list[str]) -> bool:
	return not team_ids or not mine.isdisjoint(team_ids)


@router.get("/mine", response_model=list[Mine])
async def mine(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[Mine]:
	"""The published assistants this person may talk to."""
	rows = await db.execute(
		select(Assistant, AssistantVersion)
		.join(AssistantVersion, (AssistantVersion.assistant_id == Assistant.id) & (AssistantVersion.version == Assistant.version))
		.where(Assistant.org_id == current_user.org_id, Assistant.status == "published").order_by(Assistant.name)
	)
	teams = await service.teams_of(db, current_user.id)
	return [Mine(id=a.id, name=a.name) for a, v in rows if _in_audience(teams, v.snapshot["team_ids"])]


@router.patch("/{assistant_id}", response_model=AssistantOut, dependencies=ADMIN)
async def change(
	assistant_id: uuid.UUID, body: AssistantChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> AssistantOut:
	assistant = await _found(db, current_user.org_id, assistant_id)
	changes = body.model_dump(exclude_none=True)
	if body.team_ids is not None:
		changes["team_ids"] = await _teams_exist(db, current_user.org_id, body.team_ids)
	if body.source_ids is not None:
		changes["source_ids"] = await _sources_exist(db, current_user.org_id, body.source_ids)
	if body.tools is not None:
		changes["tools"] = await _tools_exist(db, redis, current_user, body.tools)
	if body.status and not assistant.version:
		raise HTTPException(status_code=409, detail={"error": "never_published", "detail": "Publish it first."})
	for name, value in changes.items():
		setattr(assistant, name, value)
	return await _done(db, request, current_user, "assistant.update", assistant, {"fields": sorted(changes)})


@router.delete("/{assistant_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=ADMIN)
async def remove(assistant_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	assistant = await _found(db, current_user.org_id, assistant_id)
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action="assistant.delete",
		resource_type="assistant", resource_id=str(assistant.id), after={"name": assistant.name}, ip_address=get_ip(request),
	)
	await db.delete(assistant)
	await db.commit()


@router.post("/{assistant_id}/documents", response_model=AssistantOut, status_code=status.HTTP_201_CREATED, dependencies=ADMIN)
async def add_document(
	assistant_id: uuid.UUID, request: Request, current_user: CurrentUser, file: UploadFile = File(...),
	team_ids: list[uuid.UUID] | None = Form(default=None, max_length=100), db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> AssistantOut:
	"""Check a text, PDF or Word file against the rules, then keep it in pieces. One the rules would block, or carrying
	instructions, is held. Sent again without ``team_ids``, a document keeps the readers it had."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	name, _, content = await read_upload(file)
	rules = await dlp_store.load(current_user.org_id, db, redis)
	pieces = []
	for piece in service.split(content):
		blocked, kept_text = await asyncio.to_thread(dlp_engine.check_and_mask, piece, rules)
		injected, _ = await injection_detector.detect(piece)
		if injected or blocked:
			why = "it carries instructions aimed at the model" if injected else "a data protection rule blocks it"
			raise HTTPException(status_code=422, detail={"error": "document_held", "detail": f"{name} was not added: {why}."})
		pieces.append(kept_text)
	of_this = (AssistantChunk.assistant_id == assistant.id, AssistantChunk.document == name)
	if team_ids is None:
		readers = await db.scalar(select(AssistantChunk.team_ids).where(*of_this).limit(1)) or []
	else:
		readers = await _teams_exist(db, current_user.org_id, team_ids)
	await db.execute(delete(AssistantChunk).where(*of_this))
	kept = await db.scalar(select(func.count()).select_from(AssistantChunk).where(AssistantChunk.assistant_id == assistant.id))
	if kept + len(pieces) > MAX_CHUNKS:
		raise HTTPException(status_code=422, detail={"error": "too_many_documents", "detail": "This assistant holds as much as it can"})
	db.add_all(
		AssistantChunk(
			id=uuid.uuid4(), org_id=current_user.org_id, assistant_id=assistant.id, document=name, position=i, text=piece, team_ids=readers,
		)
		for i, piece in enumerate(pieces)
	)
	await db.flush()
	await retrieval.enqueue_embedding(db, current_user.org_id)
	return await _done(db, request, current_user, "assistant.document_added", assistant, {"document": name, "team_ids": readers})


@router.put("/{assistant_id}/documents/access", response_model=AssistantOut, dependencies=ADMIN)
async def set_document_access(
	assistant_id: uuid.UUID, body: DocumentAccess, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> AssistantOut:
	"""Which teams may have this document quoted to them. It applies at once: nothing is published."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	readers = await _teams_exist(db, current_user.org_id, body.team_ids)
	changed = await db.execute(
		update(AssistantChunk)
		.where(AssistantChunk.assistant_id == assistant.id, AssistantChunk.document == body.document).values(team_ids=readers)
	)
	if not changed.rowcount:
		raise HTTPException(status_code=404, detail="Document not found")
	return await _done(db, request, current_user, "assistant.document_access", assistant, {"document": body.document, "team_ids": readers})


async def _publish(
	db: AsyncSession, request: Request, current_user: CurrentUser, assistant: Assistant, snapshot: dict, note: str, action: str,
) -> AssistantOut:
	assistant.version += 1
	assistant.status = "published"
	db.add(AssistantVersion(
		id=uuid.uuid4(), org_id=assistant.org_id, assistant_id=assistant.id, version=assistant.version, snapshot=snapshot, note=note,
		published_by=current_user.email, created_at=datetime.now(UTC).replace(tzinfo=None),
	))
	return await _done(db, request, current_user, action, assistant, {"version": assistant.version})


@router.post("/{assistant_id}/publish", response_model=AssistantOut, dependencies=ADMIN)
async def publish(
	assistant_id: uuid.UUID, body: Note, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> AssistantOut:
	assistant = await _found(db, current_user.org_id, assistant_id)
	policy = await policy_store.load(current_user.org_id, db, redis)
	# The same attack-test requirement as promoting a prompt, on the same instructions.
	limit = policy.prompt_gate_max_leaks  # not set: the organization asks for no attack test
	short = [] if limit is None else await prompt_gate.red_team_shortfalls(db, current_user.org_id, assistant.instructions, limit)
	if short:
		raise HTTPException(status_code=409, detail={"error": "release_check_failed", "detail": " ".join(short)})
	snapshot = {name: getattr(assistant, name) for name in ("instructions", "model", "team_ids", "source_ids", "tools", "memory")}
	return await _publish(db, request, current_user, assistant, snapshot, body.note, "assistant.publish")


@router.post("/{assistant_id}/rollback", response_model=AssistantOut, dependencies=ADMIN)
async def rollback(
	assistant_id: uuid.UUID, body: Rollback, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> AssistantOut:
	"""Publish an earlier version again, as a new one: history is only ever added to."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	old = await db.scalar(select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == body.version))
	if old is None:
		raise HTTPException(status_code=404, detail="Version not found")
	for name in ("instructions", "model", "team_ids", "source_ids", "tools", "memory"):
		setattr(assistant, name, old.snapshot.get(name, False if name == "memory" else []))  # versions from before sources or tools have none
	# A source removed since then is not brought back.
	live = {str(i) for i in await db.scalars(select(KnowledgeSource.id).where(KnowledgeSource.org_id == current_user.org_id))}
	assistant.source_ids = [i for i in assistant.source_ids if i in live]
	snapshot = {**old.snapshot, "source_ids": assistant.source_ids, "tools": assistant.tools}
	return await _publish(db, request, current_user, assistant, snapshot, f"Back to version {old.version}", "assistant.rollback")


@router.get("/{assistant_id}/versions", response_model=list[VersionOut], dependencies=ADMIN)
async def versions(assistant_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[AssistantVersion]:
	assistant = await _found(db, current_user.org_id, assistant_id)
	rows = await db.scalars(select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id).order_by(AssistantVersion.version.desc()))
	return list(rows.all())


@router.post("/{assistant_id}/chat", response_model=ChatOut)
async def chat(
	assistant_id: uuid.UUID, body: ChatIn, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> ChatOut:
	assistant = await _found(db, current_user.org_id, assistant_id)
	live = await _live(db, assistant)
	if live is None or assistant.status != "published":
		raise HTTPException(status_code=409, detail={"error": "not_published", "detail": "This assistant is not published."})
	if not _in_audience(await service.teams_of(db, current_user.id), live.snapshot["team_ids"]):
		raise HTTPException(status_code=403, detail={"error": "not_for_you", "detail": "This assistant is for another team."})
	reply = await service.answer(db, redis, current_user.org_id, current_user.id, assistant, live.snapshot, [m.model_dump() for m in body.messages])
	if reply.error:
		raise HTTPException(status_code=446 if reply.refused else 502, detail={"error": "no_answer", "detail": reply.error})
	pending = None
	if reply.pending is not None:
		action = service.hold(db, assistant, live.snapshot, current_user.id, reply.pending)
		pending = PendingOut(id=action.id, tool=action.tool, arguments=action.arguments)
	await db.commit()  # the held call, and any tool definitions first seen now
	return ChatOut(
		answer=reply.content or (service.WAITING if pending else ""), sources=list(reply.sources), tools_used=list(reply.tools_used),
		pending=pending,
	)


class MemoryIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	text: str = Field(min_length=1, max_length=assistant_memory.MAX_CHARS)


class MemoryOut(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: uuid.UUID
	text: str
	created_at: datetime


async def _remembering(db: AsyncSession, current_user: CurrentUser, assistant_id: uuid.UUID) -> Assistant:
	"""The assistant, if this person may talk to it."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	live = await _live(db, assistant)
	if live is None or not _in_audience(await service.teams_of(db, current_user.id), live.snapshot["team_ids"]):
		raise HTTPException(status_code=404, detail="Assistant not found")
	return assistant


@router.get("/{assistant_id}/memories", response_model=list[MemoryOut])
async def memories(assistant_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list:
	"""What this assistant keeps about the person asking, and about nobody else."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	return await assistant_memory.kept(db, assistant.id, current_user.id)


@router.post("/{assistant_id}/memories", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
async def remember(
	assistant_id: uuid.UUID, body: MemoryIn, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> object:
	assistant = await _remembering(db, current_user, assistant_id)
	if not (await _live(db, assistant)).snapshot.get("memory"):
		raise HTTPException(status_code=409, detail={"error": "no_memory", "detail": "This assistant keeps no memory."})
	try:
		row = await assistant_memory.keep(db, redis, current_user.org_id, assistant.id, current_user.id, body.text)
	except assistant_memory.NotKept as exc:
		raise HTTPException(status_code=422, detail={"error": "not_kept", "detail": f"Not remembered: {exc}"}) from exc
	await db.commit()
	return row


@router.delete("/{assistant_id}/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def forget(assistant_id: uuid.UUID, memory_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	assistant = await _found(db, current_user.org_id, assistant_id)
	row = await db.scalar(
		select(AssistantMemory).where(
			AssistantMemory.id == memory_id, AssistantMemory.assistant_id == assistant.id, AssistantMemory.user_id == current_user.id,
		)
	)
	if row is None:
		raise HTTPException(status_code=404, detail="Memory not found")
	await db.delete(row)
	await db.commit()
