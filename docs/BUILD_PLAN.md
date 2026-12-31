# Building plan: start here

Full plan: [superpowers/plans/2026-12-31-console-backend.md](superpowers/plans/2026-12-31-console-backend.md)

## Start a new session

Work from the `feat/console-screens` branch: the new console screens are there and not yet on `main`. Then paste:

> Read docs/BUILD_PLAN.md and the full plan it links. Continue phase 0 at task 0.3, test first. Do not push or deploy without asking me.

## Where things stand (2026-12-31)

| Part | State |
|---|---|
| Product modules (turn features on per organization) | Committed, off by default |
| Company monthly budget (part of phase 2) | Live on the API since 31 Dec |
| New console screens in `admin-console/` | Built (31 Dec), checked in demo mode only. On branch `feat/console-screens`; keep it off `main` until task 1.13 |
| Backend plan, phases 0 to 9 | Task 0.1 (decision records) built on `feat/console-screens`, not deployed; migration `f3a4b5c6d7e8`. 0.2 (lists and time series) built too. Next: 0.3, steps in [the phase 0 plan](superpowers/plans/2026-12-31-phase-0-spine.md) |

## Order

Phase 0 (decision records), 1 (connect the screens that already have a backend), 2 (budgets and alerts), 3 (data protection). Then show it to real companies before phases 4 to 9.

## Rules

- Tests first. Backend files use tabs.
- Commit messages are plain, with no mention of AI tools.
- The repository is public. Name no person and no private document in files or commits.
- Screens reading `admin-console/src/sample-data/` show made-up values. Do not deploy them as real protection.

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
