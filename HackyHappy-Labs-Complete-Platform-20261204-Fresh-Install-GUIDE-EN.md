# HackyHappy Labs Complete Platform
## Fresh Installation Guide for a New VPS

- **Target package:** `HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip`
- **Guide date:** December 5, 2026
- **Installation method:** Run the integrated installer on a new Ubuntu VPS
- **Installation order:** HackyHappy core → Browser Agent v6.5.0 → Telegram Webhook Bridge → Reservation Addon → manual OpenWebUI Tool registration
- **Important:** This guide is based on the actual file layout, `install.sh`, and component installation scripts in the ZIP package.

---

## 1. Important Information Before Installation

This package is a **fresh-install bundle for a new VPS**, not an update package intended to overwrite an existing production installation.

The integrated installer checks the following conditions:

1. It stops if `$HOME/HackyHappy-OpenWebUI` already exists.
2. It stops if `$HOME/telegram-openwebui-bridge` already exists.
3. It stops if Docker is running and any existing container is detected.
4. You must enter `YES` to confirm that installation should proceed.
5. It invokes the component installation scripts in sequence.

### Commands you must not run

A full Docker reset is not required for this package's fresh-install procedure. Do not run the following commands manually:

```bash
docker system prune -af --volumes
docker volume prune -f
docker rm -f $(docker ps -aq)
```

The HackyHappy core installer also has a `--reset-docker` option. This option can delete all Docker containers, images, volumes, custom networks, and HackyHappy data directories.

**For the integrated installation, use only `./install.sh --fresh`. Do not run the core installer with `--reset-docker`.**

If the server already hosts other services or data, do not follow this guide on that server. Prepare a separate, clean VPS first. When the integrated installer detects existing Docker containers, it stops instead of deleting them automatically.

---

## 2. Installation Components

| Order | Component | Main purpose |
|---|---|---|
| 1 | HackyHappy core | OpenWebUI, Twilio Bot, Qdrant, Redis, and core services |
| 2 | Browser Agent v6.5.0 | Browser automation API and OpenWebUI integration source |
| 3 | Telegram Webhook Bridge | Connects one existing Telegram Bot through a webhook |
| 4 | Reservation Addon | Separate API for managing hotel, restaurant, hospital, and train reservation requests |
| 5 | OpenWebUI Tool setup | Register the Reservation Addon and Browser Agent Python Tools |

The Reservation Addon runs as a separate Docker Compose project. Its API container is bound to `127.0.0.1:8002` on the host. Internal communication from OpenWebUI and the Bridge uses the Docker network address `reservation-addon:8000`, as configured by the package.

### Main addresses and ports after installation

| Component | Address/port | Purpose |
|---|---|---|
| OpenWebUI | `http://127.0.0.1:3000` | Local verification |
| Browser Agent | `127.0.0.1:8001` | Browser Agent API |
| Reservation Addon | `127.0.0.1:8002` | Host-side Addon API check |
| Telegram Bridge Webhook | `https://your-domain/telegram-webhook` | Receives Telegram updates |
| Telegram Bridge Health | Container-internal port `8444` | Bridge health check |
| Telegram Bridge Dashboard | Local port `8445` | Administrative inspection; do not expose directly to the public Internet |

Publicly exposed ports depend on the actual core/Nginx configuration. Do not expose OpenWebUI, Browser Agent, or Addon management ports directly to the Internet. HTTPS requires a correctly configured domain and Nginx/TLS setup.

---

## 3. Prepare the VPS

### 3.1 Recommended prerequisites

- A new Ubuntu 24.04 LTS VPS is recommended.
- A regular user account with `sudo` privileges.
- Permission to install and run Docker.
- A domain and the ability to configure Nginx and an HTTPS certificate.
- Sufficient disk space and memory.
- SSH access and a stable network connection.

Actual CPU, RAM, and disk requirements depend on the selected models, voice features, browser workload, and retained data. The ZIP's `--check` command does not benchmark whether the server has sufficient resources.

### 3.2 Prepare DNS

