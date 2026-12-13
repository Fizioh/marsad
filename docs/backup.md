# Backing up and restoring the database

The database holds the loaded data (bathymetry tiles and maritime zones) in the `marsad`
schema. It can always be rebuilt with the loaders, but that downloads several
gigabytes and takes time; a dump restores the same data in seconds.

## Back up

```bash
db/backup.sh
```

The script writes `backups/marsad-<UTC time>.dump` (PostgreSQL custom format, the
`marsad` schema only, with its grants) and a `.sha256` checksum next to it, then removes
the script's own dumps older than 14 days. It runs `pg_dump` inside the `db` container,
so nothing has to be installed on the host. Settings:

| Variable | Default | Meaning |
| --- | --- | --- |
| `MARSAD_BACKUP_DIR` | `backups` | Where dumps are written |
| `MARSAD_BACKUP_KEEP_DAYS` | `14` | Older dumps are removed; `0` keeps them all |

`backups/` is ignored by git. Copy dumps off the host as well: a backup that only
lives on the server it protects is lost with that server.

### Daily backup on a server

`deploy/systemd/` has a service and a timer that run the script every day at 03:00 UTC:

```bash
sudo cp deploy/systemd/marsad-backup.* /etc/systemd/system/
# edit WorkingDirectory and MARSAD_BACKUP_DIR in marsad-backup.service if needed
sudo systemctl daemon-reload
sudo systemctl enable --now marsad-backup.timer
systemctl list-timers marsad-backup.timer       # next run
journalctl -u marsad-backup.service             # output of the last runs
```

## Restore

```bash
docker compose stop mcp api      # optional: the services keep answering otherwise
db/restore.sh backups/marsad-20261214T030000Z.dump
docker compose start mcp api
```

The script checks the checksum when the `.sha256` file is there, then replaces the
tables of the `marsad` schema with those of the dump in a single transaction: if
anything fails, the database is left as it was. It then reapplies the read-only role's
grants and prints the row count of every table.

To restore on a new server, or after losing the volume: copy the repository, the `.env`
file and the dump, start the database alone (`docker compose up -d --wait db`, which
creates an empty volume), run `db/restore.sh`, then start the other services.

## Tested in CI

The **Live data check** workflow (`.github/workflows/live-data.yml`, job
`load-and-query`) runs the whole procedure on real data every week: it loads the
Marine Regions zones and the GEBCO grid of the demonstration area, backs up, deletes the
volume (`docker compose down -v`), starts an empty database, restores, and fails unless
the row counts, a few depth and zone lookups and the read-only account's access are the
same as before. The dump size and the backup and restore times are in the run summary.
