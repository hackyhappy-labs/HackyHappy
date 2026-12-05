# HackyHappy Labs — Integrated AI Platform

**OpenWebUI · Twilio AI Phone Assistant · Telegram Webhook Bridge · Browser Agent · Reservation Addon · WebRTC · AI Security Monitoring**

This README describes `HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip`. Installation commands and component descriptions are based on the actual files and behavior of `install.sh` in that integrated archive.

> **Important:** This is a sequential installation bundle for a new VPS. It is not an in-place upgrade or reset package for an existing HackyHappy production server. Do not install it over a server that already contains production containers, volumes, or data. Prepare a separate new VPS first.

## 1. Package Components

`./install.sh --fresh` installs the following components in order:

1. **HackyHappy core** — OpenWebUI, Twilio Bot, calendar integration, and core services
2. **Browser Agent v6.5.0** — browser automation and web research service
3. **Telegram Webhook Bridge** — receives updates through the existing Telegram Bot
4. **Reservation Addon** — separate Compose project for reservation requests, approvals, status, and history

OpenWebUI Tool registration targets:

| Tool | Tool ID | Registration behavior |
|---|---|---|
| Browser Agent | `ai_browser_agent` | Registration and Valve configuration are attempted during installation |
| Reservation Addon | `hackyhappy_reservation_addon` | Registration and Valve configuration are attempted during installation |

Automatic registration may be skipped or fail because of administrator API access or account-mapping conditions. The installation may continue and print manual instructions. Review the installation output.

## 2. Main Features

- OpenWebUI AI chat and document RAG
- Twilio inbound/outbound calls and SMS
- Personal (`personal`) and Customer (`customer`) operating modes
- Calendar view/create/update/delete and reminder integration
- Telegram Webhook Bridge reusing the existing Bot
- Telegram voice-message support and other Bridge features included in the source
- Browser Agent for website navigation and data extraction
- Reservation Addon for hotel, restaurant, hospital, KTX, and SRT request management
- Self-hosted WebRTC 1:1 video-call components
- AI security-monitoring components for SSH, Nginx, and CrowdSec

Actual availability depends on installation choices, external accounts and API keys, domain/HTTPS configuration, and service health.

## 3. Reservation Scope and Limitations

The Reservation Addon is a common workflow layer for collecting requests, obtaining user confirmation, requiring administrator approval where applicable, and tracking status and history.

- A search result or reservation draft is not a confirmed reservation.
- Administrator approval is not the same as provider confirmation.
- Live room/seat/appointment availability, actual booking or cancellation, payments, and ticket issuance require a supported and configured provider integration.
- Mock or unconnected providers do not make real reservations.
- Do not test real bookings, calls, payments, or ticket issuance during initial installation verification. Use read-only requests and test data.

## 4. Prepare Before Installation

### Server

- A new Ubuntu VPS is recommended.
- A regular Linux user account with `sudo` privileges.
- Permission to install and run Docker and Docker Compose.
- SSH access and a stable network connection.
- A domain and permission to configure its DNS A record.
- An environment suitable for Nginx and HTTPS certificate configuration.
- Sufficient CPU, RAM, and disk for the selected models, voice features, browser workload, and retained data.

`install.sh --check` does not benchmark server resources. Actual requirements depend on enabled features and models.

### External accounts and credentials

Prepare the items relevant to the features you intend to use:

- Twilio Account SID, Auth Token, and phone number — for phone/SMS features
- AI model/provider API key — according to the selected AI mode
- Telegram Bot Token and numeric administrator Telegram ID — for Telegram Bridge
- Public HTTPS domain — required for Telegram Webhook and external service access
- OpenWebUI administrator account/API key — for Tool registration and integration
- API tokens and configuration values required by Browser Agent and Reservation Addon

Never place API keys, Bot Tokens, passwords, or administrator tokens in this README or in GitHub.

## 5. Upload the ZIP from Windows to the VPS

From Windows PowerShell, copy the integrated ZIP to the home directory of your regular VPS user:

```powershell
scp .\HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip username@YOUR_SERVER_IP:~/
```

Replace `username` and `YOUR_SERVER_IP` with your actual VPS SSH username and address.

Connect to the VPS:

```powershell
ssh username@YOUR_SERVER_IP
```

## 6. Extract the Archive and Run the Preflight Check

Run these commands as your **regular user, not with sudo**:

```bash
cd "$HOME" || exit 1

unzip -q HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip

cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

chmod +x install.sh

./install.sh --check
```