Configure an A record for the domain you intend to use so that it points to the new VPS public IPv4 address.

Example:

```text
A    ai.example.com    YOUR_NEW_VPS_PUBLIC_IP
```

Replace `ai.example.com` with your own domain.

Check DNS resolution:

```bash
getent ahosts ai.example.com
```

The returned IP address should match the new VPS public IP.

### 3.3 Firewall

Keep SSH access available and expose only the web ports that are required.

Typical ports to review:

- SSH: the SSH port configured on your server
- HTTP: 80, if required for certificate issuance or HTTP redirection
- HTTPS: 443

Do not expose internal service ports such as `3000`, `8001`, `8002`, `8444`, or `8445` directly to the public Internet. Confirm the exact port and network policy against the installed services and Nginx configuration.

---

## 4. Upload the ZIP Package

Upload these two files to the home directory of your regular VPS user:

```text
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256
```

For example, from Windows PowerShell:

```powershell
scp .\HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip username@server-address:~/
scp .\HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256 username@server-address:~/
```

Replace `username` and `server-address` with your actual SSH username and server address.

Connect to the VPS:

```bash
ssh username@server-address
```

Confirm the account and working directory:

```bash
whoami
hostname
pwd
```

Continue as a regular user with `sudo` privileges, not as `root`.

---

## 5. Verify the Checksum and Extract the Archive

Run the following commands from your home directory:

```bash
cd "$HOME" || exit 1

sha256sum -c HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256
```

A successful verification should display:

```text
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip: OK
```

If the checksum does not match, do not install the package. Download the ZIP again and obtain the SHA256 file from the same release.

Extract the archive:

```bash
cd "$HOME" || exit 1
unzip -q HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204" || exit 1
```

Inspect the extracted files:

```bash
pwd
ls -lah
find . -maxdepth 3 -type f | sort | head -200
```

The expected top-level layout is:

```text
HackyHappy-Labs-Complete-Platform-20261204/
├── install.sh
├── INSTALL-KO.md
├── README.md
├── FRESH-INSTALL-CHANGELOG-20261204.md
├── HackyHappy/
│   ├── HackyHappy-FULL-INSTALL-...sh
│   ├── setup-telegram-bridge-calendar-hackyhappy-paths.sh
│   └── reservation-addon-release/
│       ├── configure-integrated-addon.sh
│       └── reservation-addon/
│           ├── compose.yaml
│           └── openwebui-tool/
│               └── reservation_addon.py
└── components/
    └── HackyHappy-Browser-Agent-v6.5.0/
        ├── install-browser-agent-v6.5.0.sh
        └── browser-agent/
```

---

## 6. Run the Integrated Installer Preflight Check

Make the installer executable:

```bash
chmod +x install.sh
```

Run the static preflight check first:

```bash
./install.sh --check
```

Example of a successful result:

```text
[PASS] Required sources, Webhook defaults, and Bash syntax checks
This is a static preflight check. It does not install Docker services or verify Telegram Webhook delivery.
```

The check verifies items such as:

- Required installation scripts are present.
- Browser Agent source files are present.
- Telegram Bridge source files are present.
- Reservation Addon Compose and OpenWebUI Tool source files are present.
- The core installer has the expected Telegram Webhook defaults.
- Major Bash scripts pass syntax checks.

**Passing `--check` does not mean that Docker installation or runtime startup has succeeded.** Docker startup and actual Telegram Webhook delivery must be checked separately after installation.

To display the Korean installation guide from the installer:

```bash
./install.sh --guide
```

---

## 7. Final Checks Before Fresh Installation

The integrated installer checks for conflicts with existing installations.

Run:

```bash
echo "===== USER ====="
whoami

echo
echo "===== EXISTING INSTALLATION PATHS ====="
for p in "$HOME/HackyHappy-OpenWebUI" "$HOME/telegram-openwebui-bridge"; do
  if [ -e "$p" ]; then
    echo "[STOP] Existing path found: $p"
  else
    echo "[OK] Not present: $p"
  fi
done

echo
echo "===== DOCKER CONTAINERS ====="
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
else
  echo "Docker is not installed yet or is not running."
fi
```

