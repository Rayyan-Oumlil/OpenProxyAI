import os

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_startup_errors_do_not_echo_configured_values():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, AIRGAP_MODE=True, LICENSE_KEY="hunter2-short")

    assert "hunter2" not in str(error.value)
    assert "AIRGAP_MODE=true requires a valid LICENSE_KEY" in str(error.value)


def test_airgap_mode_uses_the_bundled_model_price_list(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "False")

    Settings(_env_file=None, AIRGAP_MODE=True, LICENSE_KEY="0123456789abcdef")

    assert os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"
