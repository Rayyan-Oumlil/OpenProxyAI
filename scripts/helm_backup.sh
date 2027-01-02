#!/bin/sh
# Back up an install made with the Helm chart: the database, and the Secret without which the stored provider keys
# cannot be read.  usage: scripts/helm_backup.sh <secret-name> <empty-folder>
set -eu
secret=${1:?usage: scripts/helm_backup.sh <secret-name> <empty-folder>}
out=${2:?usage: scripts/helm_backup.sh <secret-name> <empty-folder>}
. "$(dirname "$0")/helm_db.sh"
umask 077
mkdir -p "$out"
[ -z "$(ls -A "$out")" ] || { echo "$out is not empty; a backup never overwrites another." >&2; exit 1; }

$kubectl get secret "$secret" -o go-template='{{range $k, $v := .data}}{{$k}}={{$v | base64decode}}{{"\n"}}{{end}}' > "$out/secret.env"
grep -q '^SECRET_KEY=.' "$out/secret.env" || { echo "Secret $secret has no SECRET_KEY." >&2; exit 1; }

trap db_pod_down EXIT
db_pod_up "$secret"
db_require_full_access
db 'psql "$U" -Atc "select version_num from alembic_version"' > "$out/REVISION"
db 'pg_dump -Fc "$U"' > "$out/database.dump"
# Reading the archive back catches a copy that was cut short.
db 'cat > /tmp/check.dump && pg_restore -f /dev/null /tmp/check.dump' < "$out/database.dump"
echo "Backup written to $out (schema revision $(cat "$out/REVISION"))."
echo "secret.env holds your keys in clear text. Store it apart from the dump, somewhere only operators can read."
