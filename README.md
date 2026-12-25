> ✅ Verified end-to-end on a live Ubuntu VPS — all four components (HackyHappy core · Browser Agent · Telegram Bridge · Reservation Add-on) installed and came up healthy. Review every script and confirm on your own server/environment before production use. / 실제 Ubuntu VPS에서 4개 구성요소(본체 · Browser Agent · Telegram Bridge · 예약 애드온) 전체 설치·정상 기동까지 확인했습니다. 운영 투입 전 스크립트 검토와 본인 서버·환경에서의 최종 확인은 직접 수행하세요.

> ℹ️ **This build is Gemini-only (v24 · 20261214-GEMINI-ONLY-FINAL).** Every AI call in the stack — the Twilio phone bot, true real-time voice, VoiceMem, and the Browser Agent — runs on a **single Google Gemini API key**. Groq / OpenAI / Claude are no longer wired into the executable code. A non-destructive `[1.7/4]` overlay also patches OpenWebUI so Gemini tool-calling works.

> 🧅 **Security dashboard + Tor onion (new).** A security-event dashboard (view · clean up · delete · file upload) is served **locally** and over an **optional Tor onion (.onion)**. It's wired up automatically at install, with onion **serving OFF by default** — you turn it on from an OpenWebUI tool valve (token-gated). See [Security dashboard and Tor onion access](#security-dashboard-and-tor-onion-access).

# HackyHappy Labs — Complete Platform

**English** · [한국어](README_ko.md)

A Docker-based, self-hosted **installation bundle** that runs on any Debian/Ubuntu host — a cloud VPS **or a local Ubuntu PC / Windows WSL2**. One orchestrator script (`install.sh --fresh`) installs the **HackyHappy core** (OpenWebUI + Twilio AI phone assistant + calendar), the **Browser Agent**, a **Telegram Webhook Bridge** that reuses your existing single bot, and the **Reservation Add-on**, in sequence — and, once the core is healthy, applies a non-destructive **OpenWebUI Gemini tool_call index fix** before continuing.

---

## Table of Contents

