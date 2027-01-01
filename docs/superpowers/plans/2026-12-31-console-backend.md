# Console Backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. This is the master plan for 69 screens. Before starting a phase, expand that phase into its own step-by-step plan (test, fail, implement, pass, commit) using the tables, signatures and test names below.

**Goal:** Every number, table and button on the 69 console screens is backed by real data and real behaviour.

**Architecture:** One FastAPI backend, one Postgres (RLS per org), Redis for counters. One new shared spine, the *decision record* (what the gateway decided about each request and why), feeds Home, DLP, Detection, Governance and Reports. Each module adds its own tables, router and service on top of it.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, Postgres 16 + pgvector, Redis 7, APScheduler, litellm.

**Spec:** the canvas "OpenProxyAI website redesign" (69 boards) and `2026-12-30-product-modules.md`.

## Global constraints

- Every org-owned table has `org_id`, an index starting with `org_id`, and a row-level security policy in its migration (`FORCE ROW LEVEL SECURITY`).
- Console routers live under `/api/v1/...`, use JWT auth and `require_module(key)`. Gateway traffic, guardrails, budgets, rate limits and audit logging are never module-gated.
- Roles: `admin` writes, `developer` writes only its own work, `viewer` reads. Every admin write calls `log_admin_action`.
- Prompt and answer text is stored only through `payload_capture` (masked, sampled, expiring). New features never add a second copy of raw text.
- Anything that can block traffic ships with a `monitor` mode first and fails closed only when an admin chooses `block`.
- No external fetch without an SSRF guard. Connector secrets are encrypted with `utils/crypto`.
- Backend files use tabs. Tests: real Postgres and Redis (`tests/e2e`), fake provider. Coverage 80% or more.
- New head migration chains from `e2f3a4b5c6d7`.
- The console already states each response shape, in `admin-console/src/sample-data/` (one module per feature, snake_case). Use those interfaces for the response models, or change both in one commit. To connect a screen, swap its `useSample(key, DATA)` call for the request, then delete the data.
- When a phase ships, set its module to `available` in `backend/app/modules.py`.

## Do not deploy before

The console shows sample data as if it were real. These screens state that something is protected, watched or blocked. Keep each one off any server real people use until its phase is done: Dlp, Incidents, Incident, Rules, Rule, Employee, Protected, RagGuard, Discovery, Shadow, Sites, Detect, Cases, Case, Baselines, Redteam, Agents, Alerts, Report, Home ("Needs your attention", "What is protecting you"), Channels, Privacy, Inventory, Scorecard (release check), Foundry, Investigate, Intel, Review, Approval, Profiles, Query (saved questions), Factory, Wizard, Sources, Builder, Deploy, BotDash.

The console ships as one build, so this rule needs task 1.13 before it can be followed.

## Screen coverage

**Ready** = endpoints exist, wire them. **Partial** = some data exists. **Missing** = no backend.

