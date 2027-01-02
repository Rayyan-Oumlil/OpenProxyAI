#!/bin/sh
# Proves install, backup, upgrade, rollback behaviour and restore on the Helm chart, in a throwaway Kubernetes (k3s)
# inside one Docker container. Needs only Docker and git.  usage: scripts/helm_test.sh [old-git-ref]
set -eu
# pwd -W gives Git Bash on Windows a path Docker understands; elsewhere it falls back to pwd.
root=$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })
old_ref=${1:-$(git -C "$root" log -1 --format=%H --diff-filter=A -- 'backend/alembic/versions/1a2b3c4d5e6f_*.py')^}
work=$(mktemp -d)
node=opx-helm-test
export MSYS2_ARG_CONV_EXCL="*"
diagnose() {
	echo "--- failed: state of the cluster"
	docker exec "$node" kubectl get pods -o wide || true
	docker exec "$node" kubectl describe pods -l app.kubernetes.io/instance=opx | tail -60 || true
	for pod in $(docker exec "$node" kubectl get pods -l app.kubernetes.io/instance=opx -o name); do
		for container in migrate openproxy; do
			echo "--- $pod $container"
			docker exec "$node" kubectl logs "$pod" -c "$container" --tail=40 || true
		done
	done
}
cleanup() {
	rc=$?
	[ "$rc" = 0 ] || diagnose 2>&1
	docker rm -f -v "$node" >/dev/null 2>&1 || true; rm -rf "$work"
}
trap cleanup EXIT

echo "--- images: old ($old_ref) and new (this checkout)"
git -C "$root" archive "$old_ref" backend | tar -x -C "$work"
docker build -q --provenance=false --build-arg INSTALL_ML=false -t openproxyai/backend:helm-old "$work/backend"
docker build -q --provenance=false --build-arg INSTALL_ML=false -t openproxyai/backend:helm-new "$root/backend"

echo "--- cluster"
docker rm -f -v "$node" >/dev/null 2>&1 || true
docker run -d --privileged --name "$node" rancher/k3s:v1.31.4-k3s1 server --disable traefik --disable metrics-server >/dev/null
kube() { docker exec -i "$node" kubectl "$@"; }
for i in $(seq 60); do kube get nodes 2>/dev/null | grep -q " Ready" && break; sleep 2; done
for i in $(seq 60); do kube get serviceaccount default >/dev/null 2>&1 && break; sleep 2; done
# Only the images built here are loaded; the cluster pulls Postgres and Redis itself. Importing multi-platform images
# saved from Docker fails on a missing digest.
docker save openproxyai/backend:helm-old openproxyai/backend:helm-new | docker exec -i "$node" ctr images import - >/dev/null
docker exec "$node" cat /etc/rancher/k3s/k3s.yaml > "$work/kubeconfig"
cp -r "$root/deploy/helm/openproxy" "$work/chart"
# The files are copied in rather than mounted, so this also works where Docker cannot see the temporary folder.
helm() {
	docker rm -f "$node-helm" >/dev/null 2>&1 || true
	docker create --name "$node-helm" --network "container:$node" -e KUBECONFIG=/tmp/kubeconfig alpine/helm:3.16.4 "$@" >/dev/null
	docker cp "$work/kubeconfig" "$node-helm:/tmp/kubeconfig"
	docker cp "$work/chart" "$node-helm:/tmp/chart"
	rc=0; docker start -a "$node-helm" || rc=$?
	docker rm -f "$node-helm" >/dev/null
	return $rc
}
release() { # <image tag>
	helm upgrade --install opx /tmp/chart --wait --timeout 8m --set "image.tag=$1" --set image.repository=openproxyai/backend \
		--set image.pullPolicy=Never --set existingSecret=opx-secrets --set autoscaling.enabled=false --set replicaCount=2 \
		--set-string env.ALLOW_INTERNAL_PROVIDER_ENDPOINTS=true --set resources.requests.cpu=100m --set resources.requests.memory=256Mi
}
secret() { # <database name>
	kube delete secret opx-secrets --ignore-not-found >/dev/null
	kube create secret generic opx-secrets --from-literal=SECRET_KEY="$secret_key" --from-literal=REDIS_URL=redis://redis:6379/0 \
		--from-literal=DATABASE_URL="postgresql+asyncpg://openproxyai@postgres:5432/$1" >/dev/null
}
check() { kube exec -i deploy/opx-openproxy -c openproxy -- python - --api http://opx-openproxy:8000 "$@" < "$root/scripts/offline_check.py"; }
revision() { kube exec -i postgres -- psql -U openproxyai -d "$1" -Atc "select version_num from alembic_version"; }
restarts() { kube get pods -l app.kubernetes.io/instance=opx -o 'jsonpath={range .items[*]}{.status.initContainerStatuses[0].restartCount}{" "}{end}'; }

kube apply -f - < "$root/deploy/helm/test/fixtures.yaml" >/dev/null
kube wait --for=condition=Ready pod/postgres pod/redis pod/fake-llm --timeout=5m >/dev/null
secret_key=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 48)
secret openproxyai

echo "--- install the old version"
release helm-old
old_revision=$(revision openproxyai)
out=$(check --model gpt-4o-mini --api-base http://fake-llm:9090/v1) || { echo "$out"; exit 1; }
state=$(printf '%s\n' "$out" | tail -1)
echo "ok: installed at $old_revision, migration restarts: $(restarts)"

echo "--- back up"
KUBECTL="docker exec -i $node kubectl" sh "$root/scripts/helm_backup.sh" opx-secrets "$work/backup"

echo "--- upgrade"
release helm-new
new_revision=$(revision openproxyai)
[ "$new_revision" != "$old_revision" ] || { echo "FAIL: the upgrade ran no migration, choose an older ref"; exit 1; }
check --state "$state"
echo "ok: upgraded $old_revision -> $new_revision, migration restarts: $(restarts)"

echo "--- rolling the chart back without the database"
if helm rollback opx 1 --wait --timeout 90s; then echo "note: helm rollback succeeded"; else echo "note: helm rollback alone does not work after a migration (restore instead)"; fi

echo "--- restore into an empty database"
helm uninstall opx --wait
kube exec -i postgres -- psql -U openproxyai -d postgres -qc "create database restored"
kube exec -i redis -- redis-cli flushall >/dev/null
secret restored
KUBECTL="docker exec -i $node kubectl" sh "$root/scripts/helm_restore.sh" opx-secrets "$work/backup"
[ "$(revision restored)" = "$old_revision" ] || { echo "FAIL: wrong revision after restore"; exit 1; }
if KUBECTL="docker exec -i $node kubectl" sh "$root/scripts/helm_restore.sh" opx-secrets "$work/backup" 2>/dev/null; then echo "FAIL: restore wrote into a database that was not empty"; exit 1; fi
release helm-old
check --state "$state"
echo "ok: restored at $old_revision; now upgrading the restored copy"
release helm-new
check --state "$state"
echo "ok: install, backup, upgrade and restore verified"
