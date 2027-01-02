// Pure logic of the extension, kept apart from the browser so it can be tested with `node --test`.

export function serviceFor(url, apps) {
	let host;
	try {
		host = new URL(url).hostname;
	} catch {
		return null;
	}
	return apps.find((app) => app.hosts.includes(host)) ?? null;
}

export function day(now = new Date()) {
	const two = (n) => String(n).padStart(2, "0");
	return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

/** Counts are the day's totals, so sending them again changes nothing on the server. */
export function countVisit(counts, app, today, kind) {
	const key = kind ? `${today}|${app}|${kind}` : `${today}|${app}`;
	return { ...counts, [key]: (counts[key] ?? 0) + 1 };
}

export function toEvents(counts) {
	return Object.entries(counts).map(([key, visits]) => {
		const [when, app, kind = "unknown"] = key.split("|");
		return { day: when, app, visits, account_kind: kind };
	});
}

/** Yesterday's totals are kept until they were sent once; today's keep growing. */
export function afterSending(counts, today) {
	return Object.fromEntries(Object.entries(counts).filter(([key]) => key.startsWith(`${today}|`)));
}

/** "company" or "personal" from the address an account control shows, else "unknown". The address goes no further than this. */
export function accountKind(labels, domains) {
	const found = labels.flatMap((label) => label.toLowerCase().match(/[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}/g) ?? []);
	if (!found.length || !domains.length) return "unknown";
	return found.some((address) => domains.includes(address.split("@")[1])) ? "company" : "personal";
}

/** Remembers the account's kind, and moves today's visits counted before it was seen. */
export function withAccount({ counts, accounts }, app, kind, today) {
	const before = `${today}|${app}`;
	const after = `${before}|${kind}`;
	const { [before]: unseen, ...rest } = counts;
	const moved = unseen ? { ...rest, [after]: (rest[after] ?? 0) + unseen } : counts;
	return { counts: moved, accounts: { ...accounts, [app]: kind } };
}

export function decide(app, continued) {
	if (!app || app.action === "allow") return "allow";
	if (app.action === "warn" && continued.includes(app.app)) return "allow";
	return app.action;
}

const KEPT_FINDINGS = 500;

/** Which rule matched on which service, and what happened. Nothing of what was typed. */
export function addFindings(waiting, app, rules, newId) {
	const added = rules.map(({ id, outcome }) => ({ id: newId(), app, rule_id: id, outcome }));
	return [...waiting, ...added].slice(-KEPT_FINDINGS);
}

export function toFindings(waiting) {
	return waiting.map(({ id, app, rule_id, outcome }) => ({ id, app, rule_id, outcome }));
}
