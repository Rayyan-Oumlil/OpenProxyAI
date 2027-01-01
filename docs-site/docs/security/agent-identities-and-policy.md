---
title: Agent identities and policy as code
---

# Agent identities and policy as code

## Short-lived credentials

A registered agent can work with a credential that expires, in place of its long-lived API key.

```bash
curl -X POST https://your-gateway/v1/agent-credentials \
  -H "Authorization: Bearer $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ttl_seconds": 900, "models": ["openai/*"], "tools": ["tickets__*"]}'
```

The answer holds a `token`, shown once. Send it as the bearer token.

| Rule | Detail |
| --- | --- |
| Lifetime | 60 to 3600 seconds, 900 by default |
| Scope | Never more than the agent's key has. `permissions`, `models` and `tools` can only narrow it |
| Where it works | Model requests (chat, messages, responses, embeddings, rerank, images, audio, moderations), the model list and MCP. Not batches or files |
| Issuing | By the agent's key, or in the console by the person who owns that key. A credential cannot issue another |
| Revoking | Any administrator, at once |
| Storage | Only a hash of the token is kept |

Turn on **Its key only issues short-lived credentials** for an agent and its long-lived key is refused everywhere except
`POST /v1/agent-credentials`.

## Attribute rules

A rule restricts by who is asking (role, team, agent), what is asked for (model, tool), how sensitive the data is and
when. A rule never grants anything, and it applies in every enforcement mode.

| Field | Meaning |
| --- | --- |
| `effect` | `block`, or `log` to only record what it would have stopped |
| `roles`, `teams`, `agents` | Who. Teams and agents are ids |
| `models` or `tools` | Patterns such as `openai/*`. One rule cannot name both |
| `data_class_at_least` | `public`, `internal`, `confidential` or `secret`. A request of unknown class counts as the most sensitive |
| `time` | `days`, `from`, `to`, `match` (`inside` or `outside`), `timezone` |

Every condition a rule gives must hold. A stored rule that cannot be read blocks everything, so that a damaged rule does
not silently stop applying.

## The policy file

**Policy as code** in the console shows every policy setting and attribute rule as one YAML file.

1. Edit it, or paste the copy from your repository.
2. **Check changes** lists each setting that would change.
3. **Apply** takes the whole file or nothing, and keeps a numbered version with your note.

A setting left out of the file keeps its current value. Unknown settings and YAML aliases are refused. Data protection
rules and WebAssembly plugins are not in the file.

The same over the API, with an administrator session:

| Call | Does |
| --- | --- |
| `GET /api/v1/policy-file` | The current file |
| `POST /api/v1/policy-file/preview` | What a file would change |
| `POST /api/v1/policy-file/apply` | Applies `{"document", "note"}` |
| `GET /api/v1/policy-file/versions` | Versions, and whether the policy still matches the latest |
| `GET /api/v1/policy-file/versions/{number}` | One version's file |
