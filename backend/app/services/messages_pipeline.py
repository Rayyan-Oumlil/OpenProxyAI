"""POST /v1/messages: the Anthropic Messages shape, admitted, checked, priced and logged like every other request.

It has its own pipeline because its body is forwarded as it was sent and its stream is Anthropic's; the admission steps are
the shared ones (``request_gate.admit``), so it cannot skip policy, rate limits or budgets.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import litellm
from fastapi import BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.api_key import ApiKey
from app.models.user import User
from app.schemas.messages import MessagesRequest
from app.services import llm_service as ls
from app.services import messages_shape as shape
from app.services import messages_upstream as upstream
from app.services.classification_service import DATA_CLASS_HEADER, Classification, InvalidDataClass, classify_text
from app.services.modality_pipeline import _team_budget
from app.services.policy_service import PolicyScanLimitExceeded, policy_service
from app.services.request_gate import admit
from app.services.routing_service import RoutingDecision
from app.services.spend_holds import SpendHold, estimate_cost_usd
from app.services.stage_timing import StageTimer, timer_for_request
from app.utils.logging import get_logger

logger = get_logger(__name__)

PROVIDER = "anthropic"


def model_name(model: str) -> str:
	"""Coding agents send the bare model name; ``anthropic/name`` is accepted too. Anything else is a 400."""
	provider, _, name = model.rpartition("/")
	if provider not in ("", PROVIDER) or not name:
		raise HTTPException(status_code=400, detail="The Messages route serves Anthropic models only")
	return name


def _session_id(request: Request) -> str | None:
	"""One task reads as one trace: our own header, or the one Claude Code sends."""
	if own := ls._parse_session_id_header(request):
		return own
	agent = (request.headers.get("x-claude-code-session-id") or "").strip()
	return agent if agent and len(agent) <= 64 and agent.isprintable() else None


def estimate_input_tokens(text: str) -> int:
	return len(text) // 4 + 1


@dataclass
class _Call:
	"""One admitted request, and what has to be recorded about it however it ends."""

	redis: Redis
	user: User
	api_key: ApiKey
	request_id: uuid.UUID
	background_tasks: BackgroundTasks
	model: str
	timer: StageTimer
	start: float
	labels: dict[str, str] | None
	session_id: str | None
	team_id: uuid.UUID | None
	policy_metadata: dict | None = None
	classification: Classification | None = None
	routing: RoutingDecision | None = None
	hold: SpendHold | None = None
	rl_headers: dict[str, str] = field(default_factory=dict)
	provider_key_id: uuid.UUID | None = None

	def metadata(self) -> dict:
		out = {**(self.policy_metadata or {}), "modality": "messages"}
		if self.classification is not None:
			out["data_class"] = self.classification.as_metadata()
		if self.routing is not None:
			out["routing"] = self.routing.as_metadata()
		if stages := self.timer.as_list():
			out["stages"] = stages
		if self.session_id:
			out["session_id"] = self.session_id
		return out

	def entry(self, status_code: int, usage: dict[str, int], cost: Decimal, error: str | None) -> dict[str, Any]:
		prompt = sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
		return dict(
			redis=self.redis, request_id=self.request_id, org_id=self.user.org_id, user_id=self.user.id, api_key_id=self.api_key.id,
			model=self.model, provider=PROVIDER, prompt_tokens=prompt, completion_tokens=usage.get("output_tokens", 0), cost_usd=cost,
			latency_ms=int((time.perf_counter() - self.start) * 1000), ttft_ms=None, status_code=status_code, error_message=error,
			request_metadata=self.metadata(), labels=self.labels, team_id=self.team_id, provider_key_id=self.provider_key_id,
			hold=self.hold,
		)

	def price(self, usage: dict[str, int]) -> Decimal:
		written, read = usage.get("cache_creation_input_tokens", 0), usage.get("cache_read_input_tokens", 0)
		prompt = usage.get("input_tokens", 0) + written + read
		completion = usage.get("output_tokens", 0)
		if not prompt and not completion:
			return Decimal("0")
		try:
			costs = litellm.cost_per_token(
				model=self.model, prompt_tokens=prompt, completion_tokens=completion,
				cache_creation_input_tokens=written, cache_read_input_tokens=read,
			)
			return Decimal(str(sum(costs))).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
		except Exception as exc:  # noqa: BLE001  (LiteLLM raises plain exceptions for a model it does not know)
			logger.warning("Could not price a messages call: %s", exc)
			self.policy_metadata = {**(self.policy_metadata or {}), "cost_estimated": True}
			return Decimal(str(settings.UNPRICED_CALL_COST_USD))

	def record(self, status_code: int, usage: dict[str, int] | None = None, cost: Decimal = Decimal("0"), error: str | None = None) -> None:
		"""Written when the response has been sent, so every path that calls this must return one."""
		self.background_tasks.add_task(ls.log_request, **self.entry(status_code, usage or {}, cost, error))

	def headers(self) -> dict[str, str]:
		return {
			"X-OpenProxyAI-Request-Id": str(self.request_id), "X-OpenProxyAI-Provider": PROVIDER, "X-OpenProxyAI-Model": self.model,
			"X-OpenProxyAI-Gateway-Error": "false", **self.rl_headers,
		}


async def _admit(call: _Call, request: MessagesRequest, db: AsyncSession, http_request: Request) -> tuple[dict[str, Any], Any, JSONResponse | None]:
	"""(the body to send, the org's policy, the refusal to answer with instead)."""
	body = request.model_dump(exclude_unset=True)
	text = shape.text_of(body)
	team_budget = await _team_budget(db, call.user, call.team_id) if call.team_id is not None else None
	config_seen: Any = None

	async def evaluate(config: Any) -> Any:
		nonlocal body, text, config_seen
		config_seen = config
		decision = await policy_service.evaluate_text_request(call.model, text, config, can_mask=True)

		async def check(masked: MessagesRequest) -> Any:
			return await policy_service.evaluate_text_request(call.model, shape.text_of(masked.model_dump(exclude_unset=True)), config)

		masked, decision = await policy_service.mask_and_check(request, config, decision, check)
		body = masked.model_dump(exclude_unset=True)
		text = shape.text_of(body)
		call.policy_metadata = decision.as_metadata()
		return decision

	async def classify(config: Any) -> Classification:
		try:
			call.classification = await classify_text(None if shape.has_unreadable(body) else text, config, http_request.headers.get(DATA_CLASS_HEADER))
		except InvalidDataClass as exc:
			raise HTTPException(status_code=400, detail=str(exc)) from exc
		return call.classification

	async def route(config: Any, classified: Classification) -> RoutingDecision:
		candidates, region = await ls.llm_service.routing_inputs(db, call.user.org_id, config)
		call.routing = ls.route_decision(candidates, region, config, classified.data_class, call.model)
		return call.routing

	async def between(_config: Any, _classification: Any, _routing: Any) -> Decimal | None:
		return team_budget

	gate = await admit(
		db=db, redis=call.redis, user=call.user, model_of=lambda: call.model, timer=call.timer, evaluate=evaluate, classify=classify,
		route=route, between=between, estimate_tokens=estimate_input_tokens(text), team_id=call.team_id,
		estimate_cost=lambda: estimate_cost_usd(call.model, estimate_input_tokens(text), request.max_tokens or settings.BUDGET_HOLD_COMPLETION_TOKENS),
	)
	call.hold = gate.hold
	call.rl_headers = gate.rl_headers or {}
	if gate.refusal is not None:
		call.record(gate.refusal.status_code, error=gate.error or "refused")
		detail = gate.error.replace(":", ": ") if gate.error else "Refused by the gateway"
		return body, config_seen, shape.error_response(gate.refusal.status_code, detail, call.rl_headers)
	return body, config_seen, None


async def _open(call: _Call, db: AsyncSession, body: dict[str, Any], http_request: Request) -> tuple[Any, Any]:
	retries = ls._parse_retries_header(http_request)
	keys = await ls.llm_service._select_provider_keys(
		db, call.user.org_id, PROVIDER, model=body["model"], redis=call.redis, max_attempts=retries,
		only_key_id=call.routing.key_id if call.routing is not None and call.routing.mode == "enforce" else None,
	)
	keys = [key for key in keys if key.api_key != "claude-subscription"]
	if not keys:
		raise HTTPException(status_code=503, detail="The Messages route needs an Anthropic API key. A Claude subscription cannot serve it.")

	async def send(api_key: str) -> Any:
		return await upstream.send(api_key, body, http_request.headers.get("anthropic-version"), http_request.headers.get("anthropic-beta"), http_request.url.query)

	with call.timer.stage("upstream"):
		opened, fallbacks, call.provider_key_id = await ls.llm_service._execute_with_fallback(keys, send, call.model, tag=" (messages)", redis=call.redis)
	if fallbacks:
		call.policy_metadata = {**(call.policy_metadata or {}), "fallback_count": fallbacks}
	return opened


async def _answer(call: _Call, client: Any, response: Any, config: Any) -> Response:
	try:
		await response.aread()
		body = response.json()
	finally:
		await upstream.close(client, response)
	usage = shape.usage_of([{"type": "message_delta", "usage": body.get("usage")}])
	cost = call.price(usage)
	if call.hold is not None:
		await call.hold.settle(cost)  # before the response: the caller's next request must see this spend
	if config.checks_answers:
		found: list[dict] = []
		replacements, blocked = shape.check_answer(shape.blocks_of_body(body), shape.calls_of_body(body), config, found)
		call.policy_metadata = ls._with_findings(call.policy_metadata, found)
		if blocked:
			call.record(446, usage, cost, f"response_policy_violation:{blocked}")
			return shape.error_response(446, f"The answer was blocked: {blocked}", call.rl_headers)
		body = shape.rewrite_body(body, replacements)
	call.record(200, usage, cost)
	return JSONResponse(content=body, headers={**call.headers(), "X-OpenProxyAI-Cost-USD": f"{cost:.6f}"})


async def _events(response: Any) -> AsyncIterator[tuple[bytes, dict[str, Any] | None]]:
	buffer = b""
	async for chunk in response.aiter_bytes():
		buffer += chunk.replace(b"\r\n", b"\n")
		while b"\n\n" in buffer:
			raw, buffer = buffer.split(b"\n\n", 1)
			yield raw + b"\n\n", shape.parse_event(raw)


def _stream(call: _Call, client: Any, response: Any, config: Any) -> Response:
	"""Sent as it arrives, unless answers are checked: then it is held until complete, checked whole, and only then sent."""
	seen: list[dict[str, Any]] = []
	state = {"completed": False, "recorded": False}

	def usage_and_cost() -> tuple[dict[str, int], Decimal]:
		usage = shape.usage_of(seen)
		said = sum(len(text) for _, text in shape.blocks_of_stream(seen).values())
		if said:  # the output figure arrives last: a stream cut short has only what was produced to go by
			usage = {**usage, "output_tokens": max(usage.get("output_tokens", 0), said // 4)}
		return usage, call.price(usage)

	def record(status_code: int, error: str | None = None) -> None:
		if state["recorded"]:
			return
		state["recorded"] = True
		usage, cost = usage_and_cost()
		ls._log_detached(**call.entry(status_code, usage, cost, error))  # a client that left never runs background tasks

	async def settle() -> None:
		if call.hold is not None:
			await call.hold.settle(usage_and_cost()[1])

	async def body() -> AsyncIterator[bytes]:
		held: list[dict[str, Any]] = []
		try:
			async for raw, event in _events(response):
				if event is None:
					continue
				seen.append(event)
				if not config.checks_answers or event["type"] == "ping":
					if event["type"] == "message_stop":
						await settle()  # before the last event: the caller may send the next request at once
						state["completed"] = True
					yield raw
				else:
					held.append(event)
			if config.checks_answers:
				found: list[dict] = []
				replacements, blocked = shape.check_answer(shape.blocks_of_stream(held), shape.calls_of_stream(held), config, found)
				call.policy_metadata = ls._with_findings(call.policy_metadata, found)
				await settle()
				state["completed"] = True
				if blocked:
					record(446, f"response_policy_violation:{blocked}")
					yield shape.sse(shape.error_body(446, f"The answer was blocked: {blocked}"))
					return
				for event in shape.rewrite_stream(held, replacements):
					yield shape.sse(event)
		except Exception as exc:
			logger.error("Messages stream failed for request %s: %s", call.request_id, exc)
			record(502, str(exc))
			yield shape.sse(shape.error_body(502, ls._provider_error_public_detail(exc)))

	async def close() -> None:
		try:
			record(200 if state["completed"] else 499, None if state["completed"] else "client_disconnected")
		finally:
			await upstream.close(client, response)

	return ls._AccountedStreamingResponse(body(), on_close=close, media_type="text/event-stream", headers=call.headers())


async def serve_messages(
	request: MessagesRequest,
	*,
	db: AsyncSession,
	redis: Redis,
	user: User,
	api_key: ApiKey,
	request_id: uuid.UUID,
	background_tasks: BackgroundTasks,
	http_request: Request,
) -> Response:
	start = time.perf_counter()
	call: _Call | None = None
	streaming = False
	try:
		name = model_name(request.model)
		if (request.model_extra or {}).get("mcp_servers"):
			raise HTTPException(status_code=400, detail="mcp_servers is not allowed: connect tools through the gateway's MCP endpoint")
		request = request.model_copy(update={"model": name})
		call = _Call(
			redis=redis, user=user, api_key=api_key, request_id=request_id, background_tasks=background_tasks, model=f"{PROVIDER}/{name}",
			timer=timer_for_request(http_request, start), start=start, labels=ls._parse_labels(http_request),
			session_id=_session_id(http_request),
			team_id=getattr(api_key, "team_id", None) or ls._parse_team_id(http_request),
		)
		body, config, refusal = await _admit(call, request, db, http_request)
		if refusal is not None:
			return refusal
		client, response = await _open(call, db, body, http_request)
		if request.stream:
			result = _stream(call, client, response, config)
			streaming = True  # the stream now owns the budget hold
			return result
		return await _answer(call, client, response, config)
	except PolicyScanLimitExceeded:
		if call is not None:
			call.record(446, error="policy_blocked:scan_limit_exceeded")
		return shape.error_response(446, "The request is too large to scan completely, so it was refused.")
	except upstream.UpstreamError as exc:
		call.record(exc.status_code, error=str(exc))
		content = exc.body if isinstance(exc.body, dict) and exc.body.get("type") == "error" else shape.error_body(exc.status_code, str(exc))
		return JSONResponse(status_code=exc.status_code, content=content, headers={**call.rl_headers, "X-OpenProxyAI-Gateway-Error": "false"})
	except HTTPException as exc:
		detail = exc.detail.get("detail") or str(exc.detail) if isinstance(exc.detail, dict) else str(exc.detail)
		if call is not None:
			call.record(exc.status_code, error=detail)
		return shape.error_response(exc.status_code, detail, {**(call.rl_headers if call else {}), **(exc.headers or {})})
	except Exception as exc:
		logger.error("Provider error for messages %s: %s", request_id, exc)
		if call is not None:
			call.record(502, error=str(exc))
		return shape.error_response(502, ls._provider_error_public_detail(exc), call.rl_headers if call else None)
	finally:
		if call is not None and call.hold is not None and not streaming:
			await call.hold.release()  # nothing to do once settled
