---
title: Capturing traffic for evaluation
description: Opt in to keeping a redacted sample of prompts and answers, so changes can be judged against real traffic.
---

# Capturing traffic for evaluation

To judge whether a prompt or model change is better, you need real examples. OpenProxyAI normally keeps request metadata only: model, tokens, cost, status, policy decision. It does not keep what users typed. **Payload capture** is an opt-in that keeps a redacted sample of prompts and answers for evaluation.

It is off by default and stores nothing until you turn it on.

## Turn it on

Set a sample rate between 0 and 1 in the policy. `0` (the default) stores nothing, `1` keeps every eligible request, `0.1` keeps about one in ten.

```bash
curl -X PATCH https://your-gateway/api/v1/organizations/current/policy \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"payload_capture_sample_rate": 0.1}'
```

Policy changes take effect within 60 seconds. Only admins can change it, and the change is recorded in the admin audit log.

## What is stored

For each sampled request: the messages (role and text only), the answer, and a `redacted` flag.

- **PII is replaced before anything is written.** The same detector the policy uses finds email addresses, SSNs and payment card numbers and replaces them with `[REDACTED]`. If it replaced anything, the row is flagged `redacted`, and datasets will refuse to import it.
- **Only role and content are kept.** Tool calls, tool results and other message fields are dropped. Images and other non-text parts become a marker such as `{"type": "omitted", "was": "image_url"}`.
- **Each field is capped** at 50,000 characters and marked `[truncated]` if cut.
- **Streamed requests are stored too**, with the text that was streamed.

## Claude Code and other Messages API callers

Calls to `/v1/messages` are kept under the same settings, with less in them. A coding agent sends its whole history on every call, with the files it read inside, so only this is stored:

- **What the person typed last.** Earlier turns, tool results and the notes the agent adds on its own are left out. An attachment is named (`[image]`), not kept.
- **The words of the reply**, as the caller received them: masked if the answer was masked. Thinking and tool arguments are left out; tools the reply called are listed by name, such as `[used Bash]`.

While an agent works through tools, several requests share the same prompt. A coding session often contains numbers that look like card or ID numbers, which makes a call `confidential`: it is then kept only if the operator raised the ceiling.

Only emails, SSNs and payment card numbers are masked. Addresses that belong to nobody (`noreply@`, `git@`, `root@`, `ubuntu@`), the caller's own address, and numbers no card network issues are left as they are. A password or API key that someone types, or that a reply repeats, is stored as written.

## Chats the gateway only watched

A chat that does not pass through the gateway as a model call, such as one read by your own network proxy, can be reported to `POST /v1/guard/chat-turn` with a gateway key:

```json
{"model": "claude-sonnet-4-5", "conversation_id": "c-1", "prompt": "what was typed", "reply": "what came back"}
```

It is checked and logged as a Claude plan call at no cost, with token counts estimated, and its text is kept under the same settings as above. Rules it breaks are recorded, and nothing is stopped: it has already happened.

## What is never stored

- **Anything above the data-class ceiling.** Requests classified above `PAYLOAD_CAPTURE_MAX_DATA_CLASS` (an operator setting, default `internal`) are never kept, whatever the sample rate. A request that raised its own class to `confidential` or `secret`, by header or because it contained an SSN, is not kept.
- **Requests that were refused or failed.** Only answers that were delivered are captured.
- **Anything when the rate is 0.**

## How long it is kept

Each row expires with your plan's audit retention (7 days on the Community plan, 30 on Team, 90 on Business, 365 on Enterprise). A job runs every six hours and deletes expired rows.

## Failure never affects your traffic

Capture runs in the background after the response is built. If it fails, the failure is logged and the request is unaffected.

## Who can see it

Captured rows are protected by the same row-level security as the rest of your data: one organization cannot read another's. Inside an organization, admins read one request's prompt and answer on the console's Investigate page, reached from the request's details in the logs, and build [datasets](/api-reference/datasets) from captured traffic.