Do not proceed if any of the following applies:

- Docker is already being used by another service.
- An existing OpenWebUI or Telegram Bridge installation directory is present.
- Existing Docker volumes contain data that must be preserved.
- You are not certain that this is a dedicated fresh-install server.

The integrated installer stops when it detects existing containers; it does not delete them. Do not remove containers just to force the installation to continue. First confirm that the VPS is genuinely intended for a fresh installation.

---

## 8. Run the Integrated Installation

If all pre-installation conditions are satisfied, run:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204" || exit 1
./install.sh --fresh
```

The installer asks for confirmation similar to:

```text
Have you confirmed this is a new VPS with no existing data? (Enter YES):
```

Enter the following only if the VPS is genuinely new and there are no existing services or data that need to be preserved:

```text
YES
```

Otherwise, press `Ctrl+C` to stop.

### 8.1 Stage 1 — HackyHappy Core

The integrated installer invokes the HackyHappy core installation script. Answer the prompts displayed by the installer.

Main configuration items include:

- Service mode:
  - `1`: Customer support mode
  - `2`: Personal AI assistant mode
- LLM provider and API key
- Public domain and service settings
- Twilio account/phone settings
- Other credentials required by the core features

Enter sensitive keys and tokens only through the intended prompts. Do not paste them into chat, GitHub, documentation, or screenshots.

Use an API key issued by the provider you selected. Do not enter credentials for a provider that you did not select in the installer.

After the core installation, the integrated installer checks for these files:

```text
~/HackyHappy-OpenWebUI/docker-compose.yml
~/HackyHappy-OpenWebUI/.env
```

If these files are not created, the installer stops instead of proceeding to the next stage.

### 8.2 Stage 2 — Browser Agent v6.5.0

The integrated installer runs the Browser Agent `--dry-run` preflight and then starts its installation.

The installer performs tasks including:

- Places Browser Agent source files under the core installation directory.
- Generates a Browser Agent API credential if one is not already configured.
- Adds the Browser Agent Compose overlay while preserving existing `.env` entries and Compose layers.
- Validates the combined Compose configuration.
- Builds the Browser Agent image.
- Starts only the `browser-agent` service using `--no-deps`.
- Checks the internal Health endpoint.

The installer generates or stores the Browser Agent API key. Do not disclose it.

To use Multi-Agent features, the required LLM provider key must also be configured for those features.

### 8.3 Stage 3 — Telegram Webhook Bridge

The installer deploys a Webhook Bridge that reuses your existing Telegram Bot. It is not designed to create a second Bot or add a separate polling Bot.

Prepare these values:

1. Existing Telegram Bot Token
2. Telegram administrator numeric ID
3. OpenWebUI API Key
4. Public domain beginning with `https://`

During installation, prompts may request:

- Telegram Bot Token
- OpenWebUI API Key
- Public HTTPS server domain

Enter the domain including `https://`.

Example:

```text
https://ai.example.com
```

Replace this with your actual domain. An `http://` address or a bare IP address does not meet the integrated Webhook installation requirement.

The Telegram administrator ID must be the numeric Telegram ID, not a username such as `@username`.

The installer configures a Webhook URL in this format:

```text
https://your-actual-domain/telegram-webhook
```

During Bridge setup, the installer attempts to register the Telegram Webhook. Confirm that the registration succeeds. If it fails, check HTTPS, the Nginx route, DNS, firewall rules, and the Bot Token before retrying.

Security notes:

- The Bot Token is a secret.
- The OpenWebUI API Key is also a secret.
- An incorrect Telegram administrator ID can cause the initial administrator/user mapping to be wrong.
- Do not run another polling program using `getUpdates` with the same Bot Token while the Webhook Bridge is active.

### 8.4 Stage 4 — Reservation Addon

The integrated installer configures the Reservation Addon as a separate Compose project.

