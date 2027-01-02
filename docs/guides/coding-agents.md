# Coding agents through the gateway

Claude Code and Codex send their model traffic through the gateway, under the same policy, budgets, data protection rules and logs as any other request.

## Claude Code

1. Add an Anthropic API key under **Provider keys**. To use a Claude plan instead, see the next section.
2. Create a gateway API key.
3. Point Claude Code at the gateway:

```bash
export ANTHROPIC_BASE_URL=https://your-gateway.example.com
export ANTHROPIC_API_KEY=your-gateway-key
```

Streaming and tool use work as usual. Requests from one task share a session id, so `GET /api/v1/analytics/logs?session_id=...` reads as one trace.

## Claude Code on a Claude plan

For the gateway's owner only. Anthropic does not let a product route requests through other people's plan credentials ([their rules](https://code.claude.com/docs/en/legal-and-compliance)), so this is off until the server lists your account:

```bash
CLAUDE_PLAN_EMAILS=you@example.com
```

Create a gateway API key, keep Claude Code signed in to your plan, and add to `~/.claude/settings.json` (raise `DEFAULT_RATE_LIMIT_TPM` first: see [Before a team uses it](#before-a-team-uses-it)):

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://your-gateway.example.com",
    "ANTHROPIC_CUSTOM_HEADERS": "X-OpenProxyAI-Key: your-gateway-key"
  }
}
```

Leave `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` unset: either one replaces your login. No provider key is needed. Your login is sent on to Anthropic and is not stored or logged. Requests cost $0 in the gateway's records and are marked `billing: claude_plan`; rate limits, data protection rules and tool rules apply as on any request.

## The desktop app

The app's Code tab ignores `ANTHROPIC_BASE_URL` while signed in with claude.ai, so its model traffic cannot go through the gateway. A [Claude Code hook](https://code.claude.com/docs/en/hooks) can still show the gateway your prompts, the tool calls, what the tools return and each reply. Add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {"hooks": [{"type": "http", "url": "https://your-gateway.example.com/v1/guard/claude-code", "timeout": 10, "headers": {"Authorization": "Bearer your-gateway-key"}}]}
    ],
    "PreToolUse": [
      {"matcher": "*", "hooks": [{"type": "http", "url": "https://your-gateway.example.com/v1/guard/claude-code", "timeout": 10, "headers": {"Authorization": "Bearer your-gateway-key"}}]}
    ],
    "PostToolUse": [
      {"matcher": "*", "hooks": [{"type": "http", "url": "https://your-gateway.example.com/v1/guard/claude-code", "timeout": 10, "headers": {"Authorization": "Bearer your-gateway-key"}}]}
    ],
    "PostToolUseFailure": [
      {"matcher": "*", "hooks": [{"type": "http", "url": "https://your-gateway.example.com/v1/guard/claude-code", "timeout": 10, "headers": {"Authorization": "Bearer your-gateway-key"}}]}
    ],
    "Stop": [
      {"hooks": [{"type": "http", "url": "https://your-gateway.example.com/v1/guard/claude-code", "timeout": 10, "headers": {"Authorization": "Bearer your-gateway-key"}}]}
    ]
  }
}
```

This works in the terminal too, and needs no plan listing, because no login is involved.

- `UserPromptSubmit` and `PreToolUse` can refuse. The other three come after the fact: they are checked and recorded, and nothing is stopped. What a tool returned is checked by the rules for prompts, a reply by the rules for answers.
- The gateway sees the last message of each reply, not what the model writes between tool calls, nor the rest of the request.
- A mask rule that matches refuses the prompt or call: a hook cannot rewrite it.
- Only what a rule matches is recorded, as an incident on the channel `claude_code`. One found after the fact has the action `monitor` and the rule's severity.
- If the gateway cannot be reached, or refuses the key, Claude Code carries on unchecked. After setting it up, send a prompt a rule should refuse.
- The app's Chat tab and Cowork are not covered.

## Codex

1. Add an OpenAI (or OpenAI-compatible) key under **Provider keys**.
2. Create a gateway API key and export it as `OPENPROXY_API_KEY`.
3. Add to `~/.codex/config.toml`:

```toml
model_provider = "openproxy"
web_search = "disabled"

[model_providers.openproxy]
name = "OpenProxyAI"
base_url = "https://your-gateway.example.com/v1"
env_key = "OPENPROXY_API_KEY"
wire_api = "responses"
```

`web_search = "disabled"` is required: web search runs at the provider, and the gateway refuses requests that carry it. Tool rules see Codex's shell as `exec_command`.

## Tool rules

A tool rule matches the tool calls a model returns, on `/v1/messages`, `/v1/chat/completions` and `/v1/responses`.

```bash
curl -X POST https://your-gateway.example.com/api/v1/tool-rules \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "No forced deletes", "tool_pattern": "Bash", "argument_pattern": "rm\\s+-rf", "action": "monitor"}'
```

Start with `monitor`, which records an incident and lets the call through, then switch to `block`.

**The limit:** the gateway can refuse to pass a tool call back to an agent. It cannot stop anything the agent runs on its own machine without asking a model. A pattern over a command line is also easy to word around, so do not treat a rule as a sandbox.

## Before a team uses it

- **Rate limit.** A coding agent's request is often 20,000 tokens or more, and the default limit is 100,000 tokens a minute (`DEFAULT_RATE_LIMIT_TPM`). Raise it, or agents will be refused after a few calls.
- **Budgets.** The gateway holds the price of the longest answer a request allows while it runs. Claude Code can ask for 128,000 output tokens, a few dollars on a large model, so a nearly used budget refuses the request early.
- **Checked answers arrive all at once.** When rules read answers, or any tool rule exists, a streamed answer is held until it is complete and then sent.
- **Signed content is not rewritten.** A mask rule that matches inside a model's signed thinking or a tool call stops the request instead.

## Reading prompts and replies

The logs hold no text unless the organization turns on payload capture (`payload_capture_sample_rate`, off by default). For the Messages route it keeps what the person typed last and the words of the reply: not the history, not the files the agent read. Admins open it from the request's details in the logs. A call rated above `PAYLOAD_CAPTURE_MAX_DATA_CLASS` (default `internal`) is not kept.

## Not covered

- Images and PDFs are not read by the rules. A request carrying one is classified as unread.
- Tools that run at the provider, such as web search, run before a tool rule sees them. The `mcp_servers` request field is refused.
- `count_tokens` is an estimate made by the gateway, not the provider's figure.
- Codex sends its reasoning back encrypted. The rules cannot read it, so those requests are classified as unread.
- Batch and realtime traffic is not checked against tool rules.

## Apps that use their own API key

A program that already has its own Anthropic or OpenAI key can be recorded without giving that key to the gateway. It is off until the server allows it:

```bash
ALLOW_CALLER_PROVIDER_KEYS=true
```

Send the gateway key in `X-OpenProxyAI-Key` and leave the app's key where the app already puts it:

| API | Gateway path | The app's key |
|---|---|---|
| Anthropic Messages | `POST /v1/messages` | `x-api-key` |
| OpenAI chat completions | `POST /passthrough/openai/v1/chat/completions` | `Authorization: Bearer` |

The call is checked against your rules, priced and logged like any other (its request log says `own_key`), then sent on with the app's key. The key is never stored. An organization that sends calls through its own keys (routing mode `enforce`) refuses these.

Other OpenAI paths, Responses and embeddings among them, are not covered yet.

