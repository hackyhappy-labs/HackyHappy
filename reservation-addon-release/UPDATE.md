# Update procedure

The update script and its recovery path have not been validated on a VPS. Review release notes and backup contents before using them on a real deployment.

## Stage and apply a release

1. Keep the currently installed release directory intact. Extract the new archive into a new versioned sibling directory, for example:

   ```sh
   mkdir -p "$HOME/hackyhappy-reservation-addon/releases/NEW_VERSION"
   tar -xzf reservation-addon-NEW_VERSION.tar.gz \
     -C "$HOME/hackyhappy-reservation-addon/releases/NEW_VERSION"
   ```

2. From the staged release directory, pass the active release directory to its update script:

   ```sh
   cd "$HOME/hackyhappy-reservation-addon/releases/NEW_VERSION"
   ./update.sh "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
   ```

   Replace the paths with the actual staged and active release locations. The active `.env` is retained; the staged package must not contain a `.env`.

3. The script creates a private pre-update backup containing the SQLite/evidence volume, environment file, and source archive. It stops only the add-on API and notification worker, stages the new source, and switches the active source directory. The old source is preserved inside the backup directory as `previous-install`.

4. Review the API, migration, and worker status and logs using the Compose project path shown in [INSTALL.md](./INSTALL.md). The previous source remains in a sibling `.reservation-addon-previous-*` directory. Keep both it and the backup until the service and your approved checks are satisfactory.

The update does not delete the data volume or automatically downgrade a migration. It may apply forward migrations when starting the new Compose project.

## If update fails

- Before the source switch, the script attempts to start the previous API and worker again.
- After the source switch, it does not attempt an automatic source or database rollback. The services may be left stopped. Preserve the pre-update backup and both source directories, inspect logs, and determine whether a migration ran before taking further action.
- Do not repeatedly run the update, `docker compose down -v`, or remove the data volume.
- The backup contains the prior data snapshot and previous source. Database schema changes may be forward-only; restoring prior data with newer code can trigger migrations again. Consult the release owner before choosing a recovery sequence.

To restore a selected database/evidence backup, use the confirmation-based procedure in [BACKUP-RESTORE.md](./BACKUP-RESTORE.md). `restore.sh` makes another current backup before replacing data and asks separately before replacing `.env`.
