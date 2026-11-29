# VPS deployment and external settings

This is a deployment package, not an authorization to deploy. No VPS installation, production connection, or live external transaction was performed while preparing it. The installer and lifecycle scripts have not been run or independently validated.

## Upload from Windows

In PowerShell, from the directory containing the archive:

```powershell
Get-FileHash .\reservation-addon-v0.1.0.tar.gz -Algorithm SHA256
scp .\reservation-addon-v0.1.0.tar.gz .\SHA256SUMS USER@VPS_IP:/home/USER/
```

Replace `USER` and `VPS_IP` with the VPS account and address. On the VPS, verify the uploaded archive before extraction:

```sh
cd "$HOME"
sha256sum -c SHA256SUMS
```

## VPS installation

After confirming Docker Engine, Compose v2, and Python 3 are installed and usable by the deployment account:

```sh
mkdir -p "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
tar -xzf "$HOME/reservation-addon-v0.1.0.tar.gz" \
  -C "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
cd "$HOME/hackyhappy-reservation-addon/releases/0.1.0"
cp .env.example reservation-addon/.env
chmod 600 reservation-addon/.env
```

Edit `reservation-addon/.env`, configure a distinct administrator token and at least one user authentication method, then install:

```sh
nano reservation-addon/.env
./install.sh
```

Review the Compose service state and logs before enabling any integration. The installer will build the image and run the migration service; it does not configure the host's Docker installation or reverse proxy.

## Host and network boundaries

- Compose project: `hackyhappy-reservation-addon`.
- Dedicated data volume: `hackyhappy-reservation-addon-data`.
- Dedicated network: `hackyhappy-reservation-addon-net`.
- API bind: `127.0.0.1:8000`; place a separately managed HTTPS reverse proxy in front of it.
- Do not expose port 8000 directly to the Internet, reuse another service's database/volume/network, or run `docker compose down -v`.
- Back up database and evidence together. The default backup path is `$HOME/reservation-addon-backups`.
- The package's `uninstall.sh` removes only this Compose project's containers/network and keeps source, `.env`, data, and backups by default. Data-volume removal requires an additional exact confirmation.

The scripts check the ownership labels of the named Docker network and volume and refuse to proceed if either name belongs to a different Compose project. Do not change project, volume, or network names without reviewing the impact.

## Environment variable inventory

Use `.env.example` as the complete version-matched template. Never store plaintext user tokens in it.

| Purpose | Variables |
| --- | --- |
| Authentication | `RESERVATION_ADMIN_TOKEN`, `RESERVATION_ADMIN_ID`, `RESERVATION_USER_TOKEN_HASHES`, optional legacy `RESERVATION_API_TOKEN`, `RESERVATION_API_USER_ID` |
| OpenWebUI mapping | `RESERVATION_OPENWEBUI_USER_SUBJECTS` |
| Data paths (Compose-controlled) | `RESERVATION_DATABASE_URL`, `RESERVATION_EVIDENCE_DIR`, `RESERVATION_EVIDENCE_MAX_BYTES` |
| Rail search | `RESERVATION_RAIL_PROVIDER`, `RESERVATION_RAIL_TIMETABLE_URL`, `RESERVATION_RAIL_SERVICE_KEY` |
| Directory search | `RESERVATION_NAVER_CLIENT_ID`, `RESERVATION_NAVER_CLIENT_SECRET`, `RESERVATION_HIRA_SERVICE_KEY` |
| Telegram (optional; disabled by default) | `RESERVATION_TELEGRAM_ENABLED`, `RESERVATION_TELEGRAM_BOT_TOKEN`, `RESERVATION_TELEGRAM_WEBHOOK_SECRET`, `RESERVATION_TELEGRAM_USER_SUBJECTS`, `RESERVATION_TELEGRAM_ADMIN_CHAT_IDS`, `RESERVATION_TELEGRAM_CONVERSATION_TTL_SECONDS` |
| Twilio (disabled/Mock by default) | `RESERVATION_TWILIO_ENABLED`, `RESERVATION_TWILIO_MOCK_MODE`, `RESERVATION_TWILIO_ACCOUNT_SID`, `RESERVATION_TWILIO_AUTH_TOKEN`, `RESERVATION_TWILIO_FROM_NUMBER`, `RESERVATION_TWILIO_WEBHOOK_PUBLIC_BASE_URL`, `RESERVATION_TWILIO_MAX_CALL_DURATION_SECONDS`, `RESERVATION_TWILIO_APPROVAL_MAX_AGE_SECONDS` |

Use unique random credentials, limit administrator access, and keep `.env` mode `0600`. Configure Telegram only with an HTTPS webhook, a valid 32-256 character URL-safe webhook secret, explicit user-subject mappings, and administrator chat IDs.

## Integration status and boundaries

| Integration | Status in this package |
| --- | --- |
| OpenWebUI | Add-on API/tool source is included. OpenWebUI installation, tool registration, TLS, and user mapping are manual and external to this package. |
| Telegram | Optional bot/webhook and notification worker are included; disabled unless explicitly configured. Confirm webhook reachability and permissions separately. |
| Twilio | Mock mode is the default. Live call capability must be configured and separately authorized; this package has not been validated against a live Twilio account and must not be treated as proof of live calling readiness. |
| KTX/Korail and SRT | The package supports provider/search abstractions; authorized live timetable or booking contracts and production access are not established by packaging. |
| Hotels/restaurants/hospitals | Directory/search mechanisms are credential-gated where configured. Live booking submission, payment, and ticket issuance are not connected by this package. |

Installing the software does not approve outbound calls, reservations, payments, or ticket purchases. Keep live integrations disabled until permissions, privacy, terms, credentials, webhook validation, and operational procedures are independently reviewed.

## Operations and removal

- Use [UPDATE.md](./UPDATE.md) for versioned updates and preserve the pre-update backup.
- Use [BACKUP-RESTORE.md](./BACKUP-RESTORE.md) for data snapshots and confirmation-based recovery.
- To remove only this add-on's Compose resources, run `./uninstall.sh "$HOME/hackyhappy-reservation-addon/releases/0.1.0"` and follow its prompts. Source/configuration, data, and backups are retained by default.
- Do not deploy directly to a production VPS until the scripts, authentication configuration, HTTPS proxy, backup restoration, migrations, and external-service permissions have been reviewed in an isolated environment.
