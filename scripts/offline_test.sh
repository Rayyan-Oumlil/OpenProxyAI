#!/bin/sh
# Proof for the offline install: build the bundle, remove the images, install from the bundle without pulling, and show
# that nothing inside can reach the internet while a local model answers. Deletes its stack and volumes afterwards.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
compose() { docker compose -f "$work/compose.yml" "$@"; }
cleanup() { compose down -v >/dev/null 2>&1 || true; rm -rf "$work"; }

sh "$root/scripts/offline_bundle.sh" "$work"
trap cleanup EXIT
docker rmi openproxyai/backend:offline openproxyai/console:offline >/dev/null
docker volume rm openproxyai-offline-models >/dev/null

LICENSE_KEY=offline-test-license-0123456789 sh "$work/offline_install.sh" || { compose logs --no-color --tail 60; exit 1; }

echo "--- the gateway has no way out"
if compose exec -T api python -c "import socket; socket.create_connection(('1.1.1.1', 443), 5)" 2>/dev/null; then echo "FAIL: api reached the internet"; exit 1; fi
if compose exec -T api python -c "import socket; socket.getaddrinfo('api.openai.com', 443)" 2>/dev/null; then echo "FAIL: api resolved an outside name"; exit 1; fi
if compose exec -T model ollama pull all-minilm >/dev/null 2>&1; then echo "FAIL: the model server downloaded something"; exit 1; fi
echo "ok: no route and no outside name from the containers"

"${PYTHON:-python3}" "$root/scripts/offline_check.py" --api "http://localhost:${API_PORT:-8000}" --model "$(cat "$work/MODEL")" 2>&1 || { compose logs --no-color --tail 100 api; exit 1; }
curl -fsS -D - -o /dev/null -X OPTIONS -H "Origin: http://localhost:${CONSOLE_PORT:-5173}" -H "Access-Control-Request-Method: POST" \
	"http://localhost:${API_PORT:-8000}/api/v1/auth/login" | grep -qi "^access-control-allow-origin: http://localhost:" && echo "ok: the gateway accepts calls from the console"
curl -fsS "http://localhost:${CONSOLE_PORT:-5173}/" | grep -q "<div id=\"root\">" && echo "ok: the console is served"

echo "--- nothing tried to call home"
if compose logs --no-color api | grep -Ei "huggingface|githubusercontent|openaipublic|fonts\.googleapis|langfuse\.com|ConnectError|Name or service not known|Temporary failure in name resolution"; then
	echo "FAIL: the lines above show an attempt to reach outside"; exit 1
fi
echo "ok: offline install verified"
