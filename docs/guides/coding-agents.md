# Coding agents through the gateway

Claude Code and Codex send their model traffic through the gateway, under the same policy, budgets, data protection rules and logs as any other request.

## Claude Code

1. Add an Anthropic API key under **Provider keys**. A Claude subscription cannot serve this route.
2. Create a gateway API key.
3. Point Claude Code at the gateway:

```bash
export ANTHROPIC_BASE_URL=https://your-gateway.example.com
export ANTHROPIC_API_KEY=your-gateway-key
```

Streaming and tool use work as usual. Requests from one task share a session id, so `GET /api/v1/analytics/logs?session_id=...` reads as one trace.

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

## Not covered

- Images and PDFs are not read by the rules. A request carrying one is classified as unread.
- Tools that run at the provider, such as web search, run before a tool rule sees them. The `mcp_servers` request field is refused.
- `count_tokens` is an estimate made by the gateway, not the provider's figure.
- Codex sends its reasoning back encrypted. The rules cannot read it, so those requests are classified as unread.
- Batch and realtime traffic is not checked against tool rules.
