"""A WSDL 1.1 file turned into one tool per SOAP operation. Pure; imports are refused rather than fetched.

Supported: SOAP 1.1 and 1.2 bindings, document and rpc style with literal bodies, XSD types declared in the file.
Type and message references are matched by local name.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from app.services.integration_hub import safe_xml
from app.services.integration_hub.errors import ConnectorError
from app.services.integration_hub.names import tool_name
from app.services.integration_hub.openapi import MAX_DESCRIPTION, MAX_OPERATIONS, Parsed

WSDL = "{http://schemas.xmlsoap.org/wsdl/}"
XSD = "{http://www.w3.org/2001/XMLSchema}"
BINDINGS = {"{http://schemas.xmlsoap.org/wsdl/soap/}": "1.1", "{http://schemas.xmlsoap.org/wsdl/soap12/}": "1.2"}
NCNAME = re.compile(r"[A-Za-z_][A-Za-z0-9._-]{0,120}")
MAX_TYPE_DEPTH = 6
MAX_FIELDS = 5000
_SIMPLE = {
	**dict.fromkeys(("int", "integer", "long", "short", "byte", "unsignedInt", "unsignedLong", "unsignedShort", "nonNegativeInteger", "positiveInteger"), "integer"),
	**dict.fromkeys(("decimal", "float", "double"), "number"),
	"boolean": "boolean",
}


class _Unsupported(Exception):
	pass


def _local(reference: str | None) -> str:
	return (reference or "").rpartition(":")[2]


class _Types:
	def __init__(self, root: ET.Element) -> None:
		self.elements: dict[str, tuple[ET.Element, str, bool]] = {}
		self.named: dict[str, ET.Element] = {}
		self._count = 0
		for schema in root.iter(f"{XSD}schema"):
			namespace = schema.get("targetNamespace", "")
			qualified = schema.get("elementFormDefault") == "qualified"
			for child in schema:
				name = child.get("name", "")
				if child.tag == f"{XSD}element":
					self.elements[name] = (child, namespace, qualified)
				elif child.tag in (f"{XSD}complexType", f"{XSD}simpleType"):
					self.named[name] = child

	def schema_of(self, element: ET.Element | None, type_name: str | None, depth: int) -> dict:
		if depth > MAX_TYPE_DEPTH:
			raise _Unsupported("its types are nested too deeply or refer to themselves")
		declared = None
		if element is not None:
			type_name = element.get("type") or type_name
			declared = element.find(f"{XSD}complexType")
			if declared is None:
				declared = element.find(f"{XSD}simpleType")
		if declared is None and type_name:
			declared = self.named.get(_local(type_name))
		if declared is None:
			return {"type": _SIMPLE.get(_local(type_name), "string")}
		if declared.tag == f"{XSD}simpleType":
			restriction = declared.find(f"{XSD}restriction")
			return {"type": _SIMPLE.get(_local(restriction.get("base") if restriction is not None else None), "string")}
		return self.object_of(declared, depth)

	def object_of(self, declared: ET.Element, depth: int) -> dict:
		if declared.find(f"{XSD}complexContent") is not None or declared.find(f"{XSD}simpleContent") is not None:
			raise _Unsupported("it uses derived types")
		properties: dict[str, dict] = {}
		required: list[str] = []
		for group in ("sequence", "all", "choice"):
			for container in declared.findall(f"{XSD}{group}"):
				for child in container:
					if child.tag == f"{XSD}annotation":
						continue
					name = child.get("name", "")
					if child.tag != f"{XSD}element" or not NCNAME.fullmatch(name):
						raise _Unsupported("it uses element references, wildcards or nested groups")
					self._count += 1
					if self._count > MAX_FIELDS:
						raise ConnectorError("The types in this WSDL are too large")
					schema = self.schema_of(child, None, depth + 1)
					if child.get("maxOccurs", "1") not in ("0", "1"):
						schema = {"type": "array", "items": schema}
					properties[name] = schema
					if group != "choice" and child.get("minOccurs", "1") != "0":
						required.append(name)
		return {"type": "object", "properties": properties, **({"required": required} if required else {})}


def _refuse_imports(root: ET.Element) -> None:
	external = root.find(f".//{WSDL}import") is not None or root.find(f".//{XSD}include") is not None
	external = external or any(node.get("schemaLocation") for node in root.iter(f"{XSD}import"))
	if external:
		raise ConnectorError("This WSDL imports other files. Imports are not fetched: provide one file with everything in it")


def _soap(element: ET.Element, tag: str) -> tuple[ET.Element | None, str]:
	for namespace, version in BINDINGS.items():
		if (found := element.find(f"{namespace}{tag}")) is not None:
			return found, version
	return None, ""


def _inputs(types: _Types, root: ET.Element, abstract: ET.Element, style: str, operation: str, body: ET.Element | None):
	"""(element name, namespace, qualified children, object schema) of the request body."""
	incoming = abstract.find(f"{WSDL}input")
	wanted = _local(incoming.get("message") if incoming is not None else None)
	message = next((m for m in root.findall(f"{WSDL}message") if m.get("name") == wanted), None)
	if message is None:
		raise _Unsupported("its input message is missing")
	parts = message.findall(f"{WSDL}part")
	if style == "rpc":
		namespace = (body.get("namespace") if body is not None else None) or root.get("targetNamespace", "")
		properties = {p.get("name", ""): types.schema_of(None, p.get("type"), 1) for p in parts}
		if not all(NCNAME.fullmatch(name) for name in properties):
			raise _Unsupported("a message part has no usable name")
		return operation, namespace, False, {"type": "object", "properties": properties, "required": list(properties)}
	if len(parts) != 1 or _local(parts[0].get("element")) not in types.elements:
		raise _Unsupported("its input is not a single element declared in this file")
	element, namespace, qualified = types.elements[_local(parts[0].get("element"))]
	if not NCNAME.fullmatch(element.get("name", "")):
		raise _Unsupported("its input element has no usable name")
	schema = types.schema_of(element, None, 0)
	if schema.get("type") != "object":
		raise _Unsupported("its input element is not a structure")
	return element.get("name"), namespace, qualified, schema


def parse(document: str) -> Parsed:
	root = safe_xml.parse(document)
	if root.tag != f"{WSDL}definitions":
		raise ConnectorError("This is not a WSDL 1.1 file")
	_refuse_imports(root)
	types = _Types(root)
	port_types = {p.get("name"): p for p in root.findall(f"{WSDL}portType")}
	operations: list[dict] = []
	skipped: list[dict[str, str]] = []
	done: set[str] = set()
	taken: set[str] = set()
	address = None
	for binding in root.findall(f"{WSDL}binding"):
		soap_binding, version = _soap(binding, "binding")
		abstract_port = port_types.get(_local(binding.get("type")))
		if soap_binding is None or abstract_port is None:
			continue
		address = address or _address(root, binding.get("name"))
		for bound in binding.findall(f"{WSDL}operation"):
			name = bound.get("name", "")
			if name in done or not NCNAME.fullmatch(name):
				continue
			done.add(name)
			soap_operation, _ = _soap(bound, "operation")
			incoming = bound.find(f"{WSDL}input")
			body = _soap(incoming, "body")[0] if incoming is not None else None
			abstract = next((o for o in abstract_port.findall(f"{WSDL}operation") if o.get("name") == name), None)
			style = (soap_operation.get("style") if soap_operation is not None else None) or soap_binding.get("style", "document")
			try:
				if abstract is None:
					raise _Unsupported("it is not declared in the port type")
				if body is not None and body.get("use", "literal") != "literal":
					raise _Unsupported("SOAP encoding is not supported")
				element, namespace, qualified, schema = _inputs(types, root, abstract, style, name, body)
			except _Unsupported as exc:
				skipped.append({"operation": name, "reason": str(exc)})
				continue
			action = soap_operation.get("soapAction", "") if soap_operation is not None else ""
			documentation = abstract.findtext(f"{WSDL}documentation", "").strip()
			operations.append({
				"name": tool_name(name, taken),
				"description": (documentation or f"SOAP operation {name}")[:MAX_DESCRIPTION],
				"write": True,  # a WSDL does not say which operations only read, so none is assumed to
				"input_schema": {**schema, "additionalProperties": False},
				"call": {
					"type": "soap", "action": re.sub(r'[\x00-\x1f"]', "", action), "version": version, "namespace": namespace,
					"element": element, "fields": list(schema.get("properties", {})), "qualified": qualified,
				},
			})
			if len(operations) > MAX_OPERATIONS:
				raise ConnectorError(f"The WSDL has more than {MAX_OPERATIONS} operations; split it")
	if not operations:
		reasons = "; ".join(f"{s['operation']}: {s['reason']}" for s in skipped[:5])
		raise ConnectorError(f"The WSDL has no SOAP operation that can be used. {reasons}".strip())
	service = root.find(f"{WSDL}service")
	title = service.get("name", "") if service is not None else ""
	return Parsed(title=title[:120], server_url=address, operations=operations, skipped=skipped)


def _address(root: ET.Element, binding: str | None) -> str | None:
	for port in root.iter(f"{WSDL}port"):
		if _local(port.get("binding")) == binding:
			node, _ = _soap(port, "address")
			if node is not None and re.fullmatch(r"https?://\S+", node.get("location", "")):
				return node.get("location")
	return None
