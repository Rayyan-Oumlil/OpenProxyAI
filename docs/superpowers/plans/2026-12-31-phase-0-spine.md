# Phase 0: shared spine, step by step

Parent plan: [2026-12-31-console-backend.md](2026-12-31-console-backend.md). Each task: failing test, implementation, pass, commit.

## 0.1 Decision records

Every outcome already ends in `audit_logger.log_request` (chat, other modalities, realtime, internal model calls, refusals included), so the record is derived there. No call site and no change to `request_gate.py`.

| File | Change |
|---|---|
| `app/models/request_decision.py` | table `request_decisions` |
| `alembic/versions/f3a4b5c6d7e8_add_request_decisions.py` | table, indexes, row-level security, `SELECT, INSERT` for `app_user` |
| `app/services/decision_log.py` | `Decision`, `decide(...)` (pure), `record(db, decision)` |
| `app/services/audit_logger.py` | build and record one decision per logged request |

Rules:
- Only fixed codes are stored. Error messages and policy detail strings can quote the request, so neither is copied.
- A failed decision write is logged and does not lose the request log or the spend.
- It is written in batch-spend mode too.

Not covered: requests refused before authentication (no organization), and MCP tool calls, which do not go through `log_request` (phase 5 needs them).

## 0.2 Lists and time series

Built. `app/schemas/paging.py` (`CursorPage`, `list_params`, `paginate`) and `app/services/timeseries.py` (`parse_range`, `bucketed`). The page class is not called `Page` because the numbered one in `schemas/logs.py` still serves three screens; task 1.4 starts moving them. Times are naive UTC.

## 0.3 Durable jobs

1. Migration for `jobs` with row-level security. The worker scans organization by organization, like the other scheduled jobs.
2. `tests/e2e/test_jobs_e2e.py`: two workers never run one job; an expired lease is retried up to three times. Then `app/services/jobs.py` and the scheduler entry.

## 0.4 Notifications

1. `tests/test_notify.py`: one `dedupe_key` sends once; a failing channel does not stop the others.
2. `app/services/notify.py`; move `_send_email` out of `spend_report_service`.
