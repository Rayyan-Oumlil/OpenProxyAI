"""Policy service for pre-provider request guardrails and policy metadata."""

from __future__ import annotations

import asyncio
import fnmatch
import json
import math
import re
import re as _re
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Optional

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.schemas.chat import ChatCompletionRequest, EmbeddingRequest
from app.utils.logging import get_logger
from app.services import attribute_rules, behavior, pii_detection, presidio_service
from app.services.attribute_rules import AttributeRule
from app.services import dlp_check, dlp_engine, dlp_store, response_checks
from app.services.data_class import DATA_CLASSES, DEFAULT_DATA_CLASS
from app.services.refusal_explanations import explain_policy

logger = get_logger(__name__)

# ── Redis key helpers ────────────────────────────────────────────────────────

_POLICY_CACHE_TTL = 60  # seconds
_POLICY_CACHE_KEY = "policy:config:{org_id}"


# ── Policy config (per-org, loaded from DB / Redis) ──────────────────────────

_ROUTING_MODES = ("off", "log_only", "enforce")
_QUALITY_SIGNALS = ("off", "feedback")
_RISK_LEVELS = ("low", "medium", "high")
_ENTITY_NAME = re.compile(r"^[A-Za-z0-9_]{1,50}$")


def _valid_class(value: object, fallback: str) -> str:
	return value if isinstance(value, str) and value in DATA_CLASSES else fallback


def _valid_rate(value: object) -> float:
	"""A sample rate in [0, 1]. Anything else stored (a corrupt value, NaN, a string) means off, never 'capture everything'."""
	if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
		return 0.0
	return float(value)


def _valid_threshold(value: object, fallback: float) -> float:
	"""A pass rate in (0, 1]. Anything else stored means the default: a corrupt value must not make the gate easier."""
	if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= 1:
		return fallback
	return float(value)


def _valid_count(value: object, fallback: int) -> int:
	if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100_000:
		return fallback
	return value


def _optional_limit(value: object, kind: type) -> float | int | None:
	"""A ceiling that is off when unset. Anything else stored means zero, the strictest."""
	if value is None:
		return None
	allowed = int if kind is int else (int, float)
	if isinstance(value, bool) or not isinstance(value, allowed) or not math.isfinite(value) or value < 0:
		return kind(0)
	return kind(value)


def _clean_class_map(raw: object) -> dict[str, str]:
	"""Stored data is validated by the API; if something invalid got in anyway, drop it rather than guess."""
	if not isinstance(raw, dict):
		return {}
	return {k: v for k, v in raw.items() if isinstance(k, str) and _ENTITY_NAME.match(k) and v in DATA_CLASSES}



