"""The company's monthly budget: what admission refuses, what counts toward it, and catching its counter up with the request log."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services import model_runner, org_budget
from app.services.policy_service import PolicyConfig
from app.services.rate_limiter import rate_limiter_service
from app.services.spend_holds import SpendHold, org_month_key, record_spend


class Ledger:
	"""A database that answers the two questions asked of it: the company's budget, and what its request log adds up to this month."""

	def __init__(self, budget: str | None, logged: str = "0") -> None:
		self.budget, self.logged, self.sums = None if budget is None else Decimal(budget), Decimal(logged), 0

	async def scalar(self, statement):
		if "request_logs" in str(statement):
			self.sums += 1
			return self.logged
		return self.budget


async def _check(redis, hold=None, budget: str | None = "5"):
	return await rate_limiter_service.check_limits(
		redis=redis, org_id="o1", user_id="u1", request_tokens_estimate=1, max_rpm=1000, max_tpm=1_000_000,
		max_daily_budget_usd=Decimal("1000"), org_budget_monthly_usd=None if budget is None else Decimal(budget), hold=hold,
	)


async def test_a_request_is_refused_once_the_month_has_spent_the_company_budget(fake_redis):
	await record_spend(fake_redis, "o1", "someone-else", None, Decimal("5"))

	ok, headers, limit_type, detail, retry_after = await _check(fake_redis)

	assert (ok, limit_type) == (False, "org_budget_monthly_usd")
	assert detail == "Company monthly budget reached. Resets at start of next month."
	this_month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
	next_month = (this_month + timedelta(days=32)).replace(day=1)
	assert headers["X-RateLimit-Reset"] == str(int(next_month.timestamp()))
	assert retry_after >= 1


@pytest.mark.parametrize(("budget", "admitted"), [("5.01", True), ("5", False), ("0", False), (None, True)])
async def test_zero_blocks_everything_and_no_budget_means_no_cap(fake_redis, budget, admitted):
	await record_spend(fake_redis, "o1", "u2", None, Decimal("5"))

	assert (await _check(fake_redis, budget=budget))[0] is admitted


async def test_requests_in_flight_count_toward_the_company_budget(fake_redis):
	assert (await _check(fake_redis, SpendHold(fake_redis, "o1", "u1", None, Decimal("5"))))[0]

	ok, _, limit_type, detail, retry_after = await _check(fake_redis, SpendHold(fake_redis, "o1", "u2", None, Decimal("1")))

	assert (ok, limit_type, retry_after) == (False, "org_budget_monthly_usd", 1)
	assert "in progress" in detail


async def test_without_a_company_budget_the_request_log_is_not_read(fake_redis):
	db = Ledger(None, logged="9")

	assert await org_budget.monthly_budget(db, fake_redis, uuid.uuid4()) is None
	assert db.sums == 0


async def test_spend_logged_before_the_counter_existed_is_added_once(fake_redis):
	org = uuid.uuid4()
	await record_spend(fake_redis, org, "u1", None, Decimal("1"))  # already in the counter, and in the log with the rest
	db = Ledger("5", logged="4")

	for _ in range(3):
		assert await org_budget.monthly_budget(db, fake_redis, org) == Decimal("5")

	assert Decimal(await fake_redis.get(org_month_key(org))) == Decimal("4")
	assert db.sums == 1


async def test_the_budget_is_used_up_once_the_month_has_spent_it(fake_redis):
	org = uuid.uuid4()
	assert not await org_budget.used_up(Ledger("5", logged="4"), fake_redis, org)

	await record_spend(fake_redis, org, "u1", None, Decimal("1"))

	assert await org_budget.used_up(Ledger("5"), fake_redis, org)
	assert not await org_budget.used_up(Ledger(None), fake_redis, org)


async def test_a_call_the_gateway_makes_itself_is_refused_once_the_budget_is_used_up(fake_redis, monkeypatch):
	"""Judge calls and eval runs do not go through admission, so the runner itself has to stop them."""
	logged: list[dict] = []

	async def log_request(**kwargs):
		logged.append(kwargs)

	async def provider(**_kwargs):
		raise AssertionError("the provider was called")

	monkeypatch.setattr(model_runner, "log_request", log_request)
	monkeypatch.setattr(model_runner, "acompletion", provider)

	outcome = await model_runner.run_prompt(
		db=Ledger("0"), redis=fake_redis, org_id=uuid.uuid4(), user_id=uuid.uuid4(), model="openai/gpt-4o-mini",
		messages=[{"role": "user", "content": "grade this"}], policy_config=PolicyConfig(), source="eval_judge",
	)

	assert outcome.error == "Company monthly budget reached."
	assert [(row["status_code"], row["cost_usd"]) for row in logged] == [(429, Decimal("0"))]


async def test_a_persons_month_is_counted_and_refused_like_the_companys(fake_redis):
	await record_spend(fake_redis, "o1", "u1", None, Decimal("5"))

	ok, _, limit_type, detail, _ = await rate_limiter_service.check_limits(
		redis=fake_redis, org_id="o1", user_id="u1", request_tokens_estimate=1, max_rpm=1000, max_tpm=1_000_000,
		max_daily_budget_usd=Decimal("1000"), user_budget_monthly_usd=Decimal("5"),
	)

	assert (ok, limit_type) == (False, "user_budget_monthly_usd")
	assert detail == "Your monthly budget reached. Resets at start of next month."
