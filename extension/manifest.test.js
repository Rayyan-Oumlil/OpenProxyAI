import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// The browser only shows the extension the addresses it may reach, so the manifest must list every service.
test("the manifest covers every service of the server's catalogue", () => {
	const source = readFileSync(new URL("../backend/app/services/shadow_ai.py", import.meta.url), "utf8");
	const catalogue = source.split("CATALOGUE")[1].split("\n}\n")[0];
	const hosts = [...catalogue.matchAll(/"([a-z0-9.-]+\.[a-z]{2,})"/g)].map((m) => m[1]);
	const manifest = JSON.parse(readFileSync(new URL("./manifest.json", import.meta.url), "utf8"));
	assert.ok(hosts.length > 5);
	assert.deepEqual(manifest.host_permissions, hosts.map((h) => `https://${h}/*`));
});
