# Building plan: start here

Full plan: [superpowers/plans/2026-12-31-console-backend.md](superpowers/plans/2026-12-31-console-backend.md)

## Start a new session

Work from the `feat/console-screens` branch: the new console screens are there and not yet on `main`. Then paste:

> Read docs/BUILD_PLAN.md and the full plan it links. Start phase 2 at task 2.1, test first. Do not push or deploy without asking me.

## Where things stand (2026-12-31)

| Part | State |
|---|---|
| Product modules (turn features on per organization) | Committed, off by default |
| Company monthly budget (part of phase 2) | Live on the API since 31 Dec |
| New console screens in `admin-console/` | Built, on branch `feat/console-screens`. Screens on made-up data now show in development and `/demo` only (task 1.13) |
| Backend plan, phases 0 to 9 | Phase 0 (0.1 to 0.4) and the phase 1 endpoints built on `feat/console-screens`, not deployed; migration head `d7e8f9a0b1c2`. Connected to the console: saved questions, retention. Not yet connected: home, governance, performance, setup progress, log filters and search, usage on keys and teams, webhook test. Next: phase 2 |

## Order

Phase 0 (decision records), 1 (connect the screens that already have a backend), 2 (budgets and alerts), 3 (data protection). Then show it to real companies before phases 4 to 9.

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