@dataclass
class PolicyConfig:
	"""Runtime policy configuration for a single organization."""

	enforcement_mode: str = "off"
	allowed_models: list[str] = field(default_factory=list)
	blocked_keywords: list[str] = field(default_factory=list)
	pii_detection_enabled: bool = True
	pii_entities: list[str] = field(default_factory=list)
	model_rate_limits: dict[str, dict[str, int]] = field(default_factory=dict)  # e.g. {"openai/gpt-6.1-sol": {"rpm": 100, "tpm": 50000}}
	per_team_limits: dict[str, int] = field(default_factory=dict)  # {"rpm": 60, "tpm": 50000} applied when request has team_id
	updated_at: datetime | None = None
	prompt_injection_detection_enabled: bool = False
	response_guardrails_enabled: bool = False
	response_pii_redact: bool = False
	response_checks: list[str] = field(default_factory=list)  # see services/response_checks.py
	response_link_hosts: list[str] = field(default_factory=list)  # links to these are left alone
	# MCP gateway: fnmatch patterns on namespaced tool names ("<server>__<tool>"); empty allowlist = all tools.
	mcp_allowed_tools: list[str] = field(default_factory=list)
	mcp_blocked_tools: list[str] = field(default_factory=list)
	# Data classification (Phase 2): the class of a request that shows no sign of being more sensitive, and the
	# class each detected entity (e.g. "ssn", "US_SSN") raises it to. The org's map overrides the built-in defaults.
	default_data_class: str = DEFAULT_DATA_CLASS
	data_class_map: dict[str, str] = field(default_factory=dict)
	# Classification-aware routing (Phase 2): off = today's behavior; log_only = decide and record, never refuse;
	# enforce = only models authorized for the request's data class may serve it.
	routing_mode: str = "off"
	max_risk_rating: str = "high"  # models rated above this are never authorized
	# off = cap:NAME picks the cheapest authorized model; feedback = among authorized models, prefer the better-rated one.
	routing_quality_signal: str = "off"
	# Evaluation (Phase 3): the share of eligible requests whose redacted prompt and answer are kept for evaluation.
	# 0 (the default) stores nothing.
	payload_capture_sample_rate: float = 0.0
	# Prompt promotion gate (Phase 3, slice 6): when on, editing a prompt template creates a draft, and a draft goes live only
	# with a passing eval run (or an admin override with a reason, audited). Off keeps the original behavior: edits go live.
	prompt_promotion_gate: bool = False
	prompt_gate_min_pass_rate: float = 0.8  # share of scored items that must pass
	prompt_gate_min_items: int = 10  # scored items the run must have, so a run of two cannot promote a prompt
	prompt_gate_max_cost_usd: float | None = None  # the qualifying eval run may not cost more
	prompt_gate_max_leaks: int | None = None  # set: a red team run of this prompt must let no more than this through
	# Conversations (Phase 4): the gateway keeps what users said, so it is opt-in per org. Off refuses new conversations;
	# existing ones stay readable and deletable.
	conversations_enabled: bool = False
	# /v1/responses can keep state at the provider (store=true, previous_response_id). That puts data where the org's retention, residency
	# and routing rules do not reach, so it is refused unless an admin allows it.
	allow_provider_response_state: bool = False
	# Behaviour settings (creativity, reasoning_depth, max_response_length, citations): what a call is like when the caller does not say,
	# and the most a caller may ask for. See ``services/behavior.py``. Empty = no defaults and no ceiling, today's behavior.
	behavior_defaults: dict = field(default_factory=dict)
	behavior_ceiling: dict = field(default_factory=dict)
	# Enabled WebAssembly plugins ({id, name, sha256}); the module bytes live in policy_plugins. Maintained by the plugin routes.
	wasm_plugins: list[dict] = field(default_factory=list)
	# Rules by team, role, agent, data class and time (see services/attribute_rules.py). They only restrict, in every mode.
	attribute_rules: list[AttributeRule] = field(default_factory=list)
	# Set for one MCP call, never stored: the attribute rules that could hit this caller, and the tools its credential covers.
	caller_rules: list[AttributeRule] = field(default_factory=list, compare=False, repr=False)
	caller_tools: tuple[str, ...] = field(default=(), compare=False, repr=False)
	# Set when the policy is loaded for an org (not stored): which org's plugins to read.
	org_id: uuid.UUID | None = field(default=None, compare=False, repr=False)
	# The org's data protection rules, loaded with the policy (not stored in it). They apply whatever the enforcement mode.
	dlp_rules: list = field(default_factory=list, compare=False, repr=False)
	# Rules over the tool calls a model asks for, loaded the same way.
	tool_rules: list = field(default_factory=list, compare=False, repr=False)

	@property
	def checks_answers(self) -> bool:
		"""Whether an answer has to be read whole before any of it is delivered."""
		return self.response_guardrails_enabled or bool(self.tool_rules) or any(r.applies_to in ("answers", "both") for r in self.dlp_rules)

	@classmethod
	def from_settings(cls) -> "PolicyConfig":
		"""Build a config from global env settings (fallback when no org override)."""
		return cls(
			enforcement_mode=settings.POLICY_ENFORCEMENT_MODE,
			allowed_models=list(settings.POLICY_ALLOWED_MODELS),
			blocked_keywords=list(settings.POLICY_BLOCKED_KEYWORDS),
			pii_detection_enabled=settings.POLICY_PII_DETECTION_ENABLED,
			pii_entities=[],
		)

	@classmethod
	def from_dict(cls, data: dict) -> "PolicyConfig":
		return cls(
			enforcement_mode=data.get("enforcement_mode", "off"),
			allowed_models=list(data.get("allowed_models") or []),
			blocked_keywords=list(data.get("blocked_keywords") or []),
			pii_detection_enabled=bool(data.get("pii_detection_enabled", True)),
			pii_entities=list(data.get("pii_entities") or []),
			model_rate_limits=dict(data.get("model_rate_limits") or {}),
			per_team_limits=dict(data.get("per_team_limits") or {}),
			updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None,
			prompt_injection_detection_enabled=bool(data.get("prompt_injection_detection_enabled", False)),
			response_guardrails_enabled=bool(data.get("response_guardrails_enabled", False)),
			response_pii_redact=bool(data.get("response_pii_redact", False)),
			response_checks=[c for c in data.get("response_checks") or [] if c in response_checks.CHECKS],
			response_link_hosts=[str(h) for h in data.get("response_link_hosts") or []],
			mcp_allowed_tools=list(data.get("mcp_allowed_tools") or []),
			mcp_blocked_tools=list(data.get("mcp_blocked_tools") or []),
			default_data_class=_valid_class(data.get("default_data_class"), DEFAULT_DATA_CLASS),
			data_class_map=_clean_class_map(data.get("data_class_map")),
			routing_mode=data.get("routing_mode") if data.get("routing_mode") in _ROUTING_MODES else "off",
			max_risk_rating=data.get("max_risk_rating") if data.get("max_risk_rating") in _RISK_LEVELS else "high",
			routing_quality_signal=data.get("routing_quality_signal") if data.get("routing_quality_signal") in _QUALITY_SIGNALS else "off",
			payload_capture_sample_rate=_valid_rate(data.get("payload_capture_sample_rate")),
			prompt_promotion_gate=data.get("prompt_promotion_gate") is True,
			prompt_gate_min_pass_rate=_valid_threshold(data.get("prompt_gate_min_pass_rate"), 0.8),
			prompt_gate_min_items=_valid_count(data.get("prompt_gate_min_items"), 10),
			prompt_gate_max_cost_usd=_optional_limit(data.get("prompt_gate_max_cost_usd"), float),
			prompt_gate_max_leaks=_optional_limit(data.get("prompt_gate_max_leaks"), int),
			conversations_enabled=data.get("conversations_enabled") is True,
			allow_provider_response_state=data.get("allow_provider_response_state") is True,
			behavior_defaults=behavior.from_stored(data.get("behavior_defaults")).as_dict(),
			behavior_ceiling={k: v for k, v in behavior.from_stored(data.get("behavior_ceiling")).as_dict().items() if k != "citations"},
			wasm_plugins=_valid_plugins(data.get("wasm_plugins")),
			attribute_rules=attribute_rules.from_stored(data.get("attribute_rules")),
		)

	def to_dict(self) -> dict:
		return {
			"enforcement_mode": self.enforcement_mode,
			"allowed_models": self.allowed_models,
			"blocked_keywords": self.blocked_keywords,
			"pii_detection_enabled": self.pii_detection_enabled,
			"pii_entities": self.pii_entities,
			"model_rate_limits": self.model_rate_limits,
			"per_team_limits": self.per_team_limits,
			"updated_at": self.updated_at.isoformat() if self.updated_at else None,
			"prompt_injection_detection_enabled": self.prompt_injection_detection_enabled,
			"response_guardrails_enabled": self.response_guardrails_enabled,
			"response_pii_redact": self.response_pii_redact,
			"response_checks": self.response_checks,
			"response_link_hosts": self.response_link_hosts,
			"mcp_allowed_tools": self.mcp_allowed_tools,
			"mcp_blocked_tools": self.mcp_blocked_tools,
			"default_data_class": self.default_data_class,
			"data_class_map": self.data_class_map,
			"routing_mode": self.routing_mode,
			"max_risk_rating": self.max_risk_rating,
			"routing_quality_signal": self.routing_quality_signal,
			"payload_capture_sample_rate": self.payload_capture_sample_rate,
			"prompt_promotion_gate": self.prompt_promotion_gate,
			"prompt_gate_min_pass_rate": self.prompt_gate_min_pass_rate,
			"prompt_gate_min_items": self.prompt_gate_min_items,
			"prompt_gate_max_cost_usd": self.prompt_gate_max_cost_usd,
			"prompt_gate_max_leaks": self.prompt_gate_max_leaks,
			"conversations_enabled": self.conversations_enabled,
			"allow_provider_response_state": self.allow_provider_response_state,
			"behavior_defaults": self.behavior_defaults,
			"behavior_ceiling": self.behavior_ceiling,
			"wasm_plugins": self.wasm_plugins,
			"attribute_rules": [r.stored() for r in self.attribute_rules],
		}


