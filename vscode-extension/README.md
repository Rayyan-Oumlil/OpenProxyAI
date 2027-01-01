# VS Code extension

It tells the organization which AI extensions are installed, shows its access rules about them, and checks a selection
or a file against its data protection rules before you share it with an AI tool.

## What it sends

Only to your organization's server, and only this:

| When | What |
|---|---|
| You connect it | Your API key (once, not kept), "vscode" and the extension version |
| Once a day | The names of the AI tools from the server's list that are installed (for example GitHub Copilot) |

Never sent: code, file names, folder names, the text you check, or the result of a check.

## What it does not do

- It cannot see what you type into another extension, Copilot Chat included, and cannot stop or disable that extension.
  A "block" rule shows a warning here.
- The check runs only when you ask for it.

## Use

1. Open this folder in VS Code and press F5, or package it yourself. It is not published to the marketplace.
2. Run "OpenProxyAI: Connect this editor" and give your server address and your API key.
3. Select text, then "OpenProxyAI: Check selection before sharing it with AI".

## Tests

- `npm test`
- In VS Code, with a throwaway profile:

```bash
code --extensionDevelopmentPath="$PWD" --extensionTestsPath="$PWD/e2e/run.js" --user-data-dir="$(mktemp -d)" --extensions-dir="$(mktemp -d)" --disable-workspace-trust
```

The rules are the ones an administrator turned on for the browser. `text_check.js` is the browser extension's file; a test
keeps the two identical.
