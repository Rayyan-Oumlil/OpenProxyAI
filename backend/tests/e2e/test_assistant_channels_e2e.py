"""Department templates, and a chat surface (Slack, Teams) answering through the same rules as the console."""

import asyncio
import uuid

import pytest

from app.services import channels
from tests.e2e.conftest import admin_headers

pytestmark = pytest.mark.e2e

BASE = "/api/v1/assistants"


@pytest.fixture
def client(e2e_client, app_role_sessions):
	return e2e_client


class FakeChannel:
	name = "fake"

	def __init__(self):
		self.sent: list[tuple[str, str]] = []

	async def send(self, thread: str, text: str) -> None:
		self.sent.append((thread, text))


def test_every_template_makes_a_working_draft(client, make_tenant):
	headers = admin_headers(client, make_tenant())
	catalog = client.get(f"{BASE}/templates", headers=headers).json()
	assert {"HR", "IT", "Finance", "Legal"} <= {t["department"] for t in catalog}

	for template in catalog:
		body = {"name": template["name"], "instructions": template["instructions"], "model": "openai/gpt-4o-mini", "test_cases": template["test_cases"]}
		made = client.post(BASE, headers=headers, json=body)
		assert made.status_code == 201, made.text


def test_a_message_from_a_chat_surface_is_answered_for_the_person_who_sent_it(client, make_tenant):
	tenant = make_tenant()
	headers = admin_headers(client, tenant)
	made = client.post(BASE, headers=headers, json={"name": "desk", "instructions": "x", "model": "openai/gpt-4o-mini"}).json()["id"]
	channel = FakeChannel()

	def send(email: str) -> None:
		message = channels.Incoming(email=email, text="hello", thread="t1")
		asyncio.run(channels.deliver(channel, tenant.org_id, uuid.UUID(made), message))

	send(tenant.admin_email)
	client.post(f"{BASE}/{made}/publish", headers=headers, json={})
	send("stranger@example.com")
	send(tenant.admin_email)

	assert [text for _, text in channel.sent] == [channels.NOT_AVAILABLE, channels.UNKNOWN_PERSON, "echo: hello"]
