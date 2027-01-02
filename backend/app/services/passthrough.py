"""Requests forwarded to the provider in its own shape: Anthropic Messages and OpenAI's streamed Responses.

Their bodies are sent on as they came and their streams are the provider's own, so neither fits the other pipelines. The
admission steps are the shared ones (``request_gate.admit``), so they cannot skip policy, rate limits or budgets. A
``Dialect`` says only what differs: how to read a request and an answer, how to call the provider, how to say no.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, NamedTuple

import httpx
import litellm
from fastapi import BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.api_key import ApiKey
from app.models.user import User
from app.services import claude_plan
from app.services import llm_service as ls
from app.services import messages_shape as shape
from app.services import messages_upstream as upstream
from app.services.classification_service import DATA_CLASS_HEADER, Classification, InvalidDataClass, classify_text
from app.services.modality_pipeline import _team_budget
from app.services.payload_capture import capture_payload, should_capture
from app.services.policy_service import PolicyConfig, PolicyScanLimitExceeded, policy_service
from app.services.provider_client import ProviderEndpoint
from app.services.request_gate import admit
from app.services.routing_service import RoutingDecision
from app.services.spend_holds import SpendHold, estimate_cost_usd
from app.services.stage_timing import StageTimer, timer_for_request
from app.utils.logging import get_logger

logger = get_logger(__name__)


class Transcript(NamedTuple):
	"""How to read what a call says, for an organization that keeps prompts."""

	prompt: Callable[[dict], str]  # what the person typed, from the request as sent
	streamed: Callable[[list[dict]], str]  # the reply's words, from the events the caller was given
	whole: Callable[[dict], str]  # the same, from an unstreamed answer


@dataclass(frozen=True)
class Dialect:
	name: str
	provider: str
	text_of: Callable[[dict], str]  # what policy reads in a request
	unreadable: Callable[[Any, dict], bool]  # (request, body) -> it carries something the rules cannot read
	send: Callable[[str, ProviderEndpoint | None, dict, Request], Awaitable[tuple[httpx.AsyncClient, httpx.Response]]]
	usage_of: Callable[[list[dict]], dict[str, int]]  # prompt (cached included), completion, cache_write, cache_read
	said_length: Callable[[list[dict]], int]  # characters produced so far, for a stream that ended before its usage
	check: Callable[[list[dict], PolicyConfig, list[dict]], tuple[dict, str | None]]  # (events, config, found) -> (replacements, blocked)
	rewrite: Callable[[list[dict], dict], list[dict]]
	is_last: Callable[[dict], bool]
	error_response: Callable[[int, str, dict | None], JSONResponse]
	stream_error: Callable[[int, str], bytes]
	provider_error: Callable[[upstream.UpstreamError], dict]
	key_missing: str
	answer_body: Callable[[dict, PolicyConfig, list[dict]], tuple[dict, str | None]] | None = None  # for an API also served unstreamed
	injection_text_of: Callable[[dict], str] | None = None  # what the model reads, when that is less than ``text_of``
	send_as_caller: Callable[[dict, Request], Awaitable[tuple[httpx.AsyncClient, httpx.Response]]] | None = None  # the caller's own credential
	parse: Callable[[bytes], dict | None] = shape.parse_event  # one stream event, with a ``type``
	encode: Callable[[dict], bytes] = shape.sse
	transcript: Transcript | None = None  # without one, this API's prompts are never saved


def _session_id(request: Request) -> str | None:
	"""One task reads as one trace: our own header, or the one a coding agent sends (Claude Code, Codex)."""
	if own := ls._parse_session_id_header(request):
		return own
	agent = (request.headers.get("x-claude-code-session-id") or request.headers.get("session-id") or "").strip()
	return agent if agent and len(agent) <= 64 and agent.isprintable() else None


def estimate_input_tokens(text: str) -> int:
	return len(text) // 4 + 1


@dataclass
class _Call:
	"""One admitted request, and what has to be recorded about it however it ends."""

	dialect: Dialect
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
	prompt_estimate: int = 0
	plan: bool = False  # sent on with the caller's Claude plan login: no stored key, nothing to charge
	own_key: bool = False  # sent on with the caller's own API key: their account pays, and the cost is still recorded

	@property
	def as_caller(self) -> bool:
		return self.plan or self.own_key

	def metadata(self) -> dict:
		out = {**(self.policy_metadata or {}), "modality": self.dialect.name}
		if self.classification is not None:
			out["data_class"] = self.classification.as_metadata()
		if self.routing is not None:
			out["routing"] = self.routing.as_metadata()
		if stages := self.timer.as_list():
			out["stages"] = stages
		if self.session_id:
			out["session_id"] = self.session_id
		if self.as_caller:
			out["billing"] = "claude_plan" if self.plan else "own_key"
		return out

	def entry(self, status_code: int, usage: dict[str, int], cost: Decimal, error: str | None) -> dict[str, Any]:
		return dict(
			redis=self.redis, request_id=self.request_id, org_id=self.user.org_id, user_id=self.user.id, api_key_id=self.api_key.id,
			model=self.model, provider=self.dialect.provider, prompt_tokens=usage.get("prompt", 0), completion_tokens=usage.get("completion", 0), cost_usd=cost,
			latency_ms=int((time.perf_counter() - self.start) * 1000), ttft_ms=None, status_code=status_code, error_message=error,
			request_metadata=self.metadata(), labels=self.labels, team_id=self.team_id, provider_key_id=self.provider_key_id,
			hold=self.hold,
		)

	def price(self, usage: dict[str, int]) -> Decimal:
		written, read = usage.get("cache_write", 0), usage.get("cache_read", 0)
		prompt, completion = usage.get("prompt", 0), usage.get("completion", 0)
		if self.plan or not (prompt or completion):
			return Decimal("0")
		try:
			costs = litellm.cost_per_token(
				model=self.model, prompt_tokens=prompt, completion_tokens=completion,
				cache_creation_input_tokens=written, cache_read_input_tokens=read,
			)
			return Decimal(str(sum(costs))).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
		except Exception as exc:  # noqa: BLE001  (LiteLLM raises plain exceptions for a model it does not know)
			logger.warning("Could not price a %s call: %s", self.dialect.name, exc)
			self.policy_metadata = {**(self.policy_metadata or {}), "cost_estimated": True}
			return Decimal(str(settings.UNPRICED_CALL_COST_USD))

	def record(self, status_code: int, usage: dict[str, int] | None = None, cost: Decimal = Decimal("0"), error: str | None = None) -> None:
		"""Written when the response has been sent, so every path that calls this must return one."""
		self.background_tasks.add_task(ls.log_request, **self.entry(status_code, usage or {}, cost, error))

	def to_save(self, config: PolicyConfig, sent: dict, answer: Any, *, streamed: bool) -> tuple | None:
		"""``capture_payload``'s arguments for this call, if the organization keeps prompts and it may be kept."""
		saved = self.dialect.transcript
		if saved is None or self.classification is None or not should_capture(
			sample_rate=config.payload_capture_sample_rate, data_class=self.classification.data_class, ceiling=settings.PAYLOAD_CAPTURE_MAX_DATA_CLASS,
		):
			return None
		typed, said = saved.prompt(sent), saved.streamed(answer) if streamed else saved.whole(answer)
		return (self.user.org_id, self.request_id, [{"role": "user", "content": typed}], said) if typed and said else None

	def headers(self, upstream_headers: Any = None) -> dict[str, str]:
		return {
			**(claude_plan.relayed(upstream_headers) if self.as_caller and upstream_headers is not None else {}),
			"X-OpenProxyAI-Request-Id": str(self.request_id), "X-OpenProxyAI-Provider": self.dialect.provider, "X-OpenProxyAI-Model": self.model,
			"X-OpenProxyAI-Gateway-Error": "false", **self.rl_headers,
		}


