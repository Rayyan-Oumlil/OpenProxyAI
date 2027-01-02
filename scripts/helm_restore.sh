#!/bin/sh
# Restore a helm_backup.sh folder into an EMPTY database. Create the Secret first, with DATABASE_URL pointing at that
# database and the SECRET_KEY from the backup.  usage: scripts/helm_restore.sh <secret-name> <backup-folder>
set -eu
secret=${1:?usage: scripts/helm_restore.sh <secret-name> <backup-folder>}
in=${2:?usage: scripts/helm_restore.sh <secret-name> <backup-folder>}
. "$(dirname "$0")/helm_db.sh"
[ -s "$in/database.dump" ] && [ -s "$in/secret.env" ] || { echo "$in is not a backup folder." >&2; exit 1; }

trap db_pod_down EXIT
db_pod_up "$secret"

wanted=$(sed -n 's/^SECRET_KEY=//p' "$in/secret.env")
have=$(db 'printf %s "$SECRET_KEY"')
[ "$wanted" = "$have" ] || { echo "SECRET_KEY in Secret $secret differs from the backup's: the stored provider keys would be unreadable." >&2; exit 1; }
db_require_full_access
tables=$(db 'psql "$U" -Atc "select count(*) from pg_tables where schemaname = '\''public'\''"')
[ "$tables" = 0 ] || { echo "The database already has $tables tables. Restore only writes into an empty database." >&2; exit 1; }

# Roles belong to the Postgres server, not to one database, so the dump does not carry them.
db 'psql "$U" -v ON_ERROR_STOP=1 -q' <<'SQL'
DO $$ BEGIN CREATE ROLE app_user; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
GRANT app_user TO CURRENT_USER;
SQL
db 'cat > /tmp/restore.dump && pg_restore --exit-on-error --single-transaction --no-owner -d "$U" /tmp/restore.dump' < "$in/database.dump"
echo "Restored schema revision $(db 'psql "$U" -Atc "select version_num from alembic_version"'). Now install the chart at that version or newer."