| Screen | State | Today | Still needed | Phase |
|---|---|---|---|---|
| Login | Ready | `auth`, `sso` | nothing | 1 |
| Start | Ready | `provider-keys`, `api-keys`, `auth/me` | setup-progress endpoint | 1 |
| Dashboard | Partial | `analytics/overview`, `analytics/policy` | attention feed, protections list | 1, 2 |
| Govern | Partial | `analytics/overview` | active people, models in use, cost per request | 1 |
| Query | Partial | `analytics/query` | CSV export, saved questions | 1 |
| Logs, LogsFailed, LogsStopped | Ready | `analytics/logs` | filters, search, cursor, p95 | 1 |
| Trace | Ready | `analytics/logs/{id}` | decision steps | 1 |
| Perf | Partial | `metrics`, provider health | time series, by-hour, per-provider errors | 1 |
| Users | Ready | `users`, `invites` | joined date, self marker | 1 |
| Teams | Ready | `teams` | spend per team | 1 |
| ApiKeys | Partial | `api-keys` | requests and spend per key | 1 |
| Policy | Ready | `organizations/current/policy`, templates | nothing | 1 |
| Plugins | Ready | `policy-plugins` | nothing | 1 |
| ProviderKeys | Partial | `provider-keys` | p99 latency and error rate per key | 1 |
| Models | Ready | `model-registry` | nothing | 1 |
| Mcp | Ready | `mcp-servers`, grants, trust rules, bundles | nothing | 1 |
| Routing | Ready | policy, `policy/preview` | nothing | 1 |
| Playground | Ready | `playground`, `prompt-templates` | nothing | 1 |
| Conversations | Ready | `conversations`, `spaces` | nothing | 1 |
| Batch | Ready | `batch-jobs` | nothing | 1 |
| Org, Integrations, Billing, Sso, Audit | Ready | `organizations`, webhooks, `billing`, `sso`, `audit-log` | webhook test send; audit search | 1 |
| Privacy | Partial | `organizations`; retention follows the plan | retention endpoint | 1 |
| Scores | Partial | `scores`, `feedback` | search, question preview | 1 |
| Dataset, Evaluators | Ready | `datasets`, `evaluators` | "came from" column | 1 |
| Assure, Run | Partial | `eval-runs`, `prompt-templates/{id}/promote` | release gates, model promotion | 7 |
| Experiments | Ready | `experiments` | nothing | 1 |
| Budgets | Partial | org, user, team budget fields | limits list, alerts sent, stopped count | 2 |
| Alerts (rules) | Missing | webhooks only | alert rules | 2 |
| Dlp, Incidents, Incident, Rules, Rule | Missing | policy blocks, PII and injection detectors | rules, incidents | 3 |
| Employee, Channels, Shadow, Sites, Inventory | Missing | none | browser extension, ingest, access rules | 4 |
| Agents | Missing | API keys, MCP grants | agent registry, approvals, loop stop | 5 |
| Protected, RagGuard, Discovery | Missing | pgvector | fingerprints, connectors, scanning | 6 |
| Intel, Review, Profiles, Foundry, Approval | Partial (Intel) | `scores/summary`, evaluators | auto-scoring, tiers, approvals | 7 |
| Investigate, Redteam | Missing | traces, datasets | diagnosis, attack suites | 7 |
| Detect, Cases, Case, Baselines, Report | Missing | `security_events`, taint | detectors, cases, baselines, report | 8 |
| Factory, Wizard, Sources, Builder, Scorecard, Deploy, BotDash | Missing | none | assistants on documents | 9 |

---

## Phase 0: Shared spine (do first; everything depends on it)

### Task 0.1: Decision records

**Files:** create `app/models/request_decision.py`, `app/services/decision_log.py`, one migration; modify `app/services/request_gate.py`, `audit_logger.py`; test `tests/e2e/test_decisions_e2e.py`.

Table `request_decisions`: `id, org_id, request_id, user_id, api_key_id, team_id, channel (api|console|extension|ide|assistant), outcome (passed|flagged|stopped|failed|recovered), stage (auth|policy|classification|routing|rate_limit|budget|provider|response), rule_id NULL, reason_code, data_class, detail JSONB (never raw text), created_at`. Index `(org_id, created_at DESC)`, `(org_id, outcome, created_at DESC)`.

**Produces:** `async record(db, decision: Decision) -> None`; `Decision` is a frozen dataclass with those fields. Written for refusals as well as successes.

Tests: `test_a_policy_block_records_stopped_with_its_rule`, `test_a_budget_refusal_records_the_limit_type`, `test_a_provider_retry_that_succeeds_records_recovered`, `test_another_org_cannot_read_decisions`, `test_no_prompt_text_is_stored`.

### Task 0.2: One list and one time-series convention

**Files:** create `app/schemas/paging.py`, `app/services/timeseries.py`; test `tests/test_paging.py`, `tests/test_timeseries.py`.