async def _admit(
	call: _Call, request: Any, db: AsyncSession, http_request: Request, check: Callable[[Any, Any], None] | None, max_output: int | None,
) -> tuple[dict[str, Any], Any, JSONResponse | None]:
	"""(the body to send, the org's policy, the refusal to answer with instead)."""
	dialect = call.dialect
	body = request.model_dump(exclude_unset=True)
	text = dialect.text_of(body)
	team_budget = await _team_budget(db, call.user, call.team_id) if call.team_id is not None else None
	config_seen: Any = None

	async def evaluate(config: Any) -> Any:
		nonlocal body, text, config_seen
		config_seen = config
		if call.own_key and config.routing_mode == "enforce":  # the rules say which key sensitive data may use
			raise HTTPException(status_code=403, detail="This organization sends calls through its own keys, so an app's own API key cannot be used.")
		if check is not None:
			check(request, config)
		def read_by_model(sent: dict) -> str | None:
			return dialect.injection_text_of(sent) if dialect.injection_text_of is not None else None

		decision = await policy_service.evaluate_text_request(call.model, text, config, can_mask=True, injection_text=read_by_model(body))

		async def recheck(masked: Any) -> Any:
			sent = masked.model_dump(exclude_unset=True)
			return await policy_service.evaluate_text_request(call.model, dialect.text_of(sent), config, injection_text=read_by_model(sent))

		masked, decision = await policy_service.mask_and_check(request, config, decision, recheck)
		body = masked.model_dump(exclude_unset=True)
		text = dialect.text_of(body)
		call.policy_metadata = decision.as_metadata()
		return decision

	async def classify(config: Any) -> Classification:
		try:
			call.classification = await classify_text(None if dialect.unreadable(request, body) else text, config, http_request.headers.get(DATA_CLASS_HEADER))
		except InvalidDataClass as exc:
			raise HTTPException(status_code=400, detail=str(exc)) from exc
		return call.classification

	async def route(config: Any, classified: Classification) -> RoutingDecision:
		candidates, region = await ls.llm_service.routing_inputs(db, call.user.org_id, config)
		call.routing = ls.route_decision(candidates, region, config, classified.data_class, call.model)
		return call.routing

	async def between(_config: Any, _classification: Any, _routing: Any) -> Decimal | None:
		call.prompt_estimate = estimate_input_tokens(text)  # after masking: what is actually sent
		return team_budget

	gate = await admit(
		db=db, redis=call.redis, user=call.user, model_of=lambda: call.model, timer=call.timer, evaluate=evaluate, classify=classify,
		route=route, between=between, estimate_tokens=estimate_input_tokens(text), team_id=call.team_id,
		estimate_cost=lambda: Decimal("0") if call.plan else estimate_cost_usd(call.model, estimate_input_tokens(text), max_output or settings.BUDGET_HOLD_COMPLETION_TOKENS),
	)
	call.hold = gate.hold
	call.rl_headers = gate.rl_headers or {}
	if gate.refusal is not None:
		call.record(gate.refusal.status_code, error=gate.error or "refused")
		detail = gate.error.replace(":", ": ") if gate.error else "Refused by the gateway"
		return body, config_seen, dialect.error_response(gate.refusal.status_code, detail, call.rl_headers)
	return body, config_seen, None


