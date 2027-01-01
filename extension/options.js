const status = document.getElementById("status");

chrome.storage.local.get("token").then(({ token }) => {
	if (token) status.textContent = "This browser is connected.";
});

document.getElementById("connect").addEventListener("submit", async (event) => {
	event.preventDefault();
	const server = new URL(document.getElementById("server").value).origin;
	const key = document.getElementById("key");
	// Asked for here, so the extension can reach this one server and no other.
	if (!(await chrome.permissions.request({ origins: [`${server}/*`] }))) {
		status.textContent = "Without that permission this browser cannot reach the server.";
		return;
	}
	try {
		const response = await fetch(`${server}/ext/v1/enroll`, {
			method: "POST",
			headers: { Authorization: `Bearer ${key.value.trim()}`, "Content-Type": "application/json" },
			body: JSON.stringify({ channel: navigator.userAgent.includes("Edg/") ? "edge" : "chrome", version: chrome.runtime.getManifest().version }),
		});
		if (!response.ok) throw new Error(`the server answered ${response.status}`);
		// The API key is used once and not kept; the device token only reaches the extension's API.
		await chrome.storage.local.set({ server, token: (await response.json()).token });
		key.value = "";
		status.textContent = "This browser is connected.";
		await chrome.runtime.sendMessage("sync");
	} catch (error) {
		status.textContent = `Could not connect: ${error.message}`;
	}
});