Example of a successful static preflight:

```text
[PASS] Required sources, Webhook defaults, and Bash syntax checks
This is a static preflight check. It does not install Docker services or verify Telegram Webhook delivery.
```

If the check fails, do not continue. Verify the ZIP, extraction path, missing files, and reported error first.

To display the Korean installation guide in the terminal:

```bash
./install.sh --guide
```

## 7. Install on a New VPS

**Run the following command only after confirming that this is a new VPS.**

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

./install.sh --fresh
```

- Do not prefix the command with `sudo`. Run as a regular user with sudo privileges.
- The installer asks you to type `YES` to confirm that the server is new and contains no existing data.
- Recheck the server and Docker state before entering `YES`.
- The installer proceeds through the core, Browser Agent, Telegram Bridge, and Reservation Addon.
- Enter the domain, administrator account, phone number, API keys, Bot Token, and administrator ID when requested by the individual installation steps.
- Do not expose credentials in screenshots, public chats, or GitHub.

### Conditions that stop the installer

`install.sh --fresh` stops automatically when:

- It is run as root.
- `$HOME/HackyHappy-OpenWebUI` already exists.
- `$HOME/telegram-openwebui-bridge` already exists.
- Docker is running and existing containers are detected.
- Required source files or syntax checks fail.
- You do not type `YES` at the new-server confirmation prompt.

Do not delete existing paths or containers just to bypass these checks. This package does not automatically reset an existing production server.

## 8. Installation Stages

### 8.1 HackyHappy core

The first stage runs the core installer. It may ask for the service mode, administrator phone number, Twilio information, server domain, OpenWebUI administrator details, AI mode, and optional features.

- Select Personal or Customer mode.
- If you do not intend to use phone features, review the available prompts before entering external-service credentials.
- Provide an API key appropriate for the selected AI mode.
- Store any administrator PIN or generated credentials securely.

### 8.2 Browser Agent

After the core installation, Browser Agent v6.5.0 is installed. The orchestrator runs its `--dry-run` first and then invokes the actual installer.

Check the OpenWebUI Tool registration:

- Tool ID: `ai_browser_agent`
- Valve fields: `BROWSER_AGENT_URL`, `BROWSER_AGENT_API_KEY`

If registration is skipped or fails, follow the manual instructions printed in the installation log. See `components/HackyHappy-Browser-Agent-v6.5.0/README-EN.md` for details.

### 8.3 Telegram Webhook Bridge

The Bridge is configured to reuse the existing Telegram Bot. Do not create a second Bot.

During installation, provide the HTTPS domain, existing Bot Token, numeric administrator Telegram ID, OpenWebUI API key, and other requested values. The installer configures the Nginx `/telegram-webhook` route and Webhook settings.

**Operational caution:** When the Bridge starts or is recreated, `python-telegram-bot` may register the Webhook again using values from `.env`. Enter the correct domain and preserve the intended existing Bot configuration. Do not arbitrarily run `getUpdates` polling, `drop_pending_updates`, or `deleteWebhook`. See `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md` for the detailed analysis.

### 8.4 Reservation Addon

The final stage installs the Reservation Addon as a separate Compose project and connects it to the Telegram Bridge.

Key configuration:

- Addon API address inside Docker: `http://reservation-addon:8000`
- Host-local API binding: `127.0.0.1:8002`
- OpenWebUI Tool ID: `hackyhappy_reservation_addon`
- Tool source: `HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py`

User and administrator tokens are stored in the following files under the home directory. Their permissions must remain restricted.

```text
~/reservation-addon-user-token.txt
~/reservation-addon-admin-token.txt
```

Never upload these files to public channels or GitHub.

When there is only one OpenWebUI account, the installer attempts user mapping using the actual API result. If multiple accounts exist or the lookup is unavailable, it does not guess; mapping is skipped. In that case, verify the actual OpenWebUI email or user ID and rerun configuration:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh \
  --openwebui-user-email 'actual_openwebui_account_email'
```

Or, if you know the actual user ID:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh \
  --openwebui-user-id 'actual_openwebui_user_id'
```

Do not supply an invented or guessed account ID.

## 9. Post-installation Checks

Check each Compose project:

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps

cd "$HOME/telegram-openwebui-bridge" && docker compose ps
```

Reservation Addon:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205/HackyHappy/reservation-addon-release/reservation-addon" || exit 1

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  ps
```

Basic Health checks:

```bash
curl -fsS http://127.0.0.1:3000/health
curl -fsS http://127.0.0.1:8002/health
```

If the ports differ in your actual installation, use the installed Compose configuration as the source of truth. A single Health response does not verify the entire platform.

For errors, inspect logs from the relevant project directory:

```bash
docker compose logs --tail 100
```

## 10. Verify OpenWebUI Tool Registration and Valves

Review the installation output for:

- Browser Agent Tool `ai_browser_agent` registration
- Reservation Addon Tool `hackyhappy_reservation_addon` registration
- Valve configuration save/read-back
- Actual OpenWebUI user ID mapping

In the OpenWebUI administrator UI, open Workspace → Tools and confirm that both tools are present. Open each tool's Valve settings and verify its URL and authentication settings. The registration helper may preserve existing Valve values; do not blindly overwrite existing values.

If automatic registration fails, review:

- `HackyHappy/lib/README.md`
- `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`
- `components/HackyHappy-Browser-Agent-v6.5.0/README-EN.md`

## 11. Telegram Webhook Safety

Reading or changing Telegram Webhook state can affect the production Bot.

- Do not arbitrarily run `setWebhook`, `deleteWebhook`, `getUpdates`, or `drop_pending_updates`.
- Do not run another polling process with the same Bot Token.
- Do not expose Bot Tokens in URLs, shell history, screenshots, or chat.
- Even a read-only Webhook status check accesses the live Bot configuration; confirm the purpose before checking a production Bot.

See `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`.

## 12. Troubleshooting

### Missing files during `install.sh --check`

```bash
pwd
find . -maxdepth 4 -type f | sort | head -250
```

Confirm that the archive was fully extracted and that the command is being run from the package root.

### Existing installation path or Docker containers detected

```bash
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker volume ls
docker network ls
```

Do not blindly delete existing containers, volumes, or networks. They may belong to another service. A separate VPS is safer for a clean installation.

### Browser Agent issue

```bash
cd "$HOME/HackyHappy-OpenWebUI"
docker compose ps browser-agent
docker compose logs --tail 150 browser-agent
```

### Telegram Bridge issue

```bash
cd "$HOME/telegram-openwebui-bridge"
docker compose ps
docker compose logs --tail 150
```

Check the Webhook URL, HTTPS certificate, Nginx `/telegram-webhook` routing, and Bot configuration without printing or sharing secrets.

### Reservation Addon issue

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205/HackyHappy/reservation-addon-release/reservation-addon"

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  ps

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  logs --tail 150 migrate api notification-worker
```

## 13. Security and Data Protection

- Never commit `.env`, Docker Secrets, API keys, Bot Tokens, or administrator/user tokens to GitHub.
- Restrict permissions on token files and backup files.
- Do not expose internal service ports directly to the public Internet. Limit public access to the required HTTPS reverse-proxy routes.
- Do not casually run Docker-wide reset commands, `docker system prune --volumes`, `docker compose down -v`, or volume deletion on a production server.
- `install.sh --fresh` in this package does not perform a Docker-wide reset.

## 14. Verification Scope and Limitations

Development verification for this integrated package included static checks, Bash/Python syntax checks, automatic-registration tests using a fake OpenWebUI server/stubs, and simulated installation tests. Passing those development tests does not prove that the following have succeeded in a real environment:

- Building and starting all Docker services on a fresh VPS
- Receiving an actual Telegram Webhook over the public Internet
- Saving Tool/Valve settings and calling Tools through the real OpenWebUI UI
- Real provider bookings, phone calls, payments, or ticket issuance

Distinguish installer completion from production verification. Check service status, logs, Health endpoints, Webhook delivery, and OpenWebUI Tool calls separately on the target server.

## 15. Important Package Documents

| Document | Purpose |
|---|---|
| `INSTALL-KO.md` | Korean integrated installation guide |
| `INSTALL-EN.md` | English installation guide |
| `INTEGRATION-CHANGELOG-20261205-KO.md` | Integration changes dated 2026-12-05 |
| `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md` | Addon integration configuration |
| `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md` | Telegram Webhook safety analysis |
| `components/HackyHappy-Browser-Agent-v6.5.0/README-EN.md` | Browser Agent details |

---

**Quick installation command summary**

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205"
chmod +x install.sh
./install.sh --check
./install.sh --guide
./install.sh --fresh
```

`--fresh` is for a new VPS only. It is not a command to reset an existing production server.
