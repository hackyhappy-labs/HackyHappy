# HackyHappy Reservation Add-on VPS Installation Guide

Version: 0.1.0

This guide explains how to obtain the `reservation-addon-release`
directory from GitHub and install the reservation add-on as a separate
service on an Ubuntu VPS.

> **Important:** This procedure is for the reservation add-on only. Do not
> remove or modify existing HackyHappy/OpenWebUI/Twilio/Telegram containers,
> networks, volumes, or databases. Review `install.sh`, `lib/common.sh`, and
> `reservation-addon/compose.yaml` before installation. Never disclose or
> commit `.env`. Do not place real calls, make real reservations, process
> payments, or issue tickets without separate authorization and integration
> validation. This guide does not certify VPS installation or runtime testing.

## 1. Prerequisites

You need:

-   An Ubuntu VPS and SSH access
-   Git
-   Docker Engine and the Docker Compose plugin
-   Add-on configuration values, including the administrator token and
    authentication settings
-   The `reservation-addon/reservation-addon-release/` directory
    published in your GitHub repository

Update package metadata and install basic tools:

``` bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y git curl wget ca-certificates openssl
```

If Docker is not installed, install Docker Engine and the Compose plugin
using Docker's official Ubuntu instructions. If the VPS already runs
production Docker services, do not reinstall or reset Docker.

Check the installed tools:

``` bash
docker --version
docker compose version
git --version
```

## 2. Get the project from GitHub

The following example assumes the repository is public and the files are
available on its default branch. Adjust the repository URL or branch if
necessary.

``` bash
cd "$HOME"
git clone https://github.com/hackyhappy-labs/HackyHappy.git
cd HackyHappy/reservation-addon/reservation-addon-release
```

If you have already cloned the repository, do not clone it again. Change
to its `reservation-addon/reservation-addon-release` directory.

Inspect the directory:

``` bash
pwd
ls -la
find . -maxdepth 3 -type f | sort
```

At minimum, confirm that these items exist:

-   `install.sh`
-   `lib/common.sh`
-   `.env.example`
-   `reservation-addon/`
-   `reservation-addon/Dockerfile`
-   `reservation-addon/compose.yaml`

## 3. Verify package integrity

If `SHA256SUMS` contains checksums for files in the current directory,
run:

``` bash
sha256sum -c SHA256SUMS
```

If any entry reports `FAILED` or a required file is missing, stop and
obtain a correct release package. If the checksum file refers to files
in another directory, run the check from the directory containing those
files.

## 4. Create the environment file

Copy the release-level example environment file into the add-on
application directory:

``` bash
cp reservation-addon/.env.example reservation-addon/.env
chmod 600 reservation-addon/.env
```

If `reservation-addon/.env` already exists, do not overwrite it. Back it
up and merge only the required changes manually.

Edit the file:

``` bash
nano reservation-addon/.env
```

Set the required administrator token and user-authentication values. Use
the variable names and formats documented in
`reservation-addon/.env.example` and
`reservation-addon/docs/deployment.md`. Do not store plaintext user tokens
in `.env`; configure only their SHA-256 hashes in
`RESERVATION_USER_TOKEN_HASHES`. Keep `RESERVATION_ADMIN_TOKEN`, user
tokens, and the Telegram Bridge token separate; never reuse them.

After saving, confirm its permissions:

``` bash
chmod 600 reservation-addon/.env
ls -l reservation-addon/.env
```

The file contains secrets. Do not print its contents in terminal
transcripts or public logs.

## 5. Review and run the installer

Make the installer executable:

``` bash
chmod +x install.sh
```

Review the scripts and Compose configuration before execution:

``` bash
less install.sh
less lib/common.sh
less reservation-addon/compose.yaml
```

In particular, verify that:

-   The Compose project, container, network, and volume names do not
    conflict with existing HackyHappy services.
-   No command removes or modifies existing containers, networks, or
    volumes.
-   There are no destructive commands such as `docker compose down -v`,
    global prune operations, or deletion of an existing production
    database.
-   Published ports do not conflict with existing services.
-   Database data is stored in a persistent volume.

Run the installer only after the review is complete and the `.env` file
is configured:

``` bash
./install.sh
```

If the installer reports an error, do not repeatedly rerun it or stop
existing production services. Redact tokens, passwords, API keys, and
other secrets from the error output before investigating.

