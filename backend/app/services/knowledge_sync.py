"""Bringing a source's documents in: read what changed, clean it, check it, and keep it in passages.

A sync is a durable job that takes ``PER_RUN`` changed documents at a time and asks for the next run itself. Running a
part twice does no harm. A document the rules block, or carrying instructions aimed at the model, is held: listed with
the reason and never used. A document nearly identical to another of the same source, for the same readers, is listed as
its duplicate and not indexed twice.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import AssistantChunk
from app.models.dlp import DlpRule
from app.models.job import Job
from app.models.knowledge_source import KnowledgeSource, SourceDocument
from app.services import assistants, connectors, corpus, crypto_service, dlp_engine, dlp_store, jobs, retrieval, text_extraction
from app.services.prompt_injection_service import injection_detector

logger = logging.getLogger(__name__)

SYNC_JOB = "knowledge.sync"
PER_RUN = 25
MAX_PASSAGES = 20_000  # per source


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


def secret_of(source: KnowledgeSource) -> dict:
	return json.loads(crypto_service.decrypt(source.secret_encrypted)) if source.secret_encrypted else {}


async def pending(db: AsyncSession, source: KnowledgeSource, states: tuple[str, ...] = ("queued", "running")) -> bool:
	"""Whether a run for this source is waiting or going."""
	found = await db.scalar(
		select(Job.id).where(
			Job.org_id == source.org_id, Job.kind == SYNC_JOB, Job.status.in_(states),
			Job.payload["source_id"].astext == str(source.id),
		).limit(1)
	)
	return found is not None


async def request_sync(db: AsyncSession, source: KnowledgeSource, *, full: bool = False, changed: bool = False) -> bool:
	"""Queue a sync unless one is already under way. ``full`` reads and checks every document again. ``changed``: the
	source was just edited, so a run that is already going is not enough; only one still waiting will see the edit."""
	if await pending(db, source, ("queued",) if changed else ("queued", "running")):
		return False
	source.status, source.error = "syncing", None
	await jobs.enqueue(db, org_id=source.org_id, kind=SYNC_JOB, payload={"source_id": str(source.id), "after": "", "full": full})
	return True


async def _reread_duplicates(db: AsyncSession, originals: list[uuid.UUID]) -> None:
	"""A document that stood for others is changing or going: the others are read again."""
	if originals:
		await db.execute(update(SourceDocument).where(SourceDocument.duplicate_of.in_(originals)).values(revision=None, digest=None))


async def _drop_passages(db: AsyncSession, document: SourceDocument) -> None:
	await db.execute(delete(AssistantChunk).where(AssistantChunk.source_document_id == document.id))


async def _original(db: AsyncSession, document: SourceDocument, readers: list[str], sketch: list[str]) -> SourceDocument | None:
	"""An indexed document of the same source, for the same readers, that this one nearly repeats."""
	source_readers = await db.scalar(select(KnowledgeSource.team_ids).where(KnowledgeSource.id == document.source_id))
	rows = await db.execute(
		select(SourceDocument.id, SourceDocument.digest, SourceDocument.sketch, SourceDocument.team_ids)
		.where(SourceDocument.source_id == document.source_id, SourceDocument.status == "indexed", SourceDocument.id != document.id)
		.order_by(SourceDocument.external_id)
	)
	for other_id, digest, other, own_readers in rows.all():
		effective = source_readers if own_readers is None else own_readers
		if sorted(effective) == sorted(readers) and (digest == document.digest or corpus.similarity(sketch, other) >= corpus.NEAR_DUPLICATE):
			return await db.get(SourceDocument, other_id)
	return None


async def _ingest(
	db: AsyncSession, source: KnowledgeSource, connector: connectors.Connector, entry: connectors.Entry,
	document: SourceDocument | None, rules: list[dlp_engine.Rule], full: bool, room: int,
) -> int:
	"""Read one item and keep what can be kept. Returns how many passages it added."""
	if document is None:
		document = SourceDocument(
			id=uuid.uuid4(), org_id=source.org_id, source_id=source.id, external_id=entry.id, name=entry.name[-200:], status="failed",
		)
		db.add(document)
	document.synced_at = _now()
	try:
		data = entry.data if entry.data is not None else await connector.fetch(entry)
		name = f"file{entry.format}" if entry.format else entry.name
		content = await asyncio.to_thread(lambda: corpus.clean(text_extraction.extract(name, data)))
		if not content:
			raise text_extraction.Unreadable("No text was found in the file.")
	except connectors.ConnectorError as exc:
		# It could not be fetched this time: what was read before is kept, and it is tried again at the next sync.
		document.reason, document.revision = str(exc)[:300], None
		await db.flush()
		return 0
	except text_extraction.Unreadable as exc:
		await _reread_duplicates(db, [document.id])
		await _drop_passages(db, document)
		document.status, document.reason, document.revision, document.digest = "failed", str(exc)[:300], entry.revision, None
		await db.flush()
		return 0

	digest = hashlib.sha256(content.encode()).hexdigest()
	if digest == document.digest and document.status == "indexed" and not full:
		document.revision, document.reason = entry.revision, ""
		await db.flush()
		return 0
	await _reread_duplicates(db, [document.id])
	await _drop_passages(db, document)
	risk, types = await asyncio.to_thread(corpus.classify, content, rules)
	sketch = await asyncio.to_thread(corpus.sketch, content)
	document.revision, document.digest, document.chars = entry.revision, digest, len(content)
	document.risk, document.sensitive_types, document.sketch, document.duplicate_of, document.reason = risk, types, sketch, None, ""

	pieces, held = [], ""
	for piece in assistants.split(content):
		blocked, kept_text = await asyncio.to_thread(dlp_engine.check_and_mask, piece, rules)
		injected, _ = await injection_detector.detect(piece)
		if injected or blocked:
			held = "It carries instructions aimed at the model." if injected else "A data protection rule blocks it."
			break
		pieces.append(kept_text)

	readers = source.team_ids if document.team_ids is None else document.team_ids
	original = None if held else await _original(db, document, readers, sketch)
	if held:
		document.status, document.reason = "held", held
	elif original is not None:
		document.status, document.duplicate_of, document.reason = "duplicate", original.id, f"Nearly the same as {original.name}."[:300]
	elif len(pieces) > room:
		document.status, document.reason, document.revision = "failed", "This source holds as much as it can.", None
	else:
		document.status = "indexed"
	await db.flush()
	if document.status != "indexed":
		return 0
	db.add_all(
		AssistantChunk(
			id=uuid.uuid4(), org_id=source.org_id, source_document_id=document.id, document=document.name, position=i,
			text=piece, team_ids=readers,
		)
		for i, piece in enumerate(pieces)
	)
	await db.flush()
	return len(pieces)


@jobs.handler(SYNC_JOB)
async def sync(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	source = await db.scalar(select(KnowledgeSource).where(KnowledgeSource.id == uuid.UUID(payload["source_id"]), KnowledgeSource.org_id == org_id))
	if source is None:
		return
	after, full = payload.get("after", ""), bool(payload.get("full"))
	try:
		connector = connectors.build(source.kind, org_id, source.config, secret_of(source))
		entries = sorted(await connector.list(), key=lambda e: e.id)
	except connectors.ConnectorError as exc:
		source.status, source.error = "failed", str(exc)[:500]
		return
	known = {d.external_id: d for d in await db.scalars(select(SourceDocument).where(SourceDocument.source_id == source.id))}
	if not after:
		gone = [d for external_id, d in known.items() if external_id not in {e.id for e in entries}]
		await _reread_duplicates(db, [d.id for d in gone])
		for document in gone:
			await db.delete(document)
			del known[document.external_id]
		await db.flush()
		for document in known.values():
			await db.refresh(document)
	changed = [
		e for e in entries
		if e.id > after and (full or e.id not in known or e.revision is None or known[e.id].revision != e.revision)
	]
	rules = await _rules(db, org_id)
	room = MAX_PASSAGES - await _passages(db, source.id)
	for entry in changed[:PER_RUN]:
		room -= await _ingest(db, source, connector, entry, known.get(entry.id), rules, full, room)
	await retrieval.enqueue_embedding(db, org_id)
	if len(changed) > PER_RUN:
		await jobs.enqueue(db, org_id=org_id, kind=SYNC_JOB, payload={**payload, "after": changed[PER_RUN - 1].id})
		return
	source.status, source.error, source.synced_at = "ok", None, _now()


async def _rules(db: AsyncSession, org_id: uuid.UUID) -> list[dlp_engine.Rule]:
	rows = await db.scalars(select(DlpRule).where(DlpRule.org_id == org_id, DlpRule.enabled.is_(True)).order_by(DlpRule.created_at))
	return [await dlp_store.with_passages(org_id, db, dlp_store.as_rule(row)) for row in rows.all()]


async def _passages(db: AsyncSession, source_id: uuid.UUID) -> int:
	return await db.scalar(
		select(func.count()).select_from(AssistantChunk)
		.join(SourceDocument, SourceDocument.id == AssistantChunk.source_document_id)
		.where(SourceDocument.source_id == source_id)
	)


async def apply_readers(db: AsyncSession, source: KnowledgeSource) -> None:
	"""Put each document's readers on its passages. Duplicates are read again: they may no longer share readers."""
	for document_id, own in (await db.execute(
		select(SourceDocument.id, SourceDocument.team_ids).where(SourceDocument.source_id == source.id)
	)).all():
		await db.execute(
			update(AssistantChunk).where(AssistantChunk.source_document_id == document_id)
			.values(team_ids=source.team_ids if own is None else own)
		)
	originals = list((await db.scalars(select(SourceDocument.id).where(SourceDocument.source_id == source.id))).all())
	duplicates = await db.scalar(select(SourceDocument.id).where(SourceDocument.source_id == source.id, SourceDocument.status == "duplicate").limit(1))
	if duplicates is not None:
		await _reread_duplicates(db, originals)
		await request_sync(db, source, changed=True)
