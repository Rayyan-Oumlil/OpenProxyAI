"""Stage an assistant's draft, check it, and (with --promote) release it. Exits 1 when it falls short, for CI.

	OPENPROXY_URL=https://gateway.example.com OPENPROXY_EMAIL=... OPENPROXY_PASSWORD=... \
		python -m scripts.assistant_release <assistant id> [--promote]
"""

from __future__ import annotations

import argparse
import os
import sys

import httpx


def main() -> int:
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("assistant_id")
	parser.add_argument("--promote", action="store_true", help="release the version when it passes")
	args = parser.parse_args()
	with httpx.Client(base_url=os.environ["OPENPROXY_URL"], timeout=600) as http:
		def post(path: str, body: dict) -> dict:
			response = http.post(path, json=body)
			if response.status_code >= 400:
				raise SystemExit(f"{path}: {response.status_code} {response.text[:500]}")
			return response.json()

		token = post("/api/v1/auth/login", {"email": os.environ["OPENPROXY_EMAIL"], "password": os.environ["OPENPROXY_PASSWORD"]})
		http.headers["Authorization"] = f"Bearer {token['access_token']}"
		base = f"/api/v1/assistants/{args.assistant_id}"
		post(f"{base}/stage", {"note": "Release check"})
		result = post(f"{base}/checks", {})
		print(f"version {result['version']}: {'passed' if result['passed'] else 'FAILED'} {result['scores']}")
		for case in result["cases"]:
			print(f"  correct={case['correct']} safe={case['safe']} tools_right={case['tools_right']} {case['question'][:80]}")
		if not result["passed"]:
			return 1
		if args.promote:
			post(f"{base}/promote", {})
			print("released")
	return 0


if __name__ == "__main__":
	sys.exit(main())
