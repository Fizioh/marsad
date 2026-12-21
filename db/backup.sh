#!/usr/bin/env bash
# Back up the marsad schema of the Compose database to a dated custom-format dump.
#
#   db/backup.sh                 # writes backups/marsad-<UTC time>.dump and its .sha256
#
# Run from the repository root (or the deployment directory) on the Docker host, by hand
# or from deploy/systemd/marsad-backup.timer. Settings, all optional:
#   MARSAD_BACKUP_DIR        where dumps go (default: ./backups)
#   MARSAD_BACKUP_KEEP_DAYS  dumps older than this are removed (default: 14; 0 keeps all)
#
# Restore with db/restore.sh (see docs/backup.md).
set -euo pipefail

dir="${MARSAD_BACKUP_DIR:-backups}"
keep_days="${MARSAD_BACKUP_KEEP_DAYS:-14}"
mkdir -p "$dir"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$dir/marsad-$stamp.dump"
partial="$target.partial"

start=$(date +%s)
# pg_dump runs inside the container, as the owner, with the container's own settings.
docker compose exec -T db sh -c \
    'pg_dump --format=custom --schema=marsad --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"' \
    > "$partial"
if [ ! -s "$partial" ]; then
    rm -f "$partial"
    echo "marsad: the dump is empty, nothing written" >&2
    exit 1
fi
mv "$partial" "$target"
(cd "$dir" && sha256sum "$(basename "$target")" > "$(basename "$target").sha256")
echo "marsad: wrote $target ($(du -h "$target" | cut -f1)) in $(( $(date +%s) - start )) s"

if [ "$keep_days" -gt 0 ]; then
    # Only this script's own files: marsad-<time>.dump and their checksums.
    find "$dir" -maxdepth 1 -type f \( -name 'marsad-*.dump' -o -name 'marsad-*.dump.sha256' \) \
        -mtime +"$keep_days" -print -delete
fi
