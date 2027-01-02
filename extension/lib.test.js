import assert from "node:assert/strict";
import { test } from "node:test";

import { accountKind, addFindings, afterSending, countVisit, day, decide, serviceFor, toEvents, toFindings, withAccount } from "./lib.js";

const apps = [{ app: "chatgpt", hosts: ["chatgpt.com"], action: "warn" }];

test("only a service in the policy is matched, by exact host", () => {
	assert.equal(serviceFor("https://chatgpt.com/c/abc?x=1", apps).app, "chatgpt");
	assert.equal(serviceFor("https://notchatgpt.com/", apps), null);
	assert.equal(serviceFor("not a url", apps), null);
});

test("visits add up per day and are sent as totals", () => {
	const counts = countVisit(countVisit({}, "chatgpt", "2027-01-01"), "chatgpt", "2027-01-01");
	assert.deepEqual(toEvents(counts), [{ day: "2027-01-01", app: "chatgpt", visits: 2, account_kind: "unknown" }]);
});

test("an old day is forgotten once sent, today is kept", () => {
	const counts = { "2026-12-31|claude": 1, "2027-01-01|claude": 4 };
	assert.deepEqual(afterSending(counts, "2027-01-01"), { "2027-01-01|claude": 4 });
	assert.equal(day(new Date(2027, 0, 5)), "2027-01-05");
});

test("a warning can be passed once, a block cannot", () => {
	assert.equal(decide(apps[0], []), "warn");
	assert.equal(decide(apps[0], ["chatgpt"]), "allow");
	assert.equal(decide({ app: "x", action: "block" }, ["x"]), "block");
	assert.equal(decide(null, []), "allow");
});

test("a finding carries the rule, the service and the outcome, and nothing else", () => {
	const waiting = addFindings([], "chatgpt", [{ id: "r1", outcome: "stopped", name: "Names", text: "secret" }], () => "id-1");
	assert.deepEqual(toFindings([{ ...waiting[0], extra: "x" }]), [{ id: "id-1", app: "chatgpt", rule_id: "r1", outcome: "stopped" }]);
	assert.equal(addFindings(Array(600).fill({}), "a", [], () => "").length, 500);
});

test("the kind of account is read from its address, which is never kept", () => {
	assert.equal(accountKind(["Google Account: Ana (ana@corp.example)"], ["corp.example"]), "company");
	assert.equal(accountKind(["ana.smith@gmail.com"], ["corp.example"]), "personal");
	assert.equal(accountKind(["Account menu"], ["corp.example"]), "unknown");
	assert.equal(accountKind(["ana@gmail.com"], []), "unknown");
});

test("once the account is seen, today's visits move to it", () => {
	const moved = withAccount({ counts: { "2027-01-02|claude": 2, "2027-01-01|claude": 1 }, accounts: {} }, "claude", "personal", "2027-01-02");
	assert.deepEqual(moved.counts, { "2027-01-02|claude|personal": 2, "2027-01-01|claude": 1 });
	assert.deepEqual(moved.accounts, { claude: "personal" });
	const counts = countVisit(moved.counts, "claude", "2027-01-02", "personal");
	assert.deepEqual(toEvents(counts).find((e) => e.day === "2027-01-02"), { day: "2027-01-02", app: "claude", visits: 3, account_kind: "personal" });
	assert.deepEqual(afterSending(counts, "2027-01-02"), { "2027-01-02|claude|personal": 3 });
});
