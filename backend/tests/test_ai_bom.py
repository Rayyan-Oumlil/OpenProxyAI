"""The AI bill of materials must be a document CycloneDX's own validator accepts."""

import json
import os
import uuid

import pytest

from app.services.dependency_map import Edge, Graph, Node, to_cyclonedx

GRAPH = Graph(
	nodes=[
		Node("provider:openai", "provider", "openai", {"endpoints": "api.openai.com"}),
		Node("model:openai/gpt-6-luna", "model", "openai/gpt-6-luna", {"registered": "yes", "risk_rating": "high"}),
		Node("agent:1", "agent", "claims-triage", {"status": "active"}),
		Node("api_key:2", "api_key", "ci-pipeline", {}),
		Node("assistant:3", "assistant", "Claims helper", {"status": "published"}),
		Node("document:3:handbook.txt", "document", "handbook.txt", {}),
		Node("mcp_server:4", "mcp_server", "crm", {"endpoint": "crm.internal"}),
		Node("tool:4:lookup", "tool", "crm__lookup", {"status": "approved"}),
	],
	edges=[
		Edge("agent:1", "api_key:2", "configured"),
		Edge("api_key:2", "model:openai/gpt-6-luna", "observed"),
		Edge("model:openai/gpt-6-luna", "provider:openai", "configured"),
		Edge("assistant:3", "model:openai/gpt-6-luna", "configured"),
		Edge("assistant:3", "document:3:handbook.txt", "configured"),
		Edge("agent:1", "tool:4:lookup", "observed"),
		Edge("tool:4:lookup", "mcp_server:4", "configured"),
	],
)


def test_the_bom_passes_the_cyclonedx_validator():
	try:
		from cyclonedx.schema import SchemaVersion
		from cyclonedx.validation.json import JsonStrictValidator
	except ImportError:
		assert not os.environ.get("E2E_TESTS_REQUIRED"), "CI installs cyclonedx-python-lib[json-validation]"
		pytest.skip("cyclonedx-python-lib is not installed")
	bom = to_cyclonedx(GRAPH, "Northwind", uuid.uuid4())
	assert JsonStrictValidator(SchemaVersion.V1_6).validate_str(json.dumps(bom)) is None


def test_every_part_is_listed_once_and_every_link_points_at_a_part():
	bom = to_cyclonedx(GRAPH, "Northwind", uuid.uuid4())
	refs = [c["bom-ref"] for c in bom["components"]] + [s["bom-ref"] for s in bom["services"]]
	assert sorted(refs) == sorted(n.id for n in GRAPH.nodes)
	assert {c["type"] for c in bom["components"] if c["bom-ref"].startswith("model:")} == {"machine-learning-model"}
	assert {s["bom-ref"] for s in bom["services"]} == {"provider:openai", "mcp_server:4"}
	linked = {(d["ref"], target) for d in bom["dependencies"] for target in d["dependsOn"]}
	assert linked == {(e.source, e.target) for e in GRAPH.edges}
