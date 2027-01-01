// Counts visits to the AI services in the organization's policy, and applies its rules. It reads no page.
import { afterSending, countVisit, day, decide, serviceFor, toEvents } from "./lib.js";

const SYNC = "sync";

async function read() {
	return { apps: [], counts: {}, ...(await chrome.storage.local.get(null)) };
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
		if (policy.ok) await chrome.storage.local.set({ apps: (await policy.json()).apps, etag: policy.headers.get("etag") });

		const events = toEvents(state.counts);
		if (events.length) {
			const sent = await call(state, "/events", { method: "POST", body: JSON.stringify({ events: events.slice(0, 500) }) });
			if (sent.ok) await chrome.storage.local.set({ counts: afterSending((await read()).counts, day()) });
		}
	} catch (error) {
		console.warn("could not reach the server", error);
	}
}

chrome.tabs.onUpdated.addListener(async (tabId, change) => {
	if (change.status !== "loading" || !change.url) return;
	const state = await read();
	const app = serviceFor(change.url, state.apps);
	if (!app) return;
	const { continued = [] } = await chrome.storage.session.get("continued");
	const action = decide(app, continued);
	if (action === "allow") {
		await chrome.storage.local.set({ counts: countVisit(state.counts, app.app, day()) });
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
});