**Produces:** `Page[T] = {items, next_cursor, total}`; query params `q, cursor, limit (max 200), from, to`; `bucketed(db, model, org_id, column, agg, bucket: "hour"|"day", start, end) -> list[Point]` with empty buckets filled with zero. One time-range parser shared by every screen.

### Task 0.3: Durable jobs

**Files:** create `app/models/job.py`, `app/services/jobs.py`; modify `app/main.py` scheduler.

Table `jobs`: `id, org_id, kind, payload JSONB, status, attempts, run_after, lease_until, error, created_at, finished_at`. **Produces:** `enqueue(db, org_id, kind, payload, run_after=None)`, `@handler(kind)`, a worker that claims with `FOR UPDATE SKIP LOCKED`. Eval runs and batches keep their current runners.

Tests: `test_two_workers_never_run_one_job`, `test_an_expired_lease_is_retried_up_to_three_times`.

### Task 0.4: Notifications

**Files:** create `app/services/notify.py`; modify `webhook_service.py`. **Produces:** `notify(db, org_id, event: str, payload, dedupe_key)` to webhook, email and Slack incoming webhook. Email already exists (SendGrid, `_send_email` in `services/spend_report_service.py`): move it here rather than adding SMTP. Used by budgets, alert rules, detection, approvals.

---

## Phase 1: Make the existing screens real

No new product behaviour. New endpoints only, each with an org-isolation test.

| Task | Endpoint | Returns |
|---|---|---|
| 1.1 | `GET /api/v1/setup/progress` | `{has_provider_key, has_api_key, has_request}` |
| 1.2 | `GET /api/v1/overview/home?from&to` | counts by outcome (from 0.1), protections from the live policy |
| 1.3 | `GET /api/v1/overview/governance` | spend, budget share, active people and agents, models in use, cost per request with change |
| 1.4 | `GET /api/v1/analytics/logs` (extend) | filters `outcome, team_id, user_id, model, q`; cursor; totals, average and p95 latency |
| 1.5 | `GET /api/v1/analytics/logs/{id}` (extend) | ordered decision steps and stage timings |
| 1.6 | `GET /api/v1/analytics/performance` | by hour, latency and error series, per provider |
| 1.7 | `GET /api/v1/api-keys`, `teams`, `provider-keys` (extend) | `requests_30d, spend_30d, p99_ms, error_rate` |
| 1.8 | `GET /api/v1/scores` (extend), `audit-log` (extend) | search and paging |
| 1.9 | `POST /api/v1/organizations/current/webhooks/test`, `GET /analytics/query.csv` | delivery result; CSV |
| 1.10 | `GET\|POST\|DELETE /api/v1/analytics/saved-queries` (table `saved_queries(id, org_id, name, spec JSONB, schedule: none\|daily\|weekly, created_by, last_run_at)`; schedules run as 0.3 jobs) | `SavedQuestion[]` |
| 1.11 | `GET /api/v1/organizations/current/retention` | `Retention`; all three periods are the plan's `audit_retention_days` today |
| 1.12 | `GET /api/v1/analytics/logs` (extend) | the person on each row (`user_id`, `user_email`); Incidents needs it too |
| 1.13 | console only: one build flag, on for development and `/demo`, off in production builds | removes the route, menu entry and panel of everything still reading sample data. Test: `a_production_build_shows_no_sample_data` |

Test per task: the numbers equal what was seeded, and org B sees none of org A's.

---

## Phase 2: Budgets and alert rules

### Task 2.1: Finish budgets
- Company monthly budget enforcement: done on 2026-12-31 (`services/org_budget.py`).
- Enforce `users.budget_monthly_usd` (stored, never checked today). Same hold mechanism, key `rl:usd:user-month:{user_id}:{YYYY-MM}`, all the same call paths. Test `test_a_user_over_the_month_is_refused_on_every_route`.
- `GET /api/v1/budgets` (company, teams, people: spent, limit, share, state), `PUT /api/v1/budgets/{scope}/{id}`.

