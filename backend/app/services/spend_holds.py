"""Money budgets that see requests still in flight.

A call's cost is known only after the provider answers, so admission holds an *estimate* against each budget the request counts
toward. The hold and the spend it is checked against are read and written in one MULTI, so concurrent requests see each other.
When the cost is known, ``settle`` adds it to the spend counters and drops the hold in one MULTI: there is no moment when neither
counts. A call that fails is ``release``d. Holds expire on their own, so a killed process cannot block a budget for good.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import litellm

from app.config import settings

logger = logging.getLogger(__name__)

_MICROS = Decimal("1000000")
_DAILY_TTL_SECONDS = 48 * 3600
MONTHLY_TTL_SECONDS = 60 * 24 * 3600


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int, units: int = 1) -> Decimal:
	"""What to hold for a call that has not run. A model that cannot be priced by token is held at the flat fee per unit."""
	try:
		prompt_cost, completion_cost = litellm.cost_per_token(model=model, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
		if prompt_cost + completion_cost > 0:
			return Decimal(str(prompt_cost + completion_cost))
	except Exception as exc:  # noqa: BLE001  (LiteLLM raises plain exceptions for a model it does not know)
		logger.debug("No per-token price for %s, holding the flat fee: %s", model, exc)
	return Decimal(str(settings.UNPRICED_CALL_COST_USD)) * units


@dataclass(frozen=True)
class Budget:
	"""One cap a request counts toward."""

	limit_type: str
	spent_key: str
	hold_key: str
	limit_usd: Decimal


@dataclass(frozen=True)
class Exhausted:
	budget: Budget
	only_held: bool  # the money is not spent yet: it is held by requests still in progress


def org_month_key(org_id: Any, now: datetime | None = None) -> str:
	"""What the company has spent this month."""
	return f"rl:usd:org-month:{org_id}:{(now or datetime.now(UTC)).strftime('%Y-%m')}"


def user_month_key(user_id: Any, now: datetime | None = None) -> str:
	"""What one person has spent this month."""
	return f"rl:usd:user-month:{user_id}:{(now or datetime.now(UTC)).strftime('%Y-%m')}"


def _spend_keys(org_id: Any, user_id: Any, team_id: Any) -> list[tuple[str, int]]:
	now = datetime.now(UTC)
	day = now.strftime("%Y-%m-%d")
	keys = [(f"rl:usd:{org_id}:{day}", _DAILY_TTL_SECONDS), (f"rl:usd:user:{user_id}:{day}", _DAILY_TTL_SECONDS)]
	keys.append((org_month_key(org_id, now), MONTHLY_TTL_SECONDS))
	keys.append((user_month_key(user_id, now), MONTHLY_TTL_SECONDS))
	if team_id is not None:
		keys.append((f"rl:usd:team:{team_id}:{now.strftime('%Y-%m')}", MONTHLY_TTL_SECONDS))
	return keys


async def record_spend(
	redis: Any, org_id: Any, user_id: Any, team_id: Any, cost_usd: Decimal, drop: Sequence[tuple[str, str]] = (),
) -> Decimal:
	"""Add a cost to the org, user and team counters and drop ``drop`` (hold key, member) atomically. Returns the org's spend today."""
	keys = _spend_keys(org_id, user_id, team_id)
	pipe = redis.pipeline(transaction=True)
	for key, ttl in keys:
		pipe.incrbyfloat(key, float(cost_usd))
		pipe.expire(key, ttl)
	for hold_key, member in drop:
		pipe.zrem(hold_key, member)
	results = await pipe.execute()
	return Decimal(str(results[0] or "0"))


class SpendHold:
	"""One request's claim on its budgets, from admission until its cost is recorded (or it fails)."""

	def __init__(self, redis: Any, org_id: Any, user_id: Any, team_id: Any, estimated_usd: Decimal) -> None:
		self._redis = redis
		self._org_id, self._user_id, self._team_id = org_id, user_id, team_id
		micros = max(int(estimated_usd * _MICROS), 1)
		self._member = f"{micros}:{uuid.uuid4().hex}"
		self._held: list[str] = []
		self._done: asyncio.Task[bool] | None = None
		self._spends = False  # whether that one write records spend (settle) or only gives the hold back (release)

	async def acquire(self, budgets: Sequence[Budget]) -> Exhausted | None:
		"""Hold the estimate, or say which budget is already used up by what is spent plus what others hold.

		The request's own estimate is not counted against it: a budget with anything left admits one more call.
		"""
		now = time.time()
		ttl = settings.BUDGET_HOLD_TTL_SECONDS
		pipe = self._redis.pipeline(transaction=True)
		for budget in budgets:
			pipe.zremrangebyscore(budget.hold_key, 0, now)
			pipe.zrange(budget.hold_key, 0, -1)
			pipe.get(budget.spent_key)
			pipe.zadd(budget.hold_key, {self._member: now + ttl})
			pipe.expire(budget.hold_key, ttl)
		results = await pipe.execute()
		self._held = [budget.hold_key for budget in budgets]
		for index, budget in enumerate(budgets):
			_, members, spent_raw, _, _ = results[index * 5:index * 5 + 5]
			spent = Decimal(str(spent_raw or "0"))
			held = sum((int(str(m.decode() if isinstance(m, bytes) else m).split(":", 1)[0]) for m in members), 0) / _MICROS
			if spent + held >= budget.limit_usd:
				await self.release()
				return Exhausted(budget=budget, only_held=spent < budget.limit_usd)
		return None

	async def settle(self, cost_usd: Decimal) -> bool:
		"""Record the real cost in place of the estimate. Safe to call again: only the first call writes.

		False means the spend was not written (the write failed, or the hold was already released), so the caller still has to record it.
		"""
		return await self._finish(cost_usd) and self._spends

	async def release(self) -> None:
		"""Give the estimate back without spending anything. Does nothing after ``settle``."""
		await self._finish(None)

	async def _finish(self, cost_usd: Decimal | None) -> bool:
		if self._done is None:
			self._spends = cost_usd is not None
			self._done = asyncio.ensure_future(self._write(cost_usd))
		return await asyncio.shield(self._done)  # a caller that is cancelled must not take the write with it

	async def _write(self, cost_usd: Decimal | None) -> bool:
		drop = [(key, self._member) for key in self._held]
		try:
			if cost_usd is None:
				for key, member in drop:
					await self._redis.zrem(key, member)
			else:
				await record_spend(self._redis, self._org_id, self._user_id, self._team_id, cost_usd, drop=drop)
			return True
		except Exception:
			# The provider may already have answered: failing the request now would lose a paid answer. The hold expires by itself.
			logger.exception("could not %s a budget hold", "settle" if cost_usd is not None else "release")
			return False