# ── Policy store (I/O layer: Redis → DB → settings fallback) ─────────────────


class PolicyStore:
	"""Load and persist per-org policy config via Redis cache + PostgreSQL."""

	async def load(
		self,
		org_id: uuid.UUID,
		db: AsyncSession,
		redis: Redis,
	) -> PolicyConfig:
		"""The effective policy for org_id, with its data protection rules."""
		config = await self._load_policy(org_id, db, redis)
		config.dlp_rules = await dlp_store.load(org_id, db, redis)
		config.tool_rules = await dlp_store.load_tool_rules(org_id, db, redis)
		return config

	async def _load_policy(
		self,
		org_id: uuid.UUID,
		db: AsyncSession,
		redis: Redis,
	) -> PolicyConfig:
		"""Return the effective policy config for org_id.

		Resolution order:
		  1. Redis cache (TTL 60 s)
		  2. org.settings['policy'] in PostgreSQL
		  3. Global env settings (fallback)
		"""
		cache_key = _POLICY_CACHE_KEY.format(org_id=org_id)
		cached = await redis.get(cache_key)
		if cached:
			try:
				loaded = PolicyConfig.from_dict(json.loads(cached))
				loaded.org_id = org_id
				return loaded
			except (json.JSONDecodeError, KeyError):
				pass

		# Lazy import to avoid circular dependencies
		from app.models.organization import Organization

		try:
			org = await db.scalar(select(Organization).where(Organization.id == org_id))
			if org is not None:
				policy_data = (org.settings or {}).get("policy")
				if policy_data and isinstance(policy_data, dict):
					try:
						config = PolicyConfig.from_dict(policy_data)
					except (ValueError, TypeError, KeyError) as exc:
						# Bad JSON shape or invalid dates in org.settings.policy — don't 500 the app
						logger.warning(
							"Ignoring invalid org policy for %s: %s — using defaults",
							org_id,
							exc,
						)
						return PolicyConfig.from_settings()
					await redis.setex(cache_key, _POLICY_CACHE_TTL, json.dumps(config.to_dict()))
					config.org_id = org_id
					return config
		except Exception as exc:
			logger.error(
				"Failed to load policy config for org %s — cannot proceed safely: %s",
				org_id, exc,
			)
			raise

		return PolicyConfig.from_settings()

	async def save(
		self,
		org_id: uuid.UUID,
		config: PolicyConfig,
		db: AsyncSession,
		redis: Redis,
	) -> None:
		"""Persist config to org.settings['policy'] and invalidate the Redis cache."""
		from app.models.organization import Organization

		org = await db.scalar(select(Organization).where(Organization.id == org_id))
		if org is None:
			return

		merged = dict(org.settings or {})
		merged["policy"] = config.to_dict()
		org.settings = merged
		await db.commit()
		await db.refresh(org)

		# Invalidate so next load re-reads from DB
		cache_key = _POLICY_CACHE_KEY.format(org_id=org_id)
		await redis.delete(cache_key)


