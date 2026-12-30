"""SCIM Group resource. A group is a team; displayName is its name and members are its members.

Only teams created through SCIM are visible here. Nothing in a group can set a role.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from app.models.team import Team
from app.services.scim_errors import ScimError
from app.services.scim_resources import PATCH_SCHEMA

GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
MANAGED, RELEASED = "managed", "released"
MAX_MEMBERS = 5000
_NAME_MAX = 255
_FILTER = re.compile(r'^\s*(displayName|externalId|id)\s+eq\s+"((?:[^"\\]|\\.)*)"\s*$', re.IGNORECASE)
_MEMBER_PATH = re.compile(r'^members\[\s*value\s+eq\s+"([^"]*)"\s*\]$', re.IGNORECASE)
_ROLE_KEYS = {"roles", "entitlements"}


@dataclass(frozen=True)
class GroupState:
    name: str
    external_id: str | None
    members: frozenset[uuid.UUID]


def to_scim_group(team: Team, members: Iterable[uuid.UUID] | None, base_url: str) -> dict[str, Any]:
    resource: dict[str, Any] = {
        "schemas": [GROUP_SCHEMA],
        "id": str(team.id),
        "displayName": team.name,
        "meta": {"resourceType": "Group", "location": f"{base_url}/scim/v2/Groups/{team.id}"},
    }
    if team.external_id:
        resource["externalId"] = team.external_id
    if members is not None:
        resource["members"] = [{"value": str(member)} for member in sorted(members, key=str)]
    return resource


def parse_group_filter(raw: str | None) -> tuple[str, str] | None:
    if raw is None or not raw.strip():
        return None
    match = _FILTER.match(raw)
    if match is None:
        raise ScimError(400, 'Only filters of the form displayName eq "value" (also externalId and id) are supported', "invalidFilter")
    attribute = {"displayname": "displayName", "externalid": "externalId", "id": "id"}[match.group(1).lower()]
    return attribute, re.sub(r"\\(.)", r"\1", match.group(2))


def _name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > _NAME_MAX:
        raise ScimError(400, f"displayName must be a string of 1 to {_NAME_MAX} characters", "invalidValue")
    return value.strip()


def _external_id(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) > _NAME_MAX:
        raise ScimError(400, f"externalId must be a string of at most {_NAME_MAX} characters", "invalidValue")
    return value


def _members(value: Any) -> frozenset[uuid.UUID]:
    if value is None:
        return frozenset()
    items = value if isinstance(value, list) else [value]
    if len(items) > MAX_MEMBERS:
        raise ScimError(400, f"A request can name at most {MAX_MEMBERS} members", "tooMany")
    try:
        return frozenset(uuid.UUID(str(item["value"])) for item in items)
    except (KeyError, TypeError, ValueError) as exc:
        raise ScimError(400, "Each member needs a value that is a user id", "invalidValue") from exc


def _refuse_roles(keys: Iterable[str]) -> None:
    present = sorted(key for key in keys if key.lower() in _ROLE_KEYS)
    if present:
        raise ScimError(400, f"{', '.join(present)} cannot be set through SCIM; roles are managed in OpenProxyAI", "invalidValue")


def parse_group_payload(payload: Any) -> GroupState:
    if not isinstance(payload, dict):
        raise ScimError(400, "Request body must be a JSON object", "invalidSyntax")
    _refuse_roles(key for key, value in payload.items() if value not in (None, [], {}, ""))
    return GroupState(_name(payload.get("displayName")), _external_id(payload.get("externalId")), _members(payload.get("members")))


def _set_attribute(state: GroupState, op: str, attribute: str, value: Any) -> GroupState:
    key = attribute.lower()
    if key == "displayname":
        if op == "remove":
            raise ScimError(400, "displayName cannot be removed", "mutability")
        return replace(state, name=_name(value))
    if key == "externalid":
        return replace(state, external_id=None if op == "remove" else _external_id(value))
    if key == "members":
        if op == "add":
            return replace(state, members=state.members | _members(value))
        if op == "replace":
            return replace(state, members=_members(value))
        return replace(state, members=frozenset() if value is None else state.members - _members(value))
    raise ScimError(400, f"Unsupported attribute path: {attribute}", "invalidPath")


def apply_patch(payload: Any, state: GroupState) -> GroupState:
    if not isinstance(payload, dict) or not isinstance(payload.get("Operations"), list) or not payload["Operations"]:
        raise ScimError(400, "PATCH body needs a non-empty Operations list", "invalidSyntax")
    if PATCH_SCHEMA not in (payload.get("schemas") or []):
        raise ScimError(400, f"PATCH body must include the schema {PATCH_SCHEMA}", "invalidSyntax")
    for operation in payload["Operations"]:
        if not isinstance(operation, dict):
            raise ScimError(400, "Each operation must be an object", "invalidSyntax")
        op = str(operation.get("op", "")).strip().lower()
        if op not in {"add", "replace", "remove"}:
            raise ScimError(400, "op must be add, replace or remove", "invalidSyntax")
        path, value = str(operation.get("path") or "").strip(), operation.get("value")
        if not path:
            if op == "remove" or not isinstance(value, dict):
                raise ScimError(400, "An operation without a path needs an object value", "invalidValue")
            _refuse_roles(value)
            for key in ("displayName", "externalId", "members"):
                if key in value:
                    state = _set_attribute(state, op, key, value[key])
            continue
        selected = _MEMBER_PATH.match(path)
        if selected and op == "remove":
            state = replace(state, members=state.members - _members({"value": selected.group(1)}))
        else:
            state = _set_attribute(state, op, path, value)
    return state
