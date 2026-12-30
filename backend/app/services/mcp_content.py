"""MCP prompts and resources through the gateway, under the same controls as tools.

Each is named in the tools' namespace (``<server>__prompt:<name>``, ``<server>__resource:<uri>``), so organisation
policy, grants, bundles, the scope header, pinning and trust rules apply to it unchanged. A grant that allows only
tools therefore hides both. Definitions are pinned and scanned; content cannot be pinned, so it is scanned and taints
the session like a tool result.

A resource is shown to agents as ``<server>+<upstream uri>``, which keeps two servers' URIs apart.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

from app.services.mcp_client import McpUpstreamError
from app.services.mcp_gateway import (
    ERR_INVALID_PARAMS,
    TOOL_SEPARATOR,
    PinStore,
    ToolCallOutcome,
    UpstreamCall,
    UpstreamServer,
    _scan_definition,
    forward,
    gate,
    list_server_tools,
    list_upstream,
)
from app.services.mcp_grants import ToolAccess
from app.services.mcp_pinning import PIN_OFF, served_snapshot
from app.services.mcp_taint import TaintContext
from app.services.policy_service import PolicyConfig, policy_service

METHOD_NOT_FOUND = -32601
URI_SEPARATOR = "+"
_KINDS = {"prompts": ("prompt:", "name"), "resources": ("resource:", "uri")}


def _definition(kind: str, item: dict[str, Any]) -> dict[str, Any]:
    """The item as stored and scanned: ``name`` is its pin name, so a resource keeps its own name aside."""
    prefix, key = _KINDS[kind]
    extra = {"resourceName": item.get("name")} if kind == "resources" else {}
    return {**item, **extra, "name": f"{prefix}{item[key]}"}


def _served(kind: str, server: UpstreamServer, definition: dict[str, Any]) -> dict[str, Any]:
    prefix, _ = _KINDS[kind]
    upstream_id = definition["name"][len(prefix):]
    if kind == "prompts":
        return {**definition, "name": f"{server.name}{TOOL_SEPARATOR}{upstream_id}"}
    item = {key: value for key, value in definition.items() if key != "resourceName"}
    item["name"] = definition.get("resourceName") or upstream_id
    return {**item, "uri": f"{server.name}{URI_SEPARATOR}{upstream_id}"}


async def _definitions(server: UpstreamServer, call: UpstreamCall, kind: str) -> list[dict[str, Any]]:
    try:
        items = await list_upstream(server, call, kind, _KINDS[kind][1])
    except McpUpstreamError as exc:
        if exc.code == METHOD_NOT_FOUND:  # the server simply has no prompts or resources
            return []
        raise
    return [_definition(kind, item) for item in items]


async def list_definitions(server: UpstreamServer, call: UpstreamCall) -> list[dict[str, Any]]:
    """Everything pinning tracks for one server: tools, prompts and resources."""
    tools = await list_server_tools(server, call)
    return tools + await _definitions(server, call, "prompts") + await _definitions(server, call, "resources")


async def _list(
    kind: str, servers: list[UpstreamServer], config: PolicyConfig, call: UpstreamCall,
    pins: PinStore | None, access: ToolAccess | None,
) -> dict[str, Any]:
    results = await asyncio.gather(*(_definitions(s, call, kind) for s in servers), return_exceptions=True)
    items: list[dict[str, Any]] = []
    unavailable: list[str] = []
    for server, result in zip(servers, results):
        if isinstance(result, McpUpstreamError):
            unavailable.append(server.name)
            continue
        if isinstance(result, BaseException):
            raise result
        if pins is not None and server.pin_mode != PIN_OFF:
            pinned = await pins.reconcile(server, result)
            result = [snap for d in result if (snap := served_snapshot(pinned.get(d["name"]), server.pin_mode))]
        for definition in result:
            name = f"{server.name}{TOOL_SEPARATOR}{definition['name']}"
            if not policy_service.evaluate_tool_call(name, {}, config).allowed:
                continue
            if access is not None and not access.check(name).allowed:
                continue
            definition = _scan_definition(server, definition)
            if definition is not None:
                items.append(_served(kind, server, definition))
    response: dict[str, Any] = {kind: items}
    if unavailable:
        response["_meta"] = {"openproxyai/unavailableServers": unavailable}
    return response


async def list_prompts(servers, config, call, pins=None, access=None) -> dict[str, Any]:
    return await _list("prompts", servers, config, call, pins, access)


async def list_resources(servers, config, call, pins=None, access=None) -> dict[str, Any]:
    return await _list("resources", servers, config, call, pins, access)


def _unknown(label: str, message: str) -> ToolCallOutcome:
    return ToolCallOutcome(tool=label, server=None, status_code=400, decision=None, error={"code": ERR_INVALID_PARAMS, "message": message})


async def _fetch(
    servers: list[UpstreamServer], config: PolicyConfig, server_name: str, pin_name: str, method: str,
    params: dict[str, Any], arguments: dict[str, Any], call: UpstreamCall, pins: PinStore | None,
    access: ToolAccess | None, taint: TaintContext | None,
) -> ToolCallOutcome:
    name = f"{server_name}{TOOL_SEPARATOR}{pin_name}"
    server = next((s for s in servers if s.name == server_name), None)
    if server is None:
        return _unknown(name, f"Unknown server: {server_name}")
    refusal, decision, pin_status = await gate(server, name, pin_name, arguments, config, pins, access)
    if refusal is not None:
        return refusal
    return await forward(server, name, method, params, call, decision, pin_status, taint)


async def get_prompt(
    servers: list[UpstreamServer], config: PolicyConfig, name: Any, arguments: Any, call: UpstreamCall,
    pins: PinStore | None = None, access: ToolAccess | None = None, taint: TaintContext | None = None,
) -> ToolCallOutcome:
    if not isinstance(name, str) or not isinstance(arguments, dict):
        return _unknown(str(name), "A prompt needs a string name and an object of arguments")
    server_name, separator, prompt = name.partition(TOOL_SEPARATOR)
    if not separator or not prompt:
        return _unknown(name, f"Unknown prompt: {name}")
    return await _fetch(servers, config, server_name, f"prompt:{prompt}", "prompts/get",
                        {"name": prompt, "arguments": arguments}, arguments, call, pins, access, taint)


async def read_resource(
    servers: list[UpstreamServer], config: PolicyConfig, uri: Any, call: UpstreamCall,
    pins: PinStore | None = None, access: ToolAccess | None = None, taint: TaintContext | None = None,
) -> ToolCallOutcome:
    if not isinstance(uri, str):
        return _unknown(str(uri), "Resource uri must be a string")
    server_name, separator, upstream_uri = uri.partition(URI_SEPARATOR)
    if not separator or not upstream_uri:
        return _unknown(uri, f"Unknown resource: {uri}")
    outcome = await _fetch(servers, config, server_name, f"resource:{upstream_uri}", "resources/read",
                           {"uri": upstream_uri}, {"uri": upstream_uri}, call, pins, access, taint)
    if outcome.result is None:
        return outcome
    contents = [
        {**c, "uri": f"{server_name}{URI_SEPARATOR}{c['uri']}"} if isinstance(c, dict) and isinstance(c.get("uri"), str) else c
        for c in outcome.result.get("contents") or []
    ]
    return replace(outcome, result={**outcome.result, "contents": contents})


