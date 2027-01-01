"""The policy as one YAML file: every setting an administrator can change, and the attribute rules.

WebAssembly plugins and data protection rules are not in it: they are uploaded and managed on their own screens.
A file is taken whole or not at all, and a setting it leaves out keeps its current value.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import yaml
from pydantic import ValidationError

from app.schemas.policy import PolicyConfigRequest
from app.services.attribute_rules import MAX_RULES, AttributeRule
from app.services.policy_service import PolicyConfig

VERSION = 1
MAX_CHARS = 200_000
FIELDS = tuple(PolicyConfigRequest.model_fields)


class Invalid(ValueError):
	pass


class _Loader(yaml.SafeLoader):
	"""Aliases let a few lines expand into gigabytes; a policy file has no use for them."""

	def compose_node(self, parent, index):
		if self.check_event(yaml.events.AliasEvent):
			raise Invalid("Aliases are not allowed in a policy file.")
		return super().compose_node(parent, index)


def _content(config: PolicyConfig) -> dict[str, Any]:
	stored = config.to_dict()
	return {
		"version": VERSION,
		"policy": {name: stored[name] for name in FIELDS},
		"attribute_rules": stored["attribute_rules"],
	}


def dump(config: PolicyConfig) -> str:
	return yaml.safe_dump(_content(config), sort_keys=False, allow_unicode=True)


def parse(document: str, current: PolicyConfig) -> tuple[dict[str, Any], list[AttributeRule]]:
	"""(the settings the file gives, the rules it leaves in place)."""
	if len(document) > MAX_CHARS:
		raise Invalid("The file is too large.")
	try:
		data = yaml.load(document, Loader=_Loader)
	except yaml.YAMLError as exc:
		raise Invalid(f"Not valid YAML: {exc}") from exc
	if not isinstance(data, dict) or data.get("version") != VERSION:
		raise Invalid(f"The file has to say version: {VERSION}.")
	unknown = set(data) - {"version", "policy", "attribute_rules"}
	policy = data.get("policy")
	if unknown or not isinstance(policy, dict):
		raise Invalid("The file holds version, policy and attribute_rules, and policy is a set of settings.")
	strange = sorted(str(k) for k in set(policy) - set(FIELDS))
	if strange:
		raise Invalid(f"Unknown setting: {', '.join(strange)}.")
	try:
		updates = PolicyConfigRequest.model_validate(policy).model_dump(exclude_unset=True)
		rules = current.attribute_rules if "attribute_rules" not in data else parse_rules(data["attribute_rules"])
	except ValidationError as exc:
		first = exc.errors()[0]
		raise Invalid(f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}") from exc
	return updates, rules


def parse_rules(value: Any) -> list[AttributeRule]:
	if not isinstance(value, list) or len(value) > MAX_RULES:
		raise Invalid(f"attribute_rules is a list of at most {MAX_RULES} rules.")
	rules = [AttributeRule.model_validate(item) for item in value]
	if len({r.id for r in rules}) != len(rules):
		raise Invalid("Two rules have the same id.")
	return rules


def apply(current: PolicyConfig, updates: dict[str, Any], rules: list[AttributeRule]) -> PolicyConfig:
	values = dict(updates)
	for key in ("behavior_defaults", "behavior_ceiling"):
		if key in values:
			values[key] = {k: v for k, v in values[key].items() if v is not None}
	return dataclasses.replace(current, **values, attribute_rules=rules)


def changes(before: PolicyConfig, after: PolicyConfig) -> list[dict[str, Any]]:
	old, new = _content(before), _content(after)
	found = [{"field": k, "from": old["policy"][k], "to": new["policy"][k]} for k in FIELDS if old["policy"][k] != new["policy"][k]]
	if old["attribute_rules"] != new["attribute_rules"]:
		found.append({"field": "attribute_rules", "from": old["attribute_rules"], "to": new["attribute_rules"]})
	return found
