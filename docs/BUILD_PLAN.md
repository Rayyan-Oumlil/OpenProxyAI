# Building plan: start here

Full plan: [superpowers/plans/2026-12-31-console-backend.md](superpowers/plans/2026-12-31-console-backend.md)

## Start a new session

Work from the `feat/console-screens` branch: the new console screens are there and not yet on `main`. Then paste:

> Read docs/BUILD_PLAN.md and the full plan it links. Show phases 0 to 3 to real companies before starting phase 4. Do not push or deploy without asking me.

## Where things stand (2026-12-31)

| Part | State |
|---|---|
| Product modules (turn features on per organization) | Committed, off by default |
| Company monthly budget (part of phase 2) | Live on the API since 31 Dec |
| New console screens in `admin-console/` | Built, on branch `feat/console-screens`. Screens on made-up data now show in development and `/demo` only (task 1.13) |
| Backend plan, phases 0 to 9 | Phases 0 to 3 built on `feat/console-screens`, not deployed; migration head `f9a0b1c2d3e4`. API keys and teams do not yet show the new usage fields. Alerts go to every channel the organization set up, not one per rule. Phase 3 left out: classifier rules, rules scoped to a team, and the business reason and dispute on an incident. The policy switches stay in the policy (they were not converted to rules); their hits also become incidents. Where a request cannot be rewritten (playground, realtime, batch, evals, tool calls) a mask rule stops it. Tool results are not checked by the rules. Secrets come from detect-secrets, plus our own prefix patterns for current OpenAI and Anthropic keys. |
| Phase 10, coding agent gateway | On `main`, API not deployed; migration head `a1c2e3f4b5d6`. Claude Code (`/v1/messages`) and Codex (streamed `/v1/responses`) work against a fake provider, not yet against Anthropic or OpenAI. Tool rules have an API and no screen. See `docs/guides/coding-agents.md`. |
| Phase 11, policy replay | On `main`, API not deployed; migration head `b2d3f4a5c6e7`. API only, no screen. Reads captured text, which only chat requests have. |
| Phase 12, red teaming | On `main`, API not deployed; migration head `c3e4f5a6b7d8`. API only, no screen, no built-in attacks. Release gates wait for phase 7. |
| Phase 7, release gates | First slice only: the prompt promotion gate can cap the eval run's cost and require a red team run of the same system prompt. Org-wide settings, not a `release_gates` table per target. |
| Phase 7, automatic scoring | An evaluator grades a sample of captured requests; migration head `e5a6b7c8d9f0`. API only, no screen. |
| Phase 7, review queue | Approve or reject captured conversations; approved ones are kept as knowledge; migration head `f6b7c8d9e0a1`. API only: the Review queue and Approvals screens are not connected. No embeddings, silver tier or synthetic data. |
| Phase 5, agent control | Built: pause, sign-off, loop stop, daily limit; migration head `d4f5a6b7c8e9`. The Agents screen is connected and holds the tool-call approvals. Only MCP tool calls are counted. |

## Order

Phase 0 (decision records), 1 (connect the screens that already have a backend), 2 (budgets and alerts), 3 (data protection). Then show it to real companies. After that: 10 (coding agent gateway), 11 (policy replay), 12 (red teaming), 5 (agent control), 4 (browser extensions and shadow AI), then 6 to 9.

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