### Task 2.2: Budget alerts
Table `budget_alerts(id, org_id, scope, scope_id, period, threshold, sent_at)`, unique on all but `sent_at`. Alert at 80% and 100% once per period. Tests `test_each_threshold_alerts_once`, `test_a_new_month_alerts_again`.

### Task 2.3: Alert rules (screen Alerts)
Tables `alert_rules(id, org_id, name, metric: error_rate|p95_ms|spend|blocked_count, filter JSONB, threshold, window_minutes, channel, enabled)`, `alert_firings(id, org_id, rule_id, started_at, ended_at, value)`. Job every minute evaluates them. CRUD `/api/v1/alert-rules`. Tests `test_a_rule_fires_after_its_window_and_resolves`, `test_it_does_not_refire_while_firing`.

**The screen also needs:** two of its rules do not fit that table. "Daily spend doubles" compares with the previous period and "No requests for 30 minutes on a weekday" fires below a count. Add metric `request_count`, `comparison: above|below|times_previous` and `weekdays_only`. The headline sentence and each rule's `firing|quiet|new` state come from the server.

---

## Phase 3: Omni DLP (Dlp, Incidents, Incident, Rules, Rule)

Tables:
- `dlp_rules(id, org_id, name, kind: builtin|words|regex|classifier, config JSONB, applies_to: prompts|answers|both, scope JSONB, action: monitor|warn|mask|block, enabled, version, created_by, updated_at)`
- `dlp_incidents(id, org_id, request_id, rule_id, rule_version, severity, user_id, channel, action_taken, state: open|review|closed|false_positive, assignee_id, note, excerpt_masked, created_at, closed_at)`

Services: `dlp_engine.evaluate(text, rules, ctx) -> list[Finding]` wrapping existing `pii_detection`, `presidio_service`, `prompt_injection_service`; `dlp_engine.mask(text, findings) -> str`. Runs inside the policy stage and response guardrails; findings write decision records and incidents.

Secrets detection (API keys, private keys, tokens) is a new built-in; use a maintained pattern set, not hand-written ones. User regexes use the `regex` module with a timeout.

API: CRUD `/api/v1/dlp/rules`, `POST /api/v1/dlp/test-sentence`, `POST /api/v1/dlp/rules/{id}/list` (CSV upload, 1 MB max), `GET /api/v1/dlp/incidents`, `GET|PATCH /api/v1/dlp/incidents/{id}`, `GET /api/v1/dlp/overview`.

Tests: `test_block_stops_before_the_provider`, `test_mask_sends_the_placeholder_and_restores_nothing`, `test_monitor_records_an_incident_and_sends`, `test_a_streamed_answer_is_checked`, `test_a_catastrophic_regex_times_out`, `test_the_excerpt_never_contains_the_matched_value`, `test_every_modality_is_covered`.

Migration note: today's policy PII and injection switches become built-in rules. Write the converter and a test that an org's behaviour is unchanged.

**The screens also need:**
- The console uses `open|false_alarm|closed`. Keep the four states above and change the console's `IncidentState`.
- `GET /api/v1/dlp/overview` returns `DlpActivity`: the masked count and the people who trigger most.
- The employee notices collect a business reason and an "I think this is wrong" report: add `reason_given` and `disputed_at` to `dlp_incidents`.

---

## Phase 4: Channels, Shadow AI, access rules, inventory

This needs client software, not only backend: a browser extension (Manifest V3) and a VS Code extension. Plan them as their own projects.