async def _open(call: _Call, db: AsyncSession, body: dict[str, Any], http_request: Request) -> tuple[Any, Any]:
	dialect = call.dialect
	if call.as_caller:
		with call.timer.stage("upstream"):
			return await dialect.send_as_caller(body, http_request)
	keys = await ls.llm_service._select_provider_keys(
		db, call.user.org_id, dialect.provider, model=body["model"], redis=call.redis, max_attempts=ls._parse_retries_header(http_request),
		only_key_id=call.routing.key_id if call.routing is not None and call.routing.mode == "enforce" else None,
	)
	keys = [key for key in keys if key.api_key != "claude-subscription"]
	if not keys:
		raise HTTPException(status_code=503, detail=dialect.key_missing)

	async def send(api_key: str, endpoint: ProviderEndpoint | None = None) -> Any:
		return await dialect.send(api_key, endpoint, body, http_request)

	with call.timer.stage("upstream"):
		opened, fallbacks, call.provider_key_id = await ls.llm_service._execute_with_fallback(keys, send, call.model, tag=f" ({dialect.name})", redis=call.redis)
	if fallbacks:
		call.policy_metadata = {**(call.policy_metadata or {}), "fallback_count": fallbacks}
	return opened


async def _answer(call: _Call, client: Any, response: Any, config: Any, sent: dict) -> Response:
	try:
		await response.aread()
		body = response.json()
	finally:
		await upstream.close(client, response)
	usage = call.dialect.usage_of([{"type": "message_delta", "usage": body.get("usage")}])
	cost = call.price(usage)
	if call.hold is not None:
		await call.hold.settle(cost)  # before the response: the caller's next request must see this spend
	if config.checks_answers:
		found: list[dict] = []
		checked, blocked = call.dialect.answer_body(body, config, found)
		call.policy_metadata = ls._with_findings(call.policy_metadata, found)
		if blocked:
			call.record(446, usage, cost, f"response_policy_violation:{blocked}")
			return call.dialect.error_response(446, f"The answer was blocked: {blocked}", call.rl_headers)
		body = checked
	call.record(200, usage, cost)
	if kept := call.to_save(config, sent, body, streamed=False):
		call.background_tasks.add_task(capture_payload, *kept)
	return JSONResponse(content=body, headers={**call.headers(response.headers), "X-OpenProxyAI-Cost-USD": f"{cost:.6f}"})


async def _events(response: Any, parse: Callable[[bytes], dict | None]) -> AsyncIterator[tuple[bytes, dict[str, Any] | None]]:
	buffer = b""
	async for chunk in response.aiter_bytes():
		buffer += chunk.replace(b"\r\n", b"\n")
		while b"\n\n" in buffer:
			raw, buffer = buffer.split(b"\n\n", 1)
			yield raw + b"\n\n", parse(raw)


