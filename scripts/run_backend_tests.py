#!/usr/bin/env python3
"""Run selected backend tests in throwaway containers, set up the way CI does it (.github/workflows/ci.yml).

Needs Docker and git. Standard library only, and nothing is installed on the host. See CONTRIBUTING.md.

    python scripts/run_backend_tests.py                                # tests for files changed since origin/main
    python scripts/run_backend_tests.py tests/e2e/test_messages_e2e.py
    python scripts/run_backend_tests.py tests/test_dlp_engine.py -- -x -k secrets
"""

from __future__ import annotations

import argparse
import hashlib
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[1]
BASE_REF = "origin/main"
IMAGE = "openproxy-testenv"
POSTGRES_IMAGE = "pgvector/pgvector:pg16"
REDIS_IMAGE = "redis:7-alpine"
LABEL = "openproxy.testrun"
# Every container stops and removes itself after this long, in case this script is killed before it can clean up.
MAX_LIFETIME_SECONDS = "7200"
NO_TESTS_COLLECTED = 5

# The same values as the test job in .github/workflows/ci.yml.
POSTGRES_ENV = {"POSTGRES_DB": "openproxyai_test", "POSTGRES_USER": "openproxyai", "POSTGRES_PASSWORD": "testpassword"}
TEST_ENV = {
    "DATABASE_URL": "postgresql+asyncpg://openproxyai:testpassword@localhost:5432/openproxyai_test",
    "REDIS_URL": "redis://localhost:6379/0",
    "SECRET_KEY": "test-secret-key-for-ci-only-min-32-chars",
    "APP_ENV": "test",
}
PYTEST = [
    "python", "-m", "pytest", "-q", "--tb=short",
    "-o", "faulthandler_timeout=120",
    # Without this, faulthandler_timeout only prints the stacks and the hung test keeps hanging.
    "-o", "faulthandler_exit_on_timeout=true",
]

DOCKERFILE = """\
FROM python:3.11-slim
WORKDIR /deps
COPY requirements.txt .
# CPU torch, same version range: the default Linux wheels add several GB of CUDA libraries the tests never use.
RUN --mount=type=cache,target=/root/.cache/pip \\
    pip install "$(grep -E '^torch[<>=~!]' requirements.txt)" --index-url https://download.pytorch.org/whl/cpu
RUN --mount=type=cache,target=/root/.cache/pip \\
    pip install -r requirements.txt ruff "cyclonedx-python-lib[json-validation]"
RUN useradd --create-home runner && mkdir -p /repo/backend && chown -R runner /repo
USER runner
WORKDIR /repo/backend
"""


# ── which tests to run ───────────────────────────────────────────────────────


def _is_test_file(path: str) -> bool:
    return PurePosixPath(path).name.startswith("test_") and path.endswith(".py")


def _module(path: str) -> str:
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports(module: str, source: str) -> bool:
    """True when the source names the module: an import, or a dotted string such as a monkeypatch target."""
    if re.search(rf"\b{re.escape(module)}\b", source):
        return True
    parent, _, leaf = module.rpartition(".")
    from_import = rf"from {re.escape(parent)} import (\([^)]*\b{leaf}\b|[^\n(]*\b{leaf}\b)"
    return bool(parent) and re.search(from_import, source) is not None


def _tests_for(changed: str, test_files: dict[str, str]) -> set[str]:
    tests = {path: source for path, source in test_files.items() if _is_test_file(path)}
    inside = changed.removeprefix("backend/") if changed.startswith("backend/") else None

    if inside and inside.startswith("tests/") and inside.endswith(".py"):
        if _is_test_file(inside):
            return {inside} & tests.keys()
        if PurePosixPath(inside).name == "conftest.py":
            return {str(PurePosixPath(inside).parent)}
        users = {path for path, source in test_files.items() if _imports(_module(inside), source)}
        return {
            str(PurePosixPath(path).parent) if path.endswith("conftest.py") else path
            for path in users
            if _is_test_file(path) or path.endswith("conftest.py")
        }

    if inside and inside.startswith("app/") and inside.endswith(".py"):
        stem = PurePosixPath(inside).stem
        named = re.compile(rf"test_{re.escape(stem)}(_\w+)?\.py")
        return {
            path for path, source in tests.items()
            if _imports(_module(inside), source) or named.fullmatch(PurePosixPath(path).name)
        }

    # Anything else (a shared JSON file, a chart template, a script): the tests that name it in a string.
    mentioned = re.compile(rf"""['"/]{re.escape(PurePosixPath(changed).name)}['"]""")
    return {path for path, source in tests.items() if mentioned.search(source)}


