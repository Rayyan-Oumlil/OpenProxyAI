import assert from "node:assert/strict";
import { test } from "node:test";

import { addFindings, afterSending, countVisit, day, decide, serviceFor, toEvents, toFindings } from "./lib.js";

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
