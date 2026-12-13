#!/usr/bin/env bash
# Create or update the read-only role of the MCP server (see db/reader.sql).
#
# Runs once inside the PostGIS container when it starts on an empty volume. To add the
# role to an existing database, run:
#   docker compose exec db bash /docker-entrypoint-initdb.d/30_marsad_reader.sh
set -euo pipefail

if [ -z "${MARSAD_READER_PASSWORD:-}" ]; then
    echo "marsad: MARSAD_READER_PASSWORD is empty; set it in .env (see .env.example)" >&2
    exit 1
fi

psql --no-psqlrc --set ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set reader="${MARSAD_READER_USER:-marsad_reader}" \
    --set owner="$POSTGRES_USER" \
    --file /opt/marsad/reader.sql
echo "marsad: read-only role ${MARSAD_READER_USER:-marsad_reader} is ready"
