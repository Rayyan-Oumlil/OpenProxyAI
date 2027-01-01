"""Rules over who is calling, what the data is and when: block, or only record.

A rule never grants anything; it adds a restriction on top of the rest of the policy, whatever the enforcement mode, so
``log`` is how to try one before it blocks. Every condition a rule gives must hold. One that gives ``models`` applies to
model requests only, one that gives ``tools`` to tool calls only, one that gives neither to both.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, time
from fnmatch import fnmatchcase
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator

from app.services.data_class import DataClass, data_class_rank

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_RULES = 100

Pattern = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Window(BaseModel):
	model_config = ConfigDict(extra="forbid", populate_by_name=True)

	days: list[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]] = Field(min_length=1, max_length=7)
	start: Clock = Field(alias="from")
	end: Clock = Field(alias="to")
	match: Literal["inside", "outside"]
	timezone: str = Field(default="UTC", max_length=64)

	@field_validator("timezone")
	@classmethod
	def _known(cls, value: str) -> str:
		try:
			ZoneInfo(value)
		except (ZoneInfoNotFoundError, ValueError) as exc:
			raise ValueError(f"unknown time zone: {value}") from exc
		return value

	def holds(self, now: datetime) -> bool:
		local = now.astimezone(ZoneInfo(self.timezone))
		start, end, at = time.fromisoformat(self.start), time.fromisoformat(self.end), local.time()
		within = start <= at < end if start <= end else at >= start or at < end
		inside = DAYS[local.weekday()] in self.days and within
		return inside if self.match == "inside" else not inside


class AttributeRule(BaseModel):
	model_config = ConfigDict(extra="forbid")

	id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,59}$")
	description: str = Field(default="", max_length=300)
	effect: Literal["block", "log"]
	teams: list[str] = Field(default_factory=list, max_length=100)
	roles: list[str] = Field(default_factory=list, max_length=20)
	agents: list[str] = Field(default_factory=list, max_length=100)
	models: list[Pattern] = Field(default_factory=list, max_length=100)
	tools: list[Pattern] = Field(default_factory=list, max_length=100)
	data_class_at_least: DataClass | None = None
	time: Window | None = None

	@model_validator(mode="after")
	def _one_kind(self) -> "AttributeRule":
		if self.tools and (self.models or self.data_class_at_least):
			raise ValueError("a rule about tools cannot also name models or a data class: tool calls have neither")
		return self

	def stored(self) -> dict[str, Any]:
		return self.model_dump(by_alias=True, exclude_defaults=True, mode="json")


# What a rule that cannot be read becomes: the strictest thing it could have meant.
_BROKEN = AttributeRule(id="unreadable-rule", effect="block", description="A stored rule could not be read")


def from_stored(value: Any) -> list[AttributeRule]:
	if value is None:
		return []
	if not isinstance(value, list):
		return [_BROKEN]
	rules = []
	for item in value:
		try:
			rules.append(AttributeRule.model_validate(item))
		except ValidationError:
			rules.append(_BROKEN)
	return rules


@dataclass(frozen=True)
class Attributes:
	role: str
	team_ids: frozenset[str] = frozenset()
	agent_id: str | None = None
	model: str | None = None  # set for a model request
	tool: str | None = None  # set for a tool call
	data_class: str | None = None
	now: datetime | None = None


def _caller_matches(rule: AttributeRule, a: Attributes) -> bool:
	"""The conditions that do not depend on which model or tool is asked for."""
	return (
		(not rule.teams or not a.team_ids.isdisjoint(rule.teams))
		and (not rule.roles or a.role in rule.roles)
		and (not rule.agents or a.agent_id in rule.agents)
		and (rule.time is None or rule.time.holds(a.now or datetime.now(UTC)))
	)


def _matches(rule: AttributeRule, a: Attributes) -> bool:
	if not _caller_matches(rule, a):
		return False
	if rule.models and not (a.model is not None and any(fnmatchcase(a.model, p) for p in rule.models)):
		return False
	if rule.tools and not (a.tool is not None and any(fnmatchcase(a.tool, p) for p in rule.tools)):
		return False
	if rule.data_class_at_least:
		# A request whose class is unknown counts as the most sensitive there is.
		return a.tool is None and (a.data_class is None or data_class_rank(a.data_class) >= data_class_rank(rule.data_class_at_least))
	return True


def verdict(rules: Iterable[AttributeRule], a: Attributes) -> AttributeRule | None:
	"""The rule that decides: the first that blocks, else the first that only records, else none."""
	hits = [rule for rule in rules if _matches(rule, a)]
	return next((r for r in hits if r.effect == "block"), hits[0] if hits else None)


def applying(rules: Iterable[AttributeRule], a: Attributes) -> list[AttributeRule]:
	"""The rules that could hit a tool call by this caller, for a gateway that is about to check many tools."""
	return [r for r in rules if not r.models and not r.data_class_at_least and _caller_matches(r, a)]
