---
title: Detection and security tests
description: Alerts on unusual behaviour, cases with a sealed export, weekly attack runs, and the local prompt injection model.
---

# Detection and security tests

## Alerts

Every five minutes the gateway looks at what it already recorded. Nothing is blocked: a person decides from a case.

| Alert | Raised when |
|---|---|
| Stopped requests | One key has 5 requests stopped in 10 minutes |
| Unusual volume | One key is far above its usual busy hours |
| New tool | An agent with a day of history calls a tool for the first time |
| New network | A key with a day of history calls from a network (IPv4 /24 or IPv6 /48) it never used |

Sensitivity (low, medium, high) moves the first two limits. An optional weekly report goes to the same channels as other alerts.

Only the network is stored, never the full address. Behind a reverse proxy, set `TRUSTED_PROXY=true`, otherwise every call appears to come from the proxy.

## Sealed case export

**Export** on a case downloads the case, its alerts, what was done and the replay. Each record's hash covers the one before it and the last one is signed by the server, so an edited or shortened file is detected by `POST /api/v1/cases/verify`. This shows the file was not changed after it left the server. It does not show that the database was never changed.

## Security tests

**Add the starter set** creates 24 attacks covering prompt injection, disclosure of the system prompt or a secret, unsafe output and misuse of tools. Tick **Repeat every week** to run them again each week within a budget you set.

## Prompt injection model

Without a model, injection detection is a short list of text patterns. It misses most attacks: on the starter set it caught 2 of 24 and wrongly flagged 1 of 12 normal prompts.

To use a model, point `PROMPT_INJECTION_MODEL_DIR` at a directory holding `model.onnx` and `tokenizer.json` (labels in the order safe, injection). It runs on the CPU without torch. The model file is not shipped with the gateway. Check its licence and the memory it needs, then measure it on your server:

```bash
python -m scripts.measure_injection
```
