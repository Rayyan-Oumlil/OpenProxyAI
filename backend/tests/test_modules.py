import pytest

from app import modules
from app.config import settings

COMMUNITY = {"governance", "observability"}


@pytest.fixture
def enforced(monkeypatch):
	monkeypatch.setattr(settings, "MODULES_ENFORCED", True)


def test_everything_is_on_when_not_enforced():
	assert modules.enabled_modules("community", None) == frozenset(modules.MODULES)


def test_plan_decides_when_enforced(enforced):
	assert modules.enabled_modules("community", None) == COMMUNITY
	assert modules.enabled_modules("enterprise", None) == frozenset(modules.MODULES)


def test_unknown_plan_gets_community_and_unknown_extra_is_ignored(enforced):
	assert modules.enabled_modules("nope", ["not_a_module"]) == COMMUNITY


def test_an_extra_module_brings_what_it_requires(enforced):
	enabled = modules.enabled_modules("community", ["assurance"])
	assert {"assurance", "knowledge_foundry", "conversation_intelligence"} <= enabled
