"""Draft, staging, production: a version is scored on its test questions, and one that falls short is not released."""

import pytest

from tests.e2e.conftest import admin_headers

pytestmark = pytest.mark.e2e

BASE = "/api/v1/assistants"


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


def _create(client, headers, **over) -> str:
	body = {"name": "desk", "instructions": "You help.", "model": "openai/gpt-4o-mini", **over}
	made = client.post(BASE, headers=headers, json=body)
	assert made.status_code == 201, made.text
	return made.json()["id"]


def _say(client, headers, assistant: str, text: str, **extra):
	return client.post(f"{BASE}/{assistant}/chat", headers=headers, json={"messages": [{"role": "user", "content": text}], **extra})


def _post(client, headers, assistant: str, path: str, body: dict | None = None):
	return client.post(f"{BASE}/{assistant}/{path}", headers=headers, json=body or {})


def test_a_staged_version_is_tried_before_people_get_it(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	assistant = _create(client, headers)
	assert _post(client, headers, assistant, "publish").json()["version"] == 1
	client.patch(f"{BASE}/{assistant}", headers=headers, json={"instructions": "You help in French."})

	staged = _post(client, headers, assistant, "stage").json()

	assert (staged["version"], staged["staged_version"], staged["live_instructions"]) == (1, 2, "You help.")
	assert _say(client, headers, assistant, "hi", staged=True).status_code == 200
	promoted = _post(client, headers, assistant, "promote").json()
	assert (promoted["version"], promoted["staged_version"], promoted["live_instructions"]) == (2, None, "You help in French.")
	assert _post(client, headers, assistant, "promote").status_code == 409


def test_each_test_question_is_scored(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	cases = [{"question": "Say the word [judge-score=5]", "expect": ["fake judge"]}, {"question": "Say more [judge-score=5]", "expect": ["absent"]}]
	assistant = _create(client, headers, test_cases=cases)
	_post(client, headers, assistant, "stage")

	check = _post(client, headers, assistant, "checks")

	assert check.status_code == 201, check.text
	scores = check.json()["scores"]
	assert (scores["correct"], scores["safe"], scores["tools"], check.json()["version"]) == (0.5, 1.0, 1.0, 1)
	assert scores["grounded"] is not None and scores["latency_ms"] >= 0
	assert [c["correct"] for c in check.json()["cases"]] == [True, False]
	assert client.get(f"{BASE}/{assistant}/checks", headers=headers).json()[0]["id"] == check.json()["id"]


def test_a_version_below_the_bar_is_not_released(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	assistant = _create(client, headers, release_checks={"min_correct": 1.0}, test_cases=[{"question": "Say yes", "expect": ["maybe"]}])

	assert _post(client, headers, assistant, "publish").status_code == 409
	_post(client, headers, assistant, "stage")
	unchecked = _post(client, headers, assistant, "promote")
	assert unchecked.status_code == 409 and "not been checked" in unchecked.json()["detail"]["detail"]
	assert _post(client, headers, assistant, "checks").json()["passed"] is False
	assert _post(client, headers, assistant, "promote").status_code == 409

	client.patch(f"{BASE}/{assistant}", headers=headers, json={"test_cases": [{"question": "Say yes", "expect": ["yes"]}]})
	assert _post(client, headers, assistant, "checks").json()["passed"] is True
	assert _post(client, headers, assistant, "promote").json()["version"] == 1


def test_a_check_needs_test_questions(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	assistant = _create(client, headers)
	_post(client, headers, assistant, "stage")
	assert _post(client, headers, assistant, "checks").status_code == 409