## 6. Check the installation

The installer uses Compose project `hackyhappy-reservation-addon` and
services `migrate`, `api`, and `notification-worker`. The API is published
from host `127.0.0.1:8000` to container port `8000`. Do not expose port
8000 directly to the public Internet; configure HTTPS reverse proxy
separately.

``` bash
docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" ps
docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" \
  logs --tail=100 api migrate notification-worker
```

The dedicated Compose network is `hackyhappy-reservation-addon-net`. It is
not automatically shared with the existing HackyHappy/OpenWebUI networks
and does not automatically connect the OpenWebUI container. OpenWebUI must
use an HTTPS reverse-proxy address reachable from its runtime. Direct
container-network attachment requires separate review and approval.

Check that:

-   The reservation add-on containers are running.
-   There are no repeated restarts or obvious error logs.
-   The database persistent volume is attached.
-   Existing HackyHappy services remain operational.

Live API and integration behavior must be verified separately on the
VPS. Mock responses and unconnected providers must not be represented as
live reservation integrations.

## 7. Updates and backups

Create a backup before updating. First inspect the scripts' documented
usage:

``` bash
./backup.sh --help
./update.sh --help
```

If these scripts do not support `--help`, do not execute them with that
option; read their contents instead:

``` bash
less backup.sh
less update.sh
```

Follow only the options and procedure documented by the actual scripts.
Before updating, confirm that the `.env` file and database are backed
up, and review the recovery procedure for migration failures.

## 8. Uninstallation

Before uninstalling, inspect the script:

``` bash
less uninstall.sh
```

Confirm that it targets only add-on-specific containers and networks and
preserves the database, volumes, and backups by default. Do not run it
if it would remove existing HackyHappy resources or data.

## 9. Integration notes

-   **OpenWebUI:** Tool registration and user mapping may require a
    separate administrator configuration step.
-   **Telegram:** The add-on is designed to reuse the existing HackyHappy
    main bot through a Bridge contract. Do not create another bot, register
    an add-on webhook, call `setWebhook`, run a competing `getUpdates`
    poller, or call Telegram's API directly. The existing Bridge must
    forward private reservation messages and callbacks to
    `POST /api/v1/integrations/telegram/updates`. Its dedicated Bearer
    credential (`RESERVATION_TELEGRAM_BRIDGE_TOKEN`) is separate from
    reservation user authentication (`RESERVATION_USER_TOKEN_HASHES`) and
    administrator authentication (`RESERVATION_ADMIN_TOKEN`).
-   **Telegram outbox:** The Bridge claims deliveries using
    `POST /api/v1/integrations/telegram/outbox/claim`, sends them through
    the existing bot, then calls `/ack` on success or `/fail` with an
    allowlisted error code. Preserve the claim attempt and 90-second lease.
    The main Bridge relay and live verification are a separate integration
    task and are not complete.
-   **Telegram installation limitation:** The Add-on settings are
    `RESERVATION_TELEGRAM_ENABLED`,
    `RESERVATION_TELEGRAM_BRIDGE_TOKEN`,
    `RESERVATION_TELEGRAM_USER_SUBJECTS`, and
    `RESERVATION_TELEGRAM_ADMIN_CHAT_IDS`. However, the current release
    installer validator still checks the former separate-bot/webhook
    configuration when Telegram is enabled. Do not work around this by
    adding the obsolete values; leave Telegram disabled during installation
    until the validator is updated and the Bridge is validated.
-   **Twilio:** Live calling requires account credentials and explicit
    configuration/authorization. A disabled or Mock configuration is not
    a live calling integration.
-   **Providers:** KTX/SRT, hotel, restaurant, or hospital search
    results do not guarantee live seat, room, appointment-slot, or
    reservation availability. An unconnected provider is not a live
    booking integration.

## 10. Troubleshooting

1.  Stop further installation or update attempts.
2.  Do not stop or remove existing HackyHappy containers.
3.  Redact secrets from error messages.
4.  Collect `docker compose ps` and the relevant service's recent logs.
5.  Review `INSTALL.md`, `VPS-INSTALL-EN.md`, `VPS-INSTALL-KO.md`,
    `BACKUP-RESTORE.md`, and `reservation-addon/docs/telegram.md`.

This guide describes an installation procedure. It does not certify that
installation or runtime validation has been completed on a production
VPS.
