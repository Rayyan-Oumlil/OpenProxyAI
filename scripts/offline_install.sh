#!/bin/sh
# Run on the disconnected machine, inside the bundle folder. Loads the images and the model, writes .env with fresh
# secrets the first time, and starts. Safe to run again: an existing .env and existing data are kept.
set -eu
cd "$(dirname "$0")"
: "${LICENSE_KEY:=}"
random() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 48; }

if [ ! -f .env ]; then
	[ -n "$LICENSE_KEY" ] || { echo "Set LICENSE_KEY for the first install: LICENSE_KEY=... sh offline_install.sh" >&2; exit 1; }
	(umask 077; printf 'SECRET_KEY=%s\nPOSTGRES_PASSWORD=%s\nLICENSE_KEY=%s\n' "$(random)" "$(random)" "$LICENSE_KEY" > .env)
	if [ -n "${API_URL:-}" ]; then printf 'API_URL=%s\n' "$API_URL" >> .env; fi
	if [ -n "${CONSOLE_URL:-}" ]; then printf 'CONSOLE_URL=%s\n' "$CONSOLE_URL" >> .env; fi
	echo "Wrote .env. Back it up with your database: without SECRET_KEY the stored provider keys cannot be read."
fi

docker load -i images.tar
image="ollama/ollama:${OLLAMA_VERSION:-latest}"
docker volume create openproxyai-offline-models >/dev/null
docker run --rm -i --network none -v openproxyai-offline-models:/root/.ollama --entrypoint tar "$image" -C /root/.ollama -xf - < models.tar
docker compose -f compose.yml up -d --wait
echo "Console: http://localhost:${CONSOLE_PORT:-5173}  API: http://localhost:${API_PORT:-8000}  Local model: $(cat MODEL)"
