> ✅ This package has completed simulation verification. Actual installation verification must be performed by the installer. / 이 패키지는 시뮬레이션 검정을 완료한 제품입니다. 실제 설치 검정은 설치자가 직접 수행하세요.

# HackyHappy Labs — Complete Platform

**English** · [한국어](README_ko.md)

A Docker-based, self-hosted **installation bundle** that runs on any Debian/Ubuntu host — a cloud VPS **or a local Ubuntu PC / Windows WSL2**. One orchestrator script (`install.sh --fresh`) installs the **HackyHappy core** (OpenWebUI + Twilio AI phone assistant + calendar), the **Browser Agent**, a **Telegram Webhook Bridge** that reuses your existing single bot, and the **Reservation Add-on**, in sequence.

---

## Table of Contents

- [What's in the bundle](#whats-in-the-bundle)
- [Feature summary](#feature-summary)
- [Requirements](#requirements)
- [Installation](#installation)
- [Interactive inputs during installation](#interactive-inputs-during-installation)
- [Telegram single-bot / Webhook mode](#telegram-single-bot--webhook-mode)
- [Reservation Add-on and OpenWebUI tool mapping](#reservation-add-on-and-openwebui-tool-mapping)
- [One-time setup after installation](#one-time-setup-after-installation)
- [Post-install verification](#post-install-verification)
- [Optional API keys and where to get them](#optional-api-keys-and-where-to-get-them)
- [Safety boundaries](#safety-boundaries)
- [Project files](#project-files)
- [License and responsibility notice](#license-and-responsibility-notice)

---

## What's in the bundle

`install.sh --fresh` runs the following four steps in order. Each component asks for its own API keys, domain, and credentials **during** its step (nothing sensitive is stored in the bundle).

| # | Component | Installed into | Role |
|---|---|---|---|
| 1 | **HackyHappy core** | `~/HackyHappy-OpenWebUI` | OpenWebUI, Twilio phone bot, Qdrant, Redis, and the core services. |
| 2 | **Browser Agent v1.0** | `~/HackyHappy-OpenWebUI` | AI browser agent (web navigation, screenshots, data extraction). |
| 3 | **Telegram Webhook Bridge** | `~/telegram-openwebui-bridge` | Reuses **one existing Telegram bot** in Webhook mode and adds the Nginx `/telegram-webhook` path. |
| 4 | **Reservation Add-on** | separate Compose project `hackyhappy-reservation-addon` | Common reservation workflow (hotel/restaurant/clinic/KTX/SRT), connected to the Bridge's private network. |

OpenWebUI tool registration, Valve configuration, and user mapping are **attempted automatically** during installation. If a step cannot complete (for example, OpenWebUI has several accounts), the install stays in place and the log prints a manual hint.

## Feature summary

The HackyHappy core provides the following. Detailed tuning and per-feature usage live in the in-repo guides; this README focuses on installation.

| Feature | In short |
|---|---|
| 📞 AI phone assistant | Make/receive Twilio calls, hold voice conversations, send SMS. |
| 🎙️ True real-time calls | Barge-in during speech via Twilio Media Streams (Deepgram STT + ElevenLabs TTS). Optional. |
| 🤫 Real-time whispering | An admin tells the AI what to say mid-call via Telegram or chat. |
| 🧠 Memory Anchor / VoiceMem | Store calls as embeddings per phone number and recall them on later calls. Optional proactive check-in calls. |
| 📍 Location lookup | During a check-in call, with consent, resolve a spoken location (NAVER + Kakao) and send a map (Google satellite) to Telegram. |
| 🛰️ GPS location sharing | SMS link; the recipient taps **Allow** to share live GPS once. Consent-based (elderly safety). |
| 📹 1:1 video calls | Self-hosted WebRTC + Coturn TURN, no external meeting SDK. |
| 🛡️ AI security monitoring | Watches Docker/SSH/Nginx/CrowdSec, stores events, sends Telegram alerts. |
| 📅 Calendar | View/create/update/delete events; phone & SMS reminders reschedule automatically. |
| 📇 Smart contacts | Call and text by contact name. |
| 🤖 Browser agent · 📚 RAG · 💬 Telegram bot | Web automation, document Q&A, and Telegram chat. |
| 🧾 Reservation add-on | Unified reservation request workflow with user confirmation and admin approval. |
| 🔒 Security hardening | Container hardening, Docker Secrets, CVE patches, phone-number call authentication + PIN. |
| 🌐 Modes & languages | Personal / Customer operating modes; Korean, English, Japanese, Chinese. |

## Requirements

- **OS:** Debian/Ubuntu family (Ubuntu 22.04+) with Docker and Docker Compose — a cloud VPS, a local Ubuntu PC, or Windows **WSL2**. Not bare Windows/macOS (use WSL2 or a Linux VM there).
- **On WSL2:** enable **systemd** (the installer manages nginx/CrowdSec via `systemctl`); some security-monitoring pieces may behave differently depending on the environment.
- **Docker in a clean state** — the installer stops if existing containers are detected.
- A **non-root user with sudo** (do not run as root).
- **Twilio account** (phone number, Account SID, Auth Token) for phone features.
- A **public HTTPS domain** for the external-facing features — Twilio phone, true real-time calls (`wss`), the Telegram Webhook Bridge, and 1:1 video (WebRTC/TURN). On `localhost` these fall back or refuse. This works from a local PC too via **Cloudflare Tunnel** (no port forwarding). Local-only features (OpenWebUI chat, RAG, browser agent) need no domain.
- An **existing Telegram bot token** (the Bridge reuses a single bot) and your numeric Telegram admin ID.
- (Optional) Groq / OpenAI / Claude / Gemini API key for AI models.
- (Optional) VoiceMem requires a real OpenAI key (`sk-...`, **not** a Groq key); when enabled, the `twilio-bot` memory limit is raised to 8 GB.

## Installation

Upload the bundle to the VPS, extract it, and run the pre-check, then the guided install:

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-*.zip
cd HackyHappy-Labs-Complete-Platform-*/
chmod +x install.sh

./install.sh --check    # static package / syntax pre-check (does NOT verify live Docker)
./install.sh --fresh    # guided sequential install
```

Other modes:

```bash
./install.sh --guide    # print the Korean install guide (INSTALL-KO.md)
./install.sh            # usage help
```

`--fresh` confirms the server is new (you type `YES`), then installs the four components in order. You answer each component's prompts as they appear.

### Manual install — step by step (optional)

The **1 → 2 → 3 → 4** scripts below are the per-step install entry points **extracted from the `HackyHappy-Labs-Complete-Platform-20261208-FINAL-v15` package**. Instead of installing everything at once with `install.sh --fresh`, you can install step by step: **download them in order** and run them one after another.

| Order | Downloaded file | Role | Actual path in the package |
|---|---|---|---|
| 1 | `1_core-install.sh` | HackyHappy core (OpenWebUI · phone bot · calendar) | `HackyHappy/HackyHappy-FULL-INSTALL-...-FIX.sh` |
| 2 | `2_browser-agent-install.sh` | Browser Agent | `components/HackyHappy-Browser-Agent-v1.0/install-browser-agent-v1.0.sh` |
| 3 | `3_telegram-bridge-install.sh` | Telegram Webhook Bridge | `HackyHappy/setup-telegram-bridge-calendar-hackyhappy-paths.sh` |
| 4 | `4_reservation-addon-configure.sh` | Reservation Add-on integration | `HackyHappy/reservation-addon-release/configure-integrated-addon.sh` |

```bash
# Run in order from inside the extracted v15 folder (non-root user)
cd "$HOME"/HackyHappy-Labs-Complete-Platform-*/

bash HackyHappy/HackyHappy-FULL-INSTALL-*-FIX.sh                                     # 1) core
OWUI_DIR="$HOME/HackyHappy-OpenWebUI" \
  bash components/HackyHappy-Browser-Agent-v1.0/install-browser-agent-v1.0.sh    # 2) Browser Agent
bash HackyHappy/setup-telegram-bridge-calendar-hackyhappy-paths.sh                   # 3) Telegram Bridge
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh              # 4) Reservation Add-on
```

> ⚠️ **Steps 2, 3, and 4 load sibling files from the package via relative paths.** Do not run the standalone `2_`–`4_` files on their own — run them **from inside the extracted v15 folder** using the paths above (only step 1, the core, can run standalone). Each step waits for OpenWebUI on its own, so you only need to keep the order (1 → 2 → 3 → 4).

> `--check` is **static validation only**. It confirms required source files, the Webhook default, and Bash syntax. It does **not** prove live Docker startup, public Telegram Webhook delivery, or OpenWebUI tool invocation.

## Interactive inputs during installation

**Step 1 — core.** The core installer asks (in order): service mode (1=Customer, 2=Personal), your administrator phone number(s), Twilio SID/Token/number, server HTTPS domain, OpenWebUI admin email/password, AI mode, contacts, RAG search mode, and optional toggles for true real-time mode (Deepgram/ElevenLabs keys), Telegram reports, and NAVER/Kakao/Google location keys. You also set a **6-digit administrator PIN** (checked only for sensitive call commands; press Enter to auto-generate).

**Step 2 — Browser Agent.** On first install you enter the **NAVER Search API** Client ID and Client Secret (hidden input), verified with a real Search API request; existing `.env` values are reused.

**Step 3 — Telegram Bridge.** Enter the **same existing bot token**, your numeric Telegram admin ID, the OpenWebUI API key, and the public HTTPS domain. The step adds the Nginx `/telegram-webhook` path and registers the webhook.

**Step 4 — Reservation Add-on.** Uses the Bridge's admin Telegram ID to create the initial user link, builds a separate Compose project, and connects only its API service to the shared network. The Add-on API also binds locally to `127.0.0.1:8002`.

> Keep every API key, token, and PIN private. Never commit them to GitHub or paste them into public chats/screenshots.

## Telegram single-bot / Webhook mode

The bundled copy of the core script writes `HH_TELEGRAM_WEBHOOK_MODE=true` to `.env` and passes `true` to Compose by default. The Bridge receives updates by **Webhook**, so the core's whisper `getUpdates` polling stops while the core's Telegram `sendMessage` (outbound) still works. A valid HTTPS domain and correct Nginx configuration are required. See `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`.

## Reservation Add-on and OpenWebUI tool mapping

The installer identifies the real OpenWebUI container by the Compose `open-webui` service label and the shared Bridge network (not by container-name substrings), then registers these tools and sets their Valves automatically (admin API key required; existing Valve values are preserved and no tool is ever deleted):

- `ai_browser_agent` — Valves `BROWSER_AGENT_URL=http://browser-agent:8001`, `BROWSER_AGENT_API_KEY` from the Browser Agent `.env`.
- `hackyhappy_reservation_addon` — Valves `API_BASE_URL=http://reservation-addon:8000`, and `API_TOKEN` from `~/reservation-addon-user-token.txt` (only when its hash matches the stored `legacy-user` hash).

The real OpenWebUI user ID is looked up through the admin API and mapped to `legacy-user` in `RESERVATION_OPENWEBUI_USER_SUBJECTS`:

- **Exactly one admin account** → mapped automatically.
- **Several accounts or lookup not possible** → nothing is guessed; the install is kept and a hint is printed. Re-run with your real account:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh --openwebui-user-email you@example.com
# or: --openwebui-user-id <ID>
# or set HH_ADDON_OPENWEBUI_USER_EMAIL / HH_ADDON_OPENWEBUI_USER_ID before ./install.sh --fresh
```

User and admin tokens are written to `~/reservation-addon-user-token.txt` and `~/reservation-addon-admin-token.txt` with mode 600 — do not publish them. More detail: `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`.

## One-time setup after installation

A few features need one manual step after install (installation-related configuration only):

- **Calendar key.** In OpenWebUI, create an API key under **Settings → Account → API Keys**, paste it into **Workspace → Tools → "Calendar" → ⚙️ Valves → `OPENWEBUI_API_KEY`**, then run "Tell me today's schedule" once in chat so the key is shared with the phone bot. For phone/SMS reminders, also paste the `.env` value of `API_SECRET` into the Calendar valve's `TWILIO_BOT_SECRET`. Prefer an `sk-...` key (JWT `eyJ...` keys expire).
- **Voice engine (if true real-time mode is on).** Set the STT/TTS provider, keys, and voice under **Workspace → Tools → "Voice Engine Settings" → ⚙️ Valves**; changes apply on save.

## Post-install verification

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps
cd "$HOME/telegram-openwebui-bridge" && docker compose ps
curl -fsS http://127.0.0.1:3000/health   # OpenWebUI
curl -fsS http://127.0.0.1:8002/health   # Reservation Add-on API
```

Reservation Add-on Compose status (run from the Add-on directory inside the bundle):

```bash
cd "$HOME"/HackyHappy-Labs-Complete-Platform-*/HackyHappy/reservation-addon-release/reservation-addon
docker compose --project-directory . --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env -f compose.yaml -f compose.bridge-network.override.yaml ps
```

On error, check each project's `docker compose logs --tail 100`.

## Optional API keys and where to get them

Enter these during the relevant install step, or add them later. All are optional unless you use the matching feature.

- **Twilio** (phone/SMS, **required** for phone features) — [Twilio Console](https://console.twilio.com) → Account SID and Auth Token on the dashboard; buy a number under **Phone Numbers**. Entered as SID / Token / number during core install.
- **Groq** — [GroqCloud Console → API Keys](https://console.groq.com/keys) (keys begin with `gsk_`). Stored as the Docker Secret `secrets/groq_api_key`.
- **OpenAI (VoiceMem)** — a real `sk-...` key; a Groq key cannot be used for VoiceMem.
- **NAVER Maps** (location lookup) — [NAVER Cloud Platform](https://console.ncloud.com) → Maps → request Geocoding and Static Map (API host `maps.apigw.ntruss.com`).
- **NAVER Search API** (Browser Agent, **required** for its search path) — NAVER Cloud Platform **API Hub** → Search; Client ID/Secret used as `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET`. Verified during Browser Agent install with a real Search API request (host `naverapihub.apigw.ntruss.com`). This is separate from the NAVER Maps keys above.
- **Kakao REST** (station/business names) — [Kakao Developers](https://developers.kakao.com) → your app → REST API key → enable Kakao Map.
- **Google Maps Static** (satellite map images) — [Google Cloud Console](https://console.cloud.google.com) → enable **Maps Static API**.
- **Cloudflare Tunnel token** (public HTTPS, no port forwarding) — not an API key but a tunnel token. In the [Cloudflare dashboard](https://one.dash.cloudflare.com) → **Zero Trust → Networks → Tunnels → Create a tunnel**, add a public hostname pointing to your local service (e.g. `http://localhost:3000`), and copy the issued token. Needed for the external-facing features (phone, real-time, Telegram Bridge, video) when you don't have your own public domain — handy on a local PC/WSL2.

> Treat every key and the tunnel token like a password; revoke and rotate if exposed. The Google key is tied to billing — restrict it and set budget alerts.

## Safety boundaries

- The installer **never** runs a Docker-wide reset or deletes containers/volumes, and **stops** if an existing install path or running containers are detected.
- No real reservation, call, payment, or ticket issuance is triggered by installation; live booking depends on each provider adapter and its own approval policy. Twilio reservation calls are disabled/mock by default.
- OpenWebUI tool registration and user mapping use real API lookups only; when ambiguous or failed, nothing is changed and a manual hint is printed (existing Valves and mappings are never overwritten).
- The Telegram webhook is not set or deleted by new code; if the Bridge container is recreated, PTB re-registers from `.env` as before.

## Project files

```
HackyHappy-Labs-Complete-Platform-*/
├── install.sh                               # Orchestrator: --check / --fresh / --guide
├── INSTALL-EN.md · INSTALL-KO.md            # Install guides
├── HackyHappy/
│   ├── HackyHappy-FULL-INSTALL-...-FIX.sh    # Core installer (OpenWebUI + phone bot + calendar)
│   ├── setup-telegram-bridge-...sh           # Telegram Webhook Bridge setup
│   ├── keepalive/                            # Appendix: Twilio number keep-alive (optional)
│   ├── telegram-bridge-source/               # Bridge bot source
│   └── reservation-addon-release/            # Reservation Add-on (compose project, tools, lib)
│       └── configure-integrated-addon.sh     # OpenWebUI tool mapping / re-run entry point
└── components/
    ├── HackyHappy-Browser-Agent-v1.0/      # Browser Agent install + source
    └── HackyHappy-Telegram-Bridge-v1.0.0/    # Standalone Telegram Bridge component
```

Core install output (`~/HackyHappy-OpenWebUI/`) includes `docker-compose.yml`, `.env`, `twilio-bot/` (`ai_config.py`), `tools-api/`, `security-monitor/`, `coturn/`, `realtime-voice/`, and `secrets/`.

## Appendix — Twilio number keep-alive (optional)

The `HackyHappy/keepalive/` folder is an **appendix**, not part of the main install. Twilio may reclaim a phone number left unused for a month; this utility places a few short calls monthly to keep the number marked "in use." Only install it **if you need it** — read `HackyHappy/keepalive/KEEPALIVE.md` ([한국어](https://github.com/hackyhappy-labs/HackyHappy/blob/main/keepalive/KEEPALIVE_ko.md)) first, then:

```bash
cd HackyHappy/keepalive
chmod +x setup_keepalive.sh
./setup_keepalive.sh    # prompts for the Twilio number, your phone, SID/Token, etc.
```

## License and responsibility notice

Review every script before running it (`./install.sh --check` helps), and check the terms and charges of each external service (Twilio, Telegram, AI providers). See `HackyHappy/LICENSE`.

> ⚠️ This package uses **billable external services** (phone calls, SMS, AI APIs). Excessive calls can cause unexpectedly high charges — monitor usage and costs regularly.

> 🔒 The **installer/operator is solely responsible** for security during installation and operation (firewalls, access permissions, secret handling, server security) and for all legal responsibility regarding call recordings and consent/compliance. The developer accepts no responsibility in this regard.

---

## Where to find keys / secrets

Locations of the various keys and tokens after install. All folders use the **`HackyHappy-` prefix**, so it is `~/HackyHappy-OpenWebUI`, not `~/OpenWebUI`.

```bash
# 1) OpenWebUI core — API Key / secret key
grep -E 'OPENWEBUI_API_KEY|WEBUI_SECRET_KEY' ~/HackyHappy-OpenWebUI/.env

# 2) Telegram Bridge — dashboard token (INTERNAL_API_SECRET) / Bot Token / Webhook Secret
grep -E 'INTERNAL_API_SECRET|TELEGRAM_BOT_TOKEN|WEBHOOK_SECRET' ~/HackyHappy-telegram-openwebui-bridge/.env

# 3) Reservation addon — user/admin API tokens (stored as files)
ls -1 ~/HackyHappy-reservation-addon-*-token.txt
cat ~/HackyHappy-reservation-addon-user-token.txt
```

| Key | Location |
|---|---|
| OpenWebUI API Key | `~/HackyHappy-OpenWebUI/.env` → `OPENWEBUI_API_KEY` |
| Dashboard access token | `~/HackyHappy-telegram-openwebui-bridge/.env` → `INTERNAL_API_SECRET` |
| Reservation addon tokens | `~/HackyHappy-reservation-addon-user-token.txt` / `-admin-token.txt` |

> Not sure which key? Scan all three at once: `grep -rniE 'SECRET|API_KEY|TOKEN' ~/HackyHappy-OpenWebUI/.env ~/HackyHappy-telegram-openwebui-bridge/.env`. Never expose keys or tokens publicly.

---

## v15 changelog / auto-resolved issues

### Model update (v14 → v15)

On 2026-08-16 Groq shut down `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` on the free and developer tiers, and the previous default chat model `openai/gpt-oss-120b` easily hit the free-tier TPM (tokens-per-minute) limit of 8,000, causing `429 rate limit` errors. v15 moves every affected model ID to the current production model `openai/gpt-oss-20b`.

| Version | Target | Change |
|---|---|---|
| v14 | OpenWebUI chat | `DEFAULT_MODELS` → `openai/gpt-oss-20b` (clears the Groq free-tier 429) |
| v15 | Phone / voice | `MODEL` for `twilio-bot` and `realtime-voice`, the phone valve `MODEL_NAME`, and the OpenWebUI custom chat base → `openai/gpt-oss-20b` |
| v15 | Browser agent / multi-agent | Decommissioned `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` → `openai/gpt-oss-20b` |

> ⚠️ OpenWebUI's default model and tool valves are stored in the `open-webui-data` volume (DB). The OpenWebUI changes above therefore apply automatically only on a **completely fresh install (a new server, or the volume reset)**. If you reuse the existing volume, change the OpenWebUI default model yourself under **Admin → Settings → Models → Default Models**. Everything else (phone bot, browser agent, …) applies on container recreation.

> Note: a few places (Telegram bridge, browser-agent default) still use `qwen/qwen3.8-27b` (preview). It works, but preview models can be discontinued at short notice — switch to `openai/gpt-oss-20b` if needed.

### Install stabilization (6 issues found during fresh install)


v15 folds in **6 fixes** found during a real Ubuntu VPS install. If you see any of the symptoms below you are likely on an **older build (v12 or earlier)** — switch to v15, where all of them are handled automatically.

| # | Stage | Symptom | Fix |
|---|---|---|---|
| 1 | Core | `[1.5/4]` hangs, `alembic ... overlaps with other requested revisions` | Pre-start alembic multi-head auto-cleanup (disable with `HH_SKIP_ALEMBIC_PRECHECK=1`) |
| 2 | Bridge | Valid API key still returns `HTTP 403 (A human session is required)` | Key validation endpoint changed to `/api/models` |
| 3 | Bridge | `cd: HackyHappy: No such file or directory` during install | Resolve install dir (`_INSTALLER_DIR`) as an absolute path at the top of the script |
| 4 | Reservation addon | api crash, `127.0.0.1:8002` connection refused (pydantic ValidationError) | Write admin chat IDs as strings (`["..."]`) |
| 5 | Bot | Restart loop with `getcwd/getpgrp: Operation not permitted` | Drop custom seccomp → Docker default seccomp + `no-new-privileges` |
| 6 | Bot | `ValueError: Command '예약' is not a valid bot command` | Remove Korean slash commands (use ASCII `/reserve`, `/reserve_status`, `/reserve_list`, `/reserve_cancel`) |

> ⚠️ Fixes #4 and #6 live in **package files** (`lib/configure_addon_env.py`, `telegram-bridge-source/bot/telegram_bot.py`), not in the entry scripts. So the numbered scripts (`1_`–`4_`) must be run **from inside the v15 package folder** for all six fixes to apply.