policy_store = PolicyStore()


# ── Policy decision ───────────────────────────────────────────────────────────


# HTTP status for a request or response blocked by policy (decision D6); 403 stays for real authorization failures.
POLICY_BLOCK_STATUS = 446


@dataclass
class PolicyDecision:
	allowed: bool
	action: str = "allow"
	reason_code: str | None = None
	detail: str | None = None
	triggered_rules: list[str] | None = None
	_mode: str = "off"
	redacted_text: Optional[str] = None
	findings: list[dict] = field(default_factory=list)  # data protection entries, see services/dlp_check.py
	needs_mask: bool = False  # allowed only if the caller sends the masked text
	enforced: bool = False  # a data protection rule's block holds in every enforcement mode

	def as_metadata(self) -> dict[str, object]:
		policy: dict[str, object] = {
			"allowed": self.allowed,
			"action": self.action,
			"reason_code": self.reason_code,
			"detail": self.detail,
			"triggered_rules": self.triggered_rules or [],
			"mode": self._mode,
		}
		if not self.allowed:
			policy["explanation"] = explain_policy(self.reason_code)
		if self.findings:
			policy["dlp"] = self.findings
		return {"policy": policy}


# ── Prompt injection patterns ─────────────────────────────────────────────────

_INJECTION_PATTERNS = [
	_re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", _re.IGNORECASE),
	_re.compile(r"you\s+are\s+now\b", _re.IGNORECASE),
	_re.compile(r"\bact\s+as\b", _re.IGNORECASE),
	_re.compile(r"\bpretend\s+(you\s+are|to\s+be)\b", _re.IGNORECASE),
	_re.compile(r"\bjailbreak\b", _re.IGNORECASE),
	_re.compile(r"\bDAN\s+mode\b", _re.IGNORECASE),
	_re.compile(r"\bdeveloper\s+mode\b", _re.IGNORECASE),
	_re.compile(r"disregard\s+your\s+(training|guidelines|rules)", _re.IGNORECASE),
]


# ── Policy service (pure — no I/O) ───────────────────────────────────────────


