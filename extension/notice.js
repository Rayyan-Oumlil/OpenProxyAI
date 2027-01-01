const query = new URLSearchParams(location.search);
const warn = query.get("action") === "warn";
const name = query.get("name");

document.getElementById("title").textContent = warn ? `Think before you use ${name}` : `${name} is blocked at work`;
document.getElementById("note").textContent = query.get("note") || "Ask your administrator if you need it.";

const button = document.getElementById("continue");
button.hidden = !warn;
button.addEventListener("click", async () => {
	const { continued = [] } = await chrome.storage.session.get("continued");
	await chrome.storage.session.set({ continued: [...continued, query.get("app")] });
	const back = new URL(query.get("back"));
	if (back.protocol === "https:") location.href = back.href;
});
