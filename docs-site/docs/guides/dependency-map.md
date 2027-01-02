---
title: Dependency map and AI bill of materials
description: What your agents, assistants and keys depend on, and a CycloneDX file you can hand to an auditor.
---

# Dependency map and AI bill of materials

**Observability → Dependency map** lists every agent, assistant, API key, model, provider, tool server, tool and
assistant document, with what each one uses and what uses it. Admins only.

Links come from two places:

| Link | From |
|---|---|
| Configured | What an admin set up: an agent's key, an assistant's model and documents, a registered model's provider, a server's tools |
| Observed | The last 30 days: which key called which model, and which agent ran which tool |

A model that was called but is not in the model registry is marked, which is usually the first thing to fix.

## Download

**Download AI BOM** gives a [CycloneDX 1.6](https://cyclonedx.org/) JSON file: models as machine learning models,
agents and data as components, providers and tool servers as services, and the links between them. The export is
recorded in the audit log. Or call it:

```bash
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://your-gateway/api/v1/dependency-map/bom -o ai-bom.cdx.json
```

The file holds names, risk ratings and host names. It holds no prompt, no credential and no address beyond its host.
Agent and key names are in it, so share it as you would an asset inventory.

## What it does not cover

- Anything that does not pass through the gateway or is not registered in it.
- Training data and model internals: providers do not publish them here.
- Calls older than 30 days.
