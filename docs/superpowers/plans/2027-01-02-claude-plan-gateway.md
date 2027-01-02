# Claude plan gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude Code on a Claude plan goes through the gateway (terminal), and is checked by it (desktop Code tab).

**Architecture:** `/v1/messages` gains a plan mode chosen by the `X-OpenProxyAI-Key` header: same admission path, but the caller's own login is sent upstream. A new hook endpoint reuses the policy and tool rules.

**Tech Stack:** FastAPI, httpx, pytest against real Postgres and Redis with the fake upstream.

**Spec:** `docs/superpowers/specs/2027-01-02-claude-plan-gateway-design.md`

## Global Constraints

- Setting `CLAUDE_PLAN_EMAILS: str = ""`, comma separated, compared lower-cased.
- Header `X-OpenProxyAI-Key`. The login is never stored, logged or echoed.
- Plan requests: cost `0`, metadata `"billing": "claude_plan"`, no stored provider key used.
- Tabs for indentation, no new dependencies.

## Review Focus

- A gateway key sent with no login: refused with 401, never served from a stored key.
- An account not on the list: 403 before anything reaches the provider.
- Anthropic's 401 or 429: same status, body and `retry-after` reach Claude Code.
- A browser cookie or forwarding header on the request: never sent to the provider.
- A hook event the gateway does not handle: answered `{}`, not an error.

### Task 1: Plan pass-through

**Files:** Create `backend/app/services/claude_plan.py`, `backend/tests/e2e/test_claude_plan_e2e.py`. Modify `backend/app/config.py`, `backend/app/routes/messages.py`, `backend/app/services/messages_pipeline.py`, `backend/app/services/messages_upstream.py`, `backend/app/services/passthrough.py`, `backend/tests/fakes/fake_openai.py`.

**Produces:** `claude_plan.KEY_HEADER`, `allowed(email: str) -> bool`, `login_headers(headers) -> dict[str, str]`, `relayed(headers) -> dict[str, str]`.

- [ ] Write the failing tests: forwarding with the login and no `x-api-key`; $0 cost and `billing`; 401 without login; 403 off the list; upstream 429 with `retry-after`; cookie not forwarded; stream; count_tokens.
- [ ] Run: `pytest tests/e2e/test_claude_plan_e2e.py`. Expected: FAIL.
- [ ] Implement.
- [ ] Run it and `tests/e2e/test_messages_e2e.py`. Expected: PASS.

### Task 2: Hook checks

**Files:** Create `backend/app/routes/claude_code_guard.py`, `backend/tests/e2e/test_claude_code_guard_e2e.py`. Modify `backend/app/main.py`.

**Produces:** `POST /v1/guard/claude-code` taking a Claude Code hook event and answering in hook output shape.

- [ ] Write the failing tests: clean prompt `{}`; blocked prompt `{"decision": "block", ...}`; mask rule blocks; blocked tool call `permissionDecision: "deny"`; incident on channel `claude_code`; unknown event `{}`; no key 401; model allowlist does not block.
- [ ] Run. Expected: FAIL.
- [ ] Implement with `policy_service.evaluate_text_request(..., can_mask=False)` on a config copy with no model allowlist, and `tool_rules.apply`.
- [ ] Run. Expected: PASS.

### Task 3: Guide and checks

**Files:** Modify `docs/guides/coding-agents.md`, `backend/.env.example`.

- [ ] Document both setups and their limits.
- [ ] Run `ruff check .` and the whole backend suite. Expected: PASS.
