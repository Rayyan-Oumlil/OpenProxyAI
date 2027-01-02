import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

await import("./text_check.js");
const { check, outcome } = globalThis.opxTextCheck;
const parity = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));

test("the browser matches what the server's engine matches", () => {
	for (const { text, matches } of parity.cases) {
		assert.deepEqual(check(text, parity.rules).found.map((r) => r.id).sort(), [...matches].sort(), text);
	}
});

const secrets = [{ id: "s", name: "Secrets", kind: "builtin", config: { detector: "secrets" }, action: "block" }];
// Built here so no key-shaped text sits in the repository.
const body = (n) => "a1B2".repeat(n).slice(0, n);
const keys = {
	aws: "AKIA" + "Q".repeat(16),
	provider: "sk-" + "proj-" + body(48),
	anthropic: "sk-" + "ant-api03-" + body(48),
	github: "gh" + "p_" + body(36),
	slack: "xox" + "b-" + "1234567890-" + body(24),
	stripe: "sk" + "_live_" + body(24),
	jwt: "eyJ" + body(20) + ".eyJ" + body(20) + "." + body(20),
	private_key: "-----BEGIN " + "RSA PRIVATE KEY-----",
};

test("common key shapes are found, ordinary words are not", () => {
	for (const [name, key] of Object.entries(keys)) assert.equal(check(`use ${key} now`, secrets).found.length, 1, name);
	assert.equal(check("sk-short and a commit 9f8c2d1e4b5a", secrets).found.length, 0);
});

test("a pattern the browser cannot compile is reported, never taken as clean in silence", () => {
	const result = check("anything", [{ id: "bad", name: "Bad", kind: "regex", config: { pattern: "(" }, action: "block" }]);
	assert.deepEqual(result.found, []);
	assert.deepEqual(result.unreadable, ["bad"]);
});

test("the strongest action decides", () => {
	assert.equal(outcome([]), "send");
	assert.equal(outcome([{ action: "monitor" }]), "recorded");
	assert.equal(outcome([{ action: "monitor" }, { action: "warn" }]), "warned");
	assert.equal(outcome([{ action: "warn" }, { action: "mask" }]), "stopped");
	assert.equal(outcome([{ action: "block" }]), "stopped");
});
