// Loads the extension in a real Chromium and types into stand-in pages at the services' addresses. Nothing reaches the
// real services. Run: npm install --no-save playwright && npx playwright install chromium && node e2e.mjs
import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const received = [];
const server = createServer((request, response) => {
	let body = "";
	request.on("data", (chunk) => (body += chunk));
	request.on("end", () => {
		response.setHeader("Access-Control-Allow-Origin", "*");
		response.setHeader("Access-Control-Allow-Headers", "*");
		if (request.method === "OPTIONS") return response.end();
		received.push({ url: request.url, body, headers: JSON.stringify(request.headers) });
		response.statusCode = request.url.endsWith("/policy") ? 304 : 204;
		response.end();
	});
});
await new Promise((resolve) => server.listen(0, resolve));

// A page that sends on Enter and on a button, as the services do, and keeps what it "sent".
const page_ = (editor) => `<!doctype html><meta charset="utf-8"><body>${editor}<button type="button" aria-label="Send message">Send</button>
<script>
window.sent = [];
const box = document.querySelector("#box");
const send = () => sent.push(box.value ?? box.innerText);
box.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
document.querySelector("button[aria-label]").addEventListener("click", send);
</script>`;

const here = fileURLToPath(new URL(".", import.meta.url));
const context = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "opx-ext-")), {
	channel: process.env.BROWSER_CHANNEL || "chromium",
	args: [`--disable-extensions-except=${here}`, `--load-extension=${here}`],
});
try {
	await context.route("https://chatgpt.com/**", (route) => route.fulfill({ contentType: "text/html", body: page_('<textarea id="box"></textarea>') }));
	await context.route("https://claude.ai/**", (route) => route.fulfill({ contentType: "text/html", body: page_('<div id="box" contenteditable="true"></div>') }));
	const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
	const rule = (id, name, word, action) => ({ id, name, kind: "words", config: { words: [word] }, action });
	await worker.evaluate((state) => chrome.storage.local.set(state), {
		server: `http://localhost:${server.address().port}`,
		token: "opdv_test",
		apps: ["chatgpt.com", "claude.ai"].map((host) => ({ app: host.split(".")[0], name: host, hosts: [host], action: "allow", note: "" })),
		text_rules: [rule("r-block", "Project names", "falcon", "block"), rule("r-warn", "Clients", "northwind", "warn"), rule("r-note", "Interest", "bread", "monitor")],
	});

	for (const url of ["https://chatgpt.com/", "https://claude.ai/"]) {
		const page = await context.newPage();
		await page.goto(url);
		const box = page.locator("#box");
		const button = page.getByRole("button", { name: "Send message" });
		const sent = () => page.evaluate(() => window.sent.map((s) => s.trim()));

		await box.fill("our falcon secret alpha");
		await box.press("Enter");
		await button.click();
		assert.deepEqual(await sent(), [], `${url}: a blocked message must not be sent`);
		assert.match(await page.getByRole("alert").innerText(), /Not sent\..*Project names/);

		await box.fill("the northwind secret beta");
		await box.press("Enter");
		assert.deepEqual(await sent(), [], `${url}: a warned message waits`);
		await page.getByRole("button", { name: "Send anyway" }).click();
		await box.press("Enter");
		assert.deepEqual(await sent(), ["the northwind secret beta"]);

		await box.fill("bake bread secret gamma");
		await button.click();
		await box.fill("nothing to see delta");
		await box.press("Enter");
		assert.deepEqual(await sent(), ["the northwind secret beta", "bake bread secret gamma", "nothing to see delta"]);
		await page.close();
	}

	const posts = () => received.filter((r) => r.url === "/ext/v1/findings");
	const found = () => [...new Map(posts().flatMap((r) => JSON.parse(r.body).findings).map((f) => [f.id, f])).values()];
	for (let i = 0; i < 50 && found().length < 6; i++) await new Promise((r) => setTimeout(r, 100));
	assert.deepEqual(found().map((f) => `${f.app} ${f.rule_id} ${f.outcome}`).sort(), [
		"chatgpt r-block stopped", "chatgpt r-note recorded", "chatgpt r-warn warned",
		"claude r-block stopped", "claude r-note recorded", "claude r-warn warned",
	]);
	for (const finding of found()) assert.deepEqual(Object.keys(finding).sort(), ["app", "id", "outcome", "rule_id"]);

	// Who is signed in is read from the account control: the server learns "personal", never the address.
	await context.route("https://chatgpt.com/**", (route) =>
		route.fulfill({ contentType: "text/html", body: page_('<textarea id="box"></textarea><button type="button" aria-label="Account: ana@mail.example">A</button>') }),
	);
	await worker.evaluate(() => chrome.storage.local.set({ company_domains: ["corp.example"] }));
	const signedIn = await context.newPage();
	await signedIn.goto("https://chatgpt.com/");
	await signedIn.getByRole("button", { name: /^Account:/ }).click();
	const kinds = () => received.filter((r) => r.url === "/ext/v1/events").flatMap((r) => JSON.parse(r.body).events).map((e) => `${e.app} ${e.account_kind}`);
	for (let i = 0; i < 50 && !kinds().includes("chatgpt personal"); i++) await new Promise((r) => setTimeout(r, 100));
	assert.ok(kinds().includes("chatgpt personal"), `the personal account was not reported: ${kinds()}`);

	const everything = JSON.stringify(received);
	assert.ok(!everything.includes("ana@mail.example"), "the account's address left the device");
	for (const word of ["secret", "alpha", "beta", "gamma", "delta"]) assert.ok(!everything.includes(word), `typed text left the device: ${word}`);
	console.log(`ok: ${received.length} requests, ${found().length} findings, no typed text`);
} finally {
	await context.close();
	server.closeAllConnections();
	server.close();
}
