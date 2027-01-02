"""Each parallel test worker gets a database and a Redis database of its own."""

import pytest

from tests.parallel import use_worker_services

DB = "postgresql+asyncpg://user:pw@localhost:5432/openproxyai_test"


def test_a_worker_gets_its_own_database_and_redis_database():
	env = {"PYTEST_XDIST_WORKER": "gw2", "DATABASE_URL": DB, "REDIS_URL": "redis://localhost:6379/0"}

	use_worker_services(env)

	assert env["DATABASE_URL"] == f"{DB}_gw2"
	assert env["REDIS_URL"] == "redis://localhost:6379/3"


def test_a_run_in_one_process_changes_nothing():
	env = {"DATABASE_URL": DB, "REDIS_URL": "redis://localhost:6379/0"}

	use_worker_services(env)

	assert env == {"DATABASE_URL": DB, "REDIS_URL": "redis://localhost:6379/0"}


def test_unset_or_other_services_are_left_alone():
	env = {"PYTEST_XDIST_WORKER": "gw0", "DATABASE_URL": "sqlite+aiosqlite:///x.db"}

	use_worker_services(env)

	assert env == {"PYTEST_XDIST_WORKER": "gw0", "DATABASE_URL": "sqlite+aiosqlite:///x.db"}


def test_more_workers_than_redis_has_databases_is_refused():
	with pytest.raises(RuntimeError, match="-n 15"):
		use_worker_services({"PYTEST_XDIST_WORKER": "gw15", "REDIS_URL": "redis://localhost:6379/0"})
