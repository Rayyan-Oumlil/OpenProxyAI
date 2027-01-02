"""The browser extension's API, and what an admin sees of it.

``/ext/v1`` takes a device token and nothing else; a device token opens nothing else. A device is enrolled with the
person's own gateway key, so what it reports is theirs.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.dependencies import CurrentUser, ProxyAuth, get_db
from app.models.dlp import DlpIncident, DlpRule
from app.models.shadow_ai import AccessRule, AppSighting, Device, OrgApp
from app.models.sso_connection import SSOConnection
from app.models.user import User
from app.services import dlp_check, shadow_ai
from app.services.admin_audit_service import get_ip, log_admin_action

TOKEN_PREFIX = "opdv_"
NOTICE = (
	"Your organization records which AI services you use and how often. What you type there is checked on your computer against your "
	"organization's rules and is not sent. When a rule matches, your organization records which rule, on which service, and when. "
	"It also records whether the account you use there looks like a company or a personal one; the address itself is not sent."
)
BROWSER_ACTIONS = {"recorded": "monitor", "warned": "warn", "stopped": "block"}


def _hash(token: str) -> str:
	return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
	return datetime.now(UTC).replace(tzinfo=None)


async def device_session(authorization: str | None = Header(default=None)) -> AsyncIterator[tuple[Device, AsyncSession]]:
	token = (authorization or "").removeprefix("Bearer ").strip()
	if not token.startswith(TOKEN_PREFIX):
		raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device token")
	# The token names its organization, so it is looked up before there is one to scope to.
	async with database.SystemSessionLocal() as db:
		org_id = await db.scalar(
			select(Device.org_id).join(User, User.id == Device.user_id).where(Device.token_hash == _hash(token), User.is_active.is_(True))
		)
	if org_id is None:
		raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device token")
	async with database.org_scoped_session(org_id) as db:
		device = await db.scalar(select(Device).where(Device.token_hash == _hash(token)))
		device.last_seen_at = _now()
		yield device, db
		await db.commit()


ext_router = APIRouter(prefix="/ext/v1", tags=["Browser extension"])


class EnrollIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	channel: Literal["chrome", "edge", "firefox", "vscode"]
	version: str = Field(min_length=1, max_length=20)


class EnrollOut(BaseModel):
	token: str
	notice: str


class EventIn(BaseModel):
	"""A day's total so far for one service. Anything else in the body is refused, so content cannot slip in."""

	model_config = ConfigDict(extra="forbid")

	app: str
	account_kind: Literal["company", "personal", "unknown"] = "unknown"
	visits: int = Field(ge=1, le=100_000)
	day: date | None = None

	@field_validator("app")
	@classmethod
	def _known(cls, app: str) -> str:
		if not shadow_ai.known(app):
			raise ValueError("not a service in the catalogue")
		return app


class EventsIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	events: list[EventIn] = Field(min_length=1, max_length=500)


@ext_router.post("/enroll", response_model=EnrollOut, status_code=status.HTTP_201_CREATED)
async def enroll(body: EnrollIn, auth: ProxyAuth, db: AsyncSession = Depends(get_db)) -> EnrollOut:
	user, _ = auth
	token = TOKEN_PREFIX + secrets.token_urlsafe(32)
	await database.set_session_org_id(db, user.org_id)
	db.add(Device(
		id=uuid.uuid4(), org_id=user.org_id, user_id=user.id, channel=body.channel, version=body.version, token_hash=_hash(token),
		created_at=_now(), last_seen_at=_now(),
	))
	await db.commit()
	return EnrollOut(token=token, notice=NOTICE)


async def _company_domains(db: AsyncSession, device: Device) -> list[str]:
	"""What the extension compares an account's address with: the person's own domain here, and the single sign-on ones."""
	email = await db.scalar(select(User.email).where(User.id == device.user_id))
	signon = await db.scalars(
		select(SSOConnection.domain_hint).where(SSOConnection.org_id == device.org_id, SSOConnection.is_active.is_(True))
	)
	return sorted({d.strip().lower() for d in (email.rsplit("@", 1)[-1], *signon) if d and d.strip()})


@ext_router.get("/policy")
async def policy(request: Request, session: tuple[Device, AsyncSession] = Depends(device_session)) -> Response:
	device, db = session
	rules = list(await db.scalars(select(AccessRule).where(AccessRule.org_id == device.org_id)))
	apps = []
	for key, (name, hosts) in shadow_ai.CATALOGUE.items():
		action, note = shadow_ai.action_for(key, rules)
		apps.append({"app": key, "name": name, "hosts": list(hosts), "action": action, "note": note})
	for key, (name, extensions) in shadow_ai.IDE_CATALOGUE.items():
		action, note = shadow_ai.action_for(key, rules)
		apps.append({"app": key, "name": name, "hosts": [], "extensions": list(extensions), "action": action, "note": note})
	text_rules = await db.scalars(
		select(DlpRule).where(DlpRule.org_id == device.org_id, DlpRule.enabled.is_(True), DlpRule.in_browser.is_(True))
		.order_by(DlpRule.created_at, DlpRule.id)
	)
	body = json.dumps({
		"apps": apps, "notice": NOTICE, "company_domains": await _company_domains(db, device),
		"text_rules": [{"id": str(r.id), "name": r.name, "kind": r.kind, "config": r.config, "action": r.action} for r in text_rules],
	})
	etag = f'"{_hash(body)[:32]}"'
	if request.headers.get("if-none-match") == etag:
		return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})
	return Response(content=body, media_type="application/json", headers={"ETag": etag})


