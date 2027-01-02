#!/bin/sh
# Run on a machine with internet. Puts the images, the local model and the install files into one folder to carry to the
# disconnected machine.  usage: scripts/offline_bundle.sh <folder> [model]
set -eu
out=${1:?usage: scripts/offline_bundle.sh <folder> [model]}
model=${2:-smollm:135m}
root=$(cd "$(dirname "$0")/.." && pwd)
ollama="ollama/ollama:${OLLAMA_VERSION:-latest}"
mkdir -p "$out"

docker build --build-arg INSTALL_ML=false -t openproxyai/backend:offline "$root/backend"
# The browser calls the gateway on this address; it is part of the console build.
docker build --build-arg VITE_API_BASE_URL="${API_URL:-http://localhost:8000}" -t openproxyai/console:offline "$root/admin-console"
for image in pgvector/pgvector:pg16 redis:7-alpine nginx:1.27-alpine "$ollama"; do docker pull "$image"; done

docker volume create openproxyai-offline-models >/dev/null
docker rm -f opx-bundle-model >/dev/null 2>&1 || true
docker run -d --name opx-bundle-model -v openproxyai-offline-models:/root/.ollama "$ollama" >/dev/null
trap 'docker rm -f opx-bundle-model >/dev/null 2>&1 || true' EXIT
for i in $(seq 30); do docker exec opx-bundle-model ollama list >/dev/null 2>&1 && break; sleep 1; done
docker exec opx-bundle-model ollama pull "$model"
docker exec opx-bundle-model tar -C /root/.ollama -cf - models > "$out/models.tar"

docker save -o "$out/images.tar" openproxyai/backend:offline openproxyai/console:offline pgvector/pgvector:pg16 redis:7-alpine nginx:1.27-alpine "$ollama"
cp "$root/deploy/offline/compose.yml" "$root/deploy/offline/edge.conf" "$root/scripts/offline_install.sh" "$out/"
printf '%s\n' "$model" > "$out/MODEL"
echo "Bundle ready in $out. Copy the whole folder, then run: sh offline_install.sh"
