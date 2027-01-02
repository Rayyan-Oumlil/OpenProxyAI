"""Find out why an answer went wrong: everything recorded about one request, in the order it happened."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, get_db
from app.models.dlp import DlpIncident
from app.models.request_log import RequestLog
from app.models.request_payload import RequestPayload
from app.models.request_score import RequestScore

router = APIRouter(prefix="/api/v1/investigate", tags=["Assurance"])


class Step(BaseModel):
	stage: str
	found: str


class Score(BaseModel):
	name: str
	value: float
	source: str


class Investigation(BaseModel):
	request_id: uuid.UUID
	messages: list[dict] | None  # only when the organization captured this request
	answer: str | None
	steps: list[Step]
	scores: list[Score]
	causes: list[str]


def _checks(metadata: dict, incidents: list[DlpIncident]) -> str:
	parts = []
	data_class = (metadata.get("data_class") or {}).get("class")
	if data_class:
		parts.append(f"data class {data_class}")
	parts += [f"{i.rule_name} ({i.action_taken})" for i in incidents]
	return ", ".join(parts) or "nothing was caught"


def _memory_steps(memory: dict) -> list[Step]:
	def entries(count: int) -> str:
		return f"{count} {'entry' if count == 1 else 'entries'}"

	steps = []
	if memory["read"]:
		steps.append(Step(stage="Memory read", found=f"{entries(memory['read'])} this person asked {memory['assistant']} to keep"))
	if memory["saved"]:
		steps.append(Step(stage="Memory written", found=f"{entries(memory['saved'])} saved to what {memory['assistant']} keeps about this person"))
	return steps


def _causes(log: RequestLog, scores: list[RequestScore], incidents: list[DlpIncident], captured: bool) -> list[str]:
	"""Only what the records show. Anything else is for the person reading to judge."""
	causes = []
	if log.status_code >= 400:
		causes.append(f"The request ended with status {log.status_code}: {log.error_message or 'no message'}")
	if any(i.action_taken == "mask" for i in incidents):
		causes.append("Part of the text was masked before the model read it.")
	causes += [f"It was scored {float(s.value):g} on {s.score_name}." for s in scores if float(s.value) <= 0]
	if not captured:
		causes.append("The prompt and answer were not captured, so they cannot be read back.")
	return causes


@router.get("/{request_id}", response_model=Investigation)
async def investigate(request_id: uuid.UUID, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Investigation:
	if current_user.role != "admin":
		raise HTTPException(status_code=403, detail="Admin required")
	org = current_user.org_id
	log = await db.scalar(
		select(RequestLog).where(RequestLog.org_id == org, RequestLog.request_id == request_id).order_by(RequestLog.created_at.desc()).limit(1)
	)
	if log is None:
		raise HTTPException(status_code=404, detail="Request not found")
	payload = await db.scalar(select(RequestPayload).where(RequestPayload.org_id == org, RequestPayload.request_id == request_id))
	incidents = list(await db.scalars(select(DlpIncident).where(DlpIncident.org_id == org, DlpIncident.request_id == request_id)))
	scores = list(await db.scalars(select(RequestScore).where(RequestScore.org_id == org, RequestScore.request_id == request_id)))
	metadata = log.request_metadata or {}
	routing = metadata.get("routing") or {}
	took = f"{log.latency_ms} ms" if log.latency_ms is not None else "unknown time"
	steps = [
		Step(stage="Request", found=f"{log.created_at:%Y-%m-%d %H:%M} to {log.model}"),
		Step(stage="Checks before the model", found=_checks(metadata, incidents)),
		Step(stage="Routing", found=str(routing.get("reason") or "the model that was asked for")),
		Step(stage="Model", found=f"status {log.status_code}, {log.prompt_tokens} in, {log.completion_tokens} out, {took}, ${log.cost_usd}"),
	]
	if memory := metadata.get("memory"):
		steps[1:1] = _memory_steps(memory)
	return Investigation(
		request_id=request_id,
		messages=payload.messages if payload else None,
		answer=payload.output if payload else None,
		steps=steps,
		scores=[Score(name=s.score_name, value=float(s.value), source=s.source) for s in scores],
		causes=_causes(log, scores, incidents, payload is not None),
	)