The setup helper performs tasks including:

- Generates an Addon administrator token and user token.
- Generates a dedicated Bridge token.
- Stores the user token hash in the Addon `.env`.
- Stores plaintext user/administrator tokens in permission-restricted files in the home directory.
- Generates an encrypted Bridge Queue key and stores it under the Bridge secrets directory.
- Connects the Addon API to the shared Bridge/OpenWebUI Docker network.
- Binds the Addon API to host address `127.0.0.1:8002`.
- Runs Addon migrations and starts the services.
- Restarts the Telegram Bot service to apply Bridge configuration.
- Checks the Addon Health endpoint.

The token files are created at:

```text
~/reservation-addon-user-token.txt
~/reservation-addon-admin-token.txt
```

Both files contain sensitive information. Do not share them externally, upload them to GitHub, or paste their contents into chat.

Use the **user token** for the OpenWebUI Tool. Do not put the administrator token in the Tool's `API_TOKEN` setting.

Addon data is stored in a Docker volume. Establish a separate backup procedure for the database and evidence files.

---

## 9. Prepare the Installation Values

Use this table to prepare the information requested during installation.

| Item | What to prepare | Notes |
|---|---|---|
| Service mode | Customer support or personal assistant | Select the mode that matches your intended use |
| LLM API key | Key issued by the selected provider | Secret |
| Public domain | HTTPS domain pointing to the new VPS | Include `https://` |
| Twilio details | Account information if phone features will be used | Actual calls require separate configuration |
| Telegram Bot Token | Token for the existing Bot | Reuse one Bot |
| Telegram administrator ID | Numeric Telegram ID | Not `@username` |
| OpenWebUI API Key | Generated in OpenWebUI administration | Secret |
| Reservation user token | Generated by the installer | See `reservation-addon-user-token.txt` |
| Reservation administrator token | Generated by the installer | Do not use it in the Tool |

Do not record tokens or API keys in this document. Store them in a secure password manager.

---

## 10. Verify Services After Installation

After the integrated installer reports that all stages have finished, run the following checks over SSH.

### 10.1 HackyHappy Core

```bash
cd "$HOME/HackyHappy-OpenWebUI" || exit 1
docker compose ps
```

Inspect logs:

```bash
docker compose logs --tail 100
```

To inspect individual services:

```bash
docker compose logs --tail 100 open-webui
docker compose logs --tail 100 twilio-bot
```

Use the actual service names shown by `docker compose config --services` if they differ.

### 10.2 Browser Agent

```bash
cd "$HOME/HackyHappy-OpenWebUI" || exit 1
docker compose ps browser-agent
```

Check Health:

```bash
curl -fsS http://127.0.0.1:8001/health
```

Inspect logs:

```bash
docker compose logs --tail 100 browser-agent
```

If Health fails, inspect the container state, build logs, presence of the API-key environment variable, and Compose network. Do not print the secret value.

### 10.3 Telegram Bridge

```bash
cd "$HOME/telegram-openwebui-bridge" || exit 1
docker compose ps
```

Inspect logs:

```bash
docker compose logs --tail 150
```

The Bridge Health endpoint can be checked from inside the container:

```bash
docker exec telegram-openwebui-bridge \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8444/health',timeout=5).read().decode())"
```

If the container name differs, find the actual name:

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

The external Webhook URL should have this format:

```text
https://your-actual-domain/telegram-webhook
```

Confirm that Nginx forwards `/telegram-webhook` requests to the Bridge and that Telegram reports successful Webhook registration. A container showing `running` does not, by itself, prove that external Webhook delivery works.

### 10.4 Reservation Addon

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon" || exit 1
```

Check status:

```bash
docker compose \
  --project-directory "$PWD" \
  --project-name hackyhappy-reservation-addon \
  -f compose.yaml \
  ps
```

Check Health:

```bash
curl -fsS http://127.0.0.1:8002/health
```

Inspect logs:

```bash
docker compose \
  --project-directory "$PWD" \
  --project-name hackyhappy-reservation-addon \
  -f compose.yaml \
  logs --tail 100 migrate api notification-worker
