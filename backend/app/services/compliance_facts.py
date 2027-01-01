"""What the gateway's own records say today, and the questions the framework library asks of them.

``gather`` reads; every check is a pure function of ``Facts`` and answers "met", "partly" or "not_met" with the numbers
it went by. An organization with nothing recorded meets nothing: an empty list is not a passed control.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import PLAN_FEATURES
from app.models.admin_audit_log import AdminAuditLog
from app.models.agent import Agent
from app.models.alert_rule import AlertRule
from app.models.api_key import ApiKey
from app.models.detection import Case
from app.models.evaluation import EvalRun
from app.models.mcp_server import McpServer
from app.models.mcp_tool import McpTool
from app.models.organization import Organization
from app.models.redteam import RedteamRun
from app.models.request_log import RequestLog
from app.models.risk import Risk
from app.services import inventory
from app.services.policy_service import policy_store

STALE_CASE_AFTER = timedelta(days=30)


@dataclass(frozen=True)
class Facts:
	assets: int = 0  # models and agents
	assets_owned: int = 0
	assets_purposed: int = 0
	assets_rated: int = 0
	assets_validated: int = 0  # by somebody other than the owner
	assets_review_current: int = 0
	risks: int = 0
	open_risks: int = 0
	open_risks_current: int = 0  # with an owner and a review date not yet passed
	requests_30d: int = 0
	admin_actions: int = 0
	retention_days: int = 0
	enforcing: bool = False
	injection_check: bool = False
	answer_check: bool = False
	data_check: bool = False
	model_control: str = "off"  # off | log_only | enforce
	agents: int = 0
	agents_limited: int = 0
	agents_signed_off: int = 0
	agents_short_lived: int = 0
	keys: int = 0
	keys_expiring: int = 0
	redteam_runs_90d: int = 0
	eval_runs_90d: int = 0
	alert_rules: int = 0
	cases: int = 0
	stale_cases: int = 0
	company_budget: bool = False
	tool_servers: int = 0
	tools_unapproved: int = 0


Result = tuple[str, str]


def _share(done: int, total: int, what: str) -> Result:
	if not total:
		return "not_met", "No model or agent is recorded."
	status = "met" if done == total else "partly" if done else "not_met"
	return status, f"{done} of {total} {what}."


def _switch(on: bool, enforcing: bool, what: str) -> Result:
	if on and enforcing:
		return "met", f"{what} is on and enforced."
	if on:
		return "partly", f"{what} is on, but the policy does not enforce."
	return "not_met", f"{what} is off."


def _present(count: int, ok: str, missing: str, otherwise: str = "not_met") -> Result:
	return ("met", ok.format(n=count)) if count else (otherwise, missing)


def _risks(f: Facts) -> Result:
	if not f.risks:
		return "not_met", "The risk register is empty."
	if f.open_risks_current < f.open_risks:
		return "partly", f"{f.open_risks - f.open_risks_current} open risks lack an owner or a current review date."
	return "met", f"{f.risks} risks recorded; every open one has an owner and a current review date."


def _models(f: Facts) -> Result:
	return {
		"enforce": ("met", "Which models may be used is enforced."),
		"log_only": ("partly", "Model rules only record; nothing is refused."),
	}.get(f.model_control, ("not_met", "No rule limits which models may be used."))


def _agents(done: int, f: Facts, what: str) -> Result:
	if not f.agents:
		return "partly", "No agent is registered, so there is nothing to check."
	status = "met" if done == f.agents else "partly" if done else "not_met"
	return status, f"{done} of {f.agents} agents {what}."


def _keys(f: Facts) -> Result:
	if not f.keys:
		return "partly", "No API key is active."
	status = "met" if f.keys_expiring == f.keys else "partly" if f.keys_expiring else "not_met"
	return status, f"{f.keys_expiring} of {f.keys} active API keys expire."


def _cases(f: Facts) -> Result:
	if not f.cases:
		return "partly", "No case has been recorded, so the process has not been shown to work."
	if f.stale_cases:
		return "partly", f"{f.stale_cases} cases have been open for more than 30 days."
	return "met", f"{f.cases} cases recorded; none has been open for more than 30 days."


def _tools(f: Facts) -> Result:
	if not f.tool_servers:
		return "partly", "No tool server is connected, so there is nothing to check."
	if f.tools_unapproved:
		return "partly", f"{f.tools_unapproved} tools are new or changed and not approved."
	return "met", f"{f.tool_servers} tool servers connected; every tool is as approved."


CHECKS: dict[str, Callable[[Facts], Result]] = {
	"inventory": lambda f: _present(f.assets, "{n} models and agents are recorded.", "No model or agent is recorded."),
	"owners": lambda f: _share(f.assets_owned, f.assets, "models and agents have an owner"),
	"purposes": lambda f: _share(f.assets_purposed, f.assets, "models and agents have a stated purpose"),
	"ratings": lambda f: _share(f.assets_rated, f.assets, "models and agents have an assessed risk rating"),
	"validation": lambda f: _share(f.assets_validated, f.assets, "models and agents were validated by someone other than their owner"),
	"reviews": lambda f: _share(f.assets_review_current, f.assets, "models and agents have a review date that has not passed"),
	"risk_register": _risks,
	"request_log": lambda f: _present(f.requests_30d, "{n} requests logged in the last 30 days.", "No request was logged in the last 30 days."),
	"admin_trail": lambda f: _present(f.admin_actions, "{n} administrator actions recorded.", "No administrator action is recorded."),
	"retention": lambda f: (
		("met", f"Logs are kept {f.retention_days} days.") if f.retention_days >= 180
		else ("partly" if f.retention_days else "not_met", f"Logs are kept {f.retention_days} days; under six months.")
	),
	"bounded_retention": lambda f: _present(f.retention_days, "The gateway archives its logs after {n} days.", "No retention period applies to the logs."),
	"input_guard": lambda f: _switch(f.injection_check, f.enforcing, "Prompt injection detection"),
	"output_guard": lambda f: _switch(f.answer_check, f.enforcing, "Checking of answers"),
	"data_guard": lambda f: _switch(f.data_check, f.enforcing, "Personal data protection"),
	"model_control": _models,
	"agent_limits": lambda f: _agents(f.agents_limited, f, "have limits"),
	"human_approval": lambda f: _agents(f.agents_signed_off, f, "need a person's approval for some tools"),
	"key_expiry": _keys,
	"agent_identity": lambda f: _agents(f.agents_short_lived, f, "use only short-lived credentials"),
	"security_tests": lambda f: _present(f.redteam_runs_90d, "{n} red team runs in the last 90 days.", "No red team run in the last 90 days."),
	"evaluations": lambda f: _present(f.eval_runs_90d, "{n} evaluation runs in the last 90 days.", "No evaluation run in the last 90 days."),
	"alerting": lambda f: _present(f.alert_rules, "{n} alert rules are on.", "No alert rule is on."),
	"incidents": _cases,
	"budgets": lambda f: _switch(f.company_budget, True, "A company spending limit"),
	"tool_approval": _tools,
}


async def gather(db: AsyncSession, org_id: uuid.UUID, redis: Redis) -> Facts:
	now = datetime.now(UTC).replace(tzinfo=None)

	async def count(model, *where) -> int:
		return await db.scalar(select(func.count()).select_from(model).where(model.org_id == org_id, *where))

	entries = [e for e in await inventory.entries(db, org_id) if e.asset_type in ("model", "agent")]
	agents = list(await db.scalars(select(Agent).where(Agent.org_id == org_id)))
	config = await policy_store.load(org_id, db, redis)
	org = await db.scalar(select(Organization).where(Organization.id == org_id))
	enforcing = config.enforcement_mode.lower() == "enforce"
	dlp_acts = any(r.action in ("mask", "block") for r in config.dlp_rules)
	model_control = config.routing_mode
	if config.allowed_models and model_control != "enforce":
		model_control = {"enforce": "enforce", "log_only": "log_only"}.get(config.enforcement_mode, model_control)
	open_risk = Risk.status != "closed"
	keys = (ApiKey.is_active.is_(True),)
	return Facts(
		assets=len(entries),
		assets_owned=sum(e.owner is not None for e in entries),
		assets_purposed=sum(bool(e.purpose.strip()) for e in entries),
		assets_rated=sum(e.risk_assessed for e in entries),
		assets_validated=sum(e.validation_state == "validated" and e.validated_by is not None and e.validated_by != e.owner for e in entries),
		assets_review_current=sum(e.review_by is not None and e.review_by >= date.today() for e in entries),
		risks=await count(Risk),
		open_risks=await count(Risk, open_risk),
		open_risks_current=await count(Risk, open_risk, Risk.owner_id.is_not(None), Risk.review_by >= date.today()),
		requests_30d=await count(RequestLog, RequestLog.created_at >= now - timedelta(days=30)),
		admin_actions=await count(AdminAuditLog),
		retention_days=PLAN_FEATURES.get(org.plan, PLAN_FEATURES["community"])["audit_retention_days"],
		enforcing=enforcing,
		injection_check=config.prompt_injection_detection_enabled,
		answer_check=config.response_guardrails_enabled,
		# A data rule's block holds in every mode, so a rule that masks or blocks counts as enforced on its own.
		data_check=dlp_acts or (config.pii_detection_enabled and enforcing),
		model_control=model_control,
		agents=len(agents),
		agents_limited=sum(any(a.limits.values()) for a in agents),
		agents_signed_off=sum(bool(a.limits.get("sign_off")) for a in agents),
		agents_short_lived=sum(bool(a.limits.get("short_lived_only")) for a in agents),
		keys=await count(ApiKey, *keys),
		keys_expiring=await count(ApiKey, *keys, ApiKey.expires_at.is_not(None)),
		redteam_runs_90d=await count(RedteamRun, RedteamRun.state == "done", RedteamRun.created_at >= now - timedelta(days=90)),
		eval_runs_90d=await count(EvalRun, EvalRun.status == "completed", EvalRun.created_at >= now - timedelta(days=90)),
		alert_rules=await count(AlertRule, AlertRule.enabled.is_(True)),
		cases=await count(Case),
		stale_cases=await count(Case, Case.closed_at.is_(None), Case.opened_at < now - STALE_CASE_AFTER),
		company_budget=org.budget_monthly_usd is not None,
		tool_servers=await count(McpServer, McpServer.is_active.is_(True)),
		tools_unapproved=await count(McpTool, McpTool.status.in_(("pending", "drifted"))),
	)
