# Standalone deployment, updates, and recovery

This deployment is for the independent reservation add-on only. It does not include or modify HackyHappy, the existing OpenWebUI, Telegram bot, Twilio integration, or their Compose projects. Do not point it at an existing production database or share a volume with another service.

## Production layout

- `api`: one Uvicorn worker, bound to host loopback on port 8000.
- `migrate`: runs Alembic before the API and notification worker start.
- `notification-worker`: delivers queued Telegram messages and periodically redacts expired intake conversation data.
- `hackyhappy-reservation-addon-data`: one persistent volume for the SQLite database and evidence files.
- The API and worker run as UID 10001, with a read-only container root filesystem and only the data volume writable.

SQLite is configured for a single API worker and one notification worker. Do not scale these services horizontally. A reverse proxy must provide HTTPS and forward only to `127.0.0.1:8000`; do not expose port 8000 directly to the Internet. Back up the database and evidence directory together.

## Environment values to review

| Variable | Requirement |
| --- | --- |
| `RESERVATION_ADMIN_TOKEN`, `RESERVATION_ADMIN_ID` | Required for administrator APIs; use a new random token, distinct from every user or HackyHappy token. |
| `RESERVATION_USER_TOKEN_HASHES` | Required to authenticate users; JSON map of reservation subject IDs to SHA-256 token hashes. Keep plaintext user tokens out of `.env`. |
| `RESERVATION_API_TOKEN`, `RESERVATION_API_USER_ID` | Optional legacy single-user compatibility only; do not share across users. |
| `RESERVATION_OPENWEBUI_USER_SUBJECTS` | Required only when registering the OpenWebUI tool; map OpenWebUI user IDs to authenticated reservation subjects. |
| `RESERVATION_DATABASE_URL`, `RESERVATION_EVIDENCE_DIR` | Set by the production Compose services to paths on the persistent data volume. Do not point them at an existing service database. |
| `RESERVATION_EVIDENCE_MAX_BYTES` | Optional upload limit; default is 10 MiB. |
| `RESERVATION_TELEGRAM_ENABLED`, `RESERVATION_TELEGRAM_BOT_TOKEN`, `RESERVATION_TELEGRAM_WEBHOOK_SECRET`, `RESERVATION_TELEGRAM_USER_SUBJECTS`, `RESERVATION_TELEGRAM_ADMIN_CHAT_IDS` | Required only for the separate Telegram bot. When enabled, token, 32-256 URL-safe webhook secret, at least one valid user mapping, and at least one admin chat are required. |
| `RESERVATION_TELEGRAM_CONVERSATION_TTL_SECONDS` | Temporary intake expiry; expired request details are redacted by the worker. |
| `RESERVATION_TWILIO_ENABLED`, `RESERVATION_TWILIO_MOCK_MODE`, `RESERVATION_TWILIO_ACCOUNT_SID`, `RESERVATION_TWILIO_AUTH_TOKEN`, `RESERVATION_TWILIO_FROM_NUMBER`, `RESERVATION_TWILIO_WEBHOOK_PUBLIC_BASE_URL`, `RESERVATION_TWILIO_MAX_CALL_DURATION_SECONDS`, `RESERVATION_TWILIO_APPROVAL_MAX_AGE_SECONDS` | Leave live calling disabled and Mock mode enabled unless a separate live-integration approval is granted. Do not reuse the existing HackyHappy Twilio account configuration. |
| `RESERVATION_RAIL_PROVIDER`, `RESERVATION_RAIL_TIMETABLE_URL`, `RESERVATION_RAIL_SERVICE_KEY`, `RESERVATION_NAVER_CLIENT_ID`, `RESERVATION_NAVER_CLIENT_SECRET`, `RESERVATION_HIRA_SERVICE_KEY` | Optional lookup settings/credentials. They enable only the specific documented search integrations; they do not enable reservation submission. |

## Initial installation

1. Copy only `reservation-addon/` to a new, dedicated deployment directory on a host that has Docker Compose v2. Keep the existing HackyHappy deployment separate.
2. Create the deployment environment file and restrict its permissions:

   ```sh
   cp .env.example .env
   chmod 600 .env
   ```