- [What's in the bundle](#whats-in-the-bundle)
- [Feature summary](#feature-summary)
- [Requirements](#requirements)
- [Installation](#installation)
- [Interactive inputs during installation](#interactive-inputs-during-installation)
- [Telegram single-bot / Webhook mode](#telegram-single-bot--webhook-mode)
- [Reservation Add-on and OpenWebUI tool mapping](#reservation-add-on-and-openwebui-tool-mapping)
- [Security dashboard and Tor onion access](#security-dashboard-and-tor-onion-access)
- [One-time setup after installation](#one-time-setup-after-installation)
- [Post-install verification](#post-install-verification)
- [Optional API keys and where to get them](#optional-api-keys-and-where-to-get-them)
- [Safety boundaries](#safety-boundaries)
- [Project files](#project-files)
- [License and responsibility notice](#license-and-responsibility-notice)

---

## What's in the bundle

`install.sh --fresh` runs the following four components in order. Each component asks for its own API keys, domain, and credentials **during** its step (nothing sensitive is stored in the bundle). After the core comes up, the orchestrator waits for OpenWebUI to report healthy and applies a non-destructive Gemini tool-calling overlay before moving on.

| # | Component | Installed into | Role |
|---|---|---|---|
| 1 | **HackyHappy core** | `~/HackyHappy-OpenWebUI` | OpenWebUI, Twilio phone bot, Qdrant, Redis, and the core services. |
| — | **OpenWebUI Gemini Index Fix** | `~/HackyHappy-OpenWebUI` (overlay only) | Non-destructive overlay (`[1.7/4]`) that patches OpenWebUI's `middleware.py` so Gemini streaming tool-calls (which omit `index`) are collected. Applied automatically after the core is healthy; on any failure nothing is mounted and the core is left untouched. |
| 2 | **Browser Agent v1.0** | `~/HackyHappy-OpenWebUI` | AI browser agent (web navigation, screenshots, data extraction), running on `browser-use` native Gemini (`ChatGoogle`). |
| 3 | **Telegram Webhook Bridge** | `~/HackyHappy-telegram-openwebui-bridge` | Reuses **one existing Telegram bot** in Webhook mode and adds the Nginx `/telegram-webhook` path. |
| 4 | **Reservation Add-on** | separate Compose project `hackyhappy-reservation-addon` | Common reservation workflow (hotel/restaurant/clinic/KTX/SRT), connected to the Bridge's private network. |
| — | **Security dashboard · Tor onion** | `~/HackyHappy-OpenWebUI` (`security-dashboard` · `tor-dashboard` containers) | Serves the security-event dashboard (view · clean up · delete · file upload) locally (`127.0.0.1:8000/security/dashboard`) and over an **optional Tor onion (.onion)**. Containers and the onion address are created automatically at the end of install, but **serving defaults to OFF** (enable via an OpenWebUI tool valve). Token-gated. |

Between the core and the Browser Agent, `install.sh` runs a **health gate** that waits for OpenWebUI's `/health` to return 200. If the core is slow, it restarts `open-webui` once (`--no-deps`, no DB change) and runs a **read-only** alembic diagnosis — it never stops the DB or deletes revisions automatically; multi-head cases only print a manual recovery hint.

OpenWebUI tool registration, Valve configuration, and user mapping are **attempted automatically** during installation. If a step cannot complete (for example, OpenWebUI has several accounts), the install stays in place and the log prints a manual hint.

## Feature summary

The HackyHappy core provides the following. Detailed tuning and per-feature usage live in the in-repo guides; this README focuses on installation.

| Feature | In short |
|---|---|
| 📞 AI phone assistant | Make/receive Twilio calls, hold voice conversations, send SMS (Gemini-backed). |
| 🎙️ True real-time calls | Barge-in during speech via Twilio Media Streams (Deepgram STT + ElevenLabs TTS). Optional. |
| 🤫 Real-time whispering | An admin tells the AI what to say mid-call via Telegram or chat. |
| 🧠 Memory Anchor / VoiceMem | Store calls as embeddings per phone number and recall them on later calls. Uses the shared Gemini key; optional proactive check-in calls. |
| 📍 Location lookup | During a check-in call, with consent, resolve a spoken location (NAVER + Kakao) and send a map (Google satellite) to Telegram. |
| 🛰️ GPS location sharing | SMS link; the recipient taps **Allow** to share live GPS once. Consent-based (elderly safety). |
| 📹 1:1 video calls | Self-hosted WebRTC + Coturn TURN, no external meeting SDK. |
| 🛡️ AI security monitoring | Watches Docker/SSH/Nginx/CrowdSec, stores events, sends Telegram alerts. |
| 🖥️ Security dashboard | **Local-only** web dashboard to view, clean up, and delete security events and upload files (media management). Optional **Tor onion (.onion)** access (token-gated), toggled on/off from an OpenWebUI tool valve. |
| 🧅 Tor onion (.onion) access | Reach the security dashboard over a **dark-web Tor onion address** (optional, OFF by default). Toggle via an OpenWebUI valve, token-gated, opened in the **Tor Browser**. The only exposed surface is the token-gated dashboard (never all of `openapi-tools`). See [Security dashboard and Tor onion access](#security-dashboard-and-tor-onion-access) below for usage. |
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
- A **public HTTPS domain** for the external-facing features — Twilio phone, true real-time calls (`wss`), the Telegram Webhook Bridge, and 1:1 video (WebRTC/TURN). On `localhost` these fall back or refuse. This works from a local PC too via **Cloudflare Tunnel** (no port forwarding; the core installer can set this up for you). Local-only features (OpenWebUI chat, RAG, browser agent) need no domain.
- An **existing Telegram bot token** (the Bridge reuses a single bot) and your numeric Telegram admin ID.
- A **Google Gemini API key** (required) — a single shared credential that powers every AI call in the stack. The core installer asks for it once, stores it as `GEMINI_API_KEY` and the Docker Secret `secrets/gemini_api_key`, and wires OpenWebUI, the phone bot, real-time voice, VoiceMem, and the Browser Agent to it. Default model: `gemini-3.1-flash-lite`.
- (Optional) **VoiceMem** uses the same shared Gemini key — no separate OpenAI key is needed. When enabled, the `twilio-bot` memory limit is raised to 8 GB (for the local E5 embedding model).

## Installation

**Prerequisites:** Ubuntu 22.04+ (Debian/Ubuntu family), a **non-root user with sudo** (do not run as root). If Docker is missing, the installer installs it for you.

Upload the bundle to the server, extract it, and run the pre-check, then the guided install:

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-*.zip
cd HackyHappy-Labs-Complete-Platform-*/
chmod +x install.sh

./install.sh --check    # static package / syntax pre-check (does NOT verify live Docker)
./install.sh --fresh    # guided sequential install (interactive: keys, domain, etc.)
```

> ⚠️ **On a blank server (no Docker), run `--fresh` twice.**
> On the first run, if Docker is missing the installer auto-installs it, then **exits asking you to re-login and re-run** (so the docker group membership applies). Log out and back in (or reconnect via SSH), then run `./install.sh --fresh` **once more** to proceed with the full install. (If Docker is already present, it runs in a single pass.)
>
> The install is **interactive** — you enter keys and the domain as it runs. Have ready: a **Google Gemini API key (required)**, (for phone features) Twilio SID/Token/number, an existing Telegram bot token + numeric admin ID, and a public HTTPS domain or a Cloudflare Tunnel token.

Other modes:

```bash
./install.sh --guide    # print the Korean install guide (INSTALL-KO.md)
./install.sh            # usage help
```

`--fresh` confirms the server is new (you type `YES`), then installs the components in order — core → (health gate + Gemini index fix) → Browser Agent → Telegram Bridge → Reservation Add-on. You answer each component's prompts as they appear.

## Interactive inputs during installation

**Step 1 — core.** The core installer asks (in order): service mode (1=Customer [default], 2=Personal), performance profile, whether to use/install Ollama, the **Google Gemini API key** (required), a VoiceMem toggle (uses the same Gemini key), Twilio SID/Token/number, your real phone number, server HTTPS domain, OpenWebUI admin email/password, app name, phone-bot AI mode (1=via OpenWebUI/RAG, 2=Gemini direct [default], 3=forward to your number), contacts, RAG search mode, and optional toggles for true real-time mode (Deepgram/ElevenLabs keys), Telegram reports, NAVER/Kakao/Google location keys, SSL auto-install, CrowdSec bouncer, and **Cloudflare Tunnel**. You also set a **6-digit administrator PIN** (checked only for sensitive call commands; press Enter to auto-generate).

**Step 2 — Browser Agent.** Reuses the Gemini key from the core `.env` automatically (`LLM_PROVIDER=google`, default model `gemini-3.1-flash-lite`) — no separate LLM key is entered. The **NAVER Search API** Client ID / Client Secret are **optional**: enter them (hidden input, verified with a real Search API request) to enable NAVER search, or press Enter to skip (you can add `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET` to `.env` later, or set `HH_SKIP_NAVER=1` to skip the prompt). Existing `.env` values are reused.

**Step 3 — Telegram Bridge.** Enter the **same existing bot token**, your numeric Telegram admin ID, the OpenWebUI API key, and the public HTTPS domain. The step adds the Nginx `/telegram-webhook` path and registers the webhook.

**Step 4 — Reservation Add-on.** Uses the Bridge's admin Telegram ID to create the initial user link, builds a separate Compose project, and connects only its API service to the shared network. The Add-on API also binds locally to `127.0.0.1:8002`.

> Keep every API key, token, and PIN private. Never commit them to GitHub or paste them into public chats/screenshots.

## Telegram single-bot / Webhook mode

The bundled copy of the core script writes `HH_TELEGRAM_WEBHOOK_MODE=true` to `.env` and passes `true` to Compose by default. The Bridge receives updates by **Webhook**, so the core's whisper `getUpdates` polling stops while the core's Telegram `sendMessage` (outbound) still works. A valid HTTPS domain and correct Nginx configuration are required. See `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`.

## Reservation Add-on and OpenWebUI tool mapping

The installer identifies the real OpenWebUI container by the Compose `open-webui` service label and the shared Bridge network (not by container-name substrings), then registers these tools and sets their Valves automatically (admin API key required; existing Valve values are preserved and no tool is ever deleted):

- `ai_browser_agent` — Valves `BROWSER_AGENT_URL=http://browser-agent:8001`, `BROWSER_AGENT_API_KEY` from the Browser Agent `.env`.
- `hackyhappy_reservation_addon` — Valves `API_BASE_URL=http://reservation-addon:8000`, and `API_TOKEN` from `~/HackyHappy-reservation-addon-user-token.txt` (only when its hash matches the stored `legacy-user` hash).

The real OpenWebUI user ID is looked up through the admin API and mapped to `legacy-user` in `RESERVATION_OPENWEBUI_USER_SUBJECTS`:

- **Exactly one admin account** → mapped automatically.
- **Several accounts or lookup not possible** → nothing is guessed; the install is kept and a hint is printed. Re-run with your real account:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh --openwebui-user-email you@example.com
# or: --openwebui-user-id <ID>
# or set HH_ADDON_OPENWEBUI_USER_EMAIL / HH_ADDON_OPENWEBUI_USER_ID before ./install.sh --fresh
```

User and admin tokens are written to `~/HackyHappy-reservation-addon-user-token.txt` and `~/HackyHappy-reservation-addon-admin-token.txt` with mode 600 — do not publish them. More detail: `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`.

## Security dashboard and Tor onion access

The stack includes a human-facing **web dashboard** for security events (Docker/SSH/Nginx/CrowdSec detections) — view events, severity breakdowns, and search, **clean up / delete** records, and **upload files (media management)**. It is a web page, not an OpenWebUI tool, so you open it by URL.

- **Local access (default):** `http://127.0.0.1:8000/security/dashboard?token=<token>` — `openapi-tools` binds only to `127.0.0.1`, so it is unreachable from the public internet. The token is `SECURITY_DASHBOARD_TOKEN` in `.env`; for remote use, prefer an SSH tunnel (`ssh -L 8000:127.0.0.1:8000 <server>`).
- **Tor onion access (optional):** at the end of install, dedicated `security-dashboard` and `tor-dashboard` containers start automatically and a **.onion address is generated**. Serving, however, **defaults to OFF** (so nothing is exposed the moment the server comes online). The only surface reachable over the onion is the **token-gated dashboard** — all of `openapi-tools` (8000) is never exposed. Read the generated address with `cat ~/HackyHappy-OpenWebUI/onion-share/hostname`.
- **Turn on/off:** toggle `onion_enabled` in the OpenWebUI tool **`security_dashboard_onion`** ("보안관제 어니언 대시보드", ⚙️ Valves), or say "onion status" / "turn the onion on/off" in chat; the tool also returns the current onion URL. Access needs the **Tor Browser + the dashboard token**. Note: OpenWebUI tools run in a container with no Docker socket, so the valve only allows/blocks serving (soft on/off); to stop the containers entirely use `docker compose stop tor-dashboard security-dashboard`.
- **Security:** deleting, uploading, and onion exposure all **require the token (fail-closed)**. Proxied external requests get 403, and every deletion is recorded as an audit event. Un-banning a real firewall-blocked IP is handled by **CrowdSec** (`cscli decisions delete`), not this dashboard.
- **🧅 Onion shared (read-only) folder:** over the onion the `dashboard-uploads` list is hidden together with the upload UI. Put files you **want visible** from outside (Tor) into **`shared/`** under the media folder (`~/HackyHappy-ai-share/shared/`) — they always appear in the dashboard's **shared view-only** panel and are **view/download only** (read-only). Add/remove files server-side (e.g. `scp <file> <server>:~/HackyHappy-ai-share/shared/`). Rename via `SECURITY_DASHBOARD_VIEW_DIR` in `.env`.
- **New random onion address:** `cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh` (the old address stops working). More detail: `onion-dashboard/README-ONION-DASHBOARD-KO.md`.

**How to connect over .onion (step by step).** The full flow for reaching the dashboard at its onion address:

1. **Turn it on** — say "turn the onion on" in OpenWebUI chat (or **Workspace → Tools → `security_dashboard_onion` → ⚙️ Valves → check `onion_enabled`**). Serving is OFF by default, so this step is required.
2. **Get the address** — run "onion status" in chat and copy the returned `xxxxx.onion`, or on the server run `cat ~/HackyHappy-OpenWebUI/onion-share/hostname`.
3. **Get the token** — `grep SECURITY_DASHBOARD_TOKEN ~/HackyHappy-OpenWebUI/.env`.
4. **Open it** — in the **Tor Browser**, paste `http://<address>.onion/security/dashboard?token=<token>` (or open the `.onion` and enter the token). A normal browser will not open it.
5. **Turn off / rotate** — say "turn the onion off" when done (recommended). To rotate to a new address: `cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh`.

**Finding the token/secret & troubleshooting.**

- **Dashboard token (access · delete · upload):** `grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env`. Generated at install with `openssl rand -hex 24` — a fixed 48-hex-char random value stored in `.env`. To change it, replace the value in `.env` and run `docker compose up -d security-dashboard openapi-tools` (any URL with the old token stops working immediately). Append it to the URL as `?token=<value>`.
- **If "onion status" returns `401 Unauthorized`:** the tool's `security_api_secret` valve doesn't match the server's `.env` `API_SECRET`. Copy the value from `grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env` into **Workspace → Tools → 보안관제 어니언 대시보드 → ⚙️ Valves → `security_api_secret`** and save (auto-set on a fresh install, manual after an upgrade). `API_SECRET` and `SECURITY_DASHBOARD_TOKEN` are **different values**.
- **By symptom:** `503` = serving OFF (say "turn the onion on"), `401/403` = token mismatch, blank / no connection = check Tor connectivity or the `.onion` address.
- ⚠️ Never put the token/secret values themselves in a public repo, chat, or screenshot. Keep only the **lookup commands** in the README; read the values on your own server.

## One-time setup after installation

A few features need one manual step after install (installation-related configuration only):

- **Pick the chat model.** In the OpenWebUI chat **model picker, select `models/gemini-3.1-flash-lite`** — the recommended default chat model for this build. The phone bot, Browser Agent, and other backends use the same model. (The picker shows it with its connection prefix as `models/gemini-3.1-flash-lite`.)
- **Calendar key.** In OpenWebUI, create an API key under **Settings → Account → API Keys**, paste it into **Workspace → Tools → "Calendar" → ⚙️ Valves → `OPENWEBUI_API_KEY`**, then run "Tell me today's schedule" once in chat so the key is shared with the phone bot. For phone/SMS reminders, also paste the `.env` value of `API_SECRET` into the Calendar valve's `TWILIO_BOT_SECRET`. Prefer an `sk-...` key (JWT `eyJ...` keys expire).
- **Voice engine (if true real-time mode is on).** Set the STT/TTS provider, keys, and voice under **Workspace → Tools → "Voice Engine Settings" → ⚙️ Valves**; changes apply on save.
- **Security Onion Dashboard (optional).** The onion containers and address are created at install, but serving defaults to OFF. Check `onion_enabled` under **Workspace → Tools → "보안관제 어니언 대시보드" (`security_dashboard_onion`) → ⚙️ Valves**, then run "onion status" once in chat to enable onion serving (needs the Tor Browser and `SECURITY_DASHBOARD_TOKEN` from `.env`). The `security_api_secret` valve is set automatically during install.

## Post-install verification

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps
cd "$HOME/HackyHappy-telegram-openwebui-bridge" && docker compose ps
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

Enter these during the relevant install step, or add them later. The **Gemini** key is required; the rest are optional unless you use the matching feature.

- **Google Gemini** (AI, **required**) — [Google AI Studio](https://aistudio.google.com/apikey) → "Get API key" (keys usually start with `AIza...`). Entered once during core install; stored as `GEMINI_API_KEY` and the Docker Secret `secrets/gemini_api_key`, and shared across OpenWebUI, the phone bot, real-time voice, VoiceMem, and the Browser Agent. Default model `gemini-3.1-flash-lite`.
- **Twilio** (phone/SMS, **required** for phone features) — [Twilio Console](https://console.twilio.com) → Account SID and Auth Token on the dashboard; buy a number under **Phone Numbers**. Entered as SID / Token / number during core install.
- **NAVER Maps** (location lookup) — [NAVER Cloud Platform](https://console.ncloud.com) → Maps → request Geocoding and Static Map (API host `maps.apigw.ntruss.com`).
- **NAVER Search API** (Browser Agent search path, **optional**) — NAVER Cloud Platform **API Hub** → Search; Client ID/Secret used as `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET`. If supplied, it is verified during Browser Agent install with a real Search API request (host `naverapihub.apigw.ntruss.com`); if skipped, the Browser Agent still installs and NAVER search becomes available once the keys are added. This is separate from the NAVER Maps keys above.
- **Kakao REST** (station/business names) — [Kakao Developers](https://developers.kakao.com) → your app → REST API key → enable Kakao Map.
- **Google Maps Static** (satellite map images) — [Google Cloud Console](https://console.cloud.google.com) → enable **Maps Static API**.
- **Cloudflare Tunnel token** (public HTTPS, no port forwarding) — not an API key but a tunnel token. In the [Cloudflare dashboard](https://one.dash.cloudflare.com) → **Zero Trust → Networks → Tunnels → Create a tunnel**, add a public hostname pointing to your local service **`http://localhost:80` (nginx)**, and copy the issued token. **Do not point it at OpenWebUI (`:3000`)** — nginx does the path-based routing (`/`→OpenWebUI, `/telegram-webhook`→the bridge, `/voice`·`/respond`→Twilio), so a tunnel straight to `:3000` makes the Telegram and Twilio webhooks fail with `405 Method Not Allowed`. The core installer can set this up during install. Needed for the external-facing features (phone, real-time, Telegram Bridge, video) when you don't have your own public domain — handy on a local PC/WSL2.

> Treat every key and the tunnel token like a password; revoke and rotate if exposed. The Google (Gemini / Maps) keys are tied to billing — restrict them and set budget alerts.

## Safety boundaries

- The installer **never** runs a Docker-wide reset or deletes containers/volumes, and **stops** if an existing install path or running containers are detected.
- The OpenWebUI **health gate** between the core and the following steps is read-only: if `/health` is slow it restarts `open-webui` once (`--no-deps`, no DB change) and runs a **read-only** alembic diagnosis. It never stops the database or deletes `alembic_version` revisions automatically; a multi-head case only prints a safe, manual recovery procedure for the administrator.
- The **Gemini index fix** is a non-destructive overlay: it extracts the running image's `middleware.py` read-only, patches and compile-checks it, mounts it read-only via the `.env` `COMPOSE_FILE` chain, and restarts only `open-webui`. If any step fails — including a version whose anchors don't match — nothing is mounted and the core is left exactly as it was; the base compose file is never edited.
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
├── components/
│   ├── HackyHappy-Browser-Agent-v1.0/        # Browser Agent install + source (Gemini / browser-use)
│   ├── HackyHappy-Telegram-Bridge-v1.0.0/    # Standalone Telegram Bridge component
│   └── OpenWebUI-Gemini-Index-Fix/           # Non-destructive overlay: Gemini tool_call index fix
└── onion-dashboard/                          # Security onion dashboard add-on (security-dashboard · tor-dashboard · enable/rotate scripts)
```

Core install output (`~/HackyHappy-OpenWebUI/`) includes `docker-compose.yml`, `.env`, `twilio-bot/` (`ai_config.py`), `tools-api/`, `security-monitor/`, `coturn/`, `realtime-voice/`, `security-dashboard/` · `tor-dashboard/` · `onion-share/` (security onion dashboard), and `secrets/` (including `gemini_api_key`).

## Appendix — Twilio number keep-alive (optional)

The `HackyHappy/keepalive/` folder is an **appendix**, not part of the main install. Twilio may reclaim a phone number left unused for a month; this utility places a few short calls monthly to keep the number marked "in use." Only install it **if you need it** — read `HackyHappy/keepalive/KEEPALIVE.md` ([한국어](https://github.com/hackyhappy-labs/HackyHappy/blob/main/keepalive/KEEPALIVE_ko.md)) first, then:

```bash
cd HackyHappy/keepalive
chmod +x setup_keepalive.sh
./setup_keepalive.sh    # prompts for the Twilio number, your phone, SID/Token, etc.
```

## Appendix — Gemini API key: how it's wired and how to change it

**Get a key:** Google AI Studio → <https://aistudio.google.com/apikey> → "Get API key". Keys usually start with `AIza...`.

In this build the installer **wires Gemini for you** from the single key you enter during the core install — you normally don't need to add it anywhere by hand. The two places it lands are independent:

### A) OpenWebUI chat — configured automatically (OpenAI-compatible)

The core installer points OpenWebUI at Google's OpenAI-compatible endpoint in `.env`:

```
OPENAI_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
OPENAI_API_KEY=<your Gemini key>
```

So Gemini models are available in the selector out of the box — `OPENAI_API_KEY` here is just OpenWebUI's compatibility-layer variable and holds the same Gemini key. If you want to add or adjust a connection manually, use Admin → **Settings → Connections → OpenAI** → ➕ Add Connection with the URL above and your Gemini key.

> 💬 **Chat model:** in the chat model picker, select **`models/gemini-3.1-flash-lite`** (the recommended default chat model for this build).

> ⚠️ Gemini's OpenAI-compatible streaming omits the tool-call `index`, which otherwise prevents OpenWebUI from collecting tool-calls. The bundled **`[1.7/4]` OpenWebUI Gemini Index Fix** overlay patches `middleware.py` to handle this, so Browser Agent and other tool-calls work in chat. Apply it standalone with:
> ```
> OWUI_DIR=$HOME/HackyHappy-OpenWebUI bash components/OpenWebUI-Gemini-Index-Fix/install-owui-gemini-index-fix.sh
> ```
> Roll back by removing only the `docker-compose.owui-gemini-fix.yml` entry from `.env`'s `COMPOSE_FILE`, then `docker compose up -d --no-deps open-webui`.

### B) Browser Agent — configured automatically from the core `.env`

The Browser Agent reads the same Gemini key from the environment the core wrote, using `browser-use` native Gemini:

```
LLM_PROVIDER=google
GEMINI_API_KEY=<your Gemini key>     # the installer also mirrors this to GOOGLE_API_KEY
GEMINI_MODEL=gemini-3.1-flash-lite   # change to another Gemini model if you like
```

To change the model, edit `~/HackyHappy-OpenWebUI/.env` and apply:

```
cd ~/HackyHappy-OpenWebUI && docker compose up -d browser-agent
```

> The Browser Agent uses `browser-use` native `ChatGoogle` (and `langchain-google-genai` for text orchestration), which preserves Gemini 3's tool-call metadata path.

> 🔒 Treat the Gemini key like a password — never commit it to GitHub or paste it into public chats/screenshots.

## License and responsibility notice

Review every script before running it (`./install.sh --check` helps), and check the terms and charges of each external service (Twilio, Telegram, Google Gemini). See `HackyHappy/LICENSE`.

> ⚠️ This package uses **billable external services** (phone calls, SMS, AI APIs). Excessive calls can cause unexpectedly high charges — monitor usage and costs regularly.

> 🔒 The **installer/operator is solely responsible** for security during installation and operation (firewalls, access permissions, secret handling, server security) and for all legal responsibility regarding call recordings and consent/compliance. The developer accepts no responsibility in this regard.

---

## Where to find keys / secrets

Locations of the various keys and tokens after install. All folders use the **`HackyHappy-` prefix**, so it is `~/HackyHappy-OpenWebUI`, not `~/OpenWebUI`.

```bash
# 1) OpenWebUI core — Gemini key / API Key / secret key / security dashboard token
grep -E 'GEMINI_API_KEY|OPENWEBUI_API_KEY|WEBUI_SECRET_KEY|SECURITY_DASHBOARD_TOKEN' ~/HackyHappy-OpenWebUI/.env

# 2) Telegram Bridge — dashboard token (INTERNAL_API_SECRET) / Bot Token / Webhook Secret
grep -E 'INTERNAL_API_SECRET|TELEGRAM_BOT_TOKEN|WEBHOOK_SECRET' ~/HackyHappy-telegram-openwebui-bridge/.env

# 3) Reservation addon — user/admin API tokens (stored as files)
ls -1 ~/HackyHappy-reservation-addon-*-token.txt
cat ~/HackyHappy-reservation-addon-user-token.txt
```

| Key | Location |
|---|---|
| Gemini API Key | `~/HackyHappy-OpenWebUI/.env` → `GEMINI_API_KEY` (also as Docker Secret `secrets/gemini_api_key`) |
| OpenWebUI API Key | `~/HackyHappy-OpenWebUI/.env` → `OPENWEBUI_API_KEY` |
| Security dashboard token | `~/HackyHappy-OpenWebUI/.env` → `SECURITY_DASHBOARD_TOKEN` (local/onion dashboard access · upload · delete) |
| Telegram dashboard access token | `~/HackyHappy-telegram-openwebui-bridge/.env` → `INTERNAL_API_SECRET` |
| Reservation addon tokens | `~/HackyHappy-reservation-addon-user-token.txt` / `-admin-token.txt` |

> Not sure which key? Scan both `.env` files at once: `grep -rniE 'SECRET|API_KEY|TOKEN' ~/HackyHappy-OpenWebUI/.env ~/HackyHappy-telegram-openwebui-bridge/.env`. Never expose keys or tokens publicly.
