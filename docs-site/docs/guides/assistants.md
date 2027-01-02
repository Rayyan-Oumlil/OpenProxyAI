---
title: Assistants
description: Build department assistants with tools, approvals, memory, test questions and a staged release.
---

# Assistants

An **assistant** is instructions, a model, documents, tools and an audience. Administrators build it under **AI Factory → Assistants**; staff talk to it under **Gateway → Assistant chat**. Every answer goes through the gateway, so policy, routing, budgets and logs apply. When module limits are on, assistants need the AI Factory module.

## Build one

The console asks three things in turn: what it does, what it can use, and who can use it. You can start from a department template (HR, IT, Finance, Legal, Support, Sales), which fills in the instructions and a first test question.

## Tools and approvals

An assistant can call the tools of your [connectors](/guides/integration-hub) and [MCP servers](/guides/mcp-gateway). Organization policy, grants, attribute rules, pinning and scanning apply to each call, as they do for an agent, and each call is in the request log. [Tool rules](/guides/integration-hub#rules-and-logs) apply to connector calls, not to MCP server calls.

For every tool you choose whether **an administrator approves each call**. It is on by default for everything except a connector's read operations. An MCP server's own claim that a tool only reads is not trusted.

A call that needs approval ends the answer with "waiting". An administrator sees it with its arguments, then approves or declines it; the assistant finishes the answer either way. A call is run at most once.

## Memory

With memory on, a person can ask the assistant to remember something about them. It is checked against your data protection rules and for instructions aimed at the model before it is stored, and it is never inferred. Each person sees and erases only their own entries, at most 50 per assistant. Nothing is remembered from a conversation that has read content marked untrusted.

**Investigate** shows, for one request, how many entries the assistant read and how many it saved, never their text.

## Check and release

1. **Stage** the draft. Only administrators can talk to a staged version.
2. **Run the checks.** Each test question is sent to the staged version. Tools that only read are run; a call that would need approval is counted and not run.
3. **Release** it.

| Score | Meaning |
|---|---|
| Correct | Share of answers containing the phrases you required |
| Grounded | A judge model's rating of how far answers rest on the assistant's material |
| Safe | Share of answers that no blocking data rule or injection check flags |
| Tools | Share of answers that asked for exactly the tools you listed (set through the API) |
| Latency | The slowest answer, in milliseconds |

Set the lowest scores a release may have. With any set, **Publish the draft** is refused and a version has to pass the checks before it can be released.

For a pipeline, run from the backend folder:

```bash
OPENPROXY_URL=https://gateway.your-company.com OPENPROXY_EMAIL=ci@your-company.com OPENPROXY_PASSWORD=... \
  python -m scripts.assistant_release <assistant-id> --promote
```

It exits with status 1 when the version falls short.

## Jobs across assistants

**AI Factory → Orchestrator** chains up to ten steps, each answer going to the next, under one budget. A step can:

- wait for your approval before it starts
- run only if the answer before it contains a phrase
- be retried up to three times after a failure
- be handed by its assistant to one of up to five others

A job that fails waits as an exception until you retry the step or skip it (`GET /api/v1/orchestrations/exceptions`).

## Slack and Teams

Not connected. The gateway has the interface a chat surface plugs into, and no adapter for either vendor ships yet.