def select_tests(changed: list[str], test_files: dict[str, str]) -> tuple[list[str], list[str]]:
    """Returns (pytest targets relative to backend/, changed backend files that no test was found for).

    `changed` holds repository paths; `test_files` maps each Python file under backend/tests to its source.
    Only direct imports are followed: CI runs the full suite.
    """
    targets: set[str] = set()
    untested: list[str] = []
    for path in changed:
        found = _tests_for(path, test_files)
        targets |= found
        if not found and path.startswith("backend/") and not _is_test_file(path):
            untested.append(path)
    directories = {target for target in targets if not target.endswith(".py")}
    covered = {t for t in targets for d in directories if t.startswith(f"{d}/")}
    return sorted(targets - covered), untested


def _git(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def _git_paths(*args: str) -> list[str]:
    return [path for path in _git(*args, "-z").split("\0") if path]


def tests_for_changes() -> list[str]:
    base = _git("merge-base", BASE_REF, "HEAD").strip()
    changed = _git_paths("diff", "--name-only", "--no-renames", base)
    changed += _git_paths("ls-files", "-o", "--exclude-standard")
    test_files = {
        path.relative_to(REPO / "backend").as_posix(): path.read_text(encoding="utf-8")
        for path in (REPO / "backend" / "tests").rglob("*.py")
    }
    targets, untested = select_tests(changed, test_files)
    for path in untested:
        print(f"warning: no test found for {path}", flush=True)
    if not targets:
        raise SystemExit(f"No test matches the {len(changed)} file(s) changed since {BASE_REF}. Pass test paths.")
    return targets


def given_tests(paths: list[str]) -> list[str]:
    targets = []
    for path in paths:
        target = path.replace("\\", "/").removeprefix("./").removeprefix("backend/")
        if not (REPO / "backend" / target.split("::")[0]).exists():
            raise SystemExit(f"No such test path under backend/: {path}")
        targets.append(target)
    return targets


# ── running them ─────────────────────────────────────────────────────────────


def _docker(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=True, **kwargs)


def ensure_image(rebuild: bool) -> str:
    """The dependency image, built once per content of requirements.txt and of the Dockerfile above."""
    requirements = (REPO / "backend" / "requirements.txt").read_bytes()
    tag = f"{IMAGE}:{hashlib.sha256(DOCKERFILE.encode() + requirements).hexdigest()[:12]}"
    found = subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0
    if found and not rebuild:
        print(f"Dependencies: cached in {tag}", flush=True)
        return tag
    print(f"Dependencies: building {tag} (several minutes, then cached)", flush=True)
    with tempfile.TemporaryDirectory() as context:
        (Path(context) / "requirements.txt").write_bytes(requirements)
        fresh = ["--no-cache", "--pull"] if rebuild else []
        _docker("build", *fresh, "-t", tag, "-f", "-", context, input=DOCKERFILE.encode())
    return tag


def _env_flags(env: dict[str, str]) -> list[str]:
    return [flag for key, value in env.items() for flag in ("-e", f"{key}={value}")]


def _start(name: str, run_id: str, image: str, command: list[str], options: list[str]) -> None:
    _docker(
        "run", "-d", "--rm", "--name", name, "--label", f"{LABEL}={run_id}", *options,
        "--entrypoint", "timeout", image, MAX_LIFETIME_SECONDS, *command,
        stdout=subprocess.DEVNULL,
    )


def _wait_until_ready(container: str, probe: list[str], seconds: int = 60) -> None:
    deadline = time.monotonic() + seconds
    while subprocess.run(["docker", "exec", container, *probe], capture_output=True).returncode != 0:
        if time.monotonic() > deadline:
            subprocess.run(["docker", "logs", "--tail", "20", container])
            raise SystemExit(f"{container} was not ready after {seconds}s")
        time.sleep(0.5)


def _copy_repository(container: str) -> None:
    """Tracked and new files (not ignored ones, so no local .env) onto the container's own disk."""
    files = [path for path in _git_paths("ls-files", "-co", "--exclude-standard") if (REPO / path).is_file()]
    command = ["docker", "exec", "-i", container, "tar", "-x", "-C", "/repo"]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as extract:
        with tarfile.open(fileobj=extract.stdin, mode="w|") as archive:
            for path in files:
                archive.add(REPO / path, arcname=path, recursive=False)
    if extract.returncode != 0:
        raise SystemExit("Copying the repository into the test container failed")


def _exec(container: str, command: list[str], env: dict[str, str] | None = None) -> int:
    return subprocess.run(["docker", "exec", *_env_flags(env or {}), container, *command]).returncode


def _run_pytest(container: str, targets: list[str], extra: list[str]) -> int:
    command = [*PYTEST, *targets]
    if any(argument.startswith("-m") for argument in extra):
        return _exec(container, [*command, *extra], {"E2E_TESTS_REQUIRED": "1", "RLS_TESTS_REQUIRED": "1"})
    # Two processes, as in CI.
    codes = [
        _exec(container, [*command, "-m", "not integration", *extra], {"E2E_TESTS_REQUIRED": "1"}),
        _exec(container, [*command, "-m", "integration", "-rs", *extra], {"RLS_TESTS_REQUIRED": "1"}),
    ]
    if all(code == NO_TESTS_COLLECTED for code in codes):
        return NO_TESTS_COLLECTED
    return next((code for code in codes if code not in (0, NO_TESTS_COLLECTED)), 0)


def run_in_containers(image: str, targets: list[str], extra: list[str]) -> int:
    run_id = uuid.uuid4().hex[:8]
    postgres, redis, tests = (f"opx-test-{run_id}-{role}" for role in ("pg", "redis", "py"))
    # Redis and the tests share Postgres's network: localhost works as in CI and no host port is taken.
    shared = ["--network", f"container:{postgres}"]
    try:
        _start(postgres, run_id, POSTGRES_IMAGE, ["docker-entrypoint.sh", "postgres"], _env_flags(POSTGRES_ENV))
        _start(redis, run_id, REDIS_IMAGE, ["docker-entrypoint.sh", "redis-server"], shared)
        _start(tests, run_id, image, ["sleep", "infinity"], [*shared, *_env_flags(TEST_ENV)])
        _copy_repository(tests)
        # -h: while it initialises, the image runs a socket-only server that would answer too early.
        _wait_until_ready(postgres, ["pg_isready", "-h", "127.0.0.1", "-U", "openproxyai", "-d", "openproxyai_test"])
        _wait_until_ready(redis, ["redis-cli", "ping"])
        if _exec(tests, ["alembic", "upgrade", "head"]) != 0:
            raise SystemExit("alembic upgrade head failed")
        return _run_pytest(tests, targets, extra)
    finally:
        # -v: both service images declare a volume, which would otherwise stay behind.
        removed = subprocess.run(["docker", "rm", "-f", "-v", tests, redis, postgres], capture_output=True, text=True)
        if removed.returncode != 0 and "No such container" not in removed.stderr:
            print(f"warning: containers may be left behind: {removed.stderr.strip()}", file=sys.stderr)


def main(argv: list[str]) -> int:
    split = argv.index("--") if "--" in argv else len(argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="Arguments after -- go to pytest.")
    parser.add_argument("paths", nargs="*", help=f"test paths under backend/ (default: changes since {BASE_REF})")
    parser.add_argument("--list", action="store_true", help="print the tests that would run, then stop")
    parser.add_argument("--rebuild", action="store_true", help="install the dependencies again")
    args = parser.parse_args(argv[:split])

    targets = given_tests(args.paths) if args.paths else tests_for_changes()
    print("Tests:", " ".join(targets), flush=True)
    if args.list:
        return 0
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        raise SystemExit("Docker is not running")
    started = time.monotonic()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so the containers are removed
    code = run_in_containers(ensure_image(args.rebuild), targets, argv[split + 1:])
    print(f"Done in {time.monotonic() - started:.0f}s, exit code {code}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
