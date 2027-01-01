"""What depends on what: keys, agents, assistants, models, providers, tool servers and their tools.

"configured" links come from what an admin set up, "observed" ones from the last 30 days of calls. Names and
identifiers only: never a prompt, a credential, or more of an address than its host.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent, AgentAction
from app.models.api_key import ApiKey
from app.models.assistant import Assistant, AssistantChunk
from app.models.llm_provider_key import LLMProviderKey
from app.models.mcp_server import McpServer
from app.models.mcp_tool import McpTool
from app.models.model_registry import ModelRegistryEntry
from app.models.request_log import RequestLog

WINDOW = timedelta(days=30)
LIMIT = 2000  # of each kind
SERVICES = ("provider", "mcp_server")
COMPONENT_TYPES = {"model": "machine-learning-model", "agent": "application", "assistant": "application", "api_key": "data", "document": "data", "tool": "library"}


@dataclass(frozen=True)
class Node:
	id: str
	type: str
	name: str
	details: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Edge:
	source: str  # depends on target
	target: str
	seen: str  # configured | observed


@dataclass(frozen=True)
class Graph:
	nodes: list[Node]
	edges: list[Edge]


def _host(url: str | None) -> str:
	return urlsplit(url).hostname or "" if url else ""


class _Builder:
	def __init__(self) -> None:
		self.nodes: dict[str, Node] = {}
		self.edges: dict[tuple[str, str], str] = {}

	def add(self, kind: str, key: object, name: str, **details: str) -> str:
		node_id = f"{kind}:{key}"
		self.nodes.setdefault(node_id, Node(node_id, kind, name, {k: v for k, v in details.items() if v}))
		return node_id

	def link(self, source: str, target: str, seen: str) -> None:
		if source in self.nodes and target in self.nodes and self.edges.get((source, target)) != "configured":
			self.edges[(source, target)] = seen

	def graph(self) -> Graph:
		return Graph(list(self.nodes.values()), [Edge(s, t, seen) for (s, t), seen in self.edges.items()])


async def _rows(db: AsyncSession, statement) -> Iterable:
	return (await db.execute(statement.limit(LIMIT))).all()


async def build(db: AsyncSession, org_id: uuid.UUID) -> Graph:
	"""Only what is in use or set up: an organization with nothing gets an empty map."""
	since = datetime.now(UTC).replace(tzinfo=None) - WINDOW
	g = _Builder()

	endpoints: dict[str, set[str]] = {}
	for provider, api_base, internal in await _rows(db, select(LLMProviderKey.provider, LLMProviderKey.api_base, LLMProviderKey.is_internal).where(LLMProviderKey.org_id == org_id, LLMProviderKey.is_active.is_(True))):
		endpoints.setdefault(provider, set()).add(_host(api_base) or ("inside your network" if internal else "the provider's own endpoint"))

	def provider_node(name: str) -> str:
		return g.add("provider", name, name, endpoints=", ".join(sorted(endpoints.get(name, ()))))

	def model_node(name: str) -> str:
		return g.add("model", name, name, registered="no")

	for entry in await db.scalars(select(ModelRegistryEntry).where(ModelRegistryEntry.org_id == org_id, ModelRegistryEntry.enabled.is_(True)).limit(LIMIT)):
		model = g.add(
			"model", entry.model_id, entry.model_id, registered="yes", risk_rating=entry.risk_rating, max_data_class=entry.max_data_class,
			owner=entry.owner or "", regions=", ".join(entry.regions or []),
		)
		g.link(model, provider_node(entry.provider), "configured")

	keys = dict((row.id, row) for row in await db.scalars(select(ApiKey).where(ApiKey.org_id == org_id, ApiKey.is_active.is_(True)).limit(LIMIT)))

	def key_node(key_id: uuid.UUID) -> str | None:
		key = keys.get(key_id)
		return g.add("api_key", key.id, key.name or key.key_prefix) if key else None

	used = select(RequestLog.api_key_id, RequestLog.model, RequestLog.provider).where(
		RequestLog.org_id == org_id, RequestLog.created_at >= since, RequestLog.status_code < 400
	).group_by(RequestLog.api_key_id, RequestLog.model, RequestLog.provider)
	for key_id, model_name, provider_name in await _rows(db, used):
		model = model_node(model_name)
		g.link(model, provider_node(provider_name), "observed")
		if key := key_node(key_id):
			g.link(key, model, "observed")

	servers: dict[str, str] = {}
	tools: dict[str, str] = {}
	for server in await db.scalars(select(McpServer).where(McpServer.org_id == org_id, McpServer.is_active.is_(True)).limit(LIMIT)):
		servers[server.name] = g.add("mcp_server", server.id, server.name, endpoint=_host(server.url), pin_mode=server.pin_mode, scan_mode=server.scan_mode)
	found = select(McpServer.name, McpTool.id, McpTool.name, McpTool.status).join(McpTool, McpTool.server_id == McpServer.id).where(McpServer.org_id == org_id, McpServer.is_active.is_(True))
	for server_name, tool_id, tool_name, status in await _rows(db, found):
		full = f"{server_name}__{tool_name}"
		tools[full] = g.add("tool", tool_id, full, status=status)
		g.link(tools[full], servers.get(server_name, ""), "configured")

	agents = {}
	for agent in await db.scalars(select(Agent).where(Agent.org_id == org_id).limit(LIMIT)):
		agents[agent.id] = g.add("agent", agent.id, agent.name, purpose=agent.purpose, status=agent.status)
		if key := key_node(agent.api_key_id):
			g.link(agents[agent.id], key, "configured")
	acted = select(AgentAction.agent_id, AgentAction.tool).where(
		AgentAction.org_id == org_id, AgentAction.created_at >= since, AgentAction.outcome == "allowed"
	).group_by(AgentAction.agent_id, AgentAction.tool)
	for agent_id, tool in await _rows(db, acted):
		if agent_id in agents and tool in tools:
			g.link(agents[agent_id], tools[tool], "observed")

	assistants = {}
	for assistant in await db.scalars(select(Assistant).where(Assistant.org_id == org_id).limit(LIMIT)):
		assistants[assistant.id] = g.add("assistant", assistant.id, assistant.name, status=assistant.status)
		g.link(assistants[assistant.id], model_node(assistant.model), "configured")
	documents = select(AssistantChunk.assistant_id, AssistantChunk.document, func.count()).where(AssistantChunk.org_id == org_id).group_by(AssistantChunk.assistant_id, AssistantChunk.document)
	for assistant_id, document, _ in await _rows(db, documents):
		if assistant_id in assistants:
			g.link(assistants[assistant_id], g.add("document", f"{assistant_id}:{document}", document), "configured")

	return g.graph()


def to_cyclonedx(graph: Graph, organization: str, org_id: uuid.UUID) -> dict:
	"""CycloneDX 1.6: models, agents and data as components; providers and tool servers as services."""
	def properties(node: Node) -> list[dict]:
		return [{"name": "openproxyai:kind", "value": node.type}, *({"name": f"openproxyai:{k}", "value": v} for k, v in node.details.items())]

	depends: dict[str, list[str]] = {}
	for edge in graph.edges:
		depends.setdefault(edge.source, []).append(edge.target)
	return {
		"bomFormat": "CycloneDX",
		"specVersion": "1.6",
		"serialNumber": f"urn:uuid:{uuid.uuid4()}",
		"version": 1,
		"metadata": {
			"timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
			"component": {"type": "application", "bom-ref": f"organization:{org_id}", "name": f"AI systems of {organization}"},
		},
		"components": [
			{"type": COMPONENT_TYPES[n.type], "bom-ref": n.id, "name": n.name, "properties": properties(n)}
			for n in graph.nodes if n.type not in SERVICES
		],
		"services": [{"bom-ref": n.id, "name": n.name, "properties": properties(n)} for n in graph.nodes if n.type in SERVICES],
		"dependencies": [{"ref": ref, "dependsOn": sorted(targets)} for ref, targets in sorted(depends.items())],
	}
