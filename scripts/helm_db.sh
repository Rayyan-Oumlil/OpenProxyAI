# Shared by helm_backup.sh and helm_restore.sh: a short-lived pod in the cluster with the database tools, given the same
# Secret as the gateway. Nothing is installed on your machine and the database never has to be reachable from it.
# KUBECTL picks the cluster and namespace (default "kubectl"), PG_IMAGE must be at least as new as your Postgres.
kubectl=${KUBECTL:-kubectl}
PG_IMAGE=${PG_IMAGE:-pgvector/pgvector:pg16}
pod=openproxyai-db-tool

db_pod_down() { $kubectl delete pod "$pod" --ignore-not-found --now >/dev/null 2>&1 || true; }

db_pod_up() { # <secret>
	db_pod_down
	$kubectl apply -f - >/dev/null <<POD
apiVersion: v1
kind: Pod
metadata:
  name: $pod
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  containers:
    - name: tool
      image: $PG_IMAGE
      command: ["sleep", "7200"]
      envFrom:
        - secretRef:
            name: $1
POD
	$kubectl wait --for=condition=Ready "pod/$pod" --timeout=180s >/dev/null
}

# Runs a shell command in the pod, with $U set to the DATABASE_URL in the form the Postgres tools read.
db() {
	$kubectl exec -i "$pod" -- sh -c 'U=$(printf %s "$DATABASE_URL" | sed "s#^postgresql+asyncpg:#postgresql:#; s#ssl=#sslmode=#"); '"$1"
}

# Every table forces row-level security, so a role without this right would see only part of the data.
db_require_full_access() {
	[ "$(db 'psql "$U" -Atc "select rolsuper or rolbypassrls from pg_roles where rolname = current_user"')" = t ] && return 0
	echo "The database user in DATABASE_URL cannot read past row-level security. Use a superuser or a role with BYPASSRLS." >&2
	return 1
}
