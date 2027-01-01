"""What happened to one request, gathered in one place."""

import uuid

import pytest

from tests.e2e.conftest import admin_headers
from tests.e2e.test_review_queue_e2e import CAPTURE, _asked

pytestmark = pytest.mark.e2e


def test_a_captured_request_is_explained_step_by_step(e2e_client, make_tenant):
	tenant = make_tenant(org_settings=CAPTURE)
	headers = admin_headers(e2e_client, tenant)
	request_id = _asked(e2e_client, tenant, "reset a password", 0)
	response = e2e_client.get(f"/api/v1/investigate/{request_id}", headers=headers)
	assert response.status_code == 200, response.text
	found = response.json()
	assert found["messages"][-1]["content"] == "reset a password" and found["answer"]
	assert [s["stage"] for s in found["steps"]][:2] == ["Request", "Checks before the model"]
	assert found["scores"] == [{"name": "helpful", "value": 0.0, "source": "judge"}]
	assert any("scored" in cause for cause in found["causes"])


def test_another_organizations_request_is_not_found(e2e_client, make_tenant):
	tenant, other = make_tenant(org_settings=CAPTURE), make_tenant()
	request_id = _asked(e2e_client, tenant, "reset a password", None)
	for who, asked in ((other, request_id), (tenant, str(uuid.uuid4()))):
		assert e2e_client.get(f"/api/v1/investigate/{asked}", headers=admin_headers(e2e_client, who)).status_code == 404