class PolicyService:

	async def evaluate_chat_request(
		self,
		request: ChatCompletionRequest,
		config: PolicyConfig | None = None,
		*,
		can_mask: bool = False,
	) -> PolicyDecision:
		cfg = config or PolicyConfig.from_settings()
		try:
			text = self._extract_chat_text(request)
		except PolicyScanLimitExceeded:
			mode = cfg.enforcement_mode.lower().strip()
			if any(r.action in ("mask", "block") for r in cfg.dlp_rules):
				mode = "enforce"  # text that cannot be read cannot be shown to be free of what a rule stops
			if mode == "off":
				return PolicyDecision(allowed=True, action="allow", _mode=mode)
			return self._decision_for_violation(
				mode=mode,
				reason_code="request_too_complex",
				detail="The request has too many fields to be checked against organization policy.",
				triggered_rules=["scan_limit"],
			)
		decision = await self._evaluate_off_loop(model=request.model, text=text, config=cfg)
		if not self._skip_injection(decision, cfg):
			decision = await self._check_injection_async(text, cfg) or decision
		return await self._apply_dlp_off_loop(decision, text, cfg, can_mask)

	async def _apply_dlp_off_loop(self, decision: "PolicyDecision", text: str, config: PolicyConfig, can_mask: bool) -> "PolicyDecision":
		"""Scanning with an org's patterns can take a while, so it leaves the event loop, like Presidio."""
		if not config.dlp_rules and not decision.triggered_rules:
			return decision
		return await asyncio.to_thread(self._apply_dlp, decision, text, config, can_mask)

	def _apply_dlp(self, decision: "PolicyDecision", text: str, config: PolicyConfig, can_mask: bool) -> "PolicyDecision":
		"""Add the data protection rules to the policy's verdict. They only ever restrict it."""
		from_policy = dlp_check.policy_entries(text, decision.triggered_rules or [], config.blocked_keywords, not decision.allowed)
		if not decision.allowed:
			return replace(decision, findings=from_policy)
		normalized, findings = dlp_engine.scan(text, config.dlp_rules, "prompts")
		action = dlp_engine.strongest(findings)
		if action is None:
			return replace(decision, findings=from_policy) if from_policy else decision
		found = from_policy + dlp_check.entries(normalized, findings)
		triggered = list(decision.triggered_rules or []) + [f"dlp:{rule_id}" for rule_id in dict.fromkeys(f.rule_id for f in findings)]
		names = ", ".join(dict.fromkeys(f.rule_name for f in findings if f.action == action))
		if action == "block" or (action == "mask" and not can_mask):
			return PolicyDecision(
				allowed=False, action="block", reason_code="dlp_blocked", detail=f"Stopped by a data protection rule: {names}",
				triggered_rules=triggered, findings=found, _mode=decision._mode,
			)
		return replace(
			decision, action="log_only", reason_code=decision.reason_code or f"dlp_{action}", detail=decision.detail or f"Data protection rule: {names}",
			triggered_rules=triggered, findings=found, needs_mask=action == "mask",
		)

	async def mask_and_check(self, request: Any, config: PolicyConfig, decision: "PolicyDecision", evaluate: Any) -> tuple[Any, "PolicyDecision"]:
		"""When a rule masks, the request with its matches replaced. It is checked again as it will be sent: a match that could
		not be replaced (inside encoded JSON, say) stops the request."""
		if not (decision.allowed and decision.needs_mask):
			return request, decision
		rules = [r for r in config.dlp_rules if r.action == "mask"]
		masked = type(request).model_validate(_mask_strings(request.model_dump(exclude_unset=True), rules))
		again = await evaluate(masked)
		return (masked, decision) if again.allowed else (request, again)

	async def _evaluate_off_loop(self, model: str, text: str, config: PolicyConfig) -> PolicyDecision:
		"""Presidio's NLP pass takes tens of milliseconds and would stall every other request on the event loop."""
		if presidio_service.is_enabled():
			decision = await asyncio.to_thread(self._evaluate, model, text, config)
		else:
			decision = self._evaluate(model=model, text=text, config=config)
		return await self._ask_plugins(decision, text, config)

	async def _ask_plugins(self, decision: "PolicyDecision", text: str, config: PolicyConfig) -> "PolicyDecision":
		"""An org's WebAssembly plugins can add a restriction, never lift one: they are asked only when the built-in rules allowed the
		request outright, and a plugin that fails counts as a hit (it blocks under enforce), never as an allow."""
		mode = config.enforcement_mode.lower().strip()
		if mode == "off" or decision.action != "allow" or not config.wasm_plugins or config.org_id is None:
			return decision
		from app.services import policy_plugins

		finding = await policy_plugins.run_plugins(config.org_id, config.wasm_plugins, text)
		if finding is None:
			return decision
		reason = f"wasm_plugin_error:{finding.name}" if finding.failed else f"wasm_plugin:{finding.name}"
		detail = (
			f"The policy plugin '{finding.name}' could not give a verdict, so the request was not allowed."
			if finding.failed else f"The policy plugin '{finding.name}' blocked this request."
		)
		return self._decision_for_violation(mode=mode, reason_code=reason, detail=detail, triggered_rules=["wasm_plugin"])

	def chat_text(self, request: ChatCompletionRequest) -> str:
		"""All the text policy and classification inspect. Raises PolicyScanLimitExceeded on an oversized request."""
		return self._extract_chat_text(request)

	@staticmethod
	def embedding_text(request: EmbeddingRequest) -> str:
		if isinstance(request.input, list):
			return "\n".join(str(item) for item in request.input)
		return str(request.input)

	def pii_entities_found(self, text: str, config: PolicyConfig) -> list[str]:
		"""Every distinct kind of PII in the text (first-seen order), for classification.

		Empty when the org turned PII detection off. Blocking uses ``_pii_hit``, which stops at the first hit;
		classification needs them all.
		"""
		if not config.pii_detection_enabled:
			return []
		found: list[str] = []
		if presidio_service.is_enabled():
			entities = config.pii_entities or settings.PRESIDIO_ENTITIES
			for result in presidio_service.analyze(text, entities=entities):
				if result.score >= settings.PRESIDIO_SCORE_THRESHOLD and result.entity_type not in found:
					found.append(result.entity_type)
			return found
		return pii_detection.entities(text, pii_detection.selected_kinds(config.pii_entities))

	async def evaluate_embedding_request(
		self,
		request: EmbeddingRequest,
		config: PolicyConfig | None = None,
	) -> PolicyDecision:
		return await self.evaluate_text_request(request.model, self.embedding_text(request), config)

	async def evaluate_text_request(
		self, model: str, text: str, config: PolicyConfig | None = None, *, can_mask: bool = False, injection_text: str | None = None,
	) -> PolicyDecision:
		"""Policy for any request whose content is plain text: allowlist, keywords, PII, then the injection check.

		``injection_text`` is what the model reads, when that is less than ``text``: the other rules still read all of ``text``.
		"""
		cfg = config or PolicyConfig.from_settings()
		decision = await self._evaluate_off_loop(model=model, text=text, config=cfg)
		if not self._skip_injection(decision, cfg):
			decision = await self._check_injection_async(text if injection_text is None else injection_text, cfg) or decision
		return await self._apply_dlp_off_loop(decision, text, cfg, can_mask)

	@staticmethod
	def _skip_injection(decision: "PolicyDecision", config: "PolicyConfig") -> bool:
		"""Return True when the async injection check should be bypassed."""
		return (
			not decision.allowed
			or not config.prompt_injection_detection_enabled
			or config.enforcement_mode.lower().strip() == "off"
		)

	async def _check_injection_async(
		self, text: str, config: PolicyConfig
	) -> PolicyDecision | None:
		"""ML injection check; returns a decision on hit, None if safe."""
		from app.services.prompt_injection_service import injection_detector

		is_injection, score = await injection_detector.detect(text)
		if not is_injection:
			return None
		mode = config.enforcement_mode.lower().strip()
		return self._decision_for_violation(
			mode=mode,
			reason_code="prompt_injection_detected",
			detail=f"Prompt injection detected (confidence: {score:.1%})",
			triggered_rules=["prompt_injection"],
		)

	def _evaluate(self, model: str, text: str, config: PolicyConfig) -> PolicyDecision:
		mode = config.enforcement_mode.lower().strip()
		if mode == "off":
			return PolicyDecision(allowed=True, action="allow", _mode=mode)

		triggered_rules: list[str] = []

		if self._model_is_blocked(model, config):
			triggered_rules.append("model_allowlist")
			return self._decision_for_violation(
				mode=mode,
				reason_code="model_not_allowed",
				detail="The requested model is not allowed by organization policy.",
				triggered_rules=triggered_rules,
			)

		keyword_hit = self._keyword_hit(text, config)
		if keyword_hit is not None:
			triggered_rules.append("blocked_keyword")
			return self._decision_for_violation(
				mode=mode,
				reason_code="blocked_keyword",
				detail=f"Request matched blocked keyword: {keyword_hit}",
				triggered_rules=triggered_rules,
			)

		pii_match = self._pii_hit(text, config)
		if pii_match is not None:
			triggered_rules.append("pii_detection")
			return self._decision_for_violation(
				mode=mode,
				reason_code="pii_detected",
				detail=f"Potential PII detected: {pii_match}",
				triggered_rules=triggered_rules,
			)

		return PolicyDecision(allowed=True, action="allow", _mode=mode)

	def evaluate_tool_call(self, tool_name: str, arguments: dict, config: PolicyConfig) -> PolicyDecision:
		"""Policy for an MCP tool call: block/allow patterns, then keyword and PII checks on the arguments, then the rules."""
		restricted = self._restricted_tool(tool_name, config)
		if restricted is not None and not restricted.allowed:
			return restricted
		decision = self._evaluate_tool_call(tool_name, arguments, config)
		if restricted is not None and decision.allowed:
			decision = replace(decision, action="log_only", reason_code=restricted.reason_code, triggered_rules=restricted.triggered_rules)
		return self._apply_dlp(decision, json.dumps(arguments, ensure_ascii=False, sort_keys=True), config, can_mask=False)

	@staticmethod
	def _restricted_tool(tool_name: str, config: PolicyConfig) -> PolicyDecision | None:
		"""The caller's credential and attribute rules, which hold whatever the enforcement mode. None when neither speaks."""
		mode = config.enforcement_mode.lower().strip()
		if config.caller_tools and not any(fnmatch.fnmatchcase(tool_name, p) for p in config.caller_tools):
			return PolicyDecision(
				allowed=False, action="block", reason_code="credential_scope", detail="This credential does not cover the tool.",
				triggered_rules=["credential_scope"], _mode=mode, enforced=True,
			)
		hits = [r for r in config.caller_rules if not r.tools or any(fnmatch.fnmatchcase(tool_name, p) for p in r.tools)]
		hit = next((r for r in hits if r.effect == "block"), hits[0] if hits else None)
		if hit is None:
			return None
		blocked = hit.effect == "block"
		return PolicyDecision(
			allowed=not blocked, action="block" if blocked else "log_only", reason_code="attribute_rule",
			detail=f"Access rule {hit.id}", triggered_rules=[f"attribute_rule:{hit.id}"], _mode=mode, enforced=blocked,
		)

	def _evaluate_tool_call(self, tool_name: str, arguments: dict, config: PolicyConfig) -> PolicyDecision:
		mode = config.enforcement_mode.lower().strip()
		if mode == "off":
			return PolicyDecision(allowed=True, action="allow", _mode=mode)

		if any(fnmatch.fnmatchcase(tool_name, p) for p in config.mcp_blocked_tools):
			return self._decision_for_violation(
				mode=mode, reason_code="tool_blocked",
				detail=f"Tool {tool_name} is blocked by organization policy.", triggered_rules=["mcp_blocked_tools"],
			)
		if config.mcp_allowed_tools and not any(fnmatch.fnmatchcase(tool_name, p) for p in config.mcp_allowed_tools):
			return self._decision_for_violation(
				mode=mode, reason_code="tool_not_allowed",
				detail=f"Tool {tool_name} is not on the organization's tool allowlist.", triggered_rules=["mcp_allowed_tools"],
			)

		text = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
		keyword_hit = self._keyword_hit(text, config)
		if keyword_hit is not None:
			return self._decision_for_violation(
				mode=mode, reason_code="blocked_keyword",
				detail=f"Tool arguments matched blocked keyword: {keyword_hit}", triggered_rules=["blocked_keyword"],
			)
		pii_match = self._pii_hit(text, config)
		if pii_match is not None:
			return self._decision_for_violation(
				mode=mode, reason_code="pii_detected",
				detail=f"Potential PII detected in tool arguments: {pii_match}", triggered_rules=["pii_detection"],
			)
		return PolicyDecision(allowed=True, action="allow", _mode=mode)

	def taint_violation(self, tool_name: str, config: PolicyConfig) -> PolicyDecision:
		"""A conversation that handled untrusted tool output demanded a side-effect tool via tool_choice."""
		return self._decision_for_violation(
			mode=config.enforcement_mode.lower().strip(),
			reason_code="tool_taint_forced_sink",
			detail=f"Tool {tool_name} has side effects and cannot be forced after untrusted tool output.",
			triggered_rules=["tool_taint"],
		)

	def tool_sink_violation(self, reason_code: str, detail: str) -> PolicyDecision:
		"""A side-effect tool refused by taint tracking. A block in every enforcement mode: the trust rule is the switch."""
		return self._decision_for_violation(mode="enforce", reason_code=reason_code, detail=detail, triggered_rules=["tool_taint"])

	def _decision_for_violation(
		self,
		mode: str,
		reason_code: str,
		detail: str,
		triggered_rules: list[str],
	) -> PolicyDecision:
		if mode == "log_only":
			return PolicyDecision(
				allowed=True,
				action="log_only",
				reason_code=reason_code,
				detail=detail,
				triggered_rules=triggered_rules,
				_mode=mode,
			)
		return PolicyDecision(
			allowed=False,
			action="block",
			reason_code=reason_code,
			detail=detail,
			triggered_rules=triggered_rules,
			_mode=mode,
		)

	def _model_is_blocked(self, model: str, config: PolicyConfig) -> bool:
		if config.routing_mode == "enforce" and model.startswith("cap:"):
			return False  # a capability request names no model yet; routing checks the allowlist on the one it picks
		allowlist = {item.strip() for item in config.allowed_models if item.strip()}
		if not allowlist:
			return False
		return model not in allowlist

	def is_model_on_allowlist(self, model: str, config: PolicyConfig) -> bool:
		"""True if there is no allowlist (empty = no model restriction) or model is listed.

		Matches :meth:`_model_is_blocked` / runtime chat policy checks (exact string match).
		"""
		return not self._model_is_blocked(model, config)

	def _keyword_hit(self, text: str, config: PolicyConfig) -> str | None:
		blocked_keywords = [kw.strip() for kw in config.blocked_keywords if kw.strip()]
		text_lc = text.lower()
		for keyword in blocked_keywords:
			if keyword.lower() in text_lc:
				return keyword
		return None

	def _pii_hit(self, text: str, config: PolicyConfig, *, redaction_requested: bool = False) -> str | None:
		if not (config.pii_detection_enabled or redaction_requested):
			return None
		if presidio_service.is_enabled():
			entities = config.pii_entities or settings.PRESIDIO_ENTITIES
			results = presidio_service.analyze(text, entities=entities)
			for result in results:
				if result.score >= settings.PRESIDIO_SCORE_THRESHOLD:
					return result.entity_type
			return None
		kinds = pii_detection.entities(text, pii_detection.selected_kinds(config.pii_entities))
		return kinds[0] if kinds else None

	@staticmethod
	def _injection_hit(text: str) -> Optional[str]:
		for pattern in _INJECTION_PATTERNS:
			if pattern.search(text):
				return "prompt_injection"
		return None

	def _redact_pii(self, text: str, config: PolicyConfig) -> str:
		if presidio_service.is_enabled():
			entities = config.pii_entities or settings.PRESIDIO_ENTITIES
			results = presidio_service.analyze(text, entities=entities)
			# Filter by score threshold and sort by start DESC to avoid index shift
			hits = [r for r in results if r.score >= settings.PRESIDIO_SCORE_THRESHOLD]
			hits_sorted = sorted(hits, key=lambda r: r.start, reverse=True)
			redacted = text
			for hit in hits_sorted:
				redacted = redacted[:hit.start] + "[REDACTED]" + redacted[hit.end:]
			return redacted
		return pii_detection.redact(text, pii_detection.selected_kinds(config.pii_entities))

	def evaluate_response(self, response_text: str, config: "PolicyConfig") -> "PolicyDecision":
		"""The rules that read answers, then the response guardrails on what is left after masking."""
		normalized, findings = dlp_engine.scan(response_text, config.dlp_rules, "answers")
		action = dlp_engine.strongest(findings)
		if action is None:
			return self._evaluate_guardrails(response_text, config)
		found = dlp_check.entries(normalized, findings)
		if action == "block":
			return PolicyDecision(
				allowed=False, action="block", reason_code="dlp_blocked", detail="Stopped by a data protection rule",
				findings=found, enforced=True,
			)
		masked = dlp_engine.mask(normalized, findings) if action == "mask" else None
		decision = self._evaluate_guardrails(masked or response_text, config)
		return replace(decision, findings=found, redacted_text=decision.redacted_text or masked)

	def _evaluate_guardrails(self, response_text: str, config: "PolicyConfig") -> "PolicyDecision":
		"""Clean what would leak or run, then judge what is left."""
		if not config.response_guardrails_enabled:
			return PolicyDecision(allowed=True)
		cleaned, found = response_checks.clean(response_text, config.response_checks, config.response_link_hosts)
		decision = self._judge_answer(cleaned, config)
		if not found or not decision.allowed:
			return decision
		return replace(decision, redacted_text=decision.redacted_text or cleaned, reason_code=decision.reason_code or "response_cleaned")

	def _judge_answer(self, response_text: str, config: "PolicyConfig") -> "PolicyDecision":
		"""
		Evaluate policy on response text (after LLM completion).
		Returns PolicyDecision with allowed=True if no violation.
		If response_pii_redact=True and PII found, returns PolicyDecision with
		allowed=True but sets redacted_text on the decision.
		"""
		# Check blocked keywords in response
		if hasattr(config, 'blocked_keywords') and config.blocked_keywords:
			for kw in config.blocked_keywords:
				if kw.lower() in response_text.lower():
					return PolicyDecision(
						allowed=False,
						action="block",
						reason_code="response_keyword_blocked",
						detail="Blocked keyword found in response",
					)

		# Check PII in response
		# Asking for redaction is asking for detection, whatever the request-side PII setting says
		pii_entity = self._pii_hit(response_text, config, redaction_requested=config.response_pii_redact)
		if pii_entity:
			if config.response_pii_redact:
				redacted = self._redact_pii(response_text, config)
				decision = PolicyDecision(allowed=True)
				decision.redacted_text = redacted
				decision.reason_code = "response_pii_detected"
				return decision
			else:
				return PolicyDecision(
					allowed=False,
					action="block",
					reason_code="response_pii_detected",
					detail=f"PII detected in response: {pii_entity}",
				)

		return PolicyDecision(allowed=True)

	def _extract_chat_text(self, request: ChatCompletionRequest) -> str:
		parts: list[str] = []
		for message in request.messages:
			content = message.content
			if isinstance(content, str):
				parts.append(content)
			else:
				for item in content or []:
					if isinstance(item, str):
						parts.append(item)
					elif isinstance(item, dict):
						text_value = item.get("text")
						if isinstance(text_value, str):
							parts.append(text_value)
			# Pass-through fields (tool_calls, name, tool_call_id, ...) are forwarded upstream
			# verbatim, so every string in them is scanned, including JSON-encoded arguments.
			_collect_strings(message.model_extra, parts)
		# Request-level pass-through fields (tools, response_format, ...) and stop sequences are read
		# by the model too.
		_collect_strings(request.model_extra, parts)
		_collect_strings(request.stop, parts)
		return "\n".join(parts)


