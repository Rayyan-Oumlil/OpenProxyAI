# Building plan: start here

Full plan: [superpowers/plans/2026-12-31-console-backend.md](superpowers/plans/2026-12-31-console-backend.md)

## Start a new session

Open it in the project folder itself, not in a new worktree: nothing is pushed yet. Then paste:

> Read docs/BUILD_PLAN.md and the full plan it links. Start phase 0, task 0.1. Write the step-by-step plan for the phase first, then build it test first. Do not push or deploy without asking me.

## Where things stand (2026-12-31)

| Part | State |
|---|---|
| Product modules (turn features on per organization) | Committed, off by default |
| Company monthly budget (part of phase 2) | Committed, not deployed |
| New console screens in `admin-console/` | Built (31 Dec), checked in demo mode only, not committed. Commit them before starting phase 0 |
| Backend plan, phases 0 to 9 | Written. Nothing else in it is built |

## Order

Commit the console screens. Then phase 0 (decision records), 1 (connect the screens that already have a backend), 2 (budgets and alerts), 3 (data protection). Then show it to real companies before phases 4 to 9.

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

## Before the next deploy

- Run `alembic upgrade head`: the code needs migration `e2f3a4b5c6d7`.
- Check live organizations' monthly budgets. One that is 0 or already used up is refused at once.