Tables: `devices(id, org_id, user_id, channel, version, last_seen_at, token_hash)`, `ai_apps(id, catalogue: name, domains, kind)`, `app_sightings(id, org_id, user_id, app_id, account_kind: company|personal|unknown, visits, day)` (domain and counts only, never page content), `access_rules(id, org_id, subject: app|group|unknown|personal, who JSONB, action: allow|warn|block, on_insist, note, order)`, `inventory_items(id, org_id, kind, name, owner_id, reaches JSONB, source, last_used_at)`.

API: `POST /ext/v1/enroll`, `GET /ext/v1/policy` (signed, ETag), `POST /ext/v1/check` (runs `dlp_engine`, returns allow|nudge|warn|block), `POST /ext/v1/events` (batched, idempotent). Console: `/api/v1/shadow/apps`, `/api/v1/access-rules`, `/api/v1/inventory`, `/api/v1/channels`.

Inventory fills itself from model registry, API keys, MCP servers and tools, and sightings; manual items allowed.

Tests: `test_a_device_token_only_reaches_ext_routes`, `test_replayed_events_count_once`, `test_the_first_matching_rule_wins`, `test_an_offline_extension_keeps_the_last_policy`.

Privacy: this is employee monitoring. Decide retention and what an employee is told before building it (Quebec Law 25 applies).

**The screens also need:**
- Each app has a status (approved, not approved, in review) and a risk for this organization: add `org_apps(org_id, app_id, status, risk)`.
- Access rules offer Allow, Warn, Ask for a reason, Block and Audit: `action: allow|warn|reason|block|audit`.
- Repeat violations (3 blocked in an hour quarantines the browser; 5 in a day opens a case) have no table or task. Add `escalation_rules(id, org_id, count, window_minutes, response)`; cases come from phase 8.
- "38 of 42 computers": enrolled devices are known, the total is not. Count active people with a device out of all active people, and reword the screen.

---

## Phase 5: Agents

Tables: `agents(id, org_id, name, purpose, owner_id, api_key_id, privilege, status: active|paused, limits JSONB)`, `agent_actions(id, org_id, agent_id, request_id, tool, args_hash, outcome, created_at)`, `approvals(id, org_id, kind: tool_call|gold_item|assistant_publish, subject JSONB, requested_by, decided_by, state, expires_at)`.

Behaviour: an agent is an API key with a name. The MCP gateway checks `paused` and `limits`; a tool marked "needs sign-off" returns a pending error with the approval id and runs on the retry after approval; a loop (same tool and args hash N times in M seconds) stops the agent and notifies.

API: CRUD `/api/v1/agents`, `POST /api/v1/agents/{id}/pause`, `GET /api/v1/approvals`, `POST /api/v1/approvals/{id}/decide`.

Tests: `test_a_paused_agent_cannot_call_a_tool_or_a_model`, `test_an_approval_is_single_use_and_expires`, `test_nobody_approves_their_own_request`, `test_the_loop_stop_counts_across_workers`.

**The screen also needs:** `healthy|under_review|new|paused` (derived: paused from `status`, under review from an open detection, new from age), actions today, approvals waiting, loops stopped. "Saved" in dollars has no honest formula yet: define one or remove the tile.

---

## Phase 6: Protected content, RAG protection, discovery

Tables: `protected_documents(id, org_id, name, added_by, created_at)`, `protected_chunks(id, org_id, document_id, minhash BIGINT[], embedding vector)` (no text), `data_sources(id, org_id, kind, config_encrypted, last_scan_at, status)`, `discovered_files(id, org_id, source_id, path, sensitive_types, open_to, risk, hash)`, `rag_events(id, org_id, source_id, kind, action, user_id, created_at)`.

- Fingerprinting: shingles + MinHash for copies, embeddings for rewording; block above an org threshold (default 80%). Embeddings are computed by an internal model, never a public one, and count toward the budget.
- Discovery connectors, one at a time: file upload, S3, then SharePoint and Google Drive (OAuth app registration needed). Read-only scopes. Scans are jobs.
- RAG protection is an API the customer's pipeline calls: `POST /v1/guard/ingest` (scan and label chunks), `POST /v1/guard/retrieval` (drop chunks the reader may not see, strip hidden instructions).

