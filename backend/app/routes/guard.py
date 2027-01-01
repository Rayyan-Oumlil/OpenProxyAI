"""The check a customer's own retrieval pipeline calls before it puts documents in a prompt.

No chunk text is stored, only which chunk was kept out and why. A chunk comes back only if the caller's team may read it, it carries no instruction aimed at the model,
and the organization's data protection rules let it through (masked where they say mask).
"""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import ProxyAuth, get_db, get_redis
from app.models.dlp import GuardEvent
from app.services import dlp_engine, dlp_store
from app.services.prompt_injection_service import injection_detector

router = APIRouter(prefix="/v1/guard", tags=["Guard"])

PER_MINUTE = 600
WINDOW = 2000  # the injection model reads this much at a time


class Chunk(BaseModel):
	model_config = ConfigDict(extra="forbid")

	id: str = Field(min_length=1, max_length=200)
	text: str = Field(min_length=1, max_length=20_000)
	teams: list[uuid.UUID] | None = None  # who may read it; everyone when left out


class ChunksIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	chunks: list[Chunk] = Field(min_length=1, max_length=100)


class Clean(BaseModel):
	id: str
	text: str


class Removed(BaseModel):
	id: str
	reason: str  # not_for_this_reader | hidden_instruction | protected_content


class ChunksOut(BaseModel):
	chunks: list[Clean]
	removed: list[Removed]


async def _carries_instructions(text: str) -> bool:
	for start in range(0, len(text), WINDOW):
		found, _ = await injection_detector.detect(text[start : start + WINDOW])
		if found:
			return True
	return False


@router.post("/chunks", response_model=ChunksOut)
async def guard_chunks(body: ChunksIn, auth: ProxyAuth, db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> ChunksOut:
	user, key = auth
	bucket = f"guard:{key.id}"
	used = await redis.incr(bucket)
	if used == 1:
		await redis.expire(bucket, 60)
	if used > PER_MINUTE:
		raise HTTPException(status_code=429, detail="Too many guard calls")
	rules = await dlp_store.load(user.org_id, db, redis)
	clean, removed = [], []
	for chunk in body.chunks:
		if chunk.teams is not None and key.team_id not in chunk.teams:
			removed.append(Removed(id=chunk.id, reason="not_for_this_reader"))
			continue
		if await _carries_instructions(chunk.text):
			removed.append(Removed(id=chunk.id, reason="hidden_instruction"))
			continue
		normalized, findings = await asyncio.to_thread(dlp_engine.scan, chunk.text, rules, "prompts")
		if dlp_engine.strongest(findings) == "block":
			removed.append(Removed(id=chunk.id, reason="protected_content"))
			continue
		masked = any(f.action == "mask" for f in findings)
		clean.append(Clean(id=chunk.id, text=dlp_engine.mask(normalized, findings) if masked else chunk.text))
	if removed:
		db.add_all(GuardEvent(id=uuid.uuid4(), org_id=user.org_id, api_key_id=key.id, chunk_id=r.id, reason=r.reason) for r in removed)
		await db.commit()
	return ChunksOut(chunks=clean, removed=removed)
