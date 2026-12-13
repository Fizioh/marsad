#!/usr/bin/env bash
# Restore the demonstration data baked into the marsad-db image (see db/demo.Dockerfile).
#
# Runs once, when the container starts on an empty volume, after the schema script
# (20_marsad.sql) and before the read-only role script (30_marsad_reader.sh), so the role
# gets its grants on the restored tables.
set -euo pipefail

dump=/opt/marsad/demo-data.dump
if [ ! -s "$dump" ]; then
    echo "marsad: no demonstration data in this image" >&2
    exit 0
fi
pg_restore --no-owner --role="$POSTGRES_USER" --exit-on-error \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" "$dump"
echo "marsad: demonstration data restored"
