---
title: Browser and VS Code extensions
description: See which AI tools people use, apply access rules, and check typed text on their computer.
---

# Browser and VS Code extensions

Two optional extensions report to your gateway. Neither is published to a store: you install them yourself
(`extension/` and `vscode-extension/` in the repository). Tell people what is recorded before you roll them out.

| | Browser (Chrome, Edge) | VS Code |
|---|---|---|
| Reports | Visits to AI services, per day | AI extensions installed, once a day |
| Access rules | Allow, warn, block | Warning only |
| Data protection rules | Checked when you send a message | Checked when you ask, on a selection or file |
| Records a match | Yes, as an incident | No |

## Personal accounts

The browser extension reports whether the account signed in on a service looks like a **company** or a **personal** one,
and **AI apps** counts the people on personal accounts. It reads the address from the page's account or profile control
and compares its domain with the person's own domain here and your single sign-on domain. The address stays in the
browser. A service that shows no address there is reported as unknown, so the count is a minimum, and this has only been
tried on stand-in pages.

## Check typed text

1. In the console, open **Rules** and choose **Check in browser** on each rule the extensions should run.
2. The browser downloads those rules, with their words or patterns. Anyone using the computer can read them, so leave
   out a list that is itself sensitive.
3. When a message matches, the browser records, warns or stops it, following the rule's action. "Mask" stops it.
4. Each match appears under **Incidents** with the channel `browser`: the rule, the person, the service and the time.

The text stays on the computer. Only the rule's id, the service and the outcome are sent.

Patterns are read by the browser's own regular expressions. Constructs that it reads differently from the server
(named groups, inline flags such as `(?i)`, `\A`, `\Z`, atomic groups, possessive quantifiers) are refused when you turn
the check on. The browser has no time limit on a pattern: keep them simple.

## Limits

- Tested on stand-in pages, not on the real AI services, whose pages change often. Try each one you rely on.
- Attached files and images are not read. Rules on copies of documents are not run.
- It helps people avoid mistakes. It is not a barrier against someone who wants to get around it; for that, route AI
  traffic through the gateway.
