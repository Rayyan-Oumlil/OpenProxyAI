// The organization's rules run on typed text, on this computer. A classic script: the content script, the VS Code
// extension and the tests load the same file. Keep it matching backend/app/services/dlp_engine.py (parity.json).
(() => {
	const STRENGTH = ["monitor", "warn", "mask", "block"];
	const EMAIL = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/;
	const SSN = /(?<!\d)(\d{3})([-. ])(\d{2})\2(\d{4})(?!\d)/g;
	const DIGIT_RUN = /(?<!\d)\d(?:[ -]?\d)*(?!\d)/g;
	// A subset of the server's secret detectors: the shapes with a fixed prefix.
	const SECRETS = [
		/(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])/,
		/-----BEGIN[A-Z ]*PRIVATE KEY-----/,
		/(?<![A-Za-z0-9_-])sk-(?:proj|svcacct|admin|ant-api03|ant-admin01)-[A-Za-z0-9_-]{40,}/,
		/(?<![A-Za-z0-9_-])sk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}/,
		/(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36}/,
		/(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{10,}/,
		/(?<![A-Za-z0-9_])(?:sk|rk)_live_[A-Za-z0-9]{16,}/,
		/eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/,
	];

	const normalize = (text) => text.normalize("NFKC").replace(/\p{Cf}/gu, "");
	const escape = (word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

	function luhn(digits) {
		let total = 0;
		for (let i = 0; i < digits.length; i++) {
			let value = Number(digits[digits.length - 1 - i]);
			if (i % 2 === 1) value = value * 2 > 9 ? value * 2 - 9 : value * 2;
			total += value;
		}
		return total % 10 === 0;
	}

	// 13 to 19 digits written as whole groups, as on the server.
	function hasCard(text) {
		for (const [run] of text.matchAll(DIGIT_RUN)) {
			const groups = run.match(/\d+/g);
			for (let i = 0; i < groups.length; i++) {
				let digits = "";
				for (let j = i; j < groups.length && (digits += groups[j]).length <= 19; j++) {
					if (digits.length >= 13 && luhn(digits)) return true;
				}
			}
		}
		return false;
	}

	const hasSsn = (text) =>
		[...text.matchAll(SSN)].some(([, area, , group, serial]) => area >= "001" && area <= "899" && area !== "666" && group !== "00" && serial !== "0000");

	function matches(text, { kind, config }) {
		if (kind === "builtin") {
			if (config.detector === "secrets") return SECRETS.some((pattern) => pattern.test(text));
			return EMAIL.test(text) || hasSsn(text) || hasCard(text);
		}
		if (kind === "words") {
			const words = config.words.map((w) => normalize(w).trim()).filter(Boolean);
			if (!words.length) return false;
			return new RegExp(`(?<![\\p{L}\\p{N}_])(?:${words.map(escape).join("|")})(?![\\p{L}\\p{N}_])`, "iu").test(text);
		}
		if (kind === "regex") return [...text.matchAll(new RegExp(config.pattern, "g"))].some(([found]) => found.length > 0);
		throw new Error(`cannot run a rule of kind ${kind}`);
	}

	/** The rules that match, and the ids of the ones this browser cannot run: those are never counted as clean. */
	function check(text, rules) {
		const normalized = normalize(text);
		const found = [];
		const unreadable = [];
		for (const rule of rules) {
			try {
				if (matches(normalized, rule)) found.push(rule);
			} catch {
				unreadable.push(rule.id);
			}
		}
		return { found, unreadable };
	}

	/** What happens to the message. Masking is not possible in someone else's page, so it stops the message too. */
	function outcome(found) {
		const strongest = Math.max(-1, ...found.map((r) => STRENGTH.indexOf(r.action)));
		return ["send", "recorded", "warned", "stopped", "stopped"][strongest + 1];
	}

	globalThis.opxTextCheck = { check, outcome };
})();
