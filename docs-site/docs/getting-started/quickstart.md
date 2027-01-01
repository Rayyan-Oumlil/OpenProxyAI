---
title: Quickstart
description: Deploy OpenProxyAI, register an organization, and send your first proxied request in a few minutes.
---

# Quickstart

Get from zero to your first proxied request in a few minutes.

## 1. Deploy OpenProxyAI

```bash
git clone https://github.com/Rayyan-Oumlil/OpenProxyAI.git
cd OpenProxyAI
docker compose -f docker-compose.demo.yml up --build
```

This starts a try-out stack on your machine: the API on `http://localhost:8000`, the admin console on `http://localhost:5173`, Postgres, Redis and a stand-in model provider, so no provider key is needed. Its credentials are public, so never deploy it: for a real installation follow [Deploying OpenProxyAI](/guides/deployment).

## 2. Get an organization

The try-out stack already has one, with a provider key and some traffic: sign in at `http://localhost:5173` as `admin@example.com` / `DemoPass123!` and go to step 3. On your own installation, register one:

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "you@company.com",
    "password": "a-strong-password",
    "name": "Your Name",
    "org_name": "Your Org"
  }'
```

The response includes an `access_token` — use it to sign in to the admin console and issue your first API key.

## 3. Create an API key

On your own installation, add your provider's key first, on the console's Provider Keys screen. Then:

From the admin console (or `POST /api/v1/api-keys`), create a key scoped to `proxy:llm`. Keys are shown once at creation — store them in a secret manager, not in source control. See [Authentication](/getting-started/authentication) for the full key lifecycle.

## 4. Send your first request

OpenProxyAI is OpenAI-API-compatible. Point any existing OpenAI SDK at it:

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key=os.environ["OPENPROXY_KEY"],
)

response = client.chat.completions.create(
    model="openai/gpt-6.1-sol",
    messages=[{"role": "user", "content": "hello"}],
    extra_headers={
        "x-openproxy-team-id": "00000000-0000-0000-0000-000000000000",  # your team's UUID
        "x-openproxy-labels": '{"app": "quickstart"}',
    },
)
```

The `x-openproxy-team-id` header attributes the request to a team's limits and budget (use your team's real UUID, or leave it out if your key is already tied to a team). `x-openproxy-labels` tags the request in the log. Guardrails are not chosen per request: the organization's policy applies to every call — see [Policies & Guardrails](/core-concepts/policies-and-guardrails).

## 5. Verify it worked

Check the response headers or the admin console's request log — you should see the request logged with its cost, latency breakdown, and cache status (`hit` or `miss`).

## Next steps

- [Authentication](/getting-started/authentication) — key permissions and rotation
- [Request Pipeline](/core-concepts/request-pipeline) — what happens to every request
- [API Reference](/api-reference/overview) — full endpoint list
