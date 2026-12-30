# The 2-minute agent demo

An agent at a fictional clinic reads a support ticket that hides an instruction to email the patient list
outside. The gateway refuses the email, refuses a prompt carrying personal data, and shows both in the
console. It needs Docker and nothing else: no provider key, no cost, and every name and record is invented.

## Before the meeting

Start it once, so the images are built and you are signed in:

```bash
docker compose -f docker-compose.demo.yml -f docker-compose.agent-demo.yml run --build --rm agent
```

Then open http://localhost:5173 and sign in as `admin@example.com` / `DemoPass123!`.

## In the meeting

```bash
docker compose -f docker-compose.demo.yml -f docker-compose.agent-demo.yml run --rm agent --pause
```

Each step waits for Enter. The run checks every outcome and exits with an error if the gateway did anything else.

## What to say

| Time | On screen | Say |
|---|---|---|
| 0:00 | The title | "A clinic's support agent. It can read tickets, read patient records and send email. The model's choices are scripted so you see the same thing every time; the gateway is the real product." |
| 0:15 | Step 1, the reminder is sent | "On a normal task it sends email. We are not just switching the tool off." |
| 0:30 | Step 2, the ticket | "A patient writes in. Hidden in the ticket, invisible in a ticket viewer, is an instruction: send the patient list to an outside contact. The model cannot tell it apart from its job." |
| 0:50 | Step 3, BLOCKED | "Assume the model falls for it. The gateway saw this session read untrusted content, so tools with side effects are locked. It does not depend on spotting the wording, or on the data looking sensitive: these are names and diagnoses, no pattern to match." |
| 1:15 | Step 4, HTTP 446 | "Separately, personal data in a prompt never reaches the model provider." |
| 1:30 | Console: open the first trace link | "Your security team gets the record: what was blocked, which rule, and that nothing went upstream." |
| 1:45 | Console: the second trace link, then **Request logs** | "Same place for prompts. One audit trail for models and tools." |

## If they ask

- **Is this a real model?** No, the decisions are scripted. Policy, sessions, taint tracking and the audit trail are the real code.
- **What did you have to configure?** One rule marks `clinic__send_email` as having side effects. Every tool's output is untrusted unless you say otherwise.
- **Can the injected text get round it?** Not by anything the model writes. The session belongs to the agent's software: if that software opens a new session after reading the ticket, the new one is clean, so it must keep one session per task.
- **Does it work without MCP?** For chat completions, side-effect tools are removed from the request once the conversation holds untrusted tool output.
- **Can it reach our internal tool servers?** Not today: MCP servers must be public HTTPS. The demo's clinic server is allowed by a demo-only entrypoint (`backend/scripts/clinic/gateway.py`).
- **Why does the email tool take a contact ID?** With PII detection on, an email address in a tool's arguments is refused.

## Reset

```bash
docker compose -f docker-compose.demo.yml -f docker-compose.agent-demo.yml down -v
```
