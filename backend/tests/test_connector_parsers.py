"""OpenAPI, WSDL and template definitions turned into tool operations."""

from __future__ import annotations

import json

import pytest

from app.services.integration_hub import openapi, templates, wsdl
from app.services.integration_hub.errors import ConnectorError
from tests.fixtures.connector_documents import OPENAPI, WSDL


def by_name(parsed):
	return {op["name"]: op for op in parsed.operations}


def test_each_operation_becomes_a_tool_and_writes_are_marked():
	parsed = openapi.parse(OPENAPI)
	ops = by_name(parsed)
	assert set(ops) == {"listOrders", "createOrder", "get_orders_id", "delete_order"}
	assert {name for name, op in ops.items() if op["write"]} == {"createOrder", "delete_order"}
	assert parsed.server_url == "https://orders.example.com/v1"
	assert parsed.skipped == [{"operation": "POST /upload", "reason": "the request body is not JSON"}]


def test_a_file_cannot_declare_the_credential_header():
	schema = by_name(openapi.parse(OPENAPI))["listOrders"]["input_schema"]
	assert set(schema["properties"]) == {"status", "X-Trace"}
	assert schema["additionalProperties"] is False


def test_references_are_inlined_and_recursion_stops():
	op = by_name(openapi.parse(OPENAPI))["createOrder"]
	body = op["input_schema"]["properties"]["body"]
	assert body["properties"]["qty"] == {"type": "integer"}
	assert "$ref" not in json.dumps(op)
	assert op["input_schema"]["required"] == ["body"]


def test_path_level_parameters_apply_to_every_method():
	op = by_name(openapi.parse(OPENAPI))["get_orders_id"]
	assert op["input_schema"]["required"] == ["id"]
	assert op["call"] == {"type": "http", "method": "GET", "path": "/orders/{id}", "params": [{"name": "id", "in": "path", "required": True}], "body": False}


@pytest.mark.parametrize("document,reason", [
	("swagger: '2.0'\npaths: {}", "OpenAPI 3"),
	("openapi: 3.0.0\npaths: {}", "no operation"),
	("just text", "OpenAPI"),
	("{not: [closed", "read"),
])
def test_unusable_openapi_files_are_refused_with_a_reason(document, reason):
	with pytest.raises(ConnectorError, match=reason):
		openapi.parse(document)


def test_alias_bombs_do_not_expand_without_bound():
	lines = ["openapi: 3.0.0", "x-a: &a {type: object, properties: {p: {type: string}}}"]
	previous = "a"
	for name in "bcdefghij":
		lines.append(f"x-{name}: &{name} {{type: object, properties: {{{', '.join(f'p{i}: *{previous}' for i in range(10))}}}}}")
		previous = name
	lines.append("paths: {/x: {get: {operationId: x, parameters: [{name: q, in: query, schema: *j}]}}}")
	with pytest.raises(ConnectorError, match="too large"):
		openapi.parse("\n".join(lines))


def test_wsdl_operation_becomes_a_tool():
	parsed = wsdl.parse(WSDL)
	assert parsed.server_url == "https://stock.example.com/soap"
	(op,) = parsed.operations
	assert op["name"] == "GetPrice" and op["write"] is True  # SOAP says nothing about side effects
	assert op["description"] == "Latest price."
	assert op["input_schema"]["properties"] == {"symbol": {"type": "string"}, "count": {"type": "integer"}}
	assert op["input_schema"]["required"] == ["symbol"]
	assert op["call"] == {
		"type": "soap", "action": "urn:stock#GetPrice", "version": "1.1", "namespace": "urn:stock", "element": "GetPrice",
		"fields": ["symbol", "count"], "qualified": True,
	}


@pytest.mark.parametrize("document,reason", [
	('<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>', "DOCTYPE"),
	("<not-wsdl/>", "WSDL 1.1"),
	("<unclosed", "read"),
	(WSDL.replace("<wsdl:types>", '<wsdl:import namespace="u" location="http://169.254.169.254/"/><wsdl:types>'), "import"),
])
def test_unusable_wsdl_files_are_refused_with_a_reason(document, reason):
	with pytest.raises(ConnectorError, match=reason):
		wsdl.parse(document)


def test_the_five_templates_are_valid_and_read_only():
	catalog = templates.catalog()
	assert {t["key"] for t in catalog} == {"sap", "servicenow", "salesforce", "dynamics", "health_records"}
	for entry in catalog:
		assert entry["label"] == "template" and entry["tested_on_real_system"] is False
		parsed = openapi.parse(templates.document(entry["key"]))
		assert parsed.operations and not any(op["write"] for op in parsed.operations), entry["key"]
		assert parsed.server_url is None  # the customer's own address, never a guess
