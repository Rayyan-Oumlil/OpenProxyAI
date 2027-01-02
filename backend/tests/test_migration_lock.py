"""Several replicas start `alembic upgrade head` at once; the database lock makes them take turns."""

import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import pool, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.migration_lock import migration_lock

pytestmark = pytest.mark.integration

_URL = os.environ.get("DATABASE_URL", "")
_AVAILABLE = _URL.startswith("postgresql")
_BACKEND = Path(__file__).resolve().parents[1]

if os.environ.get("RLS_TESTS_REQUIRED") and not _AVAILABLE:
	raise RuntimeError("RLS_TESTS_REQUIRED is set but DATABASE_URL is not a PostgreSQL URL")
if not _AVAILABLE:
	pytestmark = [pytest.mark.integration, pytest.mark.skip(reason="needs a PostgreSQL DATABASE_URL")]


@pytest.fixture
async def empty_database():
	name = f"migration_lock_{uuid.uuid4().hex[:8]}"
	admin = create_async_engine(_URL, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
	async with admin.connect() as conn:
		await conn.execute(text(f"CREATE DATABASE {name}"))
	yield make_url(_URL).set(database=name).render_as_string(hide_password=False)
	async with admin.connect() as conn:
		await conn.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
	await admin.dispose()


async def _upgrade(url: str) -> tuple[int, str]:
	process = await asyncio.create_subprocess_exec(
		sys.executable, "-m", "alembic", "upgrade", "head",
		cwd=_BACKEND,
		env={**os.environ, "DATABASE_URL": url},
		stdout=asyncio.subprocess.PIPE,
		stderr=asyncio.subprocess.STDOUT,
	)
	try:
		output, _ = await asyncio.wait_for(process.communicate(), timeout=300)
	except TimeoutError:
		process.kill()
		raise
	return process.returncode, output.decode(errors="replace")


async def test_replicas_migrating_an_empty_database_all_succeed(empty_database):
	results = await asyncio.gather(*(_upgrade(empty_database) for _ in range(3)))

	for code, output in results:
		assert code == 0, output[-3000:]


async def test_waiting_gives_up_with_an_error(empty_database):
	engine = create_async_engine(empty_database, poolclass=pool.NullPool)
	async with migration_lock(engine):
		with pytest.raises(TimeoutError, match="migration lock"):
			async with migration_lock(engine, timeout_seconds=0.2, poll_seconds=0.05):
				pass
	async with migration_lock(engine, timeout_seconds=0.2):
		pass
	await engine.dispose()
