"""Tell an organization something once, on each channel it set up.

Webhooks use the organization's webhook settings and its list of subscribed events. Slack and email use
``settings["notifications"]`` (``slack_webhook``, ``email``). Each channel is its own job, so one that fails is retried alone.
A payload carries ``title`` and ``text``, and never request text.
"""

from __future__ import annotations

import logging
import uuid

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.notification import Notification
from app.models.organization import Organization
from app.services import jobs, webhook_service
from app.services.provider_client import guarded_http_client

logger = logging.getLogger(__name__)


async def send_slack(webhook_url: str, payload: dict) -> bool:
	try:
		async with guarded_http_client(internal=False, timeout=10.0) as client:
			response = await client.post(webhook_url, json=payload)
			return response.status_code == 200
	except Exception as exc:
		logger.warning("Slack webhook failed: %s", exc)
		return False


async def send_email(to_email: str, subject: str, body: str) -> bool:
	"""Send via SendGrid if configured."""
	api_key = settings.SENDGRID_API_KEY
	if not api_key:
		logger.warning("SENDGRID_API_KEY is not set: email not sent")
		return False
	try:
		async with httpx.AsyncClient(timeout=10.0) as client:
			response = await client.post(
				"https://api.sendgrid.com/v3/mail/send",
				headers={"Authorization": f"Bearer {api_key}"},
				json={
					"personalizations": [{"to": [{"email": to_email}]}],
					"from": {"email": getattr(settings, "EMAIL_FROM", "") or "noreply@openproxyai.com", "name": "OpenProxyAI"},
					"subject": subject,
					"content": [{"type": "text/plain", "value": body}],
				},
			)
			return response.status_code in (200, 202)
	except Exception as exc:
		logger.warning("SendGrid email failed: %s", exc)
		return False


def _channels(org: Organization, event: str) -> list[str]:
	org_settings = org.settings or {}
	hooks = org_settings.get("webhooks") or {}
	chosen = org_settings.get("notifications") or {}
	found = []
	if hooks.get("enabled") and hooks.get("url") and event in hooks.get("events", []):
		found.append("webhook")
	if chosen.get("slack_webhook"):
		found.append("slack")
	if chosen.get("email"):
		found.append("email")
	return found


async def notify(db: AsyncSession, org_id: uuid.UUID, event: str, payload: dict, dedupe_key: str) -> bool:
	"""Queue ``event`` on ``db`` (scoped to ``org_id``). False when this ``dedupe_key`` was already announced.

	Nothing leaves until the caller commits, so an announcement cannot outrun the change it describes.
	"""
	added = await db.scalar(
		insert(Notification).values(id=uuid.uuid4(), org_id=org_id, dedupe_key=dedupe_key, event=event)
		.on_conflict_do_nothing(constraint="uq_notifications_org_key").returning(Notification.id)
	)
	if added is None:
		return False
	org = await db.get(Organization, org_id)
	for channel in _channels(org, event):
		await jobs.enqueue(db, org_id, f"notify.{channel}", {"event": event, "data": payload})
	return True


@jobs.handler("notify.webhook")
async def _to_webhook(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	# Delivery, signing, the delivery log and its retries already live in webhook_service.
	org = await db.get(Organization, org_id)
	await webhook_service.dispatch_event(db=db, org=org, event_type=payload["event"], data=payload["data"])


@jobs.handler("notify.slack")
async def _to_slack(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	org = await db.get(Organization, org_id)
	url = ((org.settings or {}).get("notifications") or {}).get("slack_webhook")
	data = payload["data"]
	if url and not await send_slack(url, {"text": f"*{data['title']}*\n{data['text']}"}):
		raise RuntimeError("Slack did not accept the message")


@jobs.handler("notify.email")
async def _to_email(db: AsyncSession, org_id: uuid.UUID, payload: dict) -> None:
	org = await db.get(Organization, org_id)
	to = ((org.settings or {}).get("notifications") or {}).get("email")
	data = payload["data"]
	if to and not await send_email(to, data["title"], data["text"]):
		raise RuntimeError("the email was not sent")
