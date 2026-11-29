# Standalone VPS installation

This package installs only the independent reservation add-on. It does not install or modify HackyHappy, OpenWebUI, Telegram services, existing Twilio services, or another Compose project. The scripts have not been validated by installing them on a VPS.

## Requirements

- Ubuntu 20.04, 22.04, 24.04, or 26.04 LTS.
- Docker Engine, Docker Compose v2 plugin, and Python 3 already installed.
- The installing account can use Docker without changing another service's permissions or configuration.
- A dedicated deployment directory and sufficient disk space for the image, SQLite data, evidence, and backups.
- An HTTPS reverse proxy configured separately. The API is published only on `127.0.0.1:8000`.

The installer checks these prerequisites; it does not install Docker, configure a firewall, create TLS certificates, or edit the host's proxy.

## Prepare authentication settings

Extract this release into its own directory. Keep releases side by side so an update package can be staged without overwriting the active source:

```sh
mkdir -p "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
tar -xzf reservation-addon-v0.1.0.tar.gz \
  -C "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
cd "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
```

Create the application environment file and restrict its permissions:

```sh
cp .env.example reservation-addon/.env
chmod 600 reservation-addon/.env
```

Edit `reservation-addon/.env` before installation. Generate a unique administrator token on the VPS (keep the output private) and set it as `RESERVATION_ADMIN_TOKEN`:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Set `RESERVATION_ADMIN_ID` to a unique subject. Configure `RESERVATION_USER_TOKEN_HASHES` with a JSON mapping from each user subject to the SHA-256 hash of that user's API token. The user's plaintext token must be generated and delivered separately; do not put it in `.env`. To calculate a hash without echoing the token:

```sh
python3 -c 'import getpass,hashlib; print(hashlib.sha256(getpass.getpass("User token: ").encode()).hexdigest())'
```

Example shape only (replace both placeholders; they are not valid credentials):

```dotenv
RESERVATION_ADMIN_ID=reservation-admin
RESERVATION_ADMIN_TOKEN=replace-with-a-unique-random-token
RESERVATION_USER_TOKEN_HASHES={"user-subject":"replace-with-64-hex-character-sha256"}
```

The installer rejects a missing/short administrator token, a missing user authentication method, malformed user hash mappings, and Telegram mappings that do not point to configured user subjects. Do not reuse tokens or subjects from HackyHappy or another deployment.

Leave Telegram disabled unless its bot token, HTTPS webhook secret, user-subject mapping, and admin chat IDs are ready. Keep Twilio disabled and in Mock mode unless live calls have separately been approved and configured. The installer does not make calls, reservations, payments, or ticket purchases.

## Start the independent Compose project

Run as the account that owns the deployment and can use Docker:

```sh
./install.sh
```

The script checks its prerequisites and dedicated network/volume ownership, then builds and starts this package's `migrate`, `api`, and `notification-worker` services. It does not run `docker compose down`, remove volumes, or change another Compose project.

Review the service state and logs:

```sh
docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" ps

docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" \
  logs --tail 50 api migrate notification-worker
```

The migration service applies the package's Alembic migrations. The API's health check indicates process/database health only; it does not prove that external providers, Telegram, Twilio, or OpenWebUI are configured correctly.

## HTTPS and client connections

Configure a separately managed HTTPS reverse proxy to forward to `http://127.0.0.1:8000`. Do not publish port 8000 directly to the public Internet. Register the OpenWebUI tool against the HTTPS URL using the add-on documentation and a restricted subject mapping. OpenWebUI itself is not installed or configured by this package.

For Telegram, configure an HTTPS webhook endpoint and the matching environment settings before enabling its worker. For Twilio, use only a separately authorized account and validated webhook URL; live phone calls are disabled by default. See [VPS-DEPLOYMENT.md](./VPS-DEPLOYMENT.md) for integration status and the full settings list.

## Files and data

- Application source and configuration: this release directory.
- Persistent SQLite database and evidence: Docker volume `hackyhappy-reservation-addon-data`.
- Dedicated Compose network: `hackyhappy-reservation-addon-net`.
- Backups: `$HOME/reservation-addon-backups` by default; archives contain sensitive reservation data and a copy of `.env`.

Never run `docker compose down -v` for routine maintenance. Keep backups private, and follow [BACKUP-RESTORE.md](./BACKUP-RESTORE.md) before restoring or removing data.
