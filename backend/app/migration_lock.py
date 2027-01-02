"""A PostgreSQL advisory lock so that only one process migrates the database at a time."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

MIGRATION_LOCK_KEY = 0x6F70785F6D6967


@asynccontextmanager
async def migration_lock(
	engine: AsyncEngine, timeout_seconds: float = 900, poll_seconds: float = 1
) -> AsyncIterator[None]:
	"""Hold the lock on a connection of its own; closing that connection releases it, crash included.

	Waiters poll instead of blocking in ``pg_advisory_lock``: a blocked statement keeps a snapshot open, which
	``CREATE INDEX CONCURRENTLY`` in the lock holder's migration would wait on forever.
	"""
	async with engine.connect() as connection:
		await connection.execution_options(isolation_level="AUTOCOMMIT")
		loop = asyncio.get_running_loop()
		deadline = loop.time() + timeout_seconds
		while not await connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": MIGRATION_LOCK_KEY}):
			if loop.time() >= deadline:
				raise TimeoutError(f"Another process has held the migration lock for {timeout_seconds} seconds")
			await asyncio.sleep(poll_seconds)
		try:
			yield
		finally:
			await connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": MIGRATION_LOCK_KEY})
