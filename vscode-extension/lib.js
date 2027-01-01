// Pure logic, kept apart from the editor so it can be tested with `node --test`.

function aiTools(installed, apps) {
	const ids = new Set(installed.map((id) => id.toLowerCase()));
	return apps.filter((app) => app.extensions?.some((id) => ids.has(id)));
}

const toEvents = (tools, day) => tools.map((tool) => ({ app: tool.app, visits: 1, day, account_kind: "unknown" }));

function restricted(tools) {
	const sentence = { warn: "Your organization asks you to take care with", block: "Your organization does not allow" };
	return tools.filter((t) => sentence[t.action]).map((t) => `${sentence[t.action]} ${t.name}. ${t.note}`.trim());
}

function describeCheck({ found, unreadable }, ruleCount) {
	if (!ruleCount) return "Your organization has no rules for this check.";
	const parts = [found.length ? `Matches: ${found.map((r) => r.name).join(", ")}. Remove it before you share this with an AI tool.` : "No rule matched."];
	if (unreadable.length) parts.push(`${unreadable.length} rule could not run here, so this is not a full check.`);
	return parts.join(" ");
}

module.exports = { aiTools, describeCheck, restricted, toEvents };
