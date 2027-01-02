"""Starting points for common business systems, written from their public API shapes.

None has been tried against a real system: each is labelled a template everywhere it appears. All are read only.
"""

from __future__ import annotations

import json

from app.services.integration_hub.errors import ConnectorError

_TEXT = {"type": "string"}


def _query(name: str, description: str = "", required: bool = False, schema: dict | None = None) -> dict:
	return {"name": name, "in": "query", "required": required, "description": description, "schema": schema or _TEXT}


def _path(name: str, description: str = "") -> dict:
	return {"name": name, "in": "path", "required": True, "description": description, "schema": _TEXT}


def _get(operation: str, summary: str, *parameters: dict) -> dict:
	return {"get": {"operationId": operation, "summary": summary, "parameters": list(parameters)}}


_ODATA = (_query("$filter"), _query("$select"), _query("$top", schema={"type": "integer"}))

_TEMPLATES: dict[str, dict] = {
	"sap": {
		"name": "SAP S/4HANA business partners",
		"address_hint": "https://<your-sap-host>/sap/opu/odata/sap/API_BUSINESS_PARTNER",
		"paths": {
			"/A_BusinessPartner": _get("list_business_partners", "List business partners", *_ODATA),
			"/A_BusinessPartner('{id}')": _get("get_business_partner", "One business partner", _path("id", "Business partner number")),
		},
	},
	"servicenow": {
		"name": "ServiceNow Table API",
		"address_hint": "https://<instance>.service-now.com/api/now",
		"paths": {
			"/table/incident": _get(
				"list_incidents", "List incidents", _query("sysparm_query"), _query("sysparm_fields"), _query("sysparm_limit", schema={"type": "integer"})
			),
			"/table/incident/{sys_id}": _get("get_incident", "One incident", _path("sys_id")),
		},
	},
	"salesforce": {
		"name": "Salesforce REST API",
		"address_hint": "https://<domain>.my.salesforce.com/services/data/v60.0",
		"paths": {
			"/query": _get("soql_query", "Run a SOQL query (read only in Salesforce)", _query("q", "SOQL SELECT statement", required=True)),
			"/sobjects/Account/{id}": _get("get_account", "One account", _path("id")),
		},
	},
	"dynamics": {
		"name": "Dynamics 365 Web API",
		"address_hint": "https://<org>.crm.dynamics.com/api/data/v9.2",
		"paths": {
			"/accounts": _get("list_accounts", "List accounts", *_ODATA),
			"/contacts": _get("list_contacts", "List contacts", *_ODATA),
		},
	},
	"health_records": {
		"name": "Health records (FHIR R4)",
		"address_hint": "https://<your-fhir-server>/fhir",
		"paths": {
			"/Patient/{id}": _get("get_patient", "One patient record", _path("id")),
			"/Observation": _get(
				"list_observations", "Observations of one patient", _query("patient", required=True), _query("category"),
				_query("_count", schema={"type": "integer"}),
			),
		},
	},
}


def catalog() -> list[dict]:
	return [
		{"key": key, "name": t["name"], "label": "template", "tested_on_real_system": False, "address_hint": t["address_hint"]}
		for key, t in _TEMPLATES.items()
	]


def document(key: str) -> str:
	template = _TEMPLATES.get(key)
	if template is None:
		raise ConnectorError(f"Unknown template: {key}")
	return json.dumps({"openapi": "3.0.3", "info": {"title": template["name"], "version": "template"}, "paths": template["paths"]})