@ext_router.post("/events", status_code=status.HTTP_204_NO_CONTENT)
async def events(body: EventsIn, session: tuple[Device, AsyncSession] = Depends(device_session)) -> None:
	device, db = session
	today = date.today()
	for event in body.events:
		day = event.day or today
		if not today - timedelta(days=7) <= day <= today + timedelta(days=1):
			continue  # too old to count, or from a wrong clock
		if event.account_kind != "unknown":
			# The account was seen after these visits were first sent: they are counted under its kind from now on.
			await db.execute(delete(AppSighting).where(
				AppSighting.org_id == device.org_id, AppSighting.device_id == device.id, AppSighting.app == event.app,
				AppSighting.day == day, AppSighting.account_kind == "unknown",
			))
		row = insert(AppSighting).values(
			id=uuid.uuid4(), org_id=device.org_id, device_id=device.id, user_id=device.user_id, app=event.app,
			account_kind=event.account_kind, day=day, visits=event.visits,
		)
		# The device sends totals, so keeping the larger one makes a repeated or late batch harmless.
		await db.execute(row.on_conflict_do_update(
			index_elements=["device_id", "app", "account_kind", "day"], set_={"visits": func.greatest(AppSighting.visits, row.excluded.visits)},
		))


class FindingIn(BaseModel):
	"""Which rule matched on which service. Anything else is refused: what was typed never travels."""

	model_config = ConfigDict(extra="forbid")

	id: uuid.UUID
	app: str
	rule_id: uuid.UUID
	outcome: Literal["recorded", "warned", "stopped"]

	@field_validator("app")
	@classmethod
	def _known(cls, app: str) -> str:
		if app not in shadow_ai.CATALOGUE:
			raise ValueError("not a service in the catalogue")
		return app


class FindingsIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	findings: list[FindingIn] = Field(min_length=1, max_length=100)


@ext_router.post("/findings", status_code=status.HTTP_204_NO_CONTENT)
async def findings(body: FindingsIn, session: tuple[Device, AsyncSession] = Depends(device_session)) -> None:
	"""Each match becomes an incident beside the gateway's own. The device names the rule; the server says what it is."""
	device, db = session
	rules = {r.id: r for r in await db.scalars(
		select(DlpRule).where(DlpRule.org_id == device.org_id, DlpRule.in_browser.is_(True), DlpRule.id.in_([f.rule_id for f in body.findings]))
	)}
	if any(f.rule_id not in rules for f in body.findings):
		raise HTTPException(status_code=422, detail="Not a rule this browser was given")
	seen = set(await db.scalars(
		select(DlpIncident.request_id).where(DlpIncident.org_id == device.org_id, DlpIncident.request_id.in_([f.id for f in body.findings]))
	))
	for found in body.findings:
		if found.id in seen:
			continue
		seen.add(found.id)
		rule, action = rules[found.rule_id], BROWSER_ACTIONS[found.outcome]
		db.add(DlpIncident(
			id=uuid.uuid4(), org_id=device.org_id, request_id=found.id, user_id=device.user_id, channel="browser", rule_id=str(rule.id),
			rule_name=rule.name, rule_version=rule.version, action_taken=action, severity=dlp_check.SEVERITY[action],
			excerpt_masked=f"Typed in {shadow_ai.name_of(found.app)}. The text stayed on the person's computer.",
		))


def _admins_only(current_user: CurrentUser) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organization admins can see AI service use")


router = APIRouter(prefix="/api/v1", tags=["Shadow AI"], dependencies=[Depends(_admins_only)])


class AppUse(BaseModel):
	app: str
	name: str
	people: int
	visits: int
	personal_accounts: int
	status: str


class Apps(BaseModel):
	apps: list[AppUse]
	apps_found: int
	not_approved: int
	people_covered: int
	people_total: int


class StatusIn(BaseModel):
	model_config = ConfigDict(extra="forbid")

	status: Literal["approved", "not_approved", "in_review"]


class Rule(BaseModel):
	model_config = ConfigDict(extra="forbid", from_attributes=True)

	app: str
	action: Literal["allow", "warn", "block"]
	note: str = Field(default="", max_length=300)

	@field_validator("app")
	@classmethod
	def _known(cls, app: str) -> str:
		if app != "*" and not shadow_ai.known(app):
			raise ValueError("not a service in the catalogue")
		return app