def _stream(call: _Call, client: Any, response: Any, config: Any, sent: dict) -> Response:
	"""Sent as it arrives, unless answers are checked: then it is held until complete, checked whole, and only then sent."""
	seen: list[dict[str, Any]] = []
	given: list[dict[str, Any]] = []  # what the caller actually received: masked if masked, nothing if blocked
	state = {"completed": False, "recorded": False}

	def usage_and_cost() -> tuple[dict[str, int], Decimal]:
		usage = call.dialect.usage_of(seen)
		if seen and not usage.get("prompt"):  # OpenAI reports usage only at the end, and the input is spent either way
			usage = {**usage, "prompt": call.prompt_estimate}
		said = call.dialect.said_length(seen)
		if said:  # the output figure arrives last: a stream cut short has only what was produced to go by
			usage = {**usage, "completion": max(usage.get("completion", 0), said // 4)}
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
			async for raw, event in _events(response, call.dialect.parse):
				if event is None:
					continue
				seen.append(event)
				if not config.checks_answers or event["type"] == "ping":
					if call.dialect.is_last(event):
						await settle()  # before the last event: the caller may send the next request at once
						state["completed"] = True
					given.append(event)
					yield raw
				else:
					held.append(event)
			if config.checks_answers:
				found: list[dict] = []
				replacements, blocked = call.dialect.check(held, config, found)
				call.policy_metadata = ls._with_findings(call.policy_metadata, found)
				await settle()
				state["completed"] = True
				if blocked:
					record(446, f"response_policy_violation:{blocked}")
					yield call.dialect.stream_error(446, f"The answer was blocked: {blocked}")
					return
				for event in call.dialect.rewrite(held, replacements):
					given.append(event)
					yield call.dialect.encode(event)
		except Exception as exc:
			logger.error("%s stream failed for request %s: %s", call.dialect.name, call.request_id, exc)
			record(502, str(exc))
			yield call.dialect.stream_error(502, ls._provider_error_public_detail(exc))

	async def close() -> None:
		try:
			record(200 if state["completed"] else 499, None if state["completed"] else "client_disconnected")
		finally:
			await upstream.close(client, response)
		if state["completed"] and (kept := call.to_save(config, sent, given, streamed=True)):
			await capture_payload(*kept)  # the response is over by now, and this never raises

	return ls._AccountedStreamingResponse(body(), on_close=close, media_type="text/event-stream", headers=call.headers(response.headers))


async def serve(
	dialect: Dialect,
	request: Any,
	model_of: Callable[[str], str],
	*,
	db: AsyncSession,
	redis: Redis,
	user: User,
	api_key: ApiKey,
	request_id: uuid.UUID,
	background_tasks: BackgroundTasks,
	http_request: Request,
	check: Callable[[Any, Any], None] | None = None,
	max_output: int | None = None,
	plan: bool = False,
	own_key: bool = False,
) -> Response:
	start = time.perf_counter()
	call: _Call | None = None
	streaming = False
	try:
		name = model_of(request.model)
		request = request.model_copy(update={"model": name})
		call = _Call(
			dialect=dialect, redis=redis, user=user, api_key=api_key, request_id=request_id, background_tasks=background_tasks, model=f"{dialect.provider}/{name}",
			timer=timer_for_request(http_request, start), start=start, labels=ls._parse_labels(http_request),
			session_id=_session_id(http_request),
			team_id=getattr(api_key, "team_id", None) or ls._parse_team_id(http_request),
			plan=plan, own_key=own_key,
		)
		body, config, refusal = await _admit(call, request, db, http_request, check, max_output)
		if refusal is not None:
			return refusal
		client, response = await _open(call, db, body, http_request)
		if request.stream:
			result = _stream(call, client, response, config, body)
			streaming = True  # the stream now owns the budget hold
			return result
		return await _answer(call, client, response, config, body)
	except PolicyScanLimitExceeded:
		if call is not None:
			call.record(446, error="policy_blocked:scan_limit_exceeded")
		return dialect.error_response(446, "The request is too large to scan completely, so it was refused.", None)
	except upstream.UpstreamError as exc:
		call.record(exc.status_code, error=str(exc))
		relayed = claude_plan.relayed(exc.headers) if call.as_caller else {}
		return JSONResponse(status_code=exc.status_code, content=dialect.provider_error(exc), headers={**relayed, **call.rl_headers, "X-OpenProxyAI-Gateway-Error": "false"})
	except HTTPException as exc:
		detail = exc.detail.get("detail") or str(exc.detail) if isinstance(exc.detail, dict) else str(exc.detail)
		if call is not None:
			call.record(exc.status_code, error=detail)
		return dialect.error_response(exc.status_code, detail, {**(call.rl_headers if call else {}), **(exc.headers or {})})
	except Exception as exc:
		logger.error("Provider error for %s %s: %s", dialect.name, request_id, exc)
		if call is not None:
			call.record(502, error=str(exc))
		return dialect.error_response(502, ls._provider_error_public_detail(exc), call.rl_headers if call else None)
	finally:
		if call is not None and call.hold is not None and not streaming:
			await call.hold.release()  # nothing to do once settled
