# Backup and restore

Backups contain reservation records, evidence files, source, and a plaintext copy of `.env`. Treat them as sensitive. The scripts store backups under `$HOME/reservation-addon-backups` by default with restrictive directory/file permissions. Keep a second encrypted copy only in a location approved for this data.

## Create a backup

From the installed release directory:

```sh
./backup.sh
```

Optionally choose another private destination:

```sh
./backup.sh "$PWD" "$HOME/private-reservation-backups"
```

The script verifies the dedicated project resources, stops only the API and notification worker for a consistent SQLite/evidence snapshot, and restarts them afterward. A successful backup directory contains:

- `data.tar.gz`: the contents of the add-on's persistent data volume, including SQLite and evidence.
- `.env`: the current environment settings.
- `source.tar.gz`: the add-on source without `.env`, local development integration files, caches, or virtual environments.
- `BACKUP-METADATA.txt`: timestamp and resource names.

Do not upload or email these archives without authorization. The `.env` file contains administrator credentials and may contain integration secrets.

## Restore a backup

Run the restore script from a release directory, passing the backup directory and the active installation root:

```sh
./restore.sh "$HOME/reservation-addon-backups/reservation-addon-backup-TIMESTAMP" \
  "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
```

The script validates archive paths and content before modifying data. It requires the operator to type `RESTORE`, creates a fresh backup of the current data, and then replaces the dedicated add-on data volume. It asks separately whether to replace the current `.env`; the default is to keep the current settings.

If restore or the migration step fails, the script leaves the services stopped and reports the pre-restore backup path. Preserve both backups and investigate before restarting the application. Do not remove either volume while diagnosing.

## Retention and deletion

Keep multiple dated backups and at least one encrypted copy outside the VPS, subject to your organization's retention policy. The backup script does not delete old backups. Remove expired backups only after confirming the exact path and retention approval; never use broad wildcard deletion.

The uninstall script retains the data volume and backups by default. Removing the data volume requires the separate exact `DELETE-DATA` confirmation described in [VPS-DEPLOYMENT.md](./VPS-DEPLOYMENT.md).
