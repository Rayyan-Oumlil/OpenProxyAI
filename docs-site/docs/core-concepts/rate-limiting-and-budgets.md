---
title: Rate Limiting & Budgets
description: Requests and tokens per minute, dollars per day and per month, at the organization, user and team level, and what a request gets back when one is reached.
---

# Rate Limiting & Budgets

OpenProxyAI checks limits at the rate-limit stage of the pipeline, before any provider call. Several limits apply together; the first one reached refuses the request.

## What is limited, and where it is set

| Limit | Scope | Where it is set |
|---|---|---|
| Requests per minute | Organization | `DEFAULT_RATE_LIMIT_RPM` (default 60) |
| Tokens per minute | Organization | `DEFAULT_RATE_LIMIT_TPM` (default 100000) |
| Dollars per day | Organization | `DEFAULT_BUDGET_DAILY_USD` (default 50) |
| Dollars per month | Organization | `budget_monthly_usd` on the organization ([Organization API](/api-reference/organizations-teams-users)) |
| Dollars per day | One user | `budget_daily_usd` on the user ([Users API](/api-reference/organizations-teams-users)) |
| Requests and tokens per minute | One team | `per_team_limits` in the organization policy, for example `{"rpm": 60, "tpm": 50000}` |
| Dollars per month | One team | `budget_monthly_usd` on the team |

The organization's per-minute and daily limits are environment settings for the deployment, listed in [Environment Flags](/getting-started/environment-flags): the operator sets them, and they are the same for every organization on that deployment. The monthly budget is set by each organization's admin: `null` means no cap, and `0` stops every paid call. The policy can also set limits per model. A user's `budget_monthly_usd` is stored on the user but is not enforced on requests.

The checks run in this order: organization requests per minute, organization tokens per minute, team requests and tokens per minute, per-model limits when the policy sets them, then the money budgets (organization month, organization day, user day, team month). Every request counts toward the request counter, including ones that are then refused.

## What a refused request gets back

A request that reaches a limit is refused with HTTP `429`, a `Retry-After` header and a body that names the limit:

```json
{"error": "rate_limit_exceeded", "limit_type": "requests_per_minute", "detail": "...", "retry_after": 12}
```

Budget limits use the same `429` response, with a `limit_type` such as `org_budget_monthly_usd`, `budget_daily_usd`, `user_budget_daily_usd` or `team_budget_monthly_usd`. Match on `limit_type` rather than only on the status code. Rate limits are per minute, counted in fixed windows.

One check answers `402` instead. A **streamed** request is checked before it starts: the gateway estimates its cost from the prompt plus `max_tokens` (4096 if you did not set one), and if that is more than the organization or user has left for the day, it answers `402` with `budget_exceeded`. See [Errors & Status Codes](/api-reference/errors-and-status-codes).

## How spend is counted

A call's cost is only known once the provider has answered. So when a request is admitted, the gateway **holds** an estimate of its cost against each budget it counts toward (organization month and day, user, team), in the same atomic step as the check. A request is admitted while what is already spent plus what others hold is under the budget. When the answer arrives, the real cost replaces the hold before the response ends; a call that fails gives its hold back.

The estimate is the prompt plus the longest answer allowed (`max_tokens`, or `BUDGET_HOLD_COMPLETION_TOKENS`, default 4096) at the model's price. Calls that cannot be priced per token are held at the flat `UNPRICED_CALL_COST_USD`.

A request refused only because of money that is held, not yet spent, gets `retry_after: 1`.

### What a budget guarantees

- A request sent right after the one that used up the budget is refused, streamed or not.
- Requests sent at the same moment cannot all pass on the same remaining money: each sees what the others hold.

### What it does not guarantee

- **Spend can end above the budget.** A request is admitted while anything is left, so the last one can cost more than what was left.
- **The estimate can be low.** Images, audio, realtime responses and unpriced models are held at a flat fee, and a model can generate more than `BUDGET_HOLD_COMPLETION_TOKENS` when the request sets no `max_tokens`. Requests in flight then overshoot by the difference.
- **A hold lasts at most `BUDGET_HOLD_TTL_SECONDS`** (default 900), so that a killed process cannot block a budget. A call that runs longer is not counted by others until it finishes.
- **A cancelled or refused answer can be left out.** If the caller disconnects from a non-streamed call before the provider answers, or a response guardrail blocks the answer, the provider may bill you and the gateway counts nothing.
- **Batch and evaluation runs hold nothing.** They check what is already spent (batches against the daily and company budgets; evaluation runs against the company budget and their own `max_cost_usd` cap), so they can overshoot by what they run at the same moment.
- **Redis is the source of truth.** If writing the spend fails, the answer is still returned and the error is logged.

A model the gateway cannot price is charged a flat fee (`UNPRICED_CALL_COST_USD`, default 0.01) and marked as an estimate. See [Rerank, images, audio and Responses](/api-reference/other-endpoints).

## Team attribution

A request counts toward a team when its API key is tied to a `team_id`, or when it carries an `x-openproxy-team-id` header with the team's UUID (a header that is not a valid UUID is refused with 400). See [Authentication](/getting-started/authentication).

## Daily reset

Daily dollar budgets reset at `00:00 UTC`; monthly ones on the 1st of the month, UTC. Once a month the company's counter is topped up from the request log, so spend made before the counter existed still counts.

## Monitoring usage

Current spend is visible in the admin console and through `/api/v1/analytics/overview`. The dashboard shows a monthly burn-down with a projection to month end. When daily spend reaches 80% of the organization's daily budget, a `budget.alert` [webhook](/guides/webhooks) is sent. The monthly budgets send no alert.