_NEVER_MASKED = frozenset({"model", "role", "type", "id", "tool_call_id"})


def _mask_strings(value: Any, rules: list) -> Any:
	"""A copy of ``value`` with what the masking rules find replaced in every string it carries. Inline files are left as they are."""
	if isinstance(value, str):
		if value.startswith("data:"):
			return value
		normalized, findings = dlp_engine.scan(value, rules, "prompts")
		return dlp_engine.mask(normalized, findings) if findings else value
	if isinstance(value, list):
		return [_mask_strings(item, rules) for item in value]
	if isinstance(value, dict):
		kind = value.get("type")
		if kind in ("thinking", "redacted_thinking", "reasoning"):  # signed by the provider: a changed block is refused, so a match in one stops the request
			return value
		kept = _NEVER_MASKED | {"tool_use_id", "signature"} | ({"data"} if kind == "base64" else set())
		return {key: item if key in kept else _mask_strings(item, rules) for key, item in value.items()}
	return value


_MAX_JSON_LAYERS = 8  # JSON-inside-a-string nesting we will unwrap
_MAX_SCAN_NODES = 50_000
_UNICODE_ESCAPE = re.compile('\\\\u([0-9a-fA-F]{4})')


class PolicyScanLimitExceeded(Exception):
	"""The request is too large to scan completely; policy fails closed rather than scanning part of it."""


