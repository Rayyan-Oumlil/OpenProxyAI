from app.services.policy_service import PolicyConfig, policy_service

TEXT = "The number is 123-45-6789."


def test_redaction_works_when_input_pii_detection_is_off():
    config = PolicyConfig(pii_detection_enabled=False, response_guardrails_enabled=True, response_pii_redact=True)

    decision = policy_service.evaluate_response(TEXT, config)

    assert decision.redacted_text is not None and "123-45-6789" not in decision.redacted_text


def test_response_pii_is_left_alone_when_neither_setting_asks_for_it():
    config = PolicyConfig(pii_detection_enabled=False, response_guardrails_enabled=True, response_pii_redact=False)

    decision = policy_service.evaluate_response(TEXT, config)

    assert decision.allowed and decision.redacted_text is None