3. Before starting services, set a unique random `RESERVATION_ADMIN_TOKEN`, at least one per-user token hash in `RESERVATION_USER_TOKEN_HASHES`, and a distinct subject for each user. The example is intentionally not an authenticated deployment until credentials are configured. Never put plaintext user tokens in this file; store only their SHA-256 hashes. Do not reuse administrator credentials from HackyHappy.
4. Configure `RESERVATION_OPENWEBUI_USER_SUBJECTS` only for the separate OpenWebUI user IDs and reservation subjects intended to use this add-on. Configure Telegram independently as described in [`telegram.md`](telegram.md). Twilio remains disabled and in Mock mode by default.
5. Build and start only this standalone Compose project:

   ```sh
   docker compose build
   docker compose up -d
   docker compose ps
   docker compose logs --tail 50 api migrate notification-worker
   ```

   The one-shot `migrate` service applies Alembic migrations before `api` and `notification-worker` start. The API health check verifies process and database availability; it does not verify external integrations.
6. Configure the reverse proxy for HTTPS to `127.0.0.1:8000`. Configure OpenWebUI's separately managed tool URL to the HTTPS API URL. Register `src/reservation_addon/openwebui_tools/reservation_assistant.py` manually and set its per-user User Valves only after reviewing the deployed OpenWebUI version's at-rest secret encryption.
7. Verify that only this project's services are running. Do not run `docker compose down -v`, remove named volumes, or reuse the development integration Compose file.

## Updates and schema migrations

1. Make a consistent backup of the database and evidence before an update (instructions below).
2. Stop only the add-on API and worker, then build the new add-on image:

   ```sh
   docker compose stop api notification-worker
   docker compose build
   ```

3. Apply forward migrations using the new image, then start the services:

   ```sh
   docker compose run --rm migrate
   docker compose up -d api notification-worker
   docker compose ps
   ```

4. Review the migration and API logs for errors. Keep the prior backup until the updated service is confirmed operational. Migrations are forward-only for routine updates; do not downgrade a production database to recover an update.

The current migration head includes `0009_telegram_and_notifications`. This migration adds Telegram intake/update deduplication and a notification outbox; it does not reset or delete reservation records.

## Backup

Use the same Compose project directory and stop writers so SQLite and evidence files form a consistent snapshot:

```sh
mkdir -p backups
docker compose stop api notification-worker
docker run --rm \
  --mount type=volume,source=hackyhappy-reservation-addon-data,target=/data,readonly \
  --mount type=bind,source="$PWD/backups",target=/backup \
  alpine:3.20 \
  sh -c 'tar -czf /backup/reservation-addon-$(date -u +%Y%m%dT%H%M%SZ).tar.gz -C /data .'
docker compose start api notification-worker
```

Keep the archive encrypted and access-controlled. It contains reservation details and evidence files. Do not upload it to a third-party service without authorization.

## Recovery

Do not restore over the existing data volume as a first step.

1. Stop only `api` and `notification-worker`, and preserve the current volume and any available backup.
2. Create a separate empty volume, extract the selected archive into it, and restore ownership to UID 10001:

   ```sh
   docker volume create hackyhappy-reservation-addon-data-restore
   docker run --rm \
     --mount type=volume,source=hackyhappy-reservation-addon-data-restore,target=/data \
     --mount type=bind,source="$PWD/backups",target=/backup,readonly \
     alpine:3.20 \
     sh -c 'tar -xzf /backup/<selected-archive>.tar.gz -C /data && chown -R 10001:10001 /data'
   ```

3. In the dedicated add-on `compose.yaml`, temporarily point the `reservation-data` volume's `name` at `hackyhappy-reservation-addon-data-restore`. Keep the original volume untouched.
4. Start the add-on project, review health and logs, and confirm the restored database/evidence pair. If recovery is unsuccessful, stop the services and switch back to the original volume; do not delete either volume during diagnosis.
5. Retain the old volume and archive until the operator explicitly approves cleanup.

## External integration status

| Integration | Deployment state |
| --- | --- |
| OpenWebUI | Existing add-on tool/API supports manual registration; OpenWebUI itself is not installed or configured by this Compose project. |
| Telegram | Optional separate bot webhook and outbox worker; disabled unless explicitly configured. |
| Twilio | Mock mode and live calling disabled by default; live credentials and approval are required, and no production call was made for this implementation. |
| Provider APIs | Search integrations are credential-gated; live booking, payment, and ticket issuance remain unconnected. |

This directory is a deployment package, not approval to deploy it to a VPS. Review firewall, TLS, backups, authentication, user mappings, and external-service permissions before any real installation.