```

In the expected configuration, `migrate` completes the database migrations and exits, while `api` and `notification-worker` remain running.

### 10.5 Check All Containers

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

If a container is `Restarting`, `Exited`, or `unhealthy`, inspect its logs first. Do not repeatedly restart every Compose project or delete volumes without identifying the cause.

---

## 11. Register the Reservation Addon Tool in OpenWebUI

The integrated installation configures the Addon API. However, the OpenWebUI Tool registration and Valve configuration must be completed manually by an administrator.

### 11.1 Tool source file

Use this file:

```text
~/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py
```

Check that it exists:

```bash
test -f "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py" \
  && echo "Reservation Tool source: OK" \
  || echo "Reservation Tool source: MISSING"
```

### 11.2 OpenWebUI administrator interface

1. Open the OpenWebUI HTTPS domain in your browser.
2. Sign in with an administrator account.
3. Navigate to **Workspace → Tools**.
4. Add a new Tool.
5. Register the complete Python source from `reservation_addon.py`.
6. Confirm the Tool name/ID. The expected ID is `hackyhappy_reservation_addon`.
7. Save the Tool and open its Valve settings.

If the same Tool ID is already registered, update the existing Tool instead of creating a duplicate with another ID.

### 11.3 Valve settings

Enter the following values:

| Valve | Value |
|---|---|
| `API_BASE_URL` | `http://reservation-addon:8000` |
| `API_TOKEN` | User token from `~/reservation-addon-user-token.txt` |

Important:

- Use the **user token** for `API_TOKEN`.
- Do not use the administrator token from `reservation-addon-admin-token.txt`.
- Do not paste tokens into chat or documentation.
- Grant Tool write permissions only to trusted administrators.

### 11.4 OpenWebUI Valve encryption considerations

A password field displaying masked characters does not, by itself, prove that the stored value is encrypted.

Before storing an operational token, verify:

- Whether Valve storage encryption is enabled in the installed OpenWebUI version.
- Whether `ENABLE_VALVE_ENCRYPTION=true` is applied.
- Whether a stable `WEBUI_SECRET_KEY` is configured.

Changing `WEBUI_SECRET_KEY` without checking the current value can make previously encrypted data inaccessible. Do not replace it casually.

### 11.5 Map the OpenWebUI user ID

The Addon's initial configuration maps one Telegram administrator to the `legacy-user` subject. It does not guess or automatically register an OpenWebUI account ID.

To call the OpenWebUI Tool as a real user:

1. Find the actual user ID in OpenWebUI.
2. Add a mapping between that actual OpenWebUI user ID and `legacy-user` in `RESERVATION_OPENWEBUI_USER_SUBJECTS`.
3. Apply the configuration safely and restart the Addon API.
4. Verify authentication with a read-only Tool call.

Example format only — replace the placeholder with the real ID:

```dotenv
RESERVATION_OPENWEBUI_USER_SUBJECTS={"ACTUAL_OPENWEBUI_USER_ID":"legacy-user"}
```

This value must be valid JSON. Preserve the quotation marks and braces. Back up the original `.env` before editing it, and avoid printing administrator or user token values.

---

## 12. Register the Browser Agent Tool in OpenWebUI

Register the Browser Agent Tool after its service is running normally.

Source file:

```text
~/HackyHappy-OpenWebUI/browser-agent/openwebui_tool.py
```

In the administrator interface:

1. Navigate to **Workspace → Tools**.
2. Add the Browser Agent Tool or update the existing entry.
3. Register the complete source from `openwebui_tool.py`.
4. Review the following Valve settings.

| Valve | Value |
|---|---|
| `BROWSER_AGENT_URL` | `http://browser-agent:8001` |
| `BROWSER_AGENT_API_KEY` | Browser Agent API key from the core `.env` |

Do not expose the API key in screens, logs, or documentation. Multi-Agent features may require an LLM provider key to be configured.

---

