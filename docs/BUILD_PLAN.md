# Building plan: start here

Full plan: [superpowers/plans/2026-12-31-console-backend.md](superpowers/plans/2026-12-31-console-backend.md)

## Start a new session

Work from `main`. Then paste:

> Read docs/BUILD_PLAN.md and the full plan it links. Do not push, merge or deploy without asking me.

## Where things stand (2027-01-01)

Everything in the table was merged to `main` and deployed on 2027-01-01 (database revision `1a2b3c4d5e6f`), except the rows marked *in review*. The "not built" notes are still current. Where a row mentions a branch or an undeployed API, that is history.

| Part | State |
|---|---|
| Scheduled jobs, starter attacks, response checks (*in review*) | Jobs only visit organizations with work due. 24 starter attacks and weekly runs. Links that leak data, hidden characters and running markup are removed from answers. |
| Detection follow-up (*in review*) | New-network alerts, sensitivity, weekly report, sealed case export. Injection can run on a local ONNX model, measured (shrunk copy: 11 of 24 starter attacks, text patterns: 2) but not enabled; the API needs about 2 GB for it. Migration head `4d5e6f7a8b9c`. |
| Product modules (turn features on per organization) | Committed, off by default |
| Company monthly budget (part of phase 2) | Live on the API since 31 Dec |
| New console screens in `admin-console/` | Built, on branch `feat/console-screens`. Screens on made-up data now show in development and `/demo` only (task 1.13) |
| Backend plan, phases 0 to 9 | Phases 0 to 3 built on `feat/console-screens`, not deployed; migration head `f9a0b1c2d3e4`. API keys and teams do not yet show the new usage fields. Alerts go to every channel the organization set up, not one per rule. Phase 3 left out: classifier rules, rules scoped to a team, and the business reason and dispute on an incident. The policy switches stay in the policy (they were not converted to rules); their hits also become incidents. Where a request cannot be rewritten (playground, realtime, batch, evals, tool calls) a mask rule stops it. Tool results are not checked by the rules. Secrets come from detect-secrets, plus our own prefix patterns for current OpenAI and Anthropic keys. |
| Phase 10, coding agent gateway | On `main`, API not deployed; migration head `a1c2e3f4b5d6`. Claude Code (`/v1/messages`) and Codex (streamed `/v1/responses`) work against a fake provider, not yet against Anthropic or OpenAI. Tool rules have an API and no screen. See `docs/guides/coding-agents.md`. |
| Phase 11, policy replay | On `main`, API not deployed; migration head `b2d3f4a5c6e7`. API only, no screen. Reads captured text, which only chat requests have. |
| Phase 12, red teaming | On `main`, API not deployed; migration head `c3e4f5a6b7d8`. API only, no screen, no built-in attacks. Release gates wait for phase 7. |
| Screens for red teaming and rule replay | Security tests and Rule replay read the real API. Tool rules still have no screen. |
| Phase 8, detection and cases | Repeated blocks, unusual volume and first use of a tool; cases with a timeline, revoke and pause; baselines. Not built: new-location detector, sensitivity setting, the fuller weekly report. Migration head `a7b8c9d0e1f2`. |
| Phases 13 and 14, posture and governance center | Findings from records, why requests were stopped, owner and review date per asset; migration head `b8c9d0e1f2a3`. Attack surface is covered only by these findings. |
| Phase 4, AI service use and access rules | Extension API, a Chrome and Edge extension in `extension/` (not published), AI apps and Access rules screens; migration head `c9d0e1f2a3b4`. Not built: checking typed text, the VS Code extension, repeat-violation rules, detecting personal accounts (built since, see below). |
| Protected documents, retrieval check, discovery | A data protection rule that fingerprints documents; `POST /v1/guard/chunks` for a retrieval pipeline; file scan on Data discovery. Not built: matching reworded text, storage connectors |
| Plan gaps (2027-01-02) | On `feat/plan-gaps`, not merged or deployed; no migration. The browser extension reports company or personal accounts; data protection rules find names and health data (word rules, English and French); Investigate shows memory read and written. Account detection has only run on stand-in pages. |
| AI Factory, build phase (2027-01-02) | On `feat/build-phase`, not merged or deployed; migration head `5d8e1f2a3b4c`. Assistants call connector and MCP tools with approvals, keep per-person memory, and go draft, staged, published behind test questions and scores (`backend/scripts/assistant_release.py` for CI). Jobs branch, retry, delegate and wait as exceptions. Step-by-step builder, department templates, staff chat screen. Not built: Slack and Teams adapters (interface only), a drawing canvas. Tested against a fake provider only. This replaces the "not built" notes on the two AI Factory rows below. |
| AI Factory, first part | Assistants built on uploaded text files: audience, versions, rollback, release check, chat with sources. Screen for tool rules too. Migration head `e1f2a3b4c5d6`. Not built: other channels, embeddings, orchestrator, studio |
| Investigate and orchestrator | One request explained from its records; jobs across assistants with approvals and a budget. Migration head `0f1a2b3c4d5e`.  |
| Question topics, synthetic knowledge, user context | Labels captured questions with the organization's topics; draft rewordings a person keeps; context a person writes about themself, added to their assistant chats only. Migration head `1a2b3c4d5e6f` |
| Phase 7, release gates | First slice only: the prompt promotion gate can cap the eval run's cost and require a red team run of the same system prompt. Org-wide settings, not a `release_gates` table per target. |
| Phase 7, automatic scoring | An evaluator grades a sample of captured requests; migration head `e5a6b7c8d9f0`. Set up on the Review queue screen. |
| Phase 7, review queue | Approve or reject captured conversations; approved ones are kept as knowledge; migration head `f6b7c8d9e0a1`. The Review queue and Approved knowledge screens are connected. No embeddings, silver tier or synthetic data. |
| Phase 5, agent control | Built: pause, sign-off, loop stop, daily limit; migration head `d4f5a6b7c8e9`. The Agents screen is connected and holds the tool-call approvals. Only MCP tool calls are counted. |

## Order

All phases of the console plan are built at least in part. What remains is the "not built" list of each row, and:

1. Enable the measured injection model on the server (more memory for the API, `PROMPT_INJECTION_MODEL_DIR`).
2. Test against the real OpenAI and Anthropic APIs (needs keys).
3. Turn module limits on (`MODULES_ENFORCED`), after setting each organization's plan.

Integration hub connectors are built on request.

## Rules

- Tests first. Backend files use tabs.
- Commit messages are plain, with no mention of AI tools.
- The repository is public. Name no person and no private document in files or commits.
- Anything reading `admin-console/src/sample-data/` shows made-up values: keep it behind `showSamples()`.

## Tests

Same Postgres, Redis and variables as `.github/workflows/ci.yml`, then `alembic upgrade head` and, from `backend/`:

```bash
python -m pytest tests -q -m "not integration"
python -m pytest tests -q -m integration
ruff check .
```

Last full run (2026-12-31): 2,529 passed and 136 skipped; integration 495 passed and 2 skipped.

## Deploying

- A push to `main` deploys the console, docs and website to production. The API is deployed separately.
- The API runs `alembic upgrade head` itself when it starts.
