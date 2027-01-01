---
title: Governance, frameworks and evidence
---

# Governance, frameworks and evidence

The console's Workforce Governance product keeps an inventory of AI assets, a risk register, the status of several
frameworks and an evidence pack. It is for administrators.

## Inventory

**Governance center** lists models, agents, tool servers and API keys. For each you can record:

| Field | Values |
|---|---|
| Owner | A user of your organization. The first person to save a record owns it. |
| Purpose | Free text. For an agent it is the agent's own purpose. |
| Risk rating | Low, medium or high. For a model it is also the rating that routing uses, so raising it can stop a model from being chosen. |
| Validation | Not validated, in validation, validated or rejected. Who validated it and when are recorded. |
| Review by | The next date it must be looked at. A passed date is a finding on Security posture. |

## Risk register

**Risk register** holds each risk with a likelihood and an impact from 1 to 5. Their product gives the level: 15 or more
is high, 8 or more is medium. A risk can point at an asset, a posture finding, a case or a detection. When the thing it
points at is gone, the register says so. An accepted risk needs an owner and a date to look at it again.

## Frameworks

**Frameworks** shows OSFI E-23, Quebec Law 25, ISO/IEC 42001, NIST AI RMF, the OWASP lists for LLM and agentic
applications, and the EU AI Act. Each control is **met**, **partly** or **not met**, worked out from your records when you
open the page, with the numbers it went by and what stays your job.

Read these as support for an audit, not as a certification or legal advice:

- Only the parts the gateway holds data for are listed. A framework asks for much more.
- "Met" means the records show the technical part in place. It does not judge whether your procedure is good enough.
- AI used outside the gateway is not seen.
- ISO/IEC 42001 is listed by topic without clause numbers, because the standard is paid and its text was not checked.
- Each framework shows its source and the date it was last checked. Confirm against the current text, and have someone
  who knows the framework review the mapping before you rely on it.

## Evidence pack

Choose a period of at most one year and download a zip. It holds the administrator actions, stopped requests by day and
reason, cases, red team runs and evaluation runs of the period, plus the inventory, risk register, framework status and
policy as they stand when you download it. `manifest.json` lists the SHA-256 of every file.

The manifest shows that a file changed after the pack was made only if you keep the manifest, or its hash, somewhere the
person changing the file cannot reach.

No prompt, answer or tool argument is included. A period with more than 50,000 rows of one kind is refused, so nothing is
cut short without saying so.

## API

| Method and path | What it does |
|---|---|
| `GET /api/v1/governance/assets` | The inventory |
| `PUT /api/v1/governance/reviews` | Save fields of one asset; a field left out is kept |
| `GET, POST /api/v1/governance/risks` | List and add risks |
| `PATCH, DELETE /api/v1/governance/risks/{id}` | Change or remove one |
| `GET /api/v1/governance/risks/link-options` | What a risk can point at today |
| `GET /api/v1/governance/frameworks` | Status of every framework |
| `GET /api/v1/governance/evidence?start=2026-10-01&end=2026-12-31` | The evidence pack |
