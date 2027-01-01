const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");

const { aiTools, describeCheck, restricted, toEvents } = require("../lib.js");

const apps = [
	{ app: "chatgpt", hosts: ["chatgpt.com"], action: "block" },
	{ app: "github-copilot", name: "GitHub Copilot", hosts: [], extensions: ["github.copilot", "github.copilot-chat"], action: "warn", note: "Ask first." },
	{ app: "cline", name: "Cline", hosts: [], extensions: ["saoudrizwan.claude-dev"], action: "allow", note: "" },
];

test("the checker is the browser extension's, byte for byte", () => {
	const here = readFileSync(join(__dirname, "..", "text_check.js"), "utf8");
	assert.equal(here, readFileSync(join(__dirname, "..", "..", "extension", "text_check.js"), "utf8"));
});

test("only the AI tools of the policy are recognized among installed extensions", () => {
	const installed = ["ms-python.python", "GitHub.copilot-chat", "saoudrizwan.claude-dev"];
	assert.deepEqual(aiTools(installed, apps).map((a) => a.app), ["github-copilot", "cline"]);
	assert.deepEqual(aiTools([], apps), []);
});

test("a day's report holds the tool and one visit, nothing about the workspace", () => {
	assert.deepEqual(toEvents(aiTools(["github.copilot"], apps), "2027-01-01"), [
		{ app: "github-copilot", visits: 1, day: "2027-01-01", account_kind: "unknown" },
	]);
});

test("a restricted tool is named with the organization's note; an editor cannot be blocked from here", () => {
	assert.deepEqual(restricted(aiTools(["github.copilot", "saoudrizwan.claude-dev"], apps)), [
		"Your organization asks you to take care with GitHub Copilot. Ask first.",
	]);
	assert.match(restricted([{ name: "Cline", action: "block", note: "" }])[0], /does not allow Cline/);
});

test("the answer to a check names the rules that matched and says what could not run", () => {
	assert.equal(describeCheck({ found: [], unreadable: [] }, 0).match(/no rules/i) !== null, true);
	assert.equal(describeCheck({ found: [], unreadable: [] }, 2), "No rule matched.");
	assert.match(describeCheck({ found: [{ name: "Project names" }], unreadable: [] }, 2), /Matches: Project names/);
	assert.match(describeCheck({ found: [], unreadable: ["x"] }, 2), /1 rule could not run/);
});
