# Claude Code on a Claude plan, through the gateway

## Intent

A person who pays for a Claude plan wants the gateway to log and check their Claude Code work without moving to pay-per-token API billing.

## Goals

1. **Terminal:** Claude Code keeps its Claude login. All its model requests go through the gateway, which applies policy, data protection rules, tool rules, rate limits and logging, then sends them to Anthropic with that same login.
2. **Desktop app, Code tab:** the app ignores the gateway address while signed in with claude.ai, so a Claude Code HTTP hook sends each prompt and tool call to the gateway, which can refuse it.

## Non-goals

- The app's Chat tab and Cowork.
- Intercepting or decrypting the app's traffic.
- Offering plan logins to customers.

## Constraints

- Anthropic does not allow third-party products to route requests through other people's plan credentials (https://code.claude.com/docs/en/legal-and-compliance). Goal 1 is therefore off unless the caller's email is listed in `CLAUDE_PLAN_EMAILS`, which is empty by default.
- The login is never stored or logged. It exists only for the length of the request.
- Anthropic's headers, refusals and rate limit headers pass through unchanged.

## Approaches

| Approach | Trade-off |
|---|---|
| Pass-through plus hooks (chosen) | Full traffic in the terminal, checks only in the app. No credential leaves the app. |
| Pass-through only | Simpler, and nothing at all for the app. |
| A local proxy that decrypts the app's traffic | Might capture the app's requests. Needs a certificate on the machine, fragile across app updates, not proven. |

## How

- The gateway key travels in `X-OpenProxyAI-Key`, and `Authorization` carries the Claude login.
- A plan request costs $0 in the gateway's records and is marked `billing: claude_plan`.
- A plan request never uses a stored provider key, and never falls back to one.
- The hook endpoint is `POST /v1/guard/claude-code`. A mask rule that matches refuses the prompt or call, because a hook cannot rewrite it. Matches become incidents on the channel `claude_code`. Nothing else of the prompt is stored.
- The hook fails open: if the gateway is unreachable, Claude Code carries on.