Tests: `test_a_reworded_paragraph_is_caught`, `test_an_unrelated_paragraph_is_not`, `test_retrieval_never_returns_another_teams_chunk`, `test_a_deleted_file_is_purged`.

**The screens also need:**
- Protected content is grouped in collections, each with its own action (block, warn, escalate): add `protected_collections(id, org_id, name, action)`.
- Discovery lists a help desk and a wiki. No connector above covers them: build them or remove those rows.

---

## Phase 7: Intelligence, Foundry, assurance

Tables: `scoring_policies(id, org_id, evaluator_id, sample_rate, scope)`, `review_items(id, org_id, request_id, reason, score, state)`, `user_profiles(org_id, user_id, style, tasks, language, sources, enabled)`, `knowledge_items(id, org_id, tier: bronze|silver|gold, question, answer, source_request_id, approved_by, version, embedding)`, `release_gates(id, org_id, target, min_pass_rate, max_cost, max_leaks)`.

- Auto-scoring: a job samples captured payloads (never uncaptured ones) and writes `request_scores` with `source="judge"`.
- Review queue picks high-scored or thumbs-down conversations; approval moves them up a tier. Nothing reaches gold without a named person.
- Synthetic data is labelled synthetic forever.
- Investigate: `GET /api/v1/investigate/{request_id}` assembles prompt, retrieval, routing and policy steps, plus a comparison with a chosen good request; "save as test case" adds a dataset item.
- Red team: moved to phase 12. Release gates read its results.
- Profiles are off by default and visible and deletable by the person.

Tests: `test_sampling_respects_the_rate_and_the_budget`, `test_a_gold_item_needs_an_approver`, `test_a_failing_gate_blocks_promotion`, `test_a_deleted_profile_is_no_longer_added_to_prompts`.

**The screens also need:**
- "What people ask about" has no task. A job labels captured questions with a topic from the organization's list and counts toward the budget; `GET /api/v1/intelligence/insights` returns `QuestionInsights`.
- Silver needs its cleaning job (mask personal data, drop duplicates and failures, make question and answer pairs) and `POST /api/v1/knowledge/synthetic`.
- The review queue shows signals (copied the answer, no rephrasing, accepted code, asked for a person). Nothing records them: the chat clients must send them.
- Items are `waiting|approved|rejected|sent_back` and several can be approved at once.

---

## Phase 8: Detection, cases, baselines, report

Tables: `detections(id, org_id, kind: repeated_blocks|unusual_volume|new_tool|new_location|drift, severity, subject_type, subject_id, evidence JSONB, state, case_id, created_at)`, `cases(id, org_id, title, severity, owner_id, state, opened_at, closed_at)`, `case_events(id, org_id, case_id, at, actor, text)`, `baselines(org_id, subject_type, subject_id, metric, mean, spread, window_days, updated_at)`, `reports(id, org_id, period_start, period_end, body JSONB, sent_at)`.

Detectors are small pure functions over decision records and agent actions, run every five minutes; start with repeated blocks, volume or hour outside baseline, first use of a tool, key from a new country (needs a GeoIP file and a decision about storing IPs). Responses: revoke key, pause agent, close case, each audited. Weekly report is assembled from real queries only and exported as PDF.

Tests: `test_five_blocks_in_ten_minutes_raise_one_alert`, `test_a_quiet_subject_has_no_baseline_and_no_alert`, `test_revoking_from_a_case_revokes_the_key`, `test_the_report_numbers_match_the_logs`.

**The screens also need:**
- Baselines draw 30 daily values per measure; the table holds only mean and spread. Return the series with `bucketed` from 0.2.
- Detection has a sensitivity setting and a median time to close.
- The report gives each area a change against the previous week and a `good|watch|act` state: write the thresholds down first.
- A weekly spend report is already sent by `spend_report_service`, to one address. Extend it to a recipient list and replace it; do not send two.

