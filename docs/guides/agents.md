# Agents

An agent is an API key with a name, an owner and limits. Admins manage agents under `/api/v1/agents`. The console's Agents screen registers, pauses and approves; the other limits are set through the API.

## Register one

`POST /api/v1/agents`

```json
{
  "name": "support-bot",
  "purpose": "Answer tickets",
  "api_key_id": "...",
  "limits": {
    "sign_off": ["github__deploy*"],
    "actions_per_day": 500,
    "loop": {"repeats": 10, "seconds": 60}
  }
}
```

Tool names are written as the MCP gateway shows them, `server__tool`. The key needs the `proxy:mcp` permission to call tools.

## What the limits do

| Limit | Effect |
|---|---|
| Pause (`POST /{id}/pause`, `/resume`) | The key is refused with 403 on every gateway route, model and tool |
| `sign_off` | The call is held. The agent gets `approval_required` with an id, and the same call runs once after someone approves it |
| `loop` | The same tool with the same arguments, that many times in that window, pauses the agent and sends the `agent.loop_stopped` notification |
| `actions_per_day` | Further tool calls are refused until the next day (UTC) |

These apply to tool calls through the MCP gateway (`/v1/mcp`). Tools an agent runs on its own machine do not pass through it; use [tool rules](coding-agents.md) for the calls a model asks for.

## Approvals

`GET /api/v1/approvals`, then `POST /api/v1/approvals/{id}/decide` with `{"approve": true}`.

- Nobody decides on their own agent: the requester, the agent's owner and the key's owner are refused. An organization needs a second admin.
- An approval is for one tool with exactly those arguments, is used once, and expires after an hour.
- The preview of the arguments has personal data and secrets replaced, and is erased once decided. Other text in the arguments is shown as it was sent.

## Limits of this version

- A batch submitted before a pause still runs.
