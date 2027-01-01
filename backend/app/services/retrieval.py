"""Finding the passages a reader may see that answer a question, and giving new passages their vectors.

Two searches, merged by reciprocal rank: Postgres full text on the question's words, and, when embeddings are on, the
passages nearest the question in meaning. A passage with ``team_ids`` is only ever looked at for a member of one of them:
the filter is part of both queries, so a restricted passage is never fetched and then dropped.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Iterable

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.models.assistant import AssistantChunk
from app.models.job import Job
from app.services import embeddings, jobs

logger = logging.getLogger(__name__)

PASSAGES = 4
CANDIDATES = 20  # taken from each search before they are merged
RANK_CONSTANT = 60  # the usual constant of reciprocal rank fusion
MAX_QUERY_WORDS = 40
MIN_WORD = 4  # shorter words are mostly grammar, and would match everything
EMBED_PER_RUN = 100  # passages one job run gives vectors to
EMBED_JOB = "knowledge.embed"


def _readable_by(teams: set[str]) -> ColumnElement[bool]:
	open_to_all = func.jsonb_array_length(AssistantChunk.team_ids) == 0
	return or_(open_to_all, AssistantChunk.team_ids.has_any(array(sorted(teams)))) if teams else open_to_all


async def _by_words(db: AsyncSession, scope: list, question: str) -> list[AssistantChunk]:
	words = list(dict.fromkeys(w for w in re.findall(r"\w+", question.lower()) if len(w) >= MIN_WORD))[:MAX_QUERY_WORDS]
	if not words:
		return []
	query = func.to_tsquery("simple", " | ".join(words))
	vector = func.to_tsvector("simple", AssistantChunk.text)
	rows = await db.scalars(
		select(AssistantChunk)
		.where(*scope, vector.op("@@")(query))
		.order_by(func.ts_rank(vector, query).desc(), AssistantChunk.document, AssistantChunk.position)
		.limit(CANDIDATES)
	)
	return list(rows.all())


async def _by_meaning(db: AsyncSession, scope: list, question: str) -> list[AssistantChunk]:
	if not embeddings.enabled() or not question.strip():
		return []
	try:
		[asked] = await asyncio.to_thread(embeddings.embed, [question], query=True)
	except embeddings.Unavailable:
		# The answer is still drawn from the documents, by words alone. Nothing is let through that words would not.
		logger.exception("search by meaning is not available; searching by words only")
		return []
	distance = AssistantChunk.embedding.cosine_distance(asked)
	rows = await db.scalars(
		select(AssistantChunk)
		.where(*scope, AssistantChunk.embedding_model == embeddings.model_id(), distance <= 1 - embeddings.preset().search_floor)
		.order_by(distance)
		.limit(CANDIDATES)
	)
	return list(rows.all())


def merge(*rankings: Iterable[AssistantChunk]) -> list[AssistantChunk]:
	"""Reciprocal rank fusion: what both searches put high comes first."""
	scores: dict[uuid.UUID, float] = {}
	rows: dict[uuid.UUID, AssistantChunk] = {}
	for ranking in rankings:
		for rank, row in enumerate(ranking):
			rows[row.id] = row
			scores[row.id] = scores.get(row.id, 0.0) + 1 / (RANK_CONSTANT + rank + 1)
	return sorted(rows.values(), key=lambda r: (-scores[r.id], r.document, r.position))


async def passages(db: AsyncSession, within: ColumnElement[bool], question: str, teams: set[str]) -> list[AssistantChunk]:
	"""``within`` says which passages belong to what is being asked; ``teams`` are the reader's."""
	scope = [within, _readable_by(teams)]
	return merge(await _by_words(db, scope, question), await _by_meaning(db, scope, question))[:PASSAGES]


def _without_vector(org_id: uuid.UUID) -> list:
	return [AssistantChunk.org_id == org_id, AssistantChunk.embedding_model.is_distinct_from(embeddings.model_id())]


async def enqueue_embedding(db: AsyncSession, org_id: uuid.UUID) -> None:
	"""Ask for vectors, unless a run that has not started yet will already pick the new passages up."""
	if not embeddings.enabled():
		return
	waiting = await db.scalar(select(Job.id).where(Job.org_id == org_id, Job.kind == EMBED_JOB, Job.status == "queued").limit(1))
	if waiting is None:
		await jobs.enqueue(db, org_id=org_id, kind=EMBED_JOB, payload={})


@jobs.handler(EMBED_JOB)
async def embed_pending(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	if not embeddings.enabled():
		return
	rows = list((await db.scalars(select(AssistantChunk).where(*_without_vector(org_id)).limit(EMBED_PER_RUN))).all())
	if not rows:
		return
	made = await asyncio.to_thread(embeddings.embed, [row.text for row in rows])
	for row, vector in zip(rows, made, strict=True):
		row.embedding, row.embedding_model = vector, embeddings.model_id()
	await db.flush()
	if len(rows) == EMBED_PER_RUN:
		await jobs.enqueue(db, org_id=org_id, kind=EMBED_JOB, payload={})
