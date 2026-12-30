"""Budget holds: what admission sees while requests are in flight, and what settling and releasing write."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.config import settings
from app.services.rate_limiter import rate_limiter_service
from app.services.spend_holds import SpendHold


def _hold(redis, estimate: str, user: str = "u1", team: str | None = None) -> SpendHold:
	return SpendHold(redis, "o1", user, team, Decimal(estimate))


async def _check(redis, hold=None, *, user_budget: str | None = None, team: str | None = None, team_budget: str | None = None):
	return await rate_limiter_service.check_limits(
		redis=redis, org_id="o1", user_id="u1", request_tokens_estimate=1, max_rpm=1000, max_tpm=1_000_000,
		max_daily_budget_usd=Decimal("10"), user_daily_budget_usd=Decimal(user_budget) if user_budget else None,
		team_id=team, team_budget_monthly_usd=Decimal(team_budget) if team_budget else None, hold=hold,
	)


def _today() -> str:
	return datetime.now(UTC).strftime("%Y-%m-%d")


async def test_concurrent_requests_cannot_all_pass_on_the_same_remaining_money(fake_redis):
	holds = [_hold(fake_redis, "4") for _ in range(6)]

	results = await asyncio.gather(*(_check(fake_redis, hold) for hold in holds))

	# $10: admitted while less than $10 is held by others (0, 4, 8), refused from 12.
	assert [ok for ok, *_ in results].count(True) == 3


async def test_a_refusal_for_held_money_says_to_retry_shortly(fake_redis):
	assert (await _check(fake_redis, _hold(fake_redis, "20")))[0]

	ok, headers, limit_type, detail, retry_after = await _check(fake_redis, _hold(fake_redis, "1"))

	assert (ok, limit_type, retry_after) == (False, "budget_daily_usd", 1)
	assert "in progress" in detail
	assert headers["Retry-After"] == "1"


async def test_a_refused_request_holds_nothing(fake_redis):
	first = _hold(fake_redis, "20")
	assert (await _check(fake_redis, first))[0]
	assert not (await _check(fake_redis, _hold(fake_redis, "20")))[0]

	await first.release()

	assert (await _check(fake_redis, _hold(fake_redis, "1")))[0]


async def test_settle_replaces_the_estimate_with_the_real_cost_once(fake_redis):
	hold = _hold(fake_redis, "20", team="t1")
	assert (await _check(fake_redis, hold, team="t1", team_budget="100"))[0]

	assert await hold.settle(Decimal("0.5"))
	assert await hold.settle(Decimal("0.5"))
	await hold.release()

	month = datetime.now(UTC).strftime("%Y-%m")
	for key in (f"rl:usd:o1:{_today()}", f"rl:usd:user:u1:{_today()}", f"rl:usd:team:t1:{month}"):
		assert Decimal(await fake_redis.get(key)) == Decimal("0.5")
	assert (await _check(fake_redis, _hold(fake_redis, "1")))[0]


async def test_settle_after_release_leaves_the_cost_to_the_caller(fake_redis):
	hold = _hold(fake_redis, "1")
	assert (await _check(fake_redis, hold))[0]
	await hold.release()

	assert not await hold.settle(Decimal("0.5"))


@pytest.mark.parametrize(("budgets", "limit_type"), [
	({"user_budget": "1"}, "user_budget_daily_usd"),
	({"team": "t1", "team_budget": "1"}, "team_budget_monthly_usd"),
])
async def test_user_and_team_budgets_count_what_is_held(fake_redis, budgets, limit_type):
	hold = _hold(fake_redis, "2", team=budgets.get("team"))
	assert (await _check(fake_redis, hold, **budgets))[0]

	ok, _, refused_for, _, _ = await _check(fake_redis, _hold(fake_redis, "2", team=budgets.get("team")), **budgets)

	assert (ok, refused_for) == (False, limit_type)


async def test_a_check_without_a_hold_sees_others_and_leaves_nothing(fake_redis):
	assert (await _check(fake_redis))[0]
	assert (await _check(fake_redis, _hold(fake_redis, "20")))[0]

	assert not (await _check(fake_redis))[0]


async def test_a_hold_nobody_settles_expires(fake_redis, monkeypatch):
	monkeypatch.setattr(settings, "BUDGET_HOLD_TTL_SECONDS", 0)
	assert (await _check(fake_redis, _hold(fake_redis, "20")))[0]

	assert (await _check(fake_redis, _hold(fake_redis, "1")))[0]


async def test_a_cancelled_caller_does_not_cancel_the_write(fake_redis, monkeypatch):
	hold = _hold(fake_redis, "1")
	assert (await _check(fake_redis, hold))[0]
	started, finish = asyncio.Event(), asyncio.Event()
	write = hold._write

	async def slow_write(cost):
		started.set()
		await finish.wait()
		return await write(cost)

	monkeypatch.setattr(hold, "_write", slow_write)
	caller = asyncio.create_task(hold.settle(Decimal("0.5")))
	await started.wait()
	caller.cancel()
	finish.set()

	assert await hold.settle(Decimal("0.5"))
	assert Decimal(await fake_redis.get(f"rl:usd:o1:{_today()}")) == Decimal("0.5")