## 13. Post-Installation Functional Test Sequence

Perform checks in the order below. Avoid actions that could cause real external operations.

### Stage 1: Basic web service

- Open the OpenWebUI login page.
- Sign in as administrator.
- Confirm that the model list and chat interface load.
- Confirm that a basic chat receives a response.

### Stage 2: Browser Agent

- Check the Health endpoint.
- Confirm that the OpenWebUI Tool is registered.
- Test with a low-risk task, such as reading a public webpage.
- Do not test file deletion, account login, payment, or external account changes.

### Stage 3: Telegram Bridge

- Send `/start` to the Bot.
- Verify the administrator authentication flow.
- Verify a normal AI chat response.
- Enter the `/reserve` flow.
- Check the reservation-cancellation guidance using a test state with no real reservation.
- Confirm Webhook receipt and inspect Bridge logs.

Make sure no polling process using the same Bot Token is running at the same time. In Webhook mode, `getUpdates` polling must not run concurrently.

### Stage 4: Reservation Addon

- Check the `/health` response.
- Confirm that unauthenticated requests are protected.
- Use the user token for a read-only provider/candidate search.
- Test the administrator approval flow with test data only.
- Verify that users cannot access one another's data.

### Stage 5: OpenWebUI Tool

- Confirm that the Tool can be selected in the chat interface.
- Confirm that Valve settings are saved.
- Verify the actual OpenWebUI user ID mapping.
- Use a read-only request, such as searching reservation candidates, to verify authentication and responses.

**Do not test real reservation confirmation, outbound phone calls, payments, or KTX/SRT ticket issuance during initial installation verification.** Installation alone does not perform these actions. They require separate provider integration and explicit approval procedures. Twilio reservation calls are disabled or mocked by default in the Addon configuration.

---

## 14. Common Problems and Troubleshooting

### A. Required files are missing during `--check`

Possible causes:

- The ZIP was not fully extracted.
- The command is being run from the wrong directory.
- The archive is damaged or files are missing.

Check:

```bash
pwd
ls -lah
find . -maxdepth 4 -type f | grep -E 'install.sh|reservation_addon.py|agent_server.py|telegram_bot.py'
```

Verify the ZIP checksum again and extract a clean copy of the archive.

### B. The installer reports that an existing installation path was found

Possible causes:

- Traces of an earlier installation remain.
- A running service is using that directory.

Actions:

- Do not delete the directory automatically.
- Identify which service is using it.
- If this is intended to be a fresh installation, using a separate new VPS is the safer approach.

### C. The installer reports existing Docker containers

Inspect:

```bash
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker volume ls
docker network ls
```

Do not force-delete existing containers or volumes. They may belong to another project.

### D. Browser Agent Health check fails

Inspect:

```bash
cd "$HOME/HackyHappy-OpenWebUI"
docker compose ps browser-agent
docker compose logs --tail 150 browser-agent
docker compose config -q
```

Check whether the API-key environment variable is set without printing its value.

### E. Telegram Webhook registration fails

Check:

- DNS points to the new VPS.
- The HTTPS certificate is valid.
- Nginx forwards `/telegram-webhook` to the Bridge.
- The Bot Token is correct.
- The Telegram administrator numeric ID is correct.
- No polling process using the same Bot Token is running.

Do not place the Bot Token directly in a shell command or chat. Avoid commands that leave the token inside the shell history or a visible Telegram API URL.

### F. Addon Health check fails

Inspect:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon"
docker compose -p hackyhappy-reservation-addon -f compose.yaml ps
docker compose -p hackyhappy-reservation-addon -f compose.yaml logs --tail 150 migrate api notification-worker
```

Use the logs to distinguish a migration error from an environment-variable or Docker build error. Deleting the data volume can permanently remove reservation data and evidence files.

### G. OpenWebUI Tool reports an authentication error

Check:

- `API_BASE_URL` is `http://reservation-addon:8000`.
- `API_TOKEN` contains the user token.
- The Addon API and OpenWebUI are connected to the shared Docker network.
- The actual OpenWebUI user ID is mapped in `RESERVATION_OPENWEBUI_USER_SUBJECTS`.

