# Browser extension (Chrome and Edge)

It tells the organization which AI services are visited and how often, applies the access rules (allow, warn or block),
and checks what you are about to send on those services against the data protection rules your organization turned on
for the browser. The check runs on your computer.

## What it sends

Only to your organization's server, and only this:

| When | What |
|---|---|
| You connect it | Your API key (once, not kept), the browser (Chrome or Edge) and the extension version |
| Every 15 minutes | For each AI service: the day, the number of visits, and whether the account looks like a company or a personal one |
| A rule matches | The rule's id, the service, and what happened: recorded, warned or stopped |

Never sent: what you type, what a page shows, other addresses you visit, the address of the account you are signed in with.

The kind of account is read from the controls that show who is signed in (their labels name an account or profile), and
compared with your organization's domains on your computer. Where a service does not show an address there, it stays
"unknown".

## What the check does not cover

- Files and images you attach, and text the service sends without you pressing Enter or a button labelled Send.
- Answers. Only what you are about to send is read.
- "Mask" rules stop the message here, because another site's text box cannot be rewritten safely.
- Rules on copies of documents, and personal data kinds beyond email, US social security and card numbers.
- Secret detection covers keys with a known prefix, fewer kinds than the server.

These services change their pages often. The check is tested on stand-in pages, **not on the real services**: try each
one you rely on before you count on it. It helps people avoid mistakes; someone who wants to get around it can.

## Install for a test

1. Open `chrome://extensions`, turn on developer mode, choose "Load unpacked" and pick this folder.
2. Open the extension's options, give your server address and your own API key.

It is not published to a store. Tell people what is recorded before you roll it out; in Quebec, Law 25 applies.

## Tests

- `npm test`
- In a real browser: `npm install --no-save playwright && npx playwright install chromium && node e2e.mjs`
  (`BROWSER_CHANNEL=msedge` uses the installed Edge instead).
