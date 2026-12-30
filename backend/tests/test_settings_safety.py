import pytest
from pydantic import ValidationError

from app.config import Settings


def test_startup_errors_do_not_echo_configured_values():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, AIRGAP_MODE=True, LICENSE_KEY="hunter2-short")

    assert "hunter2" not in str(error.value)
    assert "AIRGAP_MODE=true requires a valid LICENSE_KEY" in str(error.value)