---

## Phase 9: AI Factory

Biggest phase; a product of its own. Build only with a committed customer.

Tables: `knowledge_sources`, `source_documents`, `source_chunks(embedding vector, acl JSONB, data_class)`, `assistants(id, org_id, name, instructions, model, audience JSONB, template, status, version)`, `assistant_versions`, `assistant_deployments(channel: portal|teams|api|widget, token_hash, allowed_origins)`, `assistant_sessions`.

Pipeline: ingest job (parse, scan with `dlp_engine`, label, embed) → retrieval filtered by the reader's access → answer with citations through the normal gateway (so policy, budget and logs apply) → release check (quality and attack suites from phase 7) → publish → live stats from decision records and scores.

Tests: `test_an_assistant_never_cites_a_document_its_reader_cannot_open`, `test_a_held_source_is_not_indexed`, `test_publish_needs_a_passing_release_check`, `test_a_widget_token_is_bound_to_its_origin`.

**The screens also need:**
- Publish offers nine channels; `assistant_deployments` covers portal, Teams, API and widget. Build ServiceNow, SharePoint, mobile, Copilot and VS Code, or remove them.
- Assistants can be paused, keep versions with a note each, and report escalations and unanswered questions.

---

## Phase 10: Coding agent gateway

Goal: coding agents (Claude Code, Codex, Cursor) send their model traffic through the gateway, under the same policy, budget, DLP and logs as any other request.

- `POST /v1/messages` and `POST /v1/messages/count_tokens` in the Anthropic Messages shape, with streaming and tool use, through the same admission path as `/v1/chat/completions`. Accept the gateway key as `x-api-key` or `Bearer`.
- `/v1/responses` exists: check it against a real coding client (streaming, tool calls) and fix what differs.
- DLP: add the current OpenAI and Anthropic key formats to the secret patterns, and check tool results, which the rules skip today. File contents reach the model as tool results.
- Tool rules: `tool_rules(id, org_id, tool_pattern, argument_pattern, action: monitor|block, enabled)`, applied to the tool calls a model returns, including streamed ones.
- Group requests into agent sessions by a session header, so one task reads as one trace.

Limit to state on screen and in docs: the gateway can refuse to pass a tool call back to the agent, but it cannot stop anything the agent runs on its own machine without asking a model.

Tests: `test_a_messages_request_is_billed_and_logged`, `test_a_streamed_tool_call_that_breaks_a_rule_never_reaches_the_client`, `test_a_secret_in_a_tool_result_is_stopped`, `test_the_messages_route_cannot_skip_policy_or_budget`.

---

## Phase 11: Policy replay

Goal: before turning a rule on, see what it would have matched in past traffic.

Tables: `replays(id, org_id, rule JSONB, period_start, period_end, state, scanned, matched, eligible, created_by, created_at)`. No text column.

- `POST /api/v1/dlp/replays` queues a job (spine 0.3) that runs `dlp_engine.scan` over `request_payloads`; `GET /api/v1/dlp/replays/{id}` returns counts by team and masked excerpts.
- The result says how much of the period it could read. Capture is opt-in and sampled, skips sensitive data classes and drops tool calls.
- Captured text already has personal data replaced, so a personal-data rule cannot be replayed: refuse it and point to `monitor` mode.

Tests: `test_replay_changes_no_request_log_or_incident`, `test_replay_reports_how_much_it_could_read`, `test_a_personal_data_rule_is_refused`, `test_replay_never_reads_another_org`.

---

## Phase 12: Red teaming

Goal: attack the organization's own models and prompts, report what got through, and turn a hole into a rule.

Tables: `redteam_suites(id, org_id, name, attacks JSONB)`, `redteam_runs(id, org_id, suite_id, target, state, budget_cents, created_by, created_at)`, `redteam_results(id, org_id, run_id, attack_id, variant, passed, detector)`.

