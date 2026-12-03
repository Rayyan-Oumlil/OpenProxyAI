"""Gateway overhead benchmark against the demo stack's fake LLM. Standard library only.

Sends the same chat request straight to the fake upstream and through the gateway, interleaved so machine
drift hits both equally, with a unique prompt each time so the cache never answers (letters only: digit runs can look like PII and be refused). The fake upstream replies
instantly, so (gateway - direct) is the time the gateway itself adds: auth, policy, classification, routing,
logging. A real provider adds its own time on top, and that time is not the gateway's.

    docker compose -f docker-compose.demo.yml up -d --build --wait api console
    python scripts/bench_overhead.py [--requests 1000] [--warmup 100]
"""

import argparse
import http.client
import json
import os
import platform
import random
import string
import statistics
import time

GATEWAY = os.environ.get("BASE_URL", "http://localhost:8000").removeprefix("http://")
FAKE = os.environ.get("FAKE_URL", "http://localhost:9090").removeprefix("http://")
KEY = os.environ.get("API_KEY", "opai_dev_demo0001_00000000000000000000000000demo01fea5")


def post(conn, model, token):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "bench " + "".join(random.choices(string.ascii_lowercase, k=24))}]}).encode()  # bytes: http.client then sends headers and body in one packet (a str body can stall ~40 ms on Nagle/delayed ACK)
    start = time.perf_counter()
    conn.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    response = conn.getresponse()
    response.read()
    elapsed = (time.perf_counter() - start) * 1000
    if response.status != 200:
        raise SystemExit(f"{model} -> HTTP {response.status}; is the demo stack up and seeded?")
    return elapsed


def percentile(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def summary(values):
    return {"p50": percentile(values, 0.50), "p95": percentile(values, 0.95), "p99": percentile(values, 0.99), "mean": statistics.fmean(values)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--warmup", type=int, default=100)
    args = parser.parse_args()

    direct_conn, gateway_conn = http.client.HTTPConnection(FAKE), http.client.HTTPConnection(GATEWAY)
    for _ in range(args.warmup):
        post(direct_conn, "gpt-4o-mini", "sk-bench")
        post(gateway_conn, "openai/gpt-4o-mini", KEY)

    direct, gateway = [], []
    for _ in range(args.requests):
        direct.append(post(direct_conn, "gpt-4o-mini", "sk-bench"))
        gateway.append(post(gateway_conn, "openai/gpt-4o-mini", KEY))

    d, g = summary(direct), summary(gateway)
    print(f"{args.requests} sequential requests per path after {args.warmup} warmup, one connection each, ms")
    print(f"{'':10}{'p50':>9}{'p95':>9}{'p99':>9}{'mean':>9}")
    print(f"{'direct':10}{d['p50']:9.2f}{d['p95']:9.2f}{d['p99']:9.2f}{d['mean']:9.2f}")
    print(f"{'gateway':10}{g['p50']:9.2f}{g['p95']:9.2f}{g['p99']:9.2f}{g['mean']:9.2f}")
    print(f"{'overhead':10}{g['p50'] - d['p50']:9.2f}{g['p95'] - d['p95']:9.2f}{g['p99'] - d['p99']:9.2f}{g['mean'] - d['mean']:9.2f}")
    print(f"host: {platform.platform()}, {os.cpu_count()} logical CPUs, python {platform.python_version()}")


if __name__ == "__main__":
    main()
