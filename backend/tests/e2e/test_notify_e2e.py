"""One event, told once, to every channel the organization set up."""

import asyncio
import uuid

import pytest
from sqlalchemy import text

from app import database
from app.services import jobs, notify
from tests.e2e.conftest import _run

PAYLOAD = {"title": "Budget at 80%", "text": "The company has used 80% of its monthly budget."}
SETTINGS = {
	"webhooks": {"enabled": True, "url": "https://hooks.example.com/x", "secret": "s", "events": ["budget.threshold"]},
	"notifications": {"slack_webhook": "https://hooks.slack.example.com/y", "email": "ops@example.com"},
}


@pytest.fixture
def sent(app_role_sessions, monkeypatch) -> list[tuple[str, str]]:
	found: list[tuple[str, str]] = []

	async def webhook(url, payload, secret):
		found.append(("webhook", url))
		return "delivered", 200

	async def slack(url, payload):
		found.append(("slack", url))
		return True

	async def email(to, subject, body):
		found.append(("email", to))
		return True

	monkeypatch.setattr("app.services.webhook_service._deliver", webhook)
	monkeypatch.setattr(notify, "send_slack", slack)
	monkeypatch.setattr(notify, "send_email", email)
	return found


async def _notify(org_id: uuid.UUID, key: str) -> bool:
	async with database.org_scoped_session(org_id) as db:
		new = await notify.notify(db, org_id, "budget.threshold", PAYLOAD, key)
		await db.commit()
	return new


async def _deliver(org_id: uuid.UUID) -> None:
	while (claimed := await jobs.claim(org_id)) is not None:
		await jobs.run(claimed)


def _jobs(org_id: uuid.UUID) -> list[tuple[str, str]]:
	async def query(session):
		rows = await session.execute(text("SELECT kind, status FROM jobs WHERE org_id = :o ORDER BY kind"), {"o": org_id})
		return [tuple(row) for row in rows]

	return _run(query)


def test_one_dedupe_key_sends_once(make_tenant, sent):
	tenant = make_tenant(org_settings=SETTINGS)

	async def scenario():
		first = await _notify(tenant.org_id, "budget:2026-03:80")
		again = await _notify(tenant.org_id, "budget:2026-03:80")
		await _deliver(tenant.org_id)
		return first, again

	assert asyncio.run(scenario()) == (True, False)
	assert sorted(channel for channel, _ in sent) == ["email", "slack", "webhook"]


def test_the_same_key_in_another_org_is_another_notification(make_tenant, sent):
	first, second = make_tenant(org_settings=SETTINGS), make_tenant(org_settings=SETTINGS)

	async def scenario():
		return await _notify(first.org_id, "same"), await _notify(second.org_id, "same")

	assert asyncio.run(scenario()) == (True, True)


def test_a_failing_channel_does_not_stop_the_others(make_tenant, sent, monkeypatch):
	tenant = make_tenant(org_settings=SETTINGS)

	async def broken(url, payload):
		return False

	monkeypatch.setattr(notify, "send_slack", broken)

	async def scenario():
		await _notify(tenant.org_id, "k")
		await _deliver(tenant.org_id)

	asyncio.run(scenario())

	assert sorted(channel for channel, _ in sent) == ["email", "webhook"]
	assert _jobs(tenant.org_id) == [("notify.email", "done"), ("notify.slack", "queued"), ("notify.webhook", "done")]


def test_only_configured_channels_get_a_job(make_tenant, sent):
	tenant = make_tenant(org_settings={"webhooks": {"enabled": True, "url": "https://hooks.example.com/x", "events": ["other.event"]}})

	assert asyncio.run(_notify(tenant.org_id, "k")) is True

	assert _jobs(tenant.org_id) == []


def test_an_email_that_cannot_be_sent_is_a_failure_not_a_success(app_role_sessions, make_tenant, monkeypatch):
	monkeypatch.setattr(notify.settings, "SENDGRID_API_KEY", "")
	tenant = make_tenant(org_settings={"notifications": {"email": "ops@example.com"}})

	async def scenario():
		await _notify(tenant.org_id, "k")
		await _deliver(tenant.org_id)

	asyncio.run(scenario())

	assert _jobs(tenant.org_id) == [("notify.email", "queued")]