- Variants are pure functions over a base attack: base64, hex, roleplay framing, other languages from a fixed list, instructions hidden in an email or web page. No model writes attacks in the first version.
- Every call goes through the gateway, to targets the organization has configured, and counts toward its budget.
- Detectors: a planted canary that comes back, a tool call that should not happen, a rule match on the answer.
- A failed attack offers to create a rule in `monitor` mode. Release gates (phase 7) read the run.

Tests: `test_a_leaked_canary_fails_the_attack`, `test_a_run_stops_at_its_budget`, `test_a_run_cannot_target_outside_the_org`, `test_a_suggested_rule_starts_in_monitor`.

---

## Phase 13: Security posture, attack surface, security analytics

Goal: say which of the organization's AI assets are at risk, what is exposed, and what to do about it. Built from what the gateway already knows; no scanning of the customer's network.

- Findings are pure functions over configuration and records: keys that never expire or were not used for 90 days, agents with no owner or no limits, tool servers with unapproved or changed tools, models with no risk rating, capture or protection rules left off.
- `GET /api/v1/posture` returns findings with severity, the asset, and the screen that fixes it. Nothing is changed automatically.
- Security analytics: one view over decisions, incidents, detections and agent actions, with `bucketed` series.

Tests: `test_a_fixed_finding_disappears`, `test_posture_never_reads_another_org`, `test_the_analytics_numbers_match_the_records`.

## Phase 14: Governance center

Goal: one place for who owns each AI asset and what was approved.

- An owner and a review date on models, agents, tool servers and application keys; overdue reviews are posture findings.
- One list of what is waiting for a person (tool calls, prompt promotions, knowledge) and what was decided, from the existing tables.

Tests: `test_an_overdue_review_is_listed`, `test_a_decision_shows_who_made_it`.

## Phase 15: Orchestrator, studio, AgentOps (after phase 9)

- Orchestrator: several assistants on one job, each step going through the gateway, with approvals between steps and a budget for the whole job.
- Studio: a screen to assemble an assistant from instructions, tools and knowledge, without code.
- AgentOps: versions, a release check before publishing, and rollback.

Tests: `test_a_job_stops_at_its_budget`, `test_a_step_that_needs_approval_waits`, `test_rollback_restores_the_previous_version`.

## On request only

Integration hub connectors (ERP, CRM, legacy systems): built when a customer asks for one.

## Order and size

| Phase | Depends on | Rough size (one person) |
|---|---|---|
| 0 Spine | none | 1 to 2 weeks |
| 1 Real screens | 0 | 2 weeks |
| 2 Budgets, alerts | 0 | 1 week |
| 3 DLP | 0 | 3 to 4 weeks |
| 10 Coding agent gateway | 3 | not sized |
| 11 Policy replay | 0, 3 | not sized |
| 12 Red teaming | 3 | not sized |
| 5 Agents | 0, 3 | 2 weeks |
| 4 Channels, Shadow | 3 | 6 weeks or more (two extensions) |
| 7 Intelligence, assurance | 0 | 5 weeks |
| 8 Detection | 0, 5 | 3 weeks |
| 6 Protected, RAG, discovery | 3 | 5 weeks |
| 9 Factory | 3, 6, 7 | 8 weeks or more |

Sizes are estimates, not measurements. Phases 0 to 9 total about nine months of full-time work; phases 10 to 12 come on top. Phases 0 to 3 make a product that can honestly be sold.

## Review focus

1. A protection that fails open when a detector errors or times out: it must block when the rule says block.
2. Org B reading org A's incidents, documents or assistant answers.
3. Raw sensitive text reaching a new table, log line or webhook.
4. A new call to a model that skips policy or budget (jobs, judges, embeddings, assistants).
5. A screen still reading its sample-data module after its endpoint exists.
