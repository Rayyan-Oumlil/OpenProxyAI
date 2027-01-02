"""Run an organization's data protection rules over a piece of text. No database, no network: a rule that matches by
meaning runs the embedding model in this process.

Positions in findings refer to the *normalized* text ``scan`` returns (see ``pii_detection.normalize``), so masking
happens on that text. A user's pattern runs under a timeout and a timeout is reported as a finding, never as "clean".
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import regex
from detect_secrets.plugins.artifactory import ArtifactoryDetector
from detect_secrets.plugins.aws import AWSKeyDetector
from detect_secrets.plugins.azure_storage_key import AzureStorageKeyDetector
from detect_secrets.plugins.basic_auth import BasicAuthDetector
from detect_secrets.plugins.discord import DiscordBotTokenDetector
from detect_secrets.plugins.github_token import GitHubTokenDetector
from detect_secrets.plugins.gitlab_token import GitLabTokenDetector
from detect_secrets.plugins.jwt import JwtTokenDetector
from detect_secrets.plugins.mailchimp import MailchimpDetector
from detect_secrets.plugins.npm import NpmDetector
from detect_secrets.plugins.openai import OpenAIDetector
from detect_secrets.plugins.private_key import PrivateKeyDetector
from detect_secrets.plugins.sendgrid import SendGridDetector
from detect_secrets.plugins.slack import SlackDetector
from detect_secrets.plugins.stripe import StripeDetector
from detect_secrets.plugins.twilio import TwilioKeyDetector

from app.services import context_detectors, embeddings, pii_detection, reworded

REDACTION = pii_detection.REDACTION
ACTIONS = ("monitor", "warn", "mask", "block")  # weakest first
PATTERN_TIMEOUT_SECONDS = 0.1
SHINGLE_WORDS = 6
MIN_COPIED_SHINGLES = 5  # about ten words in a row, or as much spread over a few passages
MAX_FINGERPRINTS = 50_000
_WORD = regex.compile(r"\w+")
_EXCERPT_SIDE = 60

_SECRET_PLUGINS = tuple(plugin() for plugin in (
	AWSKeyDetector, ArtifactoryDetector, AzureStorageKeyDetector, BasicAuthDetector, DiscordBotTokenDetector, GitHubTokenDetector,
	GitLabTokenDetector, JwtTokenDetector, MailchimpDetector, NpmDetector, OpenAIDetector, SendGridDetector, SlackDetector,
	StripeDetector, TwilioKeyDetector,
))
_PRIVATE_KEY = PrivateKeyDetector()
# The library's OpenAI pattern knows only the old format and it has none for Anthropic. These go by prefix, looser than
# gitleaks' rules on length, so a longer or shorter key is still caught. A short placeholder is not a key.
_PROVIDER_KEYS = regex.compile(r"(?<![A-Za-z0-9_-])sk-(?:proj|svcacct|admin|ant-api03|ant-admin01)-[A-Za-z0-9_-]{40,}")
# The library reports only the header of a private key; the key itself runs to the END line (or the end of the text).
_KEY_BLOCK_END = regex.compile(r"-----END[A-Z ]*-----")


@dataclass(frozen=True)
class Rule:
	id: str
	name: str
	kind: str  # builtin | words | regex
	config: dict = field(default_factory=dict)
	action: str = "monitor"
	applies_to: str = "both"  # prompts | answers | both
	version: int = 1
	# For a documents rule with ``match_reworded``: one unit vector per protected window (``reworded``), as a matrix.
	# ``None`` with ``stale`` means they cannot be compared. Loaded by ``dlp_store``, never cached with the rule.
	passages: Any = field(default=None, compare=False)
	stale: bool = field(default=False, compare=False)


@dataclass(frozen=True)
class Finding:
	rule_id: str
	rule_name: str
	version: int
	action: str
	start: int
	end: int
	label: str


def check_config(kind: str, config: dict) -> None:
	"""Raise ValueError for a rule that could never match or could not run."""
	if kind == "words":
		words = config.get("words")
		if not isinstance(words, list) or not any(isinstance(w, str) and w.strip() for w in words):
			raise ValueError("A word list needs at least one word")
	elif kind == "regex":
		pattern = config.get("pattern")
		if not isinstance(pattern, str) or not pattern or len(pattern) > 500:
			raise ValueError("A pattern of 1 to 500 characters is required")
		try:
			regex.compile(pattern)
		except regex.error as exc:
			raise ValueError(f"The pattern is not valid: {exc}") from exc
	elif kind == "builtin":
		if config.get("detector") not in ("pii", "secrets", *context_detectors.DETECTORS):
			raise ValueError("The detector must be pii, secrets, names or health")
	elif kind == "documents":
		hashes = config.get("hashes", [])
		if not isinstance(hashes, list) or len(hashes) > MAX_FINGERPRINTS or not all(isinstance(h, str) for h in hashes):
			raise ValueError(f"A rule holds at most {MAX_FINGERPRINTS} fingerprints")
		threshold = config.get("threshold")
		if not isinstance(config.get("match_reworded", False), bool):
			raise ValueError("match_reworded is true or false")
		if threshold is not None and not (isinstance(threshold, (int, float)) and 0.5 <= threshold <= 0.99):
			raise ValueError("The threshold must be between 0.5 and 0.99")
	else:
		raise ValueError(f"Rules of kind {kind!r} are not available")


def _shingles(text: str) -> Iterator[tuple[int, int, str]]:
	"""Each run of words as (start, end, hash). Case, punctuation and line breaks do not change the hash."""
	words = list(_WORD.finditer(text))
	for i in range(len(words) - SHINGLE_WORDS + 1):
		run = words[i : i + SHINGLE_WORDS]
		joined = " ".join(w.group().casefold() for w in run)
		yield run[0].start(), run[-1].end(), hashlib.blake2b(joined.encode(), digest_size=8).hexdigest()


def fingerprints(text: str) -> set[str]:
	"""What is kept of a protected document: hashes of its word runs, from which the text cannot be read back."""
	return {digest for _, _, digest in _shingles(pii_detection.normalize(text))}


@lru_cache(maxsize=64)
def _hash_set(hashes: tuple[str, ...]) -> frozenset[str]:
	return frozenset(hashes)


@lru_cache(maxsize=256)
def _words_pattern(words: tuple[str, ...]) -> regex.Pattern:
	longest_first = sorted(words, key=len, reverse=True)
	return regex.compile(r"(?<!\w)(?:" + "|".join(regex.escape(w) for w in longest_first) + r")(?!\w)", regex.IGNORECASE)


# The secret half of an AWS key has no prefix, so it is only looked for beside a key id. Asking for all three
# kinds of character keeps commit hashes and other hex strings out.
_AWS_KEY_ID = regex.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])")
_AWS_SECRET = regex.compile(r"(?<![A-Za-z0-9/+])(?=[A-Za-z0-9/+]{0,39}?[A-Z])(?=[A-Za-z0-9/+]{0,39}?[a-z])(?=[A-Za-z0-9/+]{0,39}?[0-9])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])")


def _secret_spans(text: str) -> Iterator[tuple[int, int, str]]:
	for header in {value for line in text.split("\n") for value in _PRIVATE_KEY.analyze_string(line)}:
		for found in regex.finditer(regex.escape(header), text):
			start = max(text.rfind("-----BEGIN", 0, found.end()), 0)
			end = _KEY_BLOCK_END.search(text, found.end())
			yield start, end.end() if end else len(text), "private_key"
	if _AWS_KEY_ID.search(text):
		for found in _AWS_SECRET.finditer(text):
			yield found.start(), found.end(), "aws_secret_key"
	for found in _PROVIDER_KEYS.finditer(text):
		yield found.start(), found.end(), "provider_key"
	for plugin in _SECRET_PLUGINS:
		values = {value for line in text.split("\n") for value in plugin.analyze_string(line)}
		for value in values:
			for found in regex.finditer(regex.escape(value), text):
				yield found.start(), found.end(), plugin.secret_type


def _reworded_spans(text: str, rule: Rule) -> Iterator[tuple[int, int, str]]:
	"""What reads like a protected passage. A rule that cannot be checked says so, and counts as a match."""
	if not rule.config.get("match_reworded") or (rule.passages is None and not rule.stale):
		return
	found = None
	if not rule.stale:
		threshold = rule.config.get("threshold") or embeddings.preset().reworded_threshold
		found = reworded.matches(text, rule.passages, threshold)
	if found is None:
		yield 0, len(text), "not_checked"
		return
	for start, end in found:
		yield start, end, "reworded_document"


def _spans(text: str, rule: Rule, direction: str) -> Iterator[tuple[int, int, str]]:
	if rule.kind == "builtin":
		if rule.config.get("detector") == "secrets":
			yield from _secret_spans(text)
		elif rule.config.get("detector") in context_detectors.DETECTORS:
			yield from context_detectors.DETECTORS[rule.config["detector"]](text)
		else:
			for hit in pii_detection.find(text):
				yield hit.start, hit.end, hit.entity
		return
	if rule.kind == "documents":
		known = _hash_set(tuple(rule.config.get("hashes", [])))
		copied = [(start, end) for start, end, digest in _shingles(text) if digest in known] if known else []
		if len(copied) >= MIN_COPIED_SHINGLES:
			for start, end in copied:
				yield start, end, "protected_document"
		# Prompts only: answers are read on the event loop, many times over while they stream.
		if direction == "prompts":
			yield from _reworded_spans(text, rule)
		return
	if rule.kind == "words":
		words = tuple(pii_detection.normalize(w).strip() for w in rule.config.get("words", []) if w.strip())
		pattern, label = _words_pattern(words), "word"
	else:
		pattern, label = regex.compile(rule.config["pattern"]), "pattern"
	for found in pattern.finditer(text, timeout=PATTERN_TIMEOUT_SECONDS):
		if found.end() > found.start():
			yield found.start(), found.end(), label


def scan(text: str, rules: Sequence[Rule], direction: str) -> tuple[str, list[Finding]]:
	"""The normalized text, and what the rules that read ``direction`` (prompts or answers) found in it."""
	normalized = pii_detection.normalize(text)
	findings: list[Finding] = []
	for rule in rules:
		if rule.applies_to not in (direction, "both"):
			continue
		of_rule = {"rule_id": rule.id, "rule_name": rule.name, "version": rule.version, "action": rule.action}
		try:
			findings += [Finding(**of_rule, start=s, end=e, label=label) for s, e, label in _spans(normalized, rule, direction)]
		except TimeoutError:
			findings.append(Finding(**of_rule, start=0, end=len(normalized), label="timed_out"))
	return normalized, sorted(findings, key=lambda f: (f.start, f.end))


def check_and_mask(text: str, rules: Sequence[Rule]) -> tuple[bool, str]:
	"""For a passage about to be kept: whether a rule blocks it, and the text as it may be stored. CPU bound."""
	normalized, findings = scan(text, rules, "prompts")
	kept = mask(normalized, findings) if any(f.action == "mask" for f in findings) else text
	return strongest(findings) == "block", kept


def strongest(findings: Sequence[Finding]) -> str | None:
	return max((f.action for f in findings), key=ACTIONS.index, default=None)


def _replace(text: str, spans: Sequence[tuple[int, int]]) -> str:
	merged: list[tuple[int, int]] = []
	for start, end in sorted(spans):
		if merged and start <= merged[-1][1]:
			merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
		else:
			merged.append((start, end))
	for start, end in reversed(merged):
		text = text[:start] + REDACTION + text[end:]
	return text


def mask(text: str, findings: Sequence[Finding]) -> str:
	"""``text`` (normalized, as ``scan`` returned it) without what the masking rules found."""
	return _replace(text, [(f.start, f.end) for f in findings if f.action == "mask"])


def excerpt(text: str, findings: Sequence[Finding], around: Finding) -> str:
	"""A short piece of the text around one finding with every match and all personal data hidden, safe to store."""
	spans = [(f.start, f.end) for f in findings] + [(h.start, h.end) for h in pii_detection.find(text)]
	spans += [(start, end) for start, end, _ in _secret_spans(text)]
	before = sum(1 for s, e in spans if e <= around.start)
	hidden = _replace(text, spans)
	# Positions shift once text is replaced; find the placeholder that stands where ``around`` was.
	at = -1
	for _ in range(before + 1):
		at = hidden.find(REDACTION, at + 1)
		if at < 0:
			return REDACTION
	return hidden[max(at - _EXCERPT_SIDE, 0) : at + len(REDACTION) + _EXCERPT_SIDE]