class Rules(BaseModel):
	model_config = ConfigDict(extra="forbid")

	rules: list[Rule] = Field(max_length=100)


class Service(BaseModel):
	app: str
	name: str


class RulesOut(BaseModel):
	rules: list[Rule]
	services: list[Service]


class DeviceOut(BaseModel):
	id: uuid.UUID
	email: str
	channel: str
	version: str
	last_seen_at: datetime


async def _audit(db: AsyncSession, request: Request, current_user: CurrentUser, action: str, resource: str, resource_id: str, after: dict) -> None:
	await log_admin_action(
		db, org_id=current_user.org_id, actor_id=current_user.id, actor_email=current_user.email, action=action, resource_type=resource,
		resource_id=resource_id, after=after, ip_address=get_ip(request),
	)


@router.get("/shadow/apps", response_model=Apps)
async def list_apps(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> Apps:
	org = current_user.org_id
	mine = (AppSighting.org_id == org, AppSighting.day >= date.today() - timedelta(days=30))
	rows = await db.execute(
		select(
			AppSighting.app, func.count(func.distinct(AppSighting.user_id)), func.sum(AppSighting.visits),
			func.count(func.distinct(AppSighting.user_id)).filter(AppSighting.account_kind == "personal"),
		).where(*mine).group_by(AppSighting.app).order_by(func.sum(AppSighting.visits).desc())
	)
	statuses = dict((await db.execute(select(OrgApp.app, OrgApp.status).where(OrgApp.org_id == org))).all())
	apps = [
		AppUse(app=app, name=shadow_ai.name_of(app), people=people, visits=visits, personal_accounts=personal,
			status=statuses.get(app, "not_reviewed"))
		for app, people, visits, personal in rows
	]
	covered = await db.scalar(select(func.count(func.distinct(Device.user_id))).where(Device.org_id == org))
	total = await db.scalar(select(func.count()).select_from(User).where(User.org_id == org, User.is_active.is_(True)))
	return Apps(
		apps=apps, apps_found=len(apps), not_approved=sum(a.status == "not_approved" for a in apps), people_covered=covered, people_total=total,
	)


@router.put("/shadow/apps/{app}", response_model=StatusIn)
async def set_status(app: str, body: StatusIn, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> StatusIn:
	if not shadow_ai.known(app):
		raise HTTPException(status_code=404, detail="Service not found")
	await db.execute(
		insert(OrgApp).values(id=uuid.uuid4(), org_id=current_user.org_id, app=app, status=body.status)
		.on_conflict_do_update(index_elements=["org_id", "app"], set_={"status": body.status})
	)
	await _audit(db, request, current_user, "org_app.set", "org_app", app, body.model_dump())
	await db.commit()
	return body


async def _rules(db: AsyncSession, org_id: uuid.UUID) -> RulesOut:
	rows = await db.scalars(select(AccessRule).where(AccessRule.org_id == org_id).order_by(AccessRule.position))
	return RulesOut(
		rules=[Rule.model_validate(r) for r in rows], services=[Service(app=k, name=v[0]) for k, v in (shadow_ai.CATALOGUE | shadow_ai.IDE_CATALOGUE).items()],
	)


@router.get("/access-rules", response_model=RulesOut)
async def read_rules(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RulesOut:
	return await _rules(db, current_user.org_id)


@router.put("/access-rules", response_model=RulesOut)
async def replace_rules(body: Rules, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> RulesOut:
	"""The whole list in order: the first match wins, so an order is part of what is saved."""
	org = current_user.org_id
	await db.execute(delete(AccessRule).where(AccessRule.org_id == org))
	db.add_all(AccessRule(id=uuid.uuid4(), org_id=org, position=i, **rule.model_dump()) for i, rule in enumerate(body.rules))
	await db.flush()
	await _audit(db, request, current_user, "access_rules.replace", "access_rules", str(org), {"rules": len(body.rules)})
	out = await _rules(db, org)
	await db.commit()
	return out


@router.get("/shadow/devices", response_model=list[DeviceOut])
async def list_devices(current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> list[DeviceOut]:
	rows = await db.execute(
		select(Device, User.email).join(User, User.id == Device.user_id).where(Device.org_id == current_user.org_id)
		.order_by(Device.last_seen_at.desc()).limit(500)
	)
	return [DeviceOut(id=d.id, email=email, channel=d.channel, version=d.version, last_seen_at=d.last_seen_at) for d, email in rows]


@router.delete("/shadow/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_device(device_id: uuid.UUID, request: Request, current_user: CurrentUser, db: AsyncSession = Depends(get_db)) -> None:
	device = await db.scalar(select(Device).where(Device.id == device_id, Device.org_id == current_user.org_id))
	if device is None:
		raise HTTPException(status_code=404, detail="Device not found")
	await db.delete(device)
	await _audit(db, request, current_user, "device.remove", "device", str(device_id), {})
	await db.commit()