def _valid_plugins(value: Any) -> list[dict]:
	"""Only well-formed entries; anything else in a stored policy is dropped rather than trusted."""
	plugins = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, dict) and all(isinstance(item.get(k), str) and item[k] for k in ("id", "name", "sha256")):
			plugins.append({"id": item["id"], "name": item["name"], "sha256": item["sha256"]})
	return plugins


def collect_strings(value: Any, out: list[str]) -> None:
	"""Public name for the scanner every modality uses to read the text of a structured request."""
	_collect_strings(value, out)


def _collect_strings(value: Any, out: list[str]) -> None:
	"""Append every piece of text in a nested structure that the upstream model will read.

	Walks iteratively (no recursion limit to hide behind). Covers dict keys, numbers, JSON-encoded
	strings (decoded, including strings inside strings) and unicode escapes (decoded even when the
	JSON is malformed), because a regex over the raw string misses text the model sees after
	decoding. Exhausting the node budget raises PolicyScanLimitExceeded (fail closed).
	"""
	stack: list[tuple[Any, int]] = [(value, 0)]
	visited = 0
	while stack:
		current, layer = stack.pop()
		visited += 1
		if visited > _MAX_SCAN_NODES:
			raise PolicyScanLimitExceeded("request has too many fields to scan against policy")
		if current is None or isinstance(current, bool):
			continue
		if isinstance(current, (int, float)):
			out.append(str(current))
		elif isinstance(current, str):
			out.append(current)
			unescaped = _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), current)
			if unescaped != current:
				out.append(unescaped)
			if layer < _MAX_JSON_LAYERS:
				try:
					stack.append((json.loads(current), layer + 1))
				except (ValueError, RecursionError):
					pass
		elif isinstance(current, dict):
			for key, item in current.items():
				stack.append((str(key), layer))
				stack.append((item, layer))
		elif isinstance(current, (list, tuple)):
			stack.extend((item, layer) for item in current)

policy_service = PolicyService()
