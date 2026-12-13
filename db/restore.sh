#!/usr/bin/env bash
# Restore a dump written by db/backup.sh into the Compose database.
#
#   db/restore.sh backups/marsad-20261214T030000Z.dump
#
# Replaces the tables of the marsad schema with those of the dump (in one transaction:
# on error, nothing changes), then reapplies the read-only role's grants and prints the
# row count of every table. Works on an existing database and on a fresh, empty volume.
# Stop the mcp and api services first if they must not see the swap. See docs/backup.md.
set -euo pipefail

dump="${1:?usage: db/restore.sh <dump file>}"
if [ -f "$dump.sha256" ]; then
    (cd "$(dirname "$dump")" && sha256sum --check --quiet "$(basename "$dump").sha256")
fi

start=$(date +%s)
docker compose exec -T db sh -c \
    'pg_restore --clean --if-exists --no-owner --role="$POSTGRES_USER" --single-transaction \
        --exit-on-error --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"' < "$dump"
docker compose exec -T db bash /docker-entrypoint-initdb.d/30_marsad_reader.sh
echo "marsad: restored $dump in $(( $(date +%s) - start )) s"

# Row count of every table of the schema, in one query.
docker compose exec -T db sh -c 'psql --no-psqlrc -v ON_ERROR_STOP=1 --tuples-only \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"' <<'SQL'
select format('marsad.%s: %s rows', table_name,
       (xpath('/row/c/text()', query_to_xml(
           format('select count(*) as c from marsad.%I', table_name), false, true, '')))[1])
from information_schema.tables
where table_schema = 'marsad'
order by table_name;
SQL
