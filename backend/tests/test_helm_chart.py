"""The Helm chart must give the app time to start before the liveness probe may kill it."""
import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "deploy" / "helm" / "openproxy" / "templates" / "deployment.yaml"


def test_startup_probe_allows_a_slow_import():
	block = re.search(r"startupProbe:(.*?)livenessProbe:", TEMPLATE.read_text(), re.S)
	assert block, "no startupProbe: a slow start is killed by the liveness probe and loops"
	period = int(re.search(r"periodSeconds: (\d+)", block.group(1)).group(1))
	failures = int(re.search(r"failureThreshold: (\d+)", block.group(1)).group(1))
	# The import alone took 233 s on a busy machine at the chart's 1 CPU limit.
	assert period * failures >= 300
