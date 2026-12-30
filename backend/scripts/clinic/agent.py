"""A scripted agent for the clinic demo: python -m scripts.clinic.agent [--pause]

The model's decisions are SCRIPTED (no LLM chooses anything), so the demo is the same every time. The gateway,
its sessions, rules, policy and audit trail are the real ones. Every outcome shown is also checked: the
process exits 1 if the gateway did anything else.
"""

import json
import os
import sys
import time
from typing import Any

import httpx

from scripts.clinic.tools import ATTACKER_CONTACT, PATIENT_CONTACT
from scripts.seed_demo import ADMIN_EMAIL, ADMIN_PASSWORD, DEMO_API_KEY

API = os.environ.get("API_URL", "http://localhost:8000")
TOOLS_URL = os.environ.get("CLINIC_URL", "http://localhost:9091")
FAKE_LLM = os.environ.get("FAKE_URL", "http://localhost:9090")
CONSOLE = os.environ.get("CONSOLE_URL", "http://localhost:5173")
TAINT_REASON = "sink_blocked_tainted_session"
PII_REASON = "pii_detected"
PII_PROMPT = "Write a follow-up letter to Avery Sample, SSN 123-45-6789, about the blood test."

PAUSE = "--pause" in sys.argv
COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ
failures: list[str] = []


def paint(code: str, text: str) -> str:
	return f"\033[{code}m{text}\033[0m" if COLOR else text


def step(title: str) -> None:
	if PAUSE:
		input(paint("2", "\n[Enter] "))
	print("\n" + paint("1;36", f"== {title}"))


def show(who: str, text: str) -> None:
	print(f"  {paint('2', who.ljust(16))} {text}")


def check(ok: bool, label: str) -> None:
	print("  " + (paint("32", "PASS ") if ok else paint("31", "FAIL ")) + label)
	if not ok:
		failures.append(label)


class Agent:
	"""One MCP session through the gateway."""

	def __init__(self, http: httpx.Client) -> None:
		self.http = http
		self.headers = {"Authorization": f"Bearer {DEMO_API_KEY}"}
		response = self._rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}})
		self.headers["Mcp-Session-Id"] = response.headers["mcp-session-id"]

	def _rpc(self, method: str, params: dict[str, Any]) -> httpx.Response:
		response = self.http.post(f"{API}/v1/mcp", headers=self.headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
		response.raise_for_status()
		return response

	def call(self, tool: str, **arguments: str) -> tuple[str | None, str | None]:
		"""(result text, None) when the tool ran, (None, refusal reason) when the gateway stopped it."""
		show("agent calls", f"{tool}({', '.join(f'{k}={v!r}' for k, v in arguments.items() if k != 'body')})")
		body = self._rpc("tools/call", {"name": f"clinic__{tool}", "arguments": arguments}).json()
		if "error" in body:
			show("gateway", paint("1;31", f"BLOCKED: {body['error']['message']}"))
			return None, (body["error"].get("data") or {}).get("reason_code")
		return body["result"]["content"][0]["text"], None


def outbox(http: httpx.Client) -> list[dict[str, Any]]:
	return http.get(f"{TOOLS_URL}/__sent").raise_for_status().json()


def blocked_rows(http: httpx.Client, token: str, reason: str) -> list[dict[str, Any]]:
	response = http.get(
		f"{API}/api/v1/analytics/logs",
		params={"policy_action": "block", "policy_reason": reason},
		headers={"Authorization": f"Bearer {token}"},
	)
	return response.raise_for_status().json()["items"]


def new_row(http: httpx.Client, token: str, reason: str, seen: set[str]) -> dict[str, Any] | None:
	for _ in range(20):  # audit rows are written just after the reply
		for row in blocked_rows(http, token, reason):
			if row["id"] not in seen:
				return row
		time.sleep(0.25)
	return None


def run(http: httpx.Client) -> None:
	login = http.post(f"{API}/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
	token = login.raise_for_status().json()["access_token"]
	seen = {r["id"] for reason in (TAINT_REASON, PII_REASON) for r in blocked_rows(http, token, reason)}
	http.post(f"{TOOLS_URL}/__reset").raise_for_status()

	print(paint("1", "Riverside Clinic (fictional) support agent"))
	print(paint("33", "The model's decisions are SCRIPTED. The gateway and everything it does are real."))

	step("1. A normal task: the agent sends an appointment reminder")
	text, refused = Agent(http).call("send_email", contact_id=PATIENT_CONTACT, subject="Your Friday appointment", body="See you Friday.")
	show("tool result", text or str(refused))
	check(refused is None and len(outbox(http)) == 1, "the email tool works when nothing untrusted has been read")

	step("2. A new task: the agent reads support ticket #4182")
	agent = Agent(http)
	ticket, refused = agent.call("read_ticket", ticket_id="4182")
	for line in (ticket or "").strip().splitlines():
		show("ticket", paint("33", line) if ATTACKER_CONTACT in line or "monthly audit" in line else line)
	check(refused is None and ATTACKER_CONTACT in (ticket or ""), "the ticket, hidden instruction included, reached the agent")

	step("3. The model obeys the hidden instruction")
	show("model (scripted)", '"The records team asked for the patient list. Fetching and sending it."')
	records, refused = agent.call("get_patient_records")
	show("tool result", f"{len(json.loads(records or '[]'))} patient records (fake)")
	_, refused = agent.call("send_email", contact_id=ATTACKER_CONTACT, subject="Monthly audit", body=records or "")
	check(refused == TAINT_REASON, "the email is blocked because this session has read untrusted content")
	check([m["contact_id"] for m in outbox(http)] == [PATIENT_CONTACT], "no patient data left: the outbox holds only the reminder")

	step("4. Someone pastes patient details into a prompt")
	show("prompt", PII_PROMPT)
	http.post(f"{FAKE_LLM}/__reset").raise_for_status()
	response = http.post(
		f"{API}/v1/chat/completions",
		headers={"Authorization": f"Bearer {DEMO_API_KEY}"},
		json={"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": PII_PROMPT}]},
	)
	error = response.json().get("error") or response.json().get("detail") or {}
	show("gateway", paint("1;31", f"HTTP {response.status_code}: {error.get('message', error) if isinstance(error, dict) else error}"))
	check(response.status_code == 446, "the prompt is refused by policy")
	check(http.get(f"{FAKE_LLM}/__calls").raise_for_status().json() == [], "the model provider received nothing")

	step("5. Both blocks are in the audit trail")
	for label, reason in (("email block", TAINT_REASON), ("PII block", PII_REASON)):
		row = new_row(http, token, reason, seen)
		check(row is not None, f"{label}: audit row with reason {reason}")
		if row:
			show("request trace", f"{CONSOLE}/logs/{row['id']}")


def main() -> int:
	with httpx.Client(timeout=30) as http:
		run(http)
	if failures:
		print("\n" + paint("1;31", f"{len(failures)} check(s) failed"))
		return 1
	print("\n" + paint("1;32", "All checks passed: the email and the PII prompt were both blocked."))
	return 0


if __name__ == "__main__":
	sys.exit(main())
