// Runs inside a real VS Code (see README). A local server stands for the gateway and records what is sent.
const assert = require("node:assert/strict");
const { createServer } = require("node:http");
const vscode = require("vscode");

exports.run = async function run() {
	const received = [];
	const server = createServer((request, response) => {
		let body = "";
		request.on("data", (chunk) => (body += chunk));
		request.on("end", () => {
			received.push({ url: request.url, body });
			const answer = {
				"/ext/v1/enroll": [201, { token: "opdv_test", notice: "Recorded: AI tools." }],
				"/ext/v1/policy": [200, {
					apps: [{ app: "test-tool", name: "Test tool", hosts: [], extensions: ["openproxyai.openproxyai"], action: "warn", note: "" }],
					text_rules: [{ id: "r1", name: "Project names", kind: "words", config: { words: ["falcon"] }, action: "block" }],
				}],
				"/ext/v1/events": [204, null],
			}[request.url];
			response.statusCode = answer[0];
			response.end(answer[1] ? JSON.stringify(answer[1]) : "");
		});
	});
	await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));

	const extension = vscode.extensions.getExtension("openproxyai.openproxyai");
	assert.ok(extension, "the extension is installed");
	await extension.activate();
	const commands = await vscode.commands.getCommands(true);
	for (const name of ["connect", "check", "disconnect"]) assert.ok(commands.includes(`openproxyai.${name}`), name);

	const store = new Map();
	const memento = { get: (key, fallback) => store.get(key) ?? fallback, update: async (key, value) => void store.set(key, value) };
	const secrets = new Map();
	const context = {
		extension,
		globalState: memento,
		workspaceState: memento,
		secrets: { get: async (k) => secrets.get(k), store: async (k, v) => void secrets.set(k, v), delete: async (k) => void secrets.delete(k) },
	};
	const answers = [`http://127.0.0.1:${server.address().port}`, "op-key-for-test"];
	const messages = [];
	vscode.window.showInputBox = async () => answers.shift();
	vscode.window.showInformationMessage = async (m) => void messages.push(m);
	vscode.window.showWarningMessage = async (m) => void messages.push(m);

	const own = require("../extension.js");
	await own.connect(context);
	const document = await vscode.workspace.openTextDocument({ content: "const plan = 'falcon secret';\n" });
	await vscode.window.showTextDocument(document);
	const before = received.length;
	await own.check(context);

	assert.deepEqual(received.map((r) => r.url), ["/ext/v1/enroll", "/ext/v1/policy", "/ext/v1/events"]);
	assert.equal(received.length, before, "a check sends nothing");
	assert.deepEqual(JSON.parse(received[2].body).events.map((e) => [e.app, e.visits]), [["test-tool", 1]]);
	assert.ok(!JSON.stringify(received).includes("falcon secret"));
	assert.ok(messages.some((m) => m.includes("Matches: Project names")), messages.join(" | "));
	assert.ok(messages.some((m) => m.includes("take care with Test tool")));
	server.closeAllConnections();
	server.close();
	console.log("ok: connected, reported one AI tool, checked a file, sent no text");
};
