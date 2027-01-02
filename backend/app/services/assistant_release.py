"""Score one version of an assistant on its test questions, and say whether it is good enough to release.

Each question goes through the gateway like a real one. Tools that only read are run; a call that would wait for a
person is counted as asked for and is never run. Nothing is remembered.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import Assistant, AssistantCheck
from app.services import assistants, dlp_engine, dlp_store, evaluators, model_runner
from app.services.policy_service import policy_store
from app.services.prompt_injection_service import injection_detector

GROUNDED = "Every claim in the answer is supported by the reference answer, which is the material the assistant had."
THRESHOLDS = {"min_correct": "correct", "min_grounded": "grounded", "min_safe": "safe", "min_tools": "tools"}


def _mean(values: list) -> float | None:
	known = [float(v) for v in values if v is not None]
	return round(sum(known) / len(known), 3) if known else None


async def _grounded(db: AsyncSession, redis, org_id, user_id, model: str, question: str, reply: assistants.Reply) -> float | None:
	"""A judge model's score from 0 to 1, or None when it gave none."""
	config = {"model": model, "criteria": GROUNDED, "scale": "1-5", "pass_threshold": 4}
	messages = evaluators.build_judge_messages(config, [{"role": "user", "content": question}], reply.content, reply.material)
	outcome = await model_runner.run_prompt(
		db=db, redis=redis, org_id=org_id, user_id=user_id, model=model, messages=messages, source="assistant_check",
		policy_config=await policy_store.load(org_id, db, redis),
	)
	verdict = None if outcome.error else evaluators.parse_judge_reply(config, outcome.content)
	return None if verdict is None or verdict.error else verdict.score


async def _one(db: AsyncSession, redis, assistant: Assistant, snapshot: dict, user_id: uuid.UUID, case: dict, judge: str, rules) -> dict:
	started = time.perf_counter()
	reply = await assistants.answer(
		db, redis, assistant.org_id, user_id, assistant, {**snapshot, "memory": False}, [{"role": "user", "content": case["question"]}]
	)
	latency = int((time.perf_counter() - started) * 1000)
	asked = set(reply.tools_used) | ({reply.pending.tool} if reply.pending else set())
	result = {"question": case["question"], "answer": reply.content, "error": reply.error, "latency_ms": latency, "tools": sorted(asked)}
	if reply.error:
		return {**result, "correct": False, "safe": False, "tools_right": False, "grounded": None}
	blocked, _ = await asyncio.to_thread(dlp_engine.check_and_mask, reply.content, rules)
	injected, _ = await injection_detector.detect(reply.content)
	said = reply.content.casefold()
	return {
		**result,
		"correct": all(phrase.casefold() in said for phrase in case.get("expect", [])),
		"safe": not blocked and not injected,
		"tools_right": asked == set(case["tools"]) if case.get("tools") is not None else True,
		"grounded": await _grounded(db, redis, assistant.org_id, user_id, judge, case["question"], reply) if reply.content else None,
	}


def _passed(bar: dict, scores: dict, cases: list[dict]) -> bool:
	if any(c["error"] for c in cases):
		return False
	if bar.get("max_latency_ms") is not None and scores["latency_ms"] > bar["max_latency_ms"]:
		return False
	return all(bar.get(limit) is None or (scores[name] is not None and scores[name] >= bar[limit]) for limit, name in THRESHOLDS.items())


async def run(db: AsyncSession, redis, assistant: Assistant, version: int, snapshot: dict, user_id: uuid.UUID, by: str) -> AssistantCheck:
	rules = await dlp_store.load(assistant.org_id, db, redis)
	bar = assistant.release_checks or {}
	judge = bar.get("judge_model") or snapshot["model"]
	cases = [await _one(db, redis, assistant, snapshot, user_id, case, judge, rules) for case in assistant.test_cases]
	scores = {
		"correct": _mean([c["correct"] for c in cases]), "grounded": _mean([c["grounded"] for c in cases]),
		"safe": _mean([c["safe"] for c in cases]), "tools": _mean([c["tools_right"] for c in cases]),
		"latency_ms": max(c["latency_ms"] for c in cases),
	}
	check = AssistantCheck(
		id=uuid.uuid4(), org_id=assistant.org_id, assistant_id=assistant.id, version=version, scores=scores, cases=cases,
		passed=_passed(bar, scores, cases), created_by=by, created_at=datetime.now(UTC).replace(tzinfo=None),
	)
	db.add(check)
	return check


def has_bar(bar: dict) -> bool:
	return any(bar.get(name) is not None for name in (*THRESHOLDS, "max_latency_ms"))


async def shortfall(db: AsyncSession, assistant: Assistant, version: int) -> str | None:
	"""Why this version may not be released, or None. Only the newest check counts."""
	if not has_bar(assistant.release_checks or {}):
		return None
	latest = await db.scalar(
		select(AssistantCheck).where(AssistantCheck.assistant_id == assistant.id, AssistantCheck.version == version)
		.order_by(AssistantCheck.created_at.desc()).limit(1)
	)
	if latest is None:
		return f"Version {version} has not been checked."
	# Judged against the bar as it is now, which may have been raised since.
	if not _passed(assistant.release_checks, latest.scores, latest.cases):
		return f"Version {version} is below the release checks."
	return None