Do not bypass the problem by substituting the administrator token into the user Tool.

---

## 15. Backup and Security Operations

Items that should be preserved:

- `~/HackyHappy-OpenWebUI/.env`
- HackyHappy Docker volumes
- `~/telegram-openwebui-bridge/.env`
- `~/telegram-openwebui-bridge/data`
- `~/telegram-openwebui-bridge/secrets`
- Reservation Addon `.env`
- Docker volume `hackyhappy-reservation-addon-data`
- `~/reservation-addon-user-token.txt`
- `~/reservation-addon-admin-token.txt`

Backups may contain credentials and personal data. Restrict file permissions and store backups in a separate encrypted location.

Do not do the following during operation:

- Upload `.env` files to GitHub.
- Publish tokens or API keys in chat or public logs.
- Delete Docker volumes without checking their contents and purpose.
- Replace `WEBUI_SECRET_KEY` without a recovery plan.
- Change the Telegram Bot Token without a controlled migration.
- Run Webhook and polling simultaneously with the same Bot Token.
- Execute external reservations, calls, payments, or ticket issuance without approval.

---

## 16. Installation Completion Checklist

Complete every applicable item before moving the system into production.

- [ ] ZIP SHA256 verification succeeded.
- [ ] `./install.sh --check` passed.
- [ ] All stages of `./install.sh --fresh` completed.
- [ ] HackyHappy core containers are healthy.
- [ ] OpenWebUI Health check and administrator login work.
- [ ] Browser Agent container and Health check work.
- [ ] Telegram Bridge container and Health check work.
- [ ] HTTPS `/telegram-webhook` route is configured.
- [ ] Telegram Webhook registration and actual update receipt are verified.
- [ ] Reservation Addon migrations completed successfully.
- [ ] Reservation Addon API Health check works.
- [ ] User/administrator token file permissions are correct.
- [ ] Reservation Tool is registered in OpenWebUI.
- [ ] Reservation Tool Valve settings are correct.
- [ ] OpenWebUI actual user ID mapping is complete.
- [ ] Browser Agent Tool is registered and its Valve settings are correct.
- [ ] Read-only functional tests succeeded.
- [ ] Backup and recovery procedures are prepared.

---

## 17. Verification Scope and Limitations of This Package

The development verification results recorded in `FRESH-INSTALL-CHANGELOG-20261204.md` include:

- Integrated installer `--check` passed.
- Major Bash script syntax checks passed.
- 136 Reservation Addon tests passed.
- 14 Telegram Bridge Queue/Reservation Bridge tests passed.
- Python AST checks passed.
- Addon Compose and Bridge Compose YAML parsing passed.

However, the changelog states that the following were **not verified on a real fresh VPS** at package build time:

- Building and running Docker images on a new VPS.
- Receiving an actual Telegram Webhook over the public Internet.
- Registering an OpenWebUI Tool and saving/retrieving its Valve settings.
- Calling the Tool from an actual OpenWebUI chat.

Therefore, test results recorded during development must not be treated as proof that a production VPS installation is complete. Perform the Health, log, Webhook, and Tool checks in this guide on the actual VPS.

The installation process also does not make real reservations, place phone calls, process payments, or issue train tickets. Actual execution of those functions requires separate provider integration, user permissions, and an explicit approval policy.

---

## 18. Installation Command Summary

After uploading the ZIP and SHA256 files to the home directory of a new Ubuntu VPS user, run:

```bash
cd "$HOME"

sha256sum -c HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256

unzip -q HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip

cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204"

chmod +x install.sh

./install.sh --check

./install.sh --fresh
```

After installation, complete the OpenWebUI Tool registration and Valve configuration separately. Verify every service Health endpoint, logs, Webhook delivery, and read-only functional test.

**Core principles: install only on a new VPS; never force-reset Docker when existing data may be present; and distinguish successful installation from verified runtime functionality.**
