"""The gateway's tools as an assistant sees them, on behalf of the person asking.

Organization policy, grants, attribute rules, tool rules, pinning, scanning and the audit log apply exactly as they do
to an agent on the MCP endpoint, because the same functions decide.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.routes.mcp import _active_servers
from app.services import access_check, attribute_rules
from app.services.integration_hub import hub
from app.services.mcp_audit import record_tool_call
from app.services.mcp_client import call_upstream
from app.services.mcp_gateway import UpstreamCall, UpstreamServer, call_tool, list_tools
from app.services.mcp_grants import Caller, ToolAccess, build_access, load_grants
from app.services.mcp_pinning import DbPinStore
from app.services.mcp_taint import SessionState, TaintContext, load_trust_rules
from app.services.policy_service import PolicyConfig, policy_store

RESULT_CHARS = 20_000
_PROVIDER_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")


@dataclass(frozen=True)
class Tool:
	name: str  # "<server>__<tool>"
	description: str
	input_schema: dict[str, Any]
	reads_only: bool  # known only for connectors, whose definitions this gateway wrote; an MCP server's word is not taken


@dataclass
class Gateway:
	db: AsyncSession
	org_id: uuid.UUID
	user_id: uuid.UUID
	servers: list[UpstreamServer]
	config: PolicyConfig
	upstream: UpstreamCall
	access: ToolAccess
	taint: TaintContext

	async def tools(self) -> list[Tool]:
		"""Every tool this person may call, as an agent would be shown it."""
		listed = await list_tools(self.servers, self.config, self.upstream, DbPinStore(self.db, self.org_id), self.access)
		ours = {s.name for s in self.servers if s.url.startswith(hub.PREFIX)}
		return [
			Tool(
				name=t["name"], description=str(t.get("description") or ""),
				input_schema=t.get("inputSchema") or {"type": "object", "properties": {}},
				reads_only=t["name"].split("__")[0] in ours and bool((t.get("annotations") or {}).get("readOnlyHint")),
			)
			for t in listed["tools"]
		]

	async def call(self, name: str, arguments: dict[str, Any]) -> str:
		"""Run one call and write its audit row. A refusal comes back as text, for the model to report."""
		started = time.perf_counter()
		outcome = await call_tool(
			self.servers, self.config, name, arguments, self.upstream, DbPinStore(self.db, self.org_id), self.access, self.taint,
		)
		if outcome.taints_session:
			self.taint = replace(self.taint, session=replace(self.taint.session, tainted=True))
		await record_tool_call(
			org_id=self.org_id, user_id=self.user_id, api_key_id=None, outcome=outcome,
			latency_ms=int((time.perf_counter() - started) * 1000),
		)
		if outcome.error is not None:
			return f"The call was refused: {outcome.error['message']}"
		content = (outcome.result or {}).get("content")
		text = "\n".join(c["text"] for c in content if c.get("type") == "text") if content else json.dumps(outcome.result)
		return text[:RESULT_CHARS]


async def open_gateway(db: AsyncSession, redis, org_id: uuid.UUID, user_id: uuid.UUID) -> Gateway:
	user = await db.get(User, user_id)
	connectors, loaded = await hub.load(db, org_id)
	config = await policy_store.load(org_id, db, redis)
	who = await access_check.attributes(db, user, config.attribute_rules, None)
	return Gateway(
		db=db, org_id=org_id, user_id=user_id,
		servers=sorted([*await _active_servers(db, org_id), *connectors], key=lambda s: s.name),
		config=replace(config, caller_rules=attribute_rules.applying(config.attribute_rules, who)),
		upstream=hub.dispatcher(loaded, call_upstream),
		access=build_access(await load_grants(db, org_id), Caller(user_id=user_id, role=user.role, team_id=None, api_key_id=None), None, None),
		taint=TaintContext(rules=await load_trust_rules(db, org_id), session=SessionState(session_id="assistant", tainted=False)),
	)


def declarations(tools: list[Tool]) -> tuple[list[dict[str, Any]], dict[str, str]]:
	"""(what the model is offered, the model's name for a tool -> ours). A name a provider would refuse gets an alias."""
	offered, names = [], {}
	for index, tool in enumerate(tools):
		alias = tool.name if _PROVIDER_NAME.fullmatch(tool.name) else f"tool_{index}"
		names[alias] = tool.name
		offered.append({"type": "function", "function": {"name": alias, "description": tool.description[:1000], "parameters": tool.input_schema}})
	return offered, names
