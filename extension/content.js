// On the AI services of the policy: checks what is about to be sent against the organization's rules, here in the
// page's isolated world. The text goes nowhere; only which rule matched is handed to the background.
(() => {
	const SEND = /send|submit|envoyer/i;
	const EDITOR = "textarea, input:not([type]), input[type=text], input[type=search], [contenteditable]:not([contenteditable=false])";
	let policy = { apps: [], text_rules: [] };
	let editor = null;
	let accepted = null; // the text the person chose to send despite a warning
	let reported = null;

	const load = () => chrome.storage.local.get(["apps", "text_rules"]).then((s) => (policy = { apps: s.apps ?? [], text_rules: s.text_rules ?? [] }));
	load();
	chrome.storage.onChanged.addListener((changes) => (changes.text_rules || changes.apps) && load());

	const textOf = (element) => ("value" in element ? element.value : element.innerText) ?? "";

	function banner(message, send) {
		document.getElementById("opx-banner")?.remove();
		const box = document.createElement("div");
		box.id = "opx-banner";
		box.setAttribute("role", "alert");
		box.style.cssText =
			"position:fixed;z-index:2147483647;left:50%;top:16px;transform:translateX(-50%);max-width:480px;padding:12px 16px;border-radius:8px;background:#1c1c1c;color:#fff;font:14px/1.4 system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.35)";
		box.append(message);
		for (const [label, run] of [...(send ? [["Send anyway", send]] : []), ["Close", () => {}]]) {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = label;
			button.style.cssText = "margin-left:12px;padding:2px 10px;cursor:pointer";
			button.addEventListener("click", () => {
				run();
				box.remove();
			});
			box.append(button);
		}
		document.documentElement.append(box);
	}

	function guard(event) {
		const app = policy.apps.find((a) => a.hosts.includes(location.hostname));
		if (!app || !policy.text_rules.length || !editor?.isConnected) return;
		const text = textOf(editor).trim();
		if (!text || text === accepted) return;
		const { found, unreadable } = globalThis.opxTextCheck.check(text, policy.text_rules);
		if (unreadable.length) console.warn("OpenProxyAI: rules this browser cannot run", unreadable);
		const result = globalThis.opxTextCheck.outcome(found);
		if (result === "send") return;
		if (result !== "recorded") {
			event.preventDefault();
			event.stopImmediatePropagation();
		}
		// One message raises a key press, a click and a form submit, and may be retried: it is reported once.
		const again = text === reported;
		reported = text;
		const names = found.map((r) => r.name).join(", ");
		if (result === "warned") banner(`Check before you send. This matches: ${names}. Press send again after choosing.`, () => (accepted = text));
		if (result === "stopped") banner(`Not sent. Remove what matches: ${names}.`);
		if (!again) {
			const rules = found.map((r) => ({ id: r.id, outcome: result }));
			chrome.runtime.sendMessage({ type: "findings", app: app.app, rules });
		}
	}

	// The controls that show which account is signed in, never the conversation. Only their labels go to the background.
	const ACCOUNT = ["account", "compte", "profile", "user-menu"]
		.flatMap((word) => [`[aria-label*="${word}" i]`, `[data-testid*="${word}" i]`])
		.join(", ");
	let told = "";
	function account() {
		const app = policy.apps.find((a) => a.hosts.includes(location.hostname));
		if (!app) return;
		const labels = [...document.querySelectorAll(ACCOUNT)]
			.flatMap((e) => [e.getAttribute("aria-label"), e.getAttribute("title"), e.textContent])
			.filter((label) => label?.includes("@") && label.length < 200);
		const key = labels.join("|");
		if (!key || key === told) return;
		told = key;
		chrome.runtime.sendMessage({ type: "account", app: app.app, labels });
	}
	// Account menus are often drawn only when opened.
	window.addEventListener("click", () => setTimeout(account, 500), true);
	window.addEventListener("load", () => setTimeout(account, 2000));

	const remember = (event) => {
		const found = event.target?.closest?.(EDITOR);
		if (found) editor = found;
	};
	// Capture on the window, registered before the page's own scripts, so a send can be stopped.
	window.addEventListener("focusin", remember, true);
	window.addEventListener("input", remember, true);
	window.addEventListener(
		"keydown",
		(event) => {
			remember(event);
			if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.target?.closest?.(EDITOR)) guard(event);
		},
		true,
	);
	window.addEventListener(
		"click",
		(event) => {
			const button = event.target?.closest?.("button, [role=button], input[type=submit]");
			if (!button || button.closest("#opx-banner")) return;
			const label = ["aria-label", "data-testid", "title", "type"].map((a) => button.getAttribute(a) ?? "").join(" ");
			if (SEND.test(label)) guard(event);
		},
		true,
	);
	window.addEventListener("submit", guard, true);
})();
