"""Fill the demo org with teams, people and 90 days of traffic: python -m scripts.seed_bulk

Opt-in, on top of ``seed_demo`` (which keeps the default demo small). The rows are invented and
written straight to the database: nothing is sent to a provider. Running it twice changes nothing.
"""

import asyncio
import hashlib
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.models.api_key import ApiKey
from app.models.organization import Organization
from app.models.request_log import RequestLog
from app.models.request_score import RequestScore
from app.models.team import Team, team_members
from app.models.user import User
from app.utils.crypto import hash_password
from scripts.seed_demo import ADMIN_PASSWORD, DEMO_SLUG

DAYS = 90
# name, monthly budget in USD
TEAMS = [
	("Platform", 900),
	("Data Science", 1200),
	("Customer Support", 500),
	("Marketing", 300),
	("Finance", 250),
	("Legal", 200),
]
# model, provider, USD per million input and output tokens, share of traffic
MODELS = [
	("openai/gpt-4o-mini", "openai", 0.15, 0.60, 40),
	("openai/gpt-4o", "openai", 2.50, 10.00, 18),
	("anthropic/claude-sonnet-4-6", "anthropic", 3.00, 15.00, 22),
	("anthropic/claude-haiku-4-5-20251001", "anthropic", 1.00, 5.00, 14),
	("gemini/gemini-1.5-flash", "gemini", 0.08, 0.30, 6),
]
FIRST = ["ada", "amir", "bea", "chen", "dana", "elif", "farid", "gia", "hugo", "ines", "jonas", "kemi", "liam", "mira", "noor", "omar", "priya", "quinn", "rosa", "sami", "tara", "uma", "victor", "wen", "yara", "zane"]
LAST = ["martin", "nguyen", "okafor", "rossi", "haddad", "tremblay", "silva", "kim", "dubois", "patel"]


def _outcome(rng: random.Random) -> tuple[int, dict[str, str] | None, str | None]:
	"""status, policy decision, error message."""
	roll = rng.random()
	if roll < 0.035:
		reason = rng.choice(["blocked_keyword", "blocked_keyword", "pii_detected", "pii_detected", "model_not_allowed"])
		return 446, {"action": "block", "reason_code": reason}, f"Blocked by policy: {reason}"
	if roll < 0.075:
		return 200, {"action": "log_only", "reason_code": rng.choice(["pii_detected", "blocked_keyword"])}, None
	if roll < 0.09:
		return 429, {"action": "allow"}, "Rate limited: user budget daily usd"
	if roll < 0.105:
		return rng.choice([500, 502, 503]), {"action": "allow"}, "Provider error: upstream unavailable"
	return 200, {"action": "allow"}, None


def _log(rng: random.Random, org_id: uuid.UUID, who: tuple[uuid.UUID, uuid.UUID, uuid.UUID], when: datetime) -> dict[str, Any]:
	user_id, key_id, team_id = who
	model, provider, price_in, price_out, _ = rng.choices(MODELS, weights=[m[4] for m in MODELS])[0]
	status, policy, error = _outcome(rng)
	answered = status == 200
	prompt = rng.randint(150, 6000) if answered else 0
	completion = rng.randint(40, 1800) if answered else 0
	latency = int(rng.lognormvariate(6.4, 0.6)) if answered else rng.randint(3, 40)
	return {
		"id": uuid.uuid4(), "request_id": uuid.uuid4(), "org_id": org_id, "user_id": user_id, "api_key_id": key_id,
		"model": model, "provider": provider, "prompt_tokens": prompt, "completion_tokens": completion,
		"total_tokens": prompt + completion,
		"cost_usd": Decimal(f"{(prompt * price_in + completion * price_out) / 1_000_000:.6f}"),
		"latency_ms": latency, "ttft_ms": latency // 3 if answered else None, "status_code": status,
		"error_message": error, "request_metadata": {"team_id": str(team_id), "policy": policy}, "created_at": when,
	}


def _moment(rng: random.Random, now: datetime) -> datetime:
	"""A working-hours time in the last DAYS days, weekdays busier and usage growing towards today."""
	while True:
		ago = int(DAYS * rng.random() ** 1.4)
		day = now - timedelta(days=ago)
		when = day.replace(hour=min(23, max(0, int(rng.gauss(14, 3.5)))), minute=rng.randrange(60), second=rng.randrange(60))
		if when <= now and (when.weekday() < 5 or rng.random() < 0.2):
			return when


async def seed_bulk(session: AsyncSession, users: int = 40, requests: int = 20_000) -> bool:
	"""Add teams, users, keys, request logs and scores. Returns False when they already exist."""
	org = await session.scalar(select(Organization).where(Organization.slug == DEMO_SLUG))
	if org is None:
		raise RuntimeError("No demo org: run python -m scripts.seed_demo first.")
	if await session.scalar(select(Team.id).where(Team.org_id == org.id, Team.name == TEAMS[0][0])):
		return False

	rng = random.Random(7)
	now = datetime.now(timezone.utc).replace(tzinfo=None)
	teams = [Team(org_id=org.id, name=name, budget_monthly_usd=Decimal(budget)) for name, budget in TEAMS]
	session.add_all(teams)
	await session.flush()

	password_hash = hash_password(ADMIN_PASSWORD)
	people: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []
	for i in range(users):
		first, last = FIRST[i % len(FIRST)], LAST[(i * 3 + i // len(FIRST)) % len(LAST)]
		user = User(
			org_id=org.id, email=f"{first}.{last}{i}@example.com", name=f"{first.title()} {last.title()}",
			password_hash=password_hash, role="viewer" if i % 9 == 8 else "developer", is_active=i % 17 != 16,
		)
		session.add(user)
		await session.flush()
		team = teams[i % len(teams)]
		await session.execute(insert(team_members).values(team_id=team.id, user_id=user.id))
		# Invented secrets that are never shown: these keys only give the logs something to belong to.
		key = ApiKey(
			user_id=user.id, org_id=org.id, team_id=team.id, name=f"{team.name} - {first}", key_prefix=f"opai_dev_bulk{i:04d}"[:18],
			key_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(), is_active=user.is_active,
		)
		session.add(key)
		await session.flush()
		people.append((user.id, key.id, team.id))

	# A few heavy users and a long tail, like real traffic.
	weights = [1 / (i + 1) ** 0.6 for i in range(len(people))]
	# Everyone gets one recent request, so no user or team is missing from a short period.
	owners = people + rng.choices(people, weights=weights, k=max(0, requests - len(people)))
	rows = [_log(rng, org.id, who, _moment(rng, now)) for who in owners]
	for start in range(0, len(rows), 1000):
		await session.execute(insert(RequestLog), rows[start : start + 1000])

	session.add_all(
		RequestScore(
			org_id=org.id, request_id=row["request_id"], score_name=name, source="api", user_id=row["user_id"],
			value=float(rng.random() < 0.82) if name == "thumbs" else round(rng.uniform(0.55, 0.98), 2),
			created_at=row["created_at"],
		)
		for row in rng.sample(rows, len(rows) // 20)
		if row["status_code"] == 200
		for name in [rng.choice(["thumbs", "quality"])]
	)
	org.budget_monthly_usd = Decimal(3000)
	await session.commit()
	return True


async def main() -> None:
	engine = create_async_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
	try:
		async with AsyncSession(engine, expire_on_commit=False) as session:
			created = await seed_bulk(session)
	finally:
		await engine.dispose()
	print("Added teams, users and 90 days of traffic to the demo org." if created else "Bulk demo data already exists; nothing to do.")


if __name__ == "__main__":
	asyncio.run(main())
