"""Building, publishing and using assistants. Admins build; the audience chats."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db, get_redis
from app.models.assistant import Assistant, AssistantChunk, AssistantVersion
from app.models.team import Team, team_members
from app.services import assistants as service
from app.services import dlp_engine, dlp_store, model_runner, prompt_gate
from app.services.admin_audit_service import get_ip, log_admin_action
from app.services.policy_service import policy_store
from app.services.prompt_injection_service import injection_detector

MAX_DOCUMENT_BYTES = 1_000_000
MAX_CHUNKS = 2000

router = APIRouter(prefix="/api/v1/assistants", tags=["Assistants"])


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can build assistants")


ADMIN = [Depends(_admins_only)]


class AssistantIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=120)
	instructions: str = Field(min_length=1, max_length=20_000)
	model: str = Field(min_length=1, max_length=200)
	team_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class AssistantChange(BaseModel):
	model_config = ConfigDict(extra="forbid")

	name: str | None = Field(default=None, min_length=1, max_length=120)
	instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
	model: str | None = Field(default=None, min_length=1, max_length=200)
	team_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
	status: Literal["published", "paused"] | None = None


class AssistantOut(BaseModel):
	id: uuid.UUID
	name: str
	instructions: str
	model: str
	team_ids: list[uuid.UUID]
	status: str
	version: int
	live_instructions: str | None  # what people talk to; differs from instructions while a draft is edited
	documents: list[str]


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


class ChatOut(BaseModel):
	answer: str
	sources: list[str]


async def _found(db: AsyncSession, org_id: uuid.UUID, assistant_id: uuid.UUID) -> Assistant:
	row = await db.scalar(select(Assistant).where(Assistant.id == assistant_id, Assistant.org_id == org_id))
	if row is None:
		raise HTTPException(status_code=404, detail="Assistant not found")
	return row


async def _live(db: AsyncSession, assistant: Assistant) -> AssistantVersion | None:
	return await db.scalar(select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id, AssistantVersion.version == assistant.version))


async def _out(db: AsyncSession, assistant: Assistant) -> AssistantOut:
	live = await _live(db, assistant)
	documents = await db.scalars(
		select(AssistantChunk.document).where(AssistantChunk.assistant_id == assistant.id).distinct().order_by(AssistantChunk.document)
	)
	return AssistantOut(
		**{name: getattr(assistant, name) for name in ("id", "name", "instructions", "model", "team_ids", "status", "version")},
		live_instructions=live.snapshot["instructions"] if live else None, documents=list(documents.all()),
	)


async def _teams_exist(db: AsyncSession, org_id: uuid.UUID, team_ids: list[uuid.UUID]) -> list[str]:
	wanted = set(team_ids)
	found = await db.scalar(select(func.count()).select_from(Team).where(Team.org_id == org_id, Team.id.in_(wanted)))
	if found != len(wanted):
		raise HTTPException(status_code=404, detail="Team not found")
	return sorted(str(t) for t in wanted)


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
async def create(body: AssistantIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> AssistantOut:
	assistant = Assistant(
		id=uuid.uuid4(), org_id=current_user.org_id, name=body.name, instructions=body.instructions, model=body.model,
		team_ids=await _teams_exist(db, current_user.org_id, body.team_ids), status="draft", version=0, created_by=current_user.id,
		created_at=datetime.now(UTC).replace(tzinfo=None),
	)
	db.add(assistant)
	await db.flush()
	return await _done(db, request, current_user, "assistant.create", assistant, {"name": body.name})


@router.get("", response_model=list[AssistantOut], dependencies=ADMIN)
async def list_all(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[AssistantOut]:
	rows = await db.scalars(select(Assistant).where(Assistant.org_id == current_user.org_id).order_by(Assistant.created_at.desc()).limit(200))
	return [await _out(db, row) for row in rows.all()]


async def _my_teams(db: AsyncSession, user_id: uuid.UUID) -> set[str]:
	return {str(t) for t in await db.scalars(select(team_members.c.team_id).where(team_members.c.user_id == user_id))}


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
	teams = await _my_teams(db, current_user.id)
	return [Mine(id=a.id, name=a.name) for a, v in rows if _in_audience(teams, v.snapshot["team_ids"])]


@router.patch("/{assistant_id}", response_model=AssistantOut, dependencies=ADMIN)
async def change(
	assistant_id: uuid.UUID, body: AssistantChange, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db),
) -> AssistantOut:
	assistant = await _found(db, current_user.org_id, assistant_id)
	changes = body.model_dump(exclude_none=True)
	if body.team_ids is not None:
		changes["team_ids"] = await _teams_exist(db, current_user.org_id, body.team_ids)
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
	assistant_id: uuid.UUID, request: Request, current_user: CurrentUser, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
	redis: Redis = Depends(get_redis),
) -> AssistantOut:
	"""Check a text file against the rules, then keep it in pieces. One the rules would block, or carrying instructions, is held."""
	assistant = await _found(db, current_user.org_id, assistant_id)
	data = await file.read(MAX_DOCUMENT_BYTES + 1)
	if len(data) > MAX_DOCUMENT_BYTES:
		raise HTTPException(status_code=413, detail={"error": "file_too_large", "detail": "A document must be 1 MB or smaller"})
	try:
		content = data.decode("utf-8-sig")
	except UnicodeDecodeError as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_file", "detail": "The file must be UTF-8 text"}) from exc
	name = (file.filename or "document")[:200]
	rules = await dlp_store.load(current_user.org_id, db, redis)
	pieces = []
	for piece in service.split(content):
		normalized, findings = dlp_engine.scan(piece, rules, "prompts")
		injected, _ = await injection_detector.detect(piece)
		if injected or dlp_engine.strongest(findings) == "block":
			why = "it carries instructions aimed at the model" if injected else "a data protection rule blocks it"
			raise HTTPException(status_code=422, detail={"error": "document_held", "detail": f"{name} was not added: {why}."})
		pieces.append(dlp_engine.mask(normalized, findings) if any(f.action == "mask" for f in findings) else piece)
	if not pieces:
		raise HTTPException(status_code=422, detail={"error": "invalid_file", "detail": "The file is empty"})
	await db.execute(delete(AssistantChunk).where(AssistantChunk.assistant_id == assistant.id, AssistantChunk.document == name))
	kept = await db.scalar(select(func.count()).select_from(AssistantChunk).where(AssistantChunk.assistant_id == assistant.id))
	if kept + len(pieces) > MAX_CHUNKS:
		raise HTTPException(status_code=422, detail={"error": "too_many_documents", "detail": "This assistant holds as much as it can"})
	db.add_all(
		AssistantChunk(id=uuid.uuid4(), org_id=current_user.org_id, assistant_id=assistant.id, document=name, position=i, text=piece)
		for i, piece in enumerate(pieces)
	)
	return await _done(db, request, current_user, "assistant.document_added", assistant, {"document": name})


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
	snapshot = {"instructions": assistant.instructions, "model": assistant.model, "team_ids": assistant.team_ids}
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
	for name in ("instructions", "model", "team_ids"):
		setattr(assistant, name, old.snapshot[name])
	return await _publish(db, request, current_user, assistant, dict(old.snapshot), f"Back to version {old.version}", "assistant.rollback")


@router.get("/{assistant_id}/versions", response_model=list[VersionOut], dependencies=ADMIN)
async def versions(assistant_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[AssistantVersion]:
	assistant = await _found(db, current_user.org_id, assistant_id)
	rows = await db.scalars(select(AssistantVersion).where(AssistantVersion.assistant_id == assistant.id).order_by(AssistantVersion.version.desc()))
	return list(rows.all())


async def answer(
	db: AsyncSession, redis: Redis, org_id: uuid.UUID, user_id: uuid.UUID, assistant: Assistant, snapshot: dict, messages: list[dict],
) -> tuple[model_runner.RunOutcome, list[str]]:
	"""One turn through the gateway: the organization's policy, routing, budget and logs apply."""
	found = await service.passages(db, assistant.id, messages[-1]["content"])
	outcome = await model_runner.run_prompt(
		db=db, redis=redis, org_id=org_id, user_id=user_id, model=snapshot["model"], source="assistant",
		messages=[{"role": "system", "content": service.prompt(snapshot["instructions"], found)}, *messages],
		policy_config=await policy_store.load(org_id, db, redis), extra_metadata={"assistant_id": str(assistant.id)},
	)
	return outcome, list(dict.fromkeys(c.document for c in found))


@router.post("/{assistant_id}/chat", response_model=ChatOut)
async def chat(
	assistant_id: uuid.UUID, body: ChatIn, current_user: CurrentUser, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis),
) -> ChatOut:
	assistant = await _found(db, current_user.org_id, assistant_id)
	live = await _live(db, assistant)
	if live is None or assistant.status != "published":
		raise HTTPException(status_code=409, detail={"error": "not_published", "detail": "This assistant is not published."})
	if not _in_audience(await _my_teams(db, current_user.id), live.snapshot["team_ids"]):
		raise HTTPException(status_code=403, detail={"error": "not_for_you", "detail": "This assistant is for another team."})
	outcome, sources = await answer(
		db, redis, current_user.org_id, current_user.id, assistant, live.snapshot, [m.model_dump() for m in body.messages],
	)
	if outcome.error:
		raise HTTPException(status_code=446 if outcome.refused else 502, detail={"error": "no_answer", "detail": outcome.error})
	return ChatOut(answer=outcome.content, sources=sources)
