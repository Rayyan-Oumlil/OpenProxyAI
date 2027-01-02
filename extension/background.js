// Counts visits to the AI services in the organization's policy, applies its rules, and reports which text rule matched.
// What it sends is listed in README.md. Typed text never reaches this file.
import { accountKind, addFindings, afterSending, countVisit, day, decide, serviceFor, toEvents, toFindings, withAccount } from "./lib.js";

const SYNC = "sync";

async function read() {
	return { apps: [], counts: {}, findings: [], accounts: {}, company_domains: [], ...(await chrome.storage.local.get(null)) };
}

async function call(state, path, init = {}) {
	return fetch(`${state.server}/ext/v1${path}`, {
		...init,
		headers: { Authorization: `Bearer ${state.token}`, "Content-Type": "application/json", ...init.headers },
	});
}

async function sync() {
	const state = await read();
	if (!state.server || !state.token) return;
	// Offline, or the server refusing: the last policy stays in force and the counts wait.
	try {
		const policy = await call(state, "/policy", state.etag ? { headers: { "If-None-Match": state.etag } } : {});
		if (policy.ok) {
			const { apps, text_rules = [], company_domains = [] } = await policy.json();
			await chrome.storage.local.set({ apps, text_rules, company_domains, etag: policy.headers.get("etag") });
		}

		const findings = toFindings(state.findings).slice(0, 100);
		if (findings.length) {
			const sent = await call(state, "/findings", { method: "POST", body: JSON.stringify({ findings }) });
			// A rule removed since is refused by the server: those findings are dropped, not retried for ever.
			if (sent.ok || sent.status === 422) {
				const done = new Set(findings.map((f) => f.id));
				await chrome.storage.local.set({ findings: (await read()).findings.filter((f) => !done.has(f.id)) });
			}
		}

		const events = toEvents(state.counts);
		if (events.length) {
			const sent = await call(state, "/events", { method: "POST", body: JSON.stringify({ events: events.slice(0, 500) }) });
			if (sent.ok) await chrome.storage.local.set({ counts: afterSending((await read()).counts, day()) });
		}
	} catch (error) {
		console.warn("could not reach the server", error);
	}
}

// One at a time, so two tabs do not overwrite each other's findings.
let recording = Promise.resolve();
function record({ app, rules }) {
	recording = recording.then(async () => {
		const { findings } = await read();
		await chrome.storage.local.set({ findings: addFindings(findings, app, rules, () => crypto.randomUUID()) });
		await sync();
	});
	return recording;
}

async function seen({ app, labels }) {
	const state = await read();
	const kind = accountKind(labels, state.company_domains);
	if (kind === "unknown" || state.accounts[app] === kind) return;
	await chrome.storage.local.set(withAccount(state, app, kind, day()));
	await sync();
}

chrome.tabs.onUpdated.addListener(async (tabId, change) => {
	if (change.status !== "loading" || !change.url) return;
	const state = await read();
	const app = serviceFor(change.url, state.apps);
	if (!app) return;
	const { continued = [] } = await chrome.storage.session.get("continued");
	const action = decide(app, continued);
	if (action === "allow") {
		await chrome.storage.local.set({ counts: countVisit(state.counts, app.app, day(), state.accounts[app.app]) });
		return;
	}
	const page = new URL(chrome.runtime.getURL("notice.html"));
	page.search = new URLSearchParams({ app: app.app, name: app.name, action, note: app.note, back: change.url }).toString();
	await chrome.tabs.update(tabId, { url: page.toString() });
});

chrome.alarms.onAlarm.addListener((alarm) => alarm.name === SYNC && sync());
chrome.runtime.onInstalled.addListener(() => chrome.alarms.create(SYNC, { periodInMinutes: 15 }));
chrome.runtime.onStartup.addListener(sync);
chrome.runtime.onMessage.addListener((message) => {
	if (message === SYNC) sync();
	if (message?.type === "findings") record(message);
	if (message?.type === "account") recording = recording.then(() => seen(message));
});
