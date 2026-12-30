"""``pii_entities`` narrows what the built-in detector looks for, the same way for blocking, redaction and classification."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services import classification_service as cs
from app.services import pii_detection as pii
from app.services import presidio_service
from app.services.compliance_templates import TEMPLATES
from app.services.policy_service import PolicyConfig, policy_service, policy_store
from tests.test_organizations import FakeDB, _make_user, _noop_audit, _override_auth, _override_db, _override_redis

TEXT = "jane@example.com, 123-45-6789 and 4111111111111111"
NO_EMAIL = ["US_SSN", "CREDIT_CARD"]


@pytest.fixture(autouse=True)
def _built_in_detector(monkeypatch):
	monkeypatch.setattr(presidio_service, "is_enabled", lambda: False)


def _config(**kw) -> PolicyConfig:
	return PolicyConfig(**{"enforcement_mode": "enforce", "pii_detection_enabled": True, **kw})


@pytest.mark.parametrize(
	"names,expected",
	[
		([], ["email", "ssn", "payment_card"]),
		(["EMAIL_ADDRESS"], ["email"]),
		(["US_SSN"], ["ssn"]),
		(["CREDIT_CARD"], ["payment_card"]),
		(["email", "ssn", "payment_card"], ["email", "ssn", "payment_card"]),
		(["EMAIL"], ["email"]),  # the spelling the policy guide used to show
		(["PERSON", "US_SSN"], ["ssn"]),  # a name only Presidio can detect adds nothing
		(["PERSON"], ["email", "ssn", "payment_card"]),  # nothing recognised never means "detect nothing"
	],
)
def test_the_list_selects_the_kinds(names, expected):
	assert policy_service.pii_entities_found(TEXT, _config(pii_entities=names)) == expected


@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_every_compliance_template_still_checks_all_three(template):
	assert pii.selected_kinds(TEMPLATES[template].pii_entities) == set(pii.ENTITY_ORDER)


def test_a_tool_call_with_an_email_is_allowed_once_email_is_left_out():
	arguments = {"to": "jane@example.com", "subject": "Hello"}
	assert not policy_service.evaluate_tool_call("mail__send", arguments, _config()).allowed
	assert policy_service.evaluate_tool_call("mail__send", arguments, _config(pii_entities=NO_EMAIL)).allowed


def test_a_tool_call_is_still_blocked_on_a_kind_that_stays_listed():
	decision = policy_service.evaluate_tool_call(
		"mail__send", {"to": "jane@example.com", "body": "SSN 123-45-6789"}, _config(pii_entities=NO_EMAIL)
	)
	assert not decision.allowed and decision.detail == "Potential PII detected in tool arguments: ssn"


async def test_a_request_honours_the_list():
	allowed = await policy_service.evaluate_text_request("m", "mail jane@example.com", _config(pii_entities=NO_EMAIL))
	blocked = await policy_service.evaluate_text_request("m", "card 4111111111111111", _config(pii_entities=NO_EMAIL))
	assert allowed.allowed and blocked.reason_code == "pii_detected"


def test_response_redaction_leaves_an_unlisted_kind_in_place():
	config = _config(pii_entities=NO_EMAIL, response_guardrails_enabled=True, response_pii_redact=True)
	decision = policy_service.evaluate_response(TEXT, config)
	assert decision.redacted_text == "jane@example.com, [REDACTED] and [REDACTED]"
	assert policy_service.evaluate_response("jane@example.com", config).redacted_text is None


async def test_classification_honours_the_list():
	assert await cs.detect_entities(TEXT, _config(pii_entities=["EMAIL_ADDRESS"])) == ["email"]
	result = await cs.classify_text("card 4111111111111111", _config(pii_entities=["EMAIL_ADDRESS"]), None)
	assert result.entities == () and result.data_class == "internal"


def _save(client, monkeypatch, names, stored=()):
	saved = {}

	async def fake_load(org_id, db, redis):
		return PolicyConfig(updated_at=datetime.now(UTC), pii_entities=list(stored))

	async def fake_save(org_id, new_config, db, redis):
		saved["config"] = new_config

	monkeypatch.setattr(policy_store, "load", fake_load)
	monkeypatch.setattr(policy_store, "save", fake_save)
	_noop_audit(monkeypatch)
	_override_auth(_make_user(uuid4(), role="admin"))
	_override_db(FakeDB(get_result=SimpleNamespace(plan="team")))
	_override_redis()
	body = {"pii_entities": names}
	return client.patch("/api/v1/organizations/current/policy", json=body, headers={"Authorization": "Bearer test"}), saved


@pytest.mark.parametrize("names", [[], NO_EMAIL, ["EMAIL"]])
def test_saving_names_the_detector_knows_works(client, monkeypatch, names):
	response, saved = _save(client, monkeypatch, names)
	assert response.status_code == 200 and saved["config"].pii_entities == names


@pytest.mark.parametrize("names", [["PERSON"], ["US_SSN", "PHONE_NUMBER"], ["EMAL_ADDRESS"]])
def test_adding_a_name_the_detector_cannot_find_is_refused(client, monkeypatch, names):
	response, saved = _save(client, monkeypatch, names)
	assert response.status_code == 422 and "EMAIL_ADDRESS" in response.text and not saved


def test_a_stored_template_list_can_be_trimmed(client, monkeypatch):
	response, saved = _save(client, monkeypatch, ["PERSON", "US_SSN"], stored=["PERSON", "US_SSN", "EMAIL_ADDRESS"])
	assert response.status_code == 200 and saved["config"].pii_entities == ["PERSON", "US_SSN"]


def test_a_list_with_nothing_detectable_is_refused_even_if_it_was_stored(client, monkeypatch):
	response, saved = _save(client, monkeypatch, ["PERSON"], stored=["PERSON", "US_SSN"])
	assert response.status_code == 422 and not saved


def test_saving_the_stored_list_back_unchanged_works(client, monkeypatch):
	response, _ = _save(client, monkeypatch, ["PERSON"], stored=["PERSON"])
	assert response.status_code == 200


def test_presidio_installs_accept_any_name(client, monkeypatch):
	monkeypatch.setattr(presidio_service, "is_enabled", lambda: True)
	response, _ = _save(client, monkeypatch, ["PERSON"])
	assert response.status_code == 200
