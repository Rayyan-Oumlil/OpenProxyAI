"""Check an install as a person would set it up and use it. Standard library only.

    python scripts/offline_check.py [--api URL] [--model NAME] [--api-base URL]
    python scripts/offline_check.py --state '<the line the first run printed>'

The first run registers the first admin, adds the model server as an internal endpoint and sends a chat, plain and
streamed. It prints one line of state. With --state it changes nothing: it signs in again, sends a chat with the same
API key (which needs the stored provider key to still decrypt) and checks the earlier requests are still logged.
"""

import argparse
import json
import secrets
import urllib.error
import urllib.request


def call(api: str, method: str, path: str, token: str | None = None, body: dict | None = None, raw: bool = False):
	request = urllib.request.Request(
		api + path, method=method, data=None if body is None else json.dumps(body).encode(),
		headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
	)
	try:
		with urllib.request.urlopen(request, timeout=300) as response:
			text = response.read().decode()
	except urllib.error.HTTPError as exc:
		raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read().decode()[:500]}") from exc
	return text if raw else json.loads(text or "null")


def chat(api: str, key: str, model: str, prompt: str, stream: bool = False):
	body = {"model": model, "max_tokens": 20, "stream": stream, "messages": [{"role": "user", "content": prompt}]}
	answer = call(api, "POST", "/v1/chat/completions", key, body, raw=stream)
	if stream:
		assert "data: [DONE]" in answer, answer[-500:]
	else:
		assert answer["choices"][0]["message"]["content"].strip(), answer


def set_up(api: str, model: str, api_base: str) -> dict:
	state = {"email": "admin@offline.example.com", "password": f"Aa1-{secrets.token_urlsafe(18)}", "model": model}
	account = {"email": state["email"], "password": state["password"], "name": "Admin", "org_name": "Offline"}
	admin = call(api, "POST", "/api/v1/auth/register", body=account)["access_token"]
	provider = {
		"provider": "openai", "key_alias": "local-model", "api_key": "local-model-needs-none", "region": "global",
		"api_base": api_base, "is_internal": True,
	}
	call(api, "POST", "/api/v1/provider-keys", admin, provider)
	state["key"] = call(api, "POST", "/api/v1/api-keys", admin, {"name": "offline-check"})["key"]
	chat(api, state["key"], model, "Say hello.")
	chat(api, state["key"], model, "Count to three.", stream=True)
	return state


def verify(api: str, state: dict) -> None:
	admin = call(api, "POST", "/api/v1/auth/login", body={"email": state["email"], "password": state["password"]})["access_token"]
	logged = call(api, "GET", "/api/v1/analytics/logs?page_size=50", admin)
	assert logged["total"] >= 2, f"earlier requests are missing from the log: {logged['total']}"
	# A new prompt each time, so the answer cannot come from the cache and the provider key has to be read.
	chat(api, state["key"], state["model"], f"Say hello again. {secrets.token_hex(4)}")


def main() -> None:
	parser = argparse.ArgumentParser()
	parser.add_argument("--api", default="http://localhost:8000")
	parser.add_argument("--model", default="smollm:135m")
	parser.add_argument("--api-base", default="http://model:11434/v1")
	parser.add_argument("--state")
	args = parser.parse_args()
	api = args.api.rstrip("/")
	if args.state:
		verify(api, json.loads(args.state))
		print("ok: same account, same API key, stored provider key still readable, request log kept")
		return
	state = set_up(api, f"openai/{args.model}", args.api_base)
	print(f"ok: the model answered through the gateway, plain and streamed ({state['model']})")
	print(json.dumps(state))


if __name__ == "__main__":
	main()
