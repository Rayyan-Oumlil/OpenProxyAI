"""Gives each pytest-xdist worker its own database and Redis database, so test files can run at the same time.

The database in ``DATABASE_URL`` (already migrated) is the template: every run copies it once per worker. A run without
``-n`` is not touched.
"""

import asyncio
import os
from collections.abc import MutableMapping
from urllib.parse import urlsplit, urlunsplit

_REDIS_DATABASES = 16  # Redis's default; number 0 stays with a run in one process


def use_worker_services(env: MutableMapping[str, str] = os.environ) -> None:
	"""Point this worker at its own services. Call before the app is imported: settings are read once."""
	worker = env.get("PYTEST_XDIST_WORKER")
	if not worker:
		return
	number = int(worker.removeprefix("gw"))
	if number + 1 >= _REDIS_DATABASES:
		raise RuntimeError(f"Redis has {_REDIS_DATABASES} databases: run with -n {_REDIS_DATABASES - 1} at most")
	if "postgresql" in env.get("DATABASE_URL", ""):
		url = urlsplit(env["DATABASE_URL"])
		env["DATABASE_URL"] = urlunsplit(url._replace(path=f"{url.path}_{worker}"))
	if env.get("REDIS_URL"):
		env["REDIS_URL"] = urlunsplit(urlsplit(env["REDIS_URL"])._replace(path=f"/{number + 1}"))


def create_worker_databases(workers: int) -> None:
	"""Copy the migrated database once for each worker, replacing the copies of an earlier run."""
	if "postgresql" in os.environ.get("DATABASE_URL", ""):
		asyncio.run(_copy(os.environ["DATABASE_URL"], workers))


async def _copy(database_url: str, workers: int) -> None:
	import asyncpg

	url = urlsplit(database_url)
	template = url.path.lstrip("/")
	server = await asyncpg.connect(urlunsplit(url._replace(scheme="postgresql", path="/postgres")))
	try:
		for number in range(workers):
			await server.execute(f'DROP DATABASE IF EXISTS "{template}_gw{number}" WITH (FORCE)')
			await server.execute(f'CREATE DATABASE "{template}_gw{number}" TEMPLATE "{template}"')
	finally:
		await server.close()
