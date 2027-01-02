"""scripts/run_backend_tests.py picks the tests for the files you changed."""

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_backend_tests.py"
_spec = importlib.util.spec_from_file_location("run_backend_tests", _SCRIPT)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)

TESTS = {
	"tests/conftest.py": "from app.main import app\n",
	"tests/e2e/conftest.py": "from tests.fakes.fake_openai import FakeUpstream\n",
	"tests/e2e/test_messages_e2e.py": "def test_x():\n    pass\n",
	"tests/test_dlp.py": "from app.services import dlp_engine\n",
	"tests/test_dlp_rules.py": "from app.services.dlp_engine import Rule\n",
	"tests/test_patched.py": "TARGET = 'app.services.dlp_engine.scan'\n",
	"tests/test_other.py": "from app.services import dlp_engine_v2\n",
	"tests/test_router_auth.py": "",
	"tests/test_parity.py": "PATH = ROOT / 'extension' / 'parity.json'\n",
	"tests/fakes/fake_openai.py": "",
}


def _select(*changed):
	return runner.select_tests(list(changed), TESTS)


def test_a_changed_test_file_runs_itself():
	assert _select("backend/tests/test_dlp.py") == (["tests/test_dlp.py"], [])


def test_a_changed_module_runs_the_tests_that_import_or_patch_it():
	targets, untested = _select("backend/app/services/dlp_engine.py")

	assert targets == ["tests/test_dlp.py", "tests/test_dlp_rules.py", "tests/test_patched.py"]
	assert untested == []


def test_a_changed_module_runs_the_test_named_after_it():
	assert _select("backend/app/routers/router_auth.py")[0] == ["tests/test_router_auth.py"]


def test_a_changed_conftest_runs_its_directory():
	assert _select("backend/tests/e2e/conftest.py", "backend/tests/e2e/test_messages_e2e.py") == (["tests/e2e"], [])
	assert _select("backend/tests/conftest.py", "backend/tests/test_dlp.py") == (["tests"], [])


def test_a_changed_helper_runs_what_imports_it():
	assert _select("backend/tests/fakes/fake_openai.py") == (["tests/e2e"], [])


def test_a_file_outside_the_backend_runs_the_tests_that_name_it():
	assert _select("extension/parity.json") == (["tests/test_parity.py"], [])


def test_backend_files_with_no_test_are_reported_and_other_files_are_not():
	assert _select("backend/app/services/nothing_tests_me.py", "docs/guide.md") == (
		[], ["backend/app/services/nothing_tests_me.py"],
	)


def test_a_deleted_test_file_is_not_selected():
	assert _select("backend/tests/test_gone.py") == ([], [])
