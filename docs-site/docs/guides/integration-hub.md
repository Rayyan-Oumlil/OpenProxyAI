---
title: Integration Hub
description: Turn an OpenAPI file, a SOAP service or a PostgreSQL database into governed tools for your agents.
---

# Integration Hub

A **connector** makes a business system available to agents as tools on the [MCP gateway](/guides/mcp-gateway) (`POST /v1/mcp`). Each operation is one tool, named `<connector>__<operation>`, and gets the same controls as any MCP tool: organization policy, grants, bundles, [attribute rules and credential scope](/security/agent-identities-and-policy), trust rules, [tool rules](#rules-and-logs) and one audit row per call.

Open **Gateway → Connectors** in the console, or use `/api/v1/connectors`. Only admins can create or change connectors. When module limits are on, managing connectors needs the AI Factory module.

## What you can connect

| Type | You provide | Tools you get |
|---|---|---|
| REST | An OpenAPI 3 file (JSON or YAML) | One per operation with a JSON body or none |
| SOAP | A WSDL 1.1 file | One per SOAP 1.1 or 1.2 operation with a literal body |
| Database | A PostgreSQL address, a role and a list of tables | One read-only query tool per table |

Operations the gateway cannot run are listed on the connector with the reason. Not supported: Swagger 2.0, non-JSON request bodies, WSDL files that import other files, SOAP encoding and derived XSD types.

**Operations that change data start switched off.** For REST that is anything other than `GET` and `HEAD`. A WSDL does not say which operations only read, so every SOAP operation starts off.

```bash
curl -X POST https://gateway.your-company.com/api/v1/connectors \
  -H "Authorization: Bearer $ADMIN_JWT" -H "Content-Type: application/json" \
  -d '{"name": "orders", "kind": "openapi", "document": "<the file as a string>",
       "base_url": "https://orders.your-company.com/v1",
       "auth": {"type": "bearer", "token": "..."}, "health_path": "/me"}'
```

## Credentials and addresses

- Credentials (bearer token, user name and password, or an API key header) are encrypted like provider keys. The API never returns them.
- Moving a connector to another address requires entering the credential again.
- The address must use HTTPS and resolve to a public address. The connection goes to the address that was checked, and redirects are refused.
- Systems on your own network need the operator setting `ALLOW_INTERNAL_CONNECTORS=true`. It applies to every organization on the deployment, so leave it off on a multi-tenant one. Cloud metadata and link-local addresses are refused either way.

## Read-only database

Agents never send SQL. A tool call names columns, filters, an order and a limit (at most 500 rows):

```json
{"columns": ["id", "status"], "where": [{"column": "total", "op": "gt", "value": 100}], "order_by": "id", "limit": 20}
```

The gateway builds the query from the table's real columns, sends every value as a parameter, and runs it in a `READ ONLY` transaction, so the database itself refuses writes. Give the connector a role that has `SELECT` on the allowed tables and nothing else; a connection check tells you if the role can also write.

```sql
CREATE ROLE agent_reader LOGIN PASSWORD '...';
GRANT USAGE ON SCHEMA public TO agent_reader;
GRANT SELECT ON public.orders, public.customers TO agent_reader;
```

TLS is verified against the host name by default. `"sslmode": "require"` encrypts without checking the certificate; `"disable"` is only accepted with `ALLOW_INTERNAL_CONNECTORS`.

## Connection checks

A new or changed connector is **Not tested**. **Check** sets one of:

| Status | Meaning |
|---|---|
| Checked OK | A request with your credential on the health check path succeeded, or the database connected and read each allowed table. |
| Reachable, not verified | The system answered, but nothing proved the credential works. Set a health check path. SOAP connectors go no further than this. |
| Check failed | No answer, a refused credential, or a missing table. |

The status is what the last check found; it is not monitored continuously.

## Versions and disable

Upload a newer file (or a new table list) to create a version. You can go back to an earlier one. A new or changed operation that changes data is never switched on by itself. **Disable** removes all of a connector's tools at once.

## Rules and logs

- [Tool rules](/guides/mcp-gateway) apply to connector calls: a rule with pattern `orders__delete*` and action block stops the call, a monitor rule records it.
- Arguments are checked by your keyword, PII and data protection rules before anything is sent.
- Each connector has an injection scan mode for what comes back: off, log, redact or block.
- A system's error text is not passed to the agent, only its HTTP status.
- Answers larger than 1 MB are refused (database results are cut to fit).

## Templates

Templates exist for SAP business partners, the ServiceNow Table API, the Salesforce REST API, the Dynamics 365 Web API and FHIR health records. They are **templates**: written from the public shape of each API and **not yet tried against a real system**. They only read. Expect to adjust paths and authentication, and check the result before relying on it. Salesforce and Dynamics tokens expire, and the gateway does not refresh them.
