// Reports which AI extensions are installed, and checks text against the organization's rules on this computer.
// It sends the enrolment and, once a day, the names of the AI tools found. Never code, file names or text.
const vscode = require("vscode");
require("./text_check.js");
const { aiTools, describeCheck, restricted, toEvents } = require("./lib.js");

const EVERY_MS = 15 * 60 * 1000;

async function call(server, token, path, init = {}) {
	return fetch(`${server}/ext/v1${path}`, {
		...init,
		redirect: "error",
		signal: AbortSignal.timeout(10_000),
		headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...init.headers },
	});
}

async function sync(context) {
	const server = context.globalState.get("server");
	const token = await context.secrets.get("token");
	if (!server || !token) return;
	const response = await call(server, token, "/policy");
	if (!response.ok) throw new Error(`the server answered ${response.status}`);
	const { apps, text_rules: textRules = [] } = await response.json();
	await context.globalState.update("textRules", textRules);

	const tools = aiTools(vscode.extensions.all.map((e) => e.id), apps);
	const day = new Date().toLocaleDateString("sv-SE");
	const reported = JSON.stringify([day, tools.map((t) => t.app)]);
	if (tools.length && context.globalState.get("reported") !== reported) {
		const sent = await call(server, token, "/events", { method: "POST", body: JSON.stringify({ events: toEvents(tools, day) }) });
		if (sent.ok) await context.globalState.update("reported", reported);
	}
	for (const message of restricted(tools)) {
		if (context.workspaceState.get(message) !== day) {
			await context.workspaceState.update(message, day);
			vscode.window.showWarningMessage(message);
		}
	}
}

async function connect(context) {
	const address = await vscode.window.showInputBox({ prompt: "Your organization's server address", placeHolder: "https://ai.example.com", ignoreFocusOut: true });
	if (!address) return;
	const key = await vscode.window.showInputBox({ prompt: "Your API key (used once, not kept)", password: true, ignoreFocusOut: true });
	if (!key) return;
	const url = new URL(address);
	if (url.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(url.hostname)) throw new Error("the address must use https");
	const response = await call(url.origin, key.trim(), "/enroll", {
		method: "POST",
		body: JSON.stringify({ channel: "vscode", version: context.extension.packageJSON.version }),
	});
	if (!response.ok) throw new Error(`the server answered ${response.status}`);
	const { token, notice } = await response.json();
	await context.secrets.store("token", token);
	await context.globalState.update("server", url.origin);
	vscode.window.showInformationMessage(`Connected. ${notice}`);
	await sync(context);
}

async function check(context) {
	const editor = vscode.window.activeTextEditor;
	if (!editor) return vscode.window.showInformationMessage("Open a file, or select the text to check.");
	const text = editor.document.getText(editor.selection.isEmpty ? undefined : editor.selection);
	const rules = context.globalState.get("textRules", []);
	const result = globalThis.opxTextCheck.check(text, rules);
	const show = result.found.length || result.unreadable.length ? "showWarningMessage" : "showInformationMessage";
	// A check a person asks for stays on their computer: nothing about it is sent or recorded.
	return vscode.window[show](describeCheck(result, rules.length));
}

function activate(context) {
	const guarded = (run) => () => run(context).catch((error) => vscode.window.showErrorMessage(`OpenProxyAI: ${error.message}`));
	// Offline, or the server refusing: the last rules stay in force.
	const quietly = () => sync(context).catch((error) => console.warn("OpenProxyAI: could not reach the server", error.message));
	const timer = setInterval(quietly, EVERY_MS);
	context.subscriptions.push(
		vscode.commands.registerCommand("openproxyai.connect", guarded(connect)),
		vscode.commands.registerCommand("openproxyai.check", guarded(check)),
		vscode.commands.registerCommand("openproxyai.disconnect", async () => {
			await context.secrets.delete("token");
			await context.globalState.update("server", undefined);
			await context.globalState.update("textRules", undefined);
		}),
		{ dispose: () => clearInterval(timer) },
	);
	quietly();
}

module.exports = { activate, connect, check, sync };
