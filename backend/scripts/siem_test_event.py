"""Send one test event to the configured SIEM and say what it answered. Run inside the API container:

    python -m scripts.siem_test_event
"""

from __future__ import annotations

import asyncio
import sys

import httpx

from app.config import settings
from app.services import telemetry
from app.services.security_events import SecurityEvent


async def main() -> int:
	if not settings.SIEM_EXPORT_ENABLED:
		print("SIEM_EXPORT_ENABLED is not true: nothing is exported.")
		return 1
	exporter = telemetry.Telemetry()
	try:
		exporter.configure_from_settings()
		siem = exporter.siem
		await siem.deliver([SecurityEvent("AI-SIEM-TEST", action="flag", reason="test")])
		await siem.close()
	except httpx.HTTPStatusError as exc:
		print(f"Refused: {exc.response.status_code} {exc.response.text[:300]}")
		return 1
	except Exception as exc:  # noqa: BLE001 - an operator needs the reason
		print(f"Not sent: {exc.__class__.__name__}: {exc}")
		return 1
	print(f"Sent AI-SIEM-TEST through {settings.SIEM_SINK}. Check that it arrived: syslog over UDP gives no confirmation.")
	return 0


if __name__ == "__main__":
	sys.exit(asyncio.run(main()))
