"""Async ML-based prompt injection detector.

Model: a local ONNX export when PROMPT_INJECTION_MODEL_DIR names one, else
protectai/deberta-v3-base-prompt-injection through transformers when that is installed.
Fallback: regex patterns from policy_service._INJECTION_PATTERNS

Fail-open contract:
  - Model unavailable / not installed → regex fallback
  - Inference timeout                 → (False, 0.0) — allow
  - Any inference exception           → (False, 0.0) — allow
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

_MODEL_ID = "protectai/deberta-v3-base-prompt-injection"
_LOCK = asyncio.Lock()
_READS = 2000  # characters the model is given, about the 512 tokens it can take
_REMEMBERED = 4096


class PromptInjectionDetector:
	"""Lazy-loading ML detector.

	Use the module-level singleton ``injection_detector`` — do not instantiate
	directly in production code.
	"""

	def __init__(self) -> None:
		self._pipeline: object | None = None
		self._model_loaded: bool = False
		self._load_attempted: bool = False
		# Its own two threads: a queue of slow runs must not hold up the gateway's other work.
		self._threads = ThreadPoolExecutor(max_workers=2, thread_name_prefix="injection")
		# By a digest of the text, so nothing a caller wrote is kept.
		self._scores: OrderedDict[bytes, float] = OrderedDict()
		self._running: dict[bytes, asyncio.Future[float]] = {}

	@property
	def engine(self) -> str:
		"""What decides right now: "model", or "patterns" when none is loaded."""
		return "model" if self._model_loaded else "patterns"

	# ── Loading ───────────────────────────────────────────────────────────────

	async def ensure_loaded(self) -> None:
		"""Lazy-load the ML model in a thread pool (idempotent)."""
		if self._load_attempted:
			return
		async with _LOCK:
			if self._load_attempted:
				return
			self._load_attempted = True
			try:
				loop = asyncio.get_event_loop()
				self._pipeline = await loop.run_in_executor(None, self._load_model_sync)
				self._model_loaded = True
				logger.info("Prompt injection model loaded")
			except Exception as exc:
				logger.warning(
					"Prompt injection ML model unavailable (%s); using regex fallback.",
					exc,
				)
				self._model_loaded = False

	@staticmethod
	def _load_model_sync() -> object:
		from app.config import settings

		if settings.PROMPT_INJECTION_MODEL_DIR:
			from app.services.injection_onnx import OnnxClassifier

			return OnnxClassifier(settings.PROMPT_INJECTION_MODEL_DIR)

		from transformers import pipeline  # type: ignore[import-untyped]

		return pipeline(
			"text-classification",
			model=_MODEL_ID,
			truncation=True,
			max_length=512,
		)

	# ── Detection ─────────────────────────────────────────────────────────────

	async def detect(self, text: str) -> tuple[bool, float]:
		"""Return ``(is_injection, confidence_score)``.

		Confidence is 0.0–1.0 from the ML model, or 1.0/0.0 from regex fallback.
		Fail-open: errors and timeouts return ``(False, 0.0)``.
		"""
		if not text:
			return False, 0.0

		from app.config import settings

		stripped = text.strip()
		if len(stripped) < settings.PROMPT_INJECTION_MIN_TEXT_LENGTH:
			# Text is too short for reliable ML classification.
			# Real injection attempts require enough words to reference and override
			# system instructions — fall through to regex patterns only.
			return self._regex_fallback(stripped)

		await self.ensure_loaded()

		if not self._model_loaded or self._pipeline is None:
			return self._regex_fallback(text)

		try:
			injection_prob = await asyncio.wait_for(
				asyncio.shield(self._score(text[:_READS])), timeout=settings.PROMPT_INJECTION_TIMEOUT_SECONDS,
			)
			return injection_prob >= settings.PROMPT_INJECTION_SCORE_THRESHOLD, injection_prob
		except asyncio.TimeoutError:
			logger.warning(
				"Prompt injection ML inference timed out (>%.1fs); failing open.",
				settings.PROMPT_INJECTION_TIMEOUT_SECONDS,
			)
			return False, 0.0
		except Exception as exc:
			logger.error("Prompt injection ML inference error: %s; failing open.", exc)
			return False, 0.0

	def _score(self, text: str) -> "asyncio.Future[float]":
		"""How likely this text is an injection. A text is read once: a coding client resends the same message on every step,
		and a run that outlives the request which started it still answers for the next one."""
		loop = asyncio.get_running_loop()
		key = hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()
		if key in self._scores:
			self._scores.move_to_end(key)
			known: asyncio.Future[float] = loop.create_future()
			known.set_result(self._scores[key])
			return known
		if key not in self._running:
			self._running[key] = loop.run_in_executor(self._threads, self._run_model, text)
			self._running[key].add_done_callback(lambda run: self._keep(key, run))
		return self._running[key]

	def _run_model(self, text: str) -> float:
		result = self._pipeline(text)  # type: ignore[misc, operator]
		label, score = result[0]["label"], float(result[0]["score"])
		# The score is for the label returned: INJECTION 0.97 is 0.97, SAFE 0.99 is 0.01.
		return score if label == "INJECTION" else 1.0 - score

	def _keep(self, key: bytes, run: "asyncio.Future[float]") -> None:
		self._running.pop(key, None)
		if run.cancelled() or run.exception() is not None:
			return  # the next request tries again
		self._scores[key] = run.result()
		while len(self._scores) > _REMEMBERED:
			self._scores.popitem(last=False)

	# ── Regex fallback ────────────────────────────────────────────────────────

	@staticmethod
	def _regex_fallback(text: str) -> tuple[bool, float]:
		"""Regex patterns from policy_service as safety net when ML unavailable."""
		from app.services.policy_service import _INJECTION_PATTERNS

		for pattern in _INJECTION_PATTERNS:
			if pattern.search(text):
				return True, 1.0
		return False, 0.0


injection_detector = PromptInjectionDetector()
