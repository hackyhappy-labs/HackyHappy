# HackyHappy Labs — OpenWebUI + Twilio AI Phone Assistant + Telegram + Browser Agent + WebRTC + AI Security Monitoring

**English** · [한국어](README_ko.md)

A Docker-based, self-hosted installation package that integrates **OpenWebUI**, an **AI phone assistant (Twilio)**, **calendar integration**, **Telegram**, an **AI browser agent**, **self-hosted 1:1 WebRTC video calls**, and **AI security monitoring**. The stack is installed together with Docker, includes security hardening, and supports Korean, English, Japanese, and Chinese.

> **In a nutshell** — Ask “What’s on my schedule today?” by phone, chat, Telegram, or browser. Only administrators can access sensitive features. Calls from unknown numbers are blocked in Personal mode or handled by the AI in Customer mode.

> ⚠️ **Version notice — read first:** This HackyHappy Labs package is maintained against **OpenWebUI 0.9.6**. If you need a different or newer release, visit the [official OpenWebUI GitHub repository](https://github.com/open-webui/open-webui) to upgrade manually or check compatibility. Newer releases may change UI elements or APIs and affect tool registration or calendar behavior.

---

## Table of Contents

- [Key Features](#key-features)
- [🧾 Reservation Add-on — Unified Reservation Workflow](#-reservation-add-on--unified-reservation-workflow)
- [Two Operating Modes](#two-operating-modes)
- [Requirements](#requirements)
- [Installation](#installation)
- [Calendar Setup](#calendar-setup)
- [Call Authentication and Security](#call-authentication-and-security)
- [Call Features: Barge-in and Operator Transfer](#call-features-barge-in-and-operator-transfer)
- [True Real-Time Call Assistant (Media Streams)](#true-real-time-call-assistant-media-streams)
- [Real-Time Whispering: Instructions During a Call](#real-time-whispering-instructions-during-a-call)
- [Voice Engine Configuration (STTTTS Valves)](#voice-engine-configuration-stttts-valves)
- [🧠 Memory Anchor: Call Recall and Proactive Calls](#-memory-anchor-call-recall-and-proactive-calls)
- [🧠🧠 VoiceMem Dual-Brain Architecture](#-voicemem-dual-brain-architecture)
- [📍 Location Lookup (NAVER + Kakao + Google)](#-location-lookup-naver--kakao--google)
- [🛰️ GPS Location Sharing (Elderly Safety)](#️-gps-location-sharing-elderly-safety)
- [📹 1:1 Video Calls (Self-Hosted WebRTC)](#-11-video-calls-self-hosted-webrtc)
- [🛡️ AI Security Monitoring (SSH, Nginx, CrowdSec)](#️-ai-security-monitoring-ssh-nginx-crowdsec)
- [Automatic Ollama Embedding Setup (WSL2)](#automatic-ollama-embedding-setup-wsl2)
- [Monthly Call-Time Limit (Cost Protection)](#monthly-call-time-limit-cost-protection)
- [Automatic Twilio Configuration](#automatic-twilio-configuration)
- [Cloudflare Tunnel Setup (External HTTPS Access)](#cloudflare-tunnel-setup-external-https-access)
- [How to Use Each Channel](#how-to-use-each-channel)
- [Installation Verification](#installation-verification)
- [Troubleshooting and Recurrence Prevention](#troubleshooting-and-recurrence-prevention)
- [Security](#security)
- [Project Files](#project-files)
- [FAQ](#faq)
- [License and Contributions](#license-and-contributions)

---

## Key Features

| Feature | Description |
|---|---|
| 📞 AI phone assistant | Make and receive calls through Twilio, have voice conversations, and send SMS messages. |
| 🎙️ True real-time call assistant | Immediate **barge-in while the other person is speaking**, using Twilio Media Streams. Deepgram (STT) + ElevenLabs (TTS); switch engines through the valve settings. |
| 🤫 Real-time whispering | While the AI is on a call, an administrator can tell it **“Say this”** through Telegram or the app; the AI naturally incorporates the instruction into its next utterance. |
| 🧠 Memory Anchor | Store call content as embeddings by phone number. On a later call, automatically recall past memories from similar times of day or weather to guide the conversation. Optionally suggest proactive check-in calls when conditions match. |
| 🧠🧠 VoiceMem dual brain | The memory engine supporting Memory Anchor. Stores and recalls call memories in two streams: **Left Brain (facts and structure: who, when, what)** and **Right Brain (emotion and context: mood and associations)**. Optional feature. Factual memories use VoiceMem's local E5-family embeddings together with OpenAI LLM analysis; emotion/personality profiles accumulate separately as JSON. |
| 📍 Location lookup (NAVER + Kakao + Google) | During a check-in call, ask for the other person's location **after obtaining consent**, then send the verbally provided location and a map image to Telegram. NAVER geocoding handles street/lot addresses; Kakao Local searches station, business, and building names. Map images use Google hybrid satellite imagery, falling back to a NAVER standard map if no Google key is configured. No covert phone GPS collection. |
| 🛰️ GPS location sharing (elderly safety) | Send the person a location-sharing link by phone and SMS. If they open it and **personally tap Allow**, their live GPS location is sent to the administrator through Telegram and SMS. This link-and-browser-permission flow addresses the technical limitation that a phone call alone cannot retrieve GPS. Five safeguards: random token, one-time use, expiry, HTTPS, and binding to the recipient's number. |
| 📹 1:1 video calls | Two-person audio/video calls using self-hosted WebRTC. Send an invitation SMS and an AI 안내 call using a contact name or phone number; show the administrator a participation link that opens in a new tab. The invitation expires if both parties have not joined within 10 minutes. Once connected, the call has no time limit; the session ends when either party leaves. No external Jitsi service or external meeting JavaScript SDK. |
| 🛡️ AI security monitoring | Inspect Docker service status, SSH authentication logs, Nginx JSON audit logs, and CrowdSec detections/decisions. Store security events in SQLite; send HIGH/CRITICAL Telegram alerts; automatically call the administrator through Twilio only for verified CRITICAL service failures. IP unban uses a request-and-administrator-approval workflow. |
| 📇 Smart contacts | Send texts and make calls by contact name (automatic number lookup), edit/delete contacts, and browse contacts 15 at a time. |
| 📅 Calendar (view/create/update/delete) | View, create, **update, and delete** events. Phone and SMS reminders are automatically rescheduled when event times change. |
| ✋ Barge-in | If someone interrupts while the AI is speaking, it stops immediately and focuses on the new question. |
| ☎️ Operator transfer | Directly connect to the administrator (a person) using keypad 0 or a spoken request; each option can be toggled independently. |
| ⏱️ Monthly call-time limit | Limit monthly inbound call usage for the administrator (300 minutes by default). Telegram warning at 90%, block calls after the limit, reset on the 21st of each month. |
| 💬 Telegram bot | Chat with OpenWebUI through Telegram, index files, schedule tasks, process **voice messages (STT)**, and display source links for search results. |
| 🤖 Browser agent | AI navigates websites, captures screenshots, and extracts data. |
| 📚 RAG | Answer questions using uploaded documents. |
| 🔒 Security hardening | Container hardening, Docker Secrets, CVE patches, phone-number-based call authentication, and **phone-number privacy protection**. |
| 🧾 Reservation add-on | Manage hotel, restaurant, hospital/clinic, KTX, and SRT requests through a common workflow with user confirmation, administrator approval where required, status tracking, and provider evidence. Live booking depends on each provider integration. |
| ⚡ Automatic Twilio setup | Automatically configure Voice, SMS, and Status Callback URLs through the Twilio API during installation. |

## 🧾 Reservation Add-on — Unified Reservation Workflow

HackyHappy includes a separately packaged **reservation add-on** designed to manage different reservation requests through one common workflow instead of maintaining a separate task system for every provider category.

### What it does

- **Natural-language requests:** Ask for a hotel, restaurant, hospital/clinic, KTX, or SRT reservation in OpenWebUI chat. The assistant interprets the request and identifies the information still needed.
- **Information gathering:** The assistant can ask follow-up questions for missing details such as date, time, party size, route, passenger count, room/appointment details, or contact information, depending on the request type.
- **User confirmation before submission:** Review the interpreted request and confirm it before it is submitted as a reservation task. A draft or incomplete request is not a completed reservation.
- **Common task and status management:** Keep reservation requests, ownership, status changes, and processing history in the add-on's common reservation workflow.
- **Administrator approval:** Where approval is required, an administrator reviews the request and the relevant quote/conditions before authorizing the next step. A request for approval is not itself approval.
- **Evidence and reference tracking:** Record provider/source details, quote conditions, reservation references or confirmation evidence when those are actually returned by an integrated provider.
- **History and reporting:** Review the current status and audit history of a reservation task. The add-on can distinguish a request being received or approved from a provider-confirmed completion.
- **OpenWebUI integration:** The release includes an OpenWebUI tool integration so the assistant can use the reservation workflow from chat, subject to the configured API credentials and tool registration.

### How to use it in OpenWebUI

1. Open an OpenWebUI chat where the reservation tool is enabled.
2. Describe the reservation in ordinary language, for example:
   - `Find a hotel in Busan for December 12–14 for two adults.`
   - `I need a table for four at a restaurant in Seoul tomorrow at 7 PM.`
   - `Help me arrange a hospital appointment next Tuesday morning.`
   - `Find a KTX ticket from Seoul to Busan for one passenger on December 15.`
   - `Check SRT options from Suseo to Busan for two passengers.`
3. Answer the assistant's follow-up questions. Check the date, time, location/route, party size or passenger count, and any other displayed conditions.
4. Review the complete request and explicitly confirm submission when prompted. Do not confirm information that is incorrect.
5. If the workflow requires administrator approval, wait for the administrator's decision. Approval authorizes only the stated next step; it does not prove that a provider has accepted or completed the reservation.
6. Ask for the task status or history using the reservation reference/task identifier shown by the system. Keep the provider's actual confirmation number or evidence when one is returned.

Example follow-up prompts:

- `Show me the status of my reservation request.`
- `Show the history and approval status for this request.`
- `I need to correct the date; show me the request details first.`

### Important limits

The add-on is the **common reservation workflow and control layer**. Actual availability checks, booking, ticket issuance, appointment confirmation, cancellation, or payment depend on the provider adapter and credentials that are implemented and configured for that provider. A search result, estimated quote, draft, approval, or locally recorded status must not be presented as a confirmed booking unless the provider has returned confirmation evidence.

Provider categories such as hotels, restaurants, hospitals, KTX, and SRT are supported as reservation request types in the common workflow; this does **not** mean every provider is already connected for live booking. Unconnected or mock providers do not make real reservations. Payment and other irreversible actions require their own explicit authorization and supported integration.

### Installation and configuration

**Do not use the main HackyHappy installer to install this add-on.** The reservation add-on is distributed separately. For prerequisites, environment variables, installation, OpenWebUI tool registration, service checks, updates, backups, and troubleshooting, follow the English VPS installation guide:

[**Reservation Add-on VPS Installation Guide (English)**](https://github.com/hackyhappy-labs/HackyHappy/blob/main/reservation-addon-release/VPS-INSTALL-EN.md)

Read the guide and review the installation scripts before running them. Keep the add-on's `.env` file private; never commit API keys, tokens, passwords, or other secrets to GitHub. The add-on is intended to run alongside HackyHappy without deleting or resetting the existing HackyHappy containers, networks, volumes, or databases.

---

---

## Two Operating Modes

The system operates in either **Personal** or **Customer** mode, depending on its intended use.

| Mode | Purpose | What happens when an unknown number calls? | Calendar and commands |
|---|---|---|---|
| **Personal (`personal`)** | Check-ins with acquaintances and delegated phone assistant | AI responds in a friendly check-in style (no operator-transfer prompt). | Administrators only |
| **Customer (`customer`)** | Customer support | AI handles a general support conversation (operator transfer via 0 is enabled by default). | Administrators only; customers cannot access them |

> In both modes, **sensitive features such as Calendar, SMS, and commands are restricted to administrators** (the phone numbers entered during installation). Even if a customer says “What’s on today’s schedule?” in Customer mode, the customer cannot access the calendar.

### Selecting a mode during installation and switching later

The script `HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh` asks what the installation is for **before doing anything else**.

```
🎯 What will this installation be used for?
   1) Customer support (Customer)
   2) Personal AI assistant (Personal)
Select (1/2) [default: 1=Customer support]:
```

- **1 (or Enter)** → Install in Customer mode.
- **2** → Install as a Personal AI assistant.

The selected value is written to **`SERVICE_MODE`** in `twilio-bot/ai_config.py`. After installation, you can switch between the two modes **without reinstalling** by changing this one setting.

```bash
# Move to the actual project directory created by the installer
cd ~/HackyHappy-OpenWebUI

# Check the current setting
grep -n '^SERVICE_MODE' twilio-bot/ai_config.py

# Change the service mode
nano twilio-bot/ai_config.py
# Change the value on this line as desired:
# SERVICE_MODE = "customer"   # Customer support
# SERVICE_MODE = "personal"   # Personal assistant

# Save, then restart the Twilio Bot container
docker compose restart twilio-bot

# Check the restart status
docker compose ps twilio-bot
```

Changing `SERVICE_MODE` adjusts the following settings as a group:

| Setting | `customer` | `personal` |
|---|---|---|
| Incoming-call response style | Customer support | Friendly check-in |
| Default greeting | Support greeting | Check-in greeting |
| Operator prompt for keypad 0 (`OPERATOR_HINT_ENABLED`) | ON | OFF |
| AI role label (`AI_ROLE`) | Customer support assistant | Personal phone assistant |
| Phone RAG search scope | Separate search (follows `.env` default) | Automatically switches to unified search (same documents for phone, web, and Telegram) |
| Proactive calls (Memory Anchor) | Disabled by default | Can be enabled (`MEMORY_AUTOCALL_ENABLED`) |

> `SERVICE_MODE` changes the **default bundle** for response style, greeting, and operator prompt. You can fine-tune each feature (operator transfer, proactive calls, etc.) individually in `ai_config.py`. Explicit individual settings take precedence.

> **Automatic phone RAG scope switching:** Even if installed with separate search, changing to `SERVICE_MODE = "personal"` automatically switches the phone bot to unified search (phone, web, and Telegram reference the same documents), without editing `.env`. In `customer` mode, the `.env` default selected during installation remains in effect. Apply the change with `docker compose restart twilio-bot`.

---

## Requirements

- **OS:** Ubuntu 22.04+ (including WSL2) or Linux with Docker support.
- **Docker** and Docker Compose.
- **OpenWebUI 0.9.6 baseline** (the final installer pins the `v0.9.6` image; check compatibility separately for other versions).
- **Twilio account** (phone number, Account SID, Auth Token) for phone features.
- (Optional) Telegram Bot Token for Telegram integration.
- (Optional) Groq / OpenAI / Claude / Gemini API key for AI models.
- (Optional) VoiceMem — requires a real OpenAI API key (`sk-...`), **not a Groq key**. Embeddings use a local E5-family model inside the container; call analysis uses the OpenAI API. When enabled, the `twilio-bot` memory limit is raised to 8 GB, so ensure sufficient RAM. When disabled, the existing Qdrant memory system is used as a fallback.

### How to obtain a GroqCloud model API key

To use **AI mode `2=Groq` (direct Groq connection)** during HackyHappy installation, you need a GroqCloud API key. Create it in the official GroqCloud console.

1. Visit the [GroqCloud Console](https://console.groq.com/) and create an account or sign in.
2. Open the [API Keys page](https://console.groq.com/keys).
3. Click **Create API Key**, enter a key name (for example, `HackyHappy-VPS`), and create it. Your organization or project permissions may restrict key creation.
4. Copy the secret key as soon as it is displayed and store it somewhere safe, such as a password manager. You may not be able to view the full key again, so save it before closing the page. Keys usually begin with `gsk_`.
5. When the HackyHappy main installer asks for **Groq API Key**, paste the key. If you skip this step, direct Groq access is disabled. Even if you selected AI mode `2`, the installer automatically switches to OpenWebUI mode when no key is supplied.

**Security notes**

- Treat the Groq API key like a password. Do not put it in the README, GitHub repository, screenshots, public chats, or source code.
- The installer stores the supplied key as the Docker Secret `secrets/groq_api_key` and uses it for Groq API calls. If you suspect exposure, revoke the key on the [GroqCloud API Keys page](https://console.groq.com/keys) and create a new one.
- Check usage, request limits, and currently available models in [GroqCloud Usage](https://console.groq.com/usage), the [Rate Limits documentation](https://console.groq.com/docs/rate-limits), and the [Models documentation](https://console.groq.com/docs/models). Free/paid terms and limits may vary by account and over time.
- **VoiceMem does not use a Groq API key.** Enabling VoiceMem requires a separate, real OpenAI API key.

---

## Installation

### Step 1 — Main installation (OpenWebUI + phone assistant + calendar)

A **single script installs both Personal and Customer modes**. It asks which mode to use on the first screen.

```bash
wget https://YOUR-HOST/HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh
less HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh    # Review before running
chmod +x HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh
./HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh
```

The installer asks you to select the purpose **first** (see [Two Operating Modes](#two-operating-modes) for details).

```
🎯 What will this installation be used for?
   1) Customer support (Customer)
   2) Personal AI assistant (Personal)
```

> In this final script, selecting **2 (Personal)** installs Personal mode. A separate administrator-only installation script is not included in this final script.

The installer prompts for the following values, in order:

| Item | Example | Description |
|---|---|---|
| **Service mode** | `1` / `2` | **Asked first** — 1=Customer, 2=Personal. Sets `SERVICE_MODE` in `ai_config.py`; can be changed later. |
| Your phone number | `+821012345678` | **Administrator number** (authorized to call the bot). Multiple numbers can be comma-separated. |
| Twilio details | SID / Token / number | Required for phone features. |
| Server domain | `https://yourdomain.com` | Used for Twilio webhooks. |
| Administrator email / password | — | OpenWebUI login credentials. |
| AI mode | `2` | 1=OpenWebUI, 2=Groq, 3=Forwarding. |
| Contacts | `Name,+821011112222` | People the bot can **call** (unrelated to caller authorization). |
| RAG search mode | `1` / `2` | 1=Unified, 2=Separate. Default recommendation follows service mode (Personal→Unified, Customer→Separate). |
| True real-time mode | `y` / `N` | `y` asks for Deepgram and ElevenLabs keys (paid services). `N` (default) keeps the existing mode; it can be enabled later. |
| Telegram reports | `y` / `N` | `y` asks for the bot token and chat ID so check-in and incoming-call reports are sent through Telegram as well as SMS. `N` (default) sends SMS reports only. |
| NAVER location lookup | `y` / `N` | `y` asks for NAVER Maps Client ID/Secret and enables location lookup and map reports during check-in calls. You can then optionally enter a Kakao REST API key (station/business search) and Google Maps API key (satellite map). `N` (default) disables location features. |

> **Set a 6-digit administrator PIN.** During installation, enter one at the “Enter 6-digit administrator PIN” prompt, or press Enter to generate one automatically (the generated PIN is displayed; write it down). This PIN is checked only for **sensitive commands** during a call (saving contacts, placing calls, sending texts, and scheduling). It is not requested for ordinary conversation or read-only requests such as “What’s on today?” One successful authentication remains valid for the rest of that call. See [Call Authentication and Security](#call-authentication-and-security).

> **🎙️ True real-time mode is optional.** If you enter `N` (or press Enter) at “Enable true real-time mode? (y/N)”, installation proceeds with the **existing call mode**. You can enable it later by setting `REALTIME_MODE=true` in `.env`. See [True Real-Time Call Assistant](#true-real-time-call-assistant-media-streams).

> **📨 Telegram reports are optional.** Enter the requested values at “Configure Telegram report notifications? (y/N)” to receive call reports in Telegram too. SMS reports continue to work if you skip this. See the Telegram section under [How to Use Each Channel](#how-to-use-each-channel).

> **📍 Location lookup is optional.** Answer `y` to “Enable NAVER map location lookup?” and enter the NAVER Maps keys. You can optionally add a Kakao REST API key to search station and business names. Location reports are sent to Telegram with a map image, so enabling Telegram reports as well is recommended if you plan to use this feature. See [Location Lookup](#-location-lookup-naver--kakao--google).

When installation finishes, the full stack—including OpenWebUI, the phone bot, RAG, and the real-time voice server—starts automatically, and **16 tools are registered automatically**. In addition to the existing tools, the 14th GPS location-sharing tool, 15th 1:1 video-call invitation tool, and 16th HackyHappy AI security-monitoring tool are registered.

### Step 2 — Browser agent (optional)

```bash
chmod +x setup-browser-agent-calendar-naver-search-api-only-hackyhappy-paths.sh
./setup-browser-agent-calendar-naver-search-api-only-hackyhappy-paths.sh
```

### Step 3 — Telegram bot (optional)

```bash
chmod +x setup-telegram-bridge-calendar-hackyhappy-paths.sh
./setup-telegram-bridge-calendar-hackyhappy-paths.sh
```

> Steps 2 and 3 are optional components distributed separately from the main installer; the main script does not automatically download or generate these files. Confirm that the files are included in the repository, then run them **after Step 1**. The Calendar tool must already be registered in OpenWebUI.

---

## Calendar Setup

The Calendar tool is **registered automatically** during installation, but you must enter an API key once before using it.

### One-time setup

1. Sign in to OpenWebUI as administrator → **Settings → Account → API Keys** → create an API key.
2. Add today's events in **Calendar** on the left.
3. Go to **Workspace → Tools → “Calendar (Today's Schedule)” → ⚙️ Valves** → enter the key in `OPENWEBUI_API_KEY` → Save.
4. In chat, run **“Tell me today's schedule” once**. ← This step is essential.
5. “Tell me today's schedule” will now work over phone and Telegram too.

> **Step 4 is important.** At this point, the key is saved in a shared folder so the phone bot can read the calendar too.

**Finding the `OPENWEBUI_API_KEY` value:**

Normally, create the key on the web through **Settings → Account → API Keys**. However, if the installer generated a value and placed it in `.env`, you can inspect it directly on the server:

```bash
# Find the OpenWebUI API key in .env (paste this value into the valve)
grep OPENWEBUI_API_KEY ~/HackyHappy-OpenWebUI/.env
```

Example output:

```
OPENWEBUI_API_KEY=eyJhbGciOi...   (JWT token) or  sk-...
```

Copy the value after `=` and paste it into the Calendar valve's `OPENWEBUI_API_KEY` field, then save. (Enter the same value in the Browser Agent tool valve as well.)

> If this value is missing or empty in `.env`, it has not been issued there yet. Create it on the web as described in Step 3 above. If the issued key starts with `eyJ...` (JWT), it can expire; the `sk-...` format is recommended for long-term use. See [API Key Formats](#api-key-formats).

### Receive calendar reminders by phone and SMS (`TWILIO_BOT_SECRET`)

To set an event reminder for “N minutes before” and receive it **by phone or SMS**, enter the `.env` value of **`API_SECRET`** in the Calendar tool valve's `TWILIO_BOT_SECRET` field. (If left empty, phone/SMS reminder scheduling is skipped.)

**Finding `API_SECRET`:**

```bash
# Find API_SECRET in .env (paste this value into the valve)
grep API_SECRET ~/HackyHappy-OpenWebUI/.env
```

Example output:

```
API_SECRET=abcd1234efgh5678...
```

Copy the value after `=` (for example, `abcd1234...`) and paste it into:

**Workspace → Tools → “Calendar (View/Create/Update/Delete)” → ⚙️ Valves → `TWILIO_BOT_SECRET`**.

> Summary: the Calendar tool valve needs **two keys**:
> - `OPENWEBUI_API_KEY` ← API key issued by OpenWebUI (for calendar lookup).
> - `TWILIO_BOT_SECRET` ← `.env` value of `API_SECRET` (for scheduling phone/SMS reminders).

### API key formats

- `sk-...` — **Recommended** (does not expire).
- `eyJ...` (JWT token) — works, but **expires**, so it is not recommended.

> If a JWT key expires, the phone assistant tells you that the key may have expired and asks you to configure a new one. It does not invent calendar events.

### Where to enter keys for each channel

| Channel | Access method | Where to enter the key |
|---|---|---|
| Chat | Call the “Calendar (Today's Schedule)” tool directly | That tool's valve |
| Phone | Detect “today's schedule” keyword → look up using shared key | Receives the key shared through chat |
| Telegram | All tools are enabled automatically, including Calendar | Receives the key shared through chat |
| Browser agent | Methods of the “AI Browser Agent” tool | **Enter separately in that tool's valve** (`OPENWEBUI_API_KEY`) |

> Only the Browser Agent needs the same key entered one more time in its own valve because it is an independent tool. Use the **`OPENWEBUI_API_KEY`** field, not `BROWSER_AGENT_API_KEY` or `LLM_API_KEY`.

### Browser agent access key (`BROWSER_AGENT_API_KEY`)

The authentication key used to access the Browser Agent service or for a tool to call the agent is generated automatically in `.env` during installation. To view it:

```bash
# View the AI Browser Agent API key
grep BROWSER_AGENT_API_KEY ~/HackyHappy-OpenWebUI/.env
```

Example output:

```
BROWSER_AGENT_API_KEY=xyz9876abcd...
```

Copy the value after `=`. This is **different from** `OPENWEBUI_API_KEY`, which is used for calendar lookup.

### Check the OpenWebUI API key on the server (`OPENWEBUI_API_KEY`)

This is the key to enter in the `OPENWEBUI_API_KEY` field of the Calendar and Browser Agent tool valves. Normally, it is created on the web through **Settings → Account → API Keys**. If the installer automatically generated it and placed it in `.env`, you can inspect it on the server:

```bash
# Find the OpenWebUI API key in .env
grep OPENWEBUI_API_KEY ~/HackyHappy-OpenWebUI/.env
```

Example output:

```
OPENWEBUI_API_KEY=eyJhbGciOi...   (JWT token) or  sk-...
```

Copy the value after `=` and paste it into **Workspace → Tools → Calendar/Browser Agent → ⚙️ Valves → `OPENWEBUI_API_KEY`**. Use the **same value** in both tools.

> If this value is missing or empty in `.env`, create a new key through **Settings → Account → API Keys** on the web, then enter it in both tool valves. If the key starts with `eyJ...` (JWT), it expires; `sk-...` is recommended for long-term use. See [API Key Formats](#api-key-formats).

> Summary: three keys you may commonly need to find in `.env`:
> - `OPENWEBUI_API_KEY` — issued by OpenWebUI (for calendar lookup; may not be present in `.env`).
> - `API_SECRET` — phone bot secret (enter it as `TWILIO_BOT_SECRET` to schedule calendar reminders).
> - `BROWSER_AGENT_API_KEY` — for access to the Browser Agent.

---

## Call Authentication and Security

### Call authentication — registered administrator numbers + 6-digit PIN for sensitive commands

Call authentication has two stages:

1. **Number verification** — Only calls from registered administrator numbers (`ADMIN_NUMBERS`) receive administrator privileges. In Personal mode, unknown numbers are blocked immediately. In Customer mode, they are connected to the general AI support flow.
2. **PIN verification (sensitive commands only)** — Even an administrator is asked for the 6-digit PIN only when executing a **sensitive command** (saving a contact, placing a call, sending an SMS, or scheduling). The PIN is not requested for ordinary conversation or read-only requests such as “What’s on today?” One successful PIN check is valid for the remainder of that call.

Set the PIN yourself during installation or press Enter to generate one automatically. **Three incorrect attempts lock the PIN for 30 minutes** (it unlocks automatically).

**Why this design:** Number verification filters out outsiders, but caller-ID spoofing is possible. The PIN adds another layer for sensitive commands that can spend money or expose information. Read-only requests and casual conversation do not require a PIN, keeping normal use convenient.

> To disable PIN checks, set `ADMIN_PIN_REQUIRED = False` in `ai_config.py` and run `docker compose restart twilio-bot`. Registered administrator numbers will then be able to execute sensitive commands without a PIN. ⚠️ This is not recommended: if caller ID is spoofed, an attacker may impersonate an administrator and trigger calls, texts, or bookings.

### Administrator numbers vs. contacts — do not confuse them

| Type | Meaning | Permission/direction |
|---|---|---|
| **Administrator number** (`ADMIN_NUMBERS`) | Your number entered during installation | Authorized to **call the bot** |
| **Contact** | A person saved in chat, such as “Kim Cheolsu” | A person the bot can **call** |

> Saving “Kim Cheolsu” as a contact does not allow Kim to call the bot; in Personal mode, that call will be blocked. To let Kim call the bot, add Kim's number to **administrator numbers**.

### Add or change administrator numbers

```bash
cd ~/HackyHappy-OpenWebUI
read -p "Administrator numbers (e.g. +821012345678,+821099998888): " NEW_ADMINS
sed -i "s/ADMIN_NUMBERS=.*/ADMIN_NUMBERS=$NEW_ADMINS/" .env
docker compose up -d twilio-bot
```

---

## Call Features: Barge-in and Operator Transfer

Adjust call naturalness and human handoff in `ai_config.py`. After editing, apply changes with `docker compose restart twilio-bot`.

### Barge-in

If the other person interrupts while the AI is speaking, the AI stops immediately, acknowledges the interruption, and focuses on the new question. This makes the conversation feel more like a human phone call.

| Setting | Default | Description |
|---|---:|---|
| `BARGEIN_THRESHOLD` | `0.6` | Sensitivity (0–1). Higher values make interruption detection more responsive. `0.4` is less sensitive (recommended in noisy environments). |
| `BARGEIN_MIN_SECONDS` | `3.0` | Ignore interruptions shorter than this duration. |
| `BARGEIN_ENABLED` | `True` | Set to `False` to disable barge-in handling. |
| `BARGEIN_NOTE` | (instruction) | AI response style when interrupted. |

> In noisy environments, background noise may stop the AI. Lower `BARGEIN_THRESHOLD` to `0.4` or set `BARGEIN_ENABLED = False`.

### Operator (human) transfer — keypad 0 / voice

The two ways for an external caller to reach a person (the administrator) while speaking with the AI can be enabled or disabled independently.

| Setting | Default | Description |
|---|---:|---|
| `OPERATOR_TRANSFER_ENABLED` | `True` | Transfer by pressing keypad **0**. |
| `OPERATOR_VOICE_ENABLED` | `True` | Transfer by saying “operator” (or configured phrase). |
| `OPERATOR_HINT_ENABLED` | `True` | Prompt such as “Press 0”. |
| `OPERATOR_VOICE_KEYWORDS` | (list) | Voice-transfer keywords; can be added or removed. |

Example combinations:

```python
# Fully automated AI response (disable all human transfer)
OPERATOR_TRANSFER_ENABLED = False
OPERATOR_VOICE_ENABLED    = False

# Add voice keywords
OPERATOR_VOICE_KEYWORDS = ["담당자", "상담원", "직원", "사람"]
```

> Even if all human-transfer options are disabled, external callers **continue to receive AI support**, and automatic administrator reports after calls still work. Sensitive features such as Calendar remain administrator-only.

---

## True Real-Time Call Assistant (Media Streams)

The default call mode exchanges “one sentence at a time” using Twilio Gather. When **True Real-Time mode** is enabled, Twilio Media Streams sends the call audio as a stream, enabling a genuinely real-time conversation in which the AI can respond and interrupt **while the other person is still speaking**.

| Item | Existing mode (default) | True Real-Time mode |
|---|---|---|
| Method | Speak one sentence → AI replies (turn-based) | Audio streaming (Media Streams) |
| Barge-in | At sentence boundaries | Immediately **during speech** |
| Engines | Twilio built-in STT/TTS | Deepgram (STT) + ElevenLabs (TTS) |
| Requirements | None | Public HTTPS domain + paid API keys |
| Cost | Twilio call charges only | Plus Deepgram and ElevenLabs usage charges |

### Enable it

**During installation:** Answer `y` to “Enable true real-time mode? (y/N)” and enter your Deepgram and ElevenLabs keys.

**Enable it later:**

```bash
cd ~/HackyHappy-OpenWebUI
nano .env
# Change REALTIME_MODE=false  →  true
# Fill in DEEPGRAM_API_KEY=... and ELEVENLABS_API_KEY=... (or use the voice-engine valve below)
docker compose up -d
```

### Required conditions (important)

- A **public HTTPS domain** is required (`SERVER_DOMAIN` must be `https://...`). Twilio must connect to `wss://your-domain/twilio-stream`. Real-time mode does not work with `localhost`; in that case, the system **automatically falls back to the existing mode**.
- Cloudflare Tunnel is an easy way to obtain a public HTTPS domain (see [Cloudflare Tunnel Setup](#cloudflare-tunnel-setup-external-https-access)).

### How it works

```
Call → twilio-bot checks REALTIME_MODE → returns <Connect><Stream> TwiML
     → Twilio connects to wss://domain/twilio-stream (Nginx proxies to realtime-voice)
     → realtime-voice: caller audio → Deepgram (STT) → LLM → ElevenLabs (TTS) → play audio back
     → when the caller starts speaking, the AI stops immediately (barge-in)
```

`realtime-voice` is installed as a separate container and remains harmlessly idle if real-time mode is disabled. To stop it completely, run `docker compose stop realtime-voice`.

### Tuning (if calls sound unnatural)

Adjust actual call quality (latency, interruptions, barge-in sensitivity) in `realtime-voice/realtime_server.py`.

| Value | Description |
|---|---|
| Deepgram `endpointing=300` | Time (ms) after the caller stops speaking before treating the utterance as complete. Higher = more cautious; lower = faster. |
| ElevenLabs `optimize_streaming_latency` | Strength of latency optimization. |
| LLM `max_tokens=120` | Call response length (kept short). |

> Follow caller speech, AI responses, and interruptions in the logs: `docker compose logs -f realtime-voice`.

---

## Real-Time Whispering: Instructions During a Call

**While the AI is on a call**, an administrator can send an instruction through Telegram or OpenWebUI chat/app, such as **“Say this: ...”**. The AI naturally incorporates it into its **next utterance** without revealing that it is an AI or that it received an instruction.

> This works in the default turn-based mode too; instructions take effect much faster in True Real-Time mode.

### Send instructions through Telegram

Send one of the following message formats to the Telegram bot (applied immediately):

| Input | Action |
|---|---|
| `이렇게 말해: 곧 찾아뵙겠다고 전해줘` | Include the requested content in the next utterance. |
| `귓속말: 목소리 톤을 더 밝게` | Style instruction. |
| `김철수 이렇게 말해: 다음 주에 연락한다고 해` | **Specify the target** when multiple calls are active. |
| `/calls` or `통화목록` | Show the list of active calls. |

> Real-time Telegram instructions require `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`. Only the registered administrator chat can issue instructions. (Even if these are not configured, you can use the OpenWebUI tool below.)

### Send instructions through OpenWebUI chat/app

Use the **“Real-Time Whisper”** tool.

- “Am I on a call right now?” → list active calls.
- “Tell them I'll visit soon.” → AI incorporates it into its next utterance.
- You can also cancel pending instructions.

---

## Voice Engine Configuration (STT/TTS Valves)

Change the **STT (speech recognition) / TTS (speech synthesis) provider, API keys, and voice** used for real-time calls through OpenWebUI valve settings (⚙️). Enter values in the gear-shaped settings window, just as you do for the Calendar tool.

### Setup steps

1. Open OpenWebUI → **Workspace → Tools → “Voice Engine Settings (Real-Time STT/TTS)” → ⚙️ Valves**.
2. Enter the values below and **Save**.

| Valve field | Description | Default |
|---|---|---|
| `STT_PROVIDER` | Speech recognition provider | `deepgram` |
| `DEEPGRAM_API_KEY` | Speech recognition API key | (empty) |
| `STT_MODEL` | Speech recognition model | `nova-2` |
| `TTS_PROVIDER` | Speech synthesis provider (`elevenlabs` or `deepgram`) | `elevenlabs` |
| `ELEVENLABS_API_KEY` | Speech synthesis API key (use the Deepgram key if TTS is Deepgram) | (empty) |
| `TTS_VOICE` | Voice ID (e.g. ElevenLabs voice ID) | `Rachel` |
| `TTS_MODEL` | Speech synthesis model | `eleven_flash_v2_5` |
| `LANGUAGE` | Call language (`ko/en/ja/zh`) | `ko` |

3. **Changes are applied automatically as soon as you save.** (OpenWebUI reinitializes the tool on save and applies the values on the server.)
4. The next call uses the new engine.

> To check, ask in chat: “Show me the current voice engine settings.” The current STT/TTS providers and voice are displayed (API keys are masked, e.g. `abcd***yz`).
>
> If the settings do not appear to take effect immediately, run “Apply voice engine settings” once in chat to synchronize them.

---

## 🧠 Memory Anchor: Call Recall and Proactive Calls

Call content is **embedded and stored in a vector database (Qdrant) by phone number**. When you speak with the same person again, the system automatically recalls past memories from **similar conditions (time of day and weather)** to help the conversation continue naturally.

Example: Someone said they were feeling down on a rainy evening. During a later call on another rainy evening, the AI may check in by saying, “You mentioned having a hard time last time. How have you been?”

### Storage (automatic)

Calls are saved automatically when they end. No separate setup is required.

- Stored information: phone number, name, date, **time of day** (morning/lunch/afternoon/evening/night), **weather**, **emotion**, **topic**, summary, and full conversation transcript.
- AI automatically extracts emotion, topic, and summary from the call.
- **All** delegated outbound calls, incoming calls, and real-time calls are stored.

> Storage quality depends on **Ollama embeddings**. Ollama must be connected to find memories with similar meaning accurately. See [Automatic Ollama Embedding Setup](#automatic-ollama-embedding-setup-wsl2).

### Recall (automatic during calls)

At the beginning of the next call, the system searches past memories for that phone number and gives extra weight to memories matching the **current time of day and weather**. The most relevant memories are passed to the AI, which naturally incorporates them into the conversation without revealing that it is an AI or that it consulted stored records.

### Manual lookup (tool)

Search directly using the **“Memory Anchor”** tool in OpenWebUI chat.

- “What did I talk about with Kim Cheolsu before?” → list past call memories.
- “Find the job-change discussion from the last call.” → search by topic.

### Proactive automatic calls (optional; disabled by default)

When conditions match, the system can **suggest or place a check-in call proactively**. Enable it in `ai_config.py`.

```python
# twilio-bot/ai_config.py
MEMORY_AUTOCALL_ENABLED = False     # ← Set True to enable proactive calls (off by default)
MEMORY_AUTOCALL_MODE = "suggest"    # suggest=notify administrator / auto=place call automatically
MEMORY_AUTOCALL_HOURS = [10, 20]    # Allowed calling hours (10:00–20:00; prevents overnight calls)
MEMORY_AUTOCALL_COOLDOWN_DAYS = 7   # At least 7 days between calls to the same person
MEMORY_AUTOCALL_MATCH = ["time_slot", "weather"]  # Trigger when time of day + weather match past context
MEMORY_AUTOCALL_MAX_PER_DAY = 3     # Maximum calls per day (cost protection)
```

After changing the settings, run `docker compose restart twilio-bot`.

| Mode | Behavior |
|---|---|
| `suggest` (default; safer) | When conditions match, notify the administrator by Telegram/SMS: “This may be a good time to call [person].” The administrator places the call manually. |
| `auto` | Automatically place a check-in call when conditions match (consider cost and frequency). |

> **Four safeguards:** master switch OFF by default, allowed calling hours, per-person cooldown, and daily maximum. We recommend observing the system in `suggest` mode for several days before switching to `auto`.

---

## 🧠🧠 VoiceMem Dual-Brain Architecture

**VoiceMem** is the memory engine supporting [Memory Anchor](#-memory-anchor-call-recall-and-proactive-calls). Similar to the way the human brain divides functions between its two hemispheres, it **stores and recalls a single call memory in two separate streams**. It is an optional component; disabling it does not stop the rest of the system from working.

### Why a dual-brain design?

If memories are stored as a single block, “accurate facts” and “the mood at the time” can become mixed, making it easy to lose one or the other during recall. VoiceMem separates them and stores each in a way suited to its role.

| Stream | Role (brain) | What it stores | How it is recalled |
|---|---|---|---|
| **Left Brain** | Facts and structure | **Who, when, what** — structured facts such as phone number, name, date, time of day, topic, appointments, and requests | Lookup using exact keys (phone number, date, topic) |
| **Right Brain** | Emotion and context | **Mood, emotion, associations** — emotional state, conversational tone, weather, and the feel of the time of day | Semantic-embedding similarity search for memories with a mood similar to the current situation |

During recall, results from both streams are **combined** and passed to the AI. The Left Brain may recall the fact that “I discussed changing jobs with this person last Tuesday,” while the Right Brain recalls the context that “it was a rainy evening and the mood was subdued.” The AI can then continue naturally with something like, “Have you been able to sort out the job-change decision we talked about?”

### Storage and recall flow

```
[Call ends]
  ↓
VoiceMem analyzes the call
  ├─ Left Brain: phone number, name, date, time of day, topic, appointments (structured facts)
  └─ Right Brain: emotion, tone, weather, context → semantic embedding (vector)
        ↓
[Next call begins]
  ↓
Query both brains simultaneously using the same phone number
  ├─ Left Brain: exact list of facts
  └─ Right Brain: past memories with a similar time of day and mood (top similarity matches)
        ↓
Combine both results and pass them to the AI → conversation reflects both facts and mood
```

### Actual implementation and activation (based on the final installer)

VoiceMem in this final script is **not** structured as a choice between Ollama and OpenAI engines.

- **Left Brain (factual memory):** Uses the `voicemem` package; embeddings and slot processing use a local E5-family model.
- **Call-content analysis:** Uses the real OpenAI API key entered during installation (`VOICEMEM_OPENAI_KEY`) and the `gpt-4o-mini` model. A Groq key cannot be used as the VoiceMem credential.
- **Right Brain (emotion/personality profile):** It does not use a separate VoiceMem Right Brain engine as-is. Instead, it accumulates and updates a per-person JSON profile under `/app/data/personas`, using the same OpenAI key.
- If VoiceMem is disabled or initialization fails, the system falls back to the existing Qdrant-based memory storage and recall.

To enable it, answer `y` to **“Configure VoiceMem memory system”** during installation and enter a real OpenAI API key. The default is `N`; if no key is provided, the existing memory system is used. When enabled, the installer raises the `twilio-bot` memory limit to 8 GB. Check available VPS memory first.

To change the setting after installation, edit the following values in the project's `.env`:

```bash
cd ~/HackyHappy-OpenWebUI
nano .env

# Disable VoiceMem
VOICEMEM_ENABLED=false

# Enable it again (a valid, real OpenAI API key is required)
VOICEMEM_ENABLED=true
VOICEMEM_OPENAI_KEY=sk-your_real_OpenAI_API_key
VOICEMEM_MODEL=gpt-4o-mini
```

Apply the changes:

```bash
cd ~/HackyHappy-OpenWebUI
docker compose up -d --force-recreate twilio-bot
```

> **Note:** If you set only `VOICEMEM_ENABLED=true` but leave the key empty, or if the `voicemem` library fails to initialize, the VoiceMem path is not used and the system falls back to the existing Qdrant memory system. After recreating `twilio-bot`, check the logs and memory usage.

---

## 📍 Location Lookup (NAVER + Kakao + Google)

During a check-in call, this feature **asks the other person for their location and, after consent, reports the location they verbally provide** to Telegram along with a map image. (It is also registered as the 13th tool, so you can look up a place and its map without making a call.)

> ⚠️ **Privacy:** This feature uses only the **location the other person tells you verbally during the call**. It does not secretly collect phone GPS. A phone call alone cannot technically retrieve GPS from the other person's device. The feature is intended to be used only after informing the person that their location will be checked/reported and obtaining consent.

### Workflow

**A call whose primary purpose is location lookup** (“Ask where [person] is”)

```
[Call answered]
  ↓
“Hello, [name]. I'm calling at the administrator's request.
 The administrator asked me to ask where you are right now. Could you tell me your location?
 If you agree, please say yes; if you would rather not, please say no.”  ← Ask for location consent immediately after greeting
  ↓
[Person says “yes”] → “Please tell me where you are now.”
      ↓  (Person answers “Yeoksam-dong”, “Gangnam Station”, etc.)
   Try NAVER geocoding → fall back to Kakao Local search if it fails
      ↓  Resolve coordinates → generate Google hybrid satellite image (NAVER standard map if no Google key)
   📨 Send map image + address to the administrator through Telegram
      ↓
   “Thank you. I'll pass this on to the person in charge. Have a pleasant day.” → End call
[Person says “no”] → Skip location lookup
```

**If location is also requested during a regular check-in call:** the conversation continues after the location is obtained.

- A location-lookup call always **starts with a greeting** (the administrator's raw command is not used as the first utterance). Immediately after greeting, ask for location consent; do not add a general check-in question such as “How have you been lately?” at this point.
- **Ask for consent no more than twice** (to prevent an endless loop if there is no response). If neither yes nor no is received within two attempts, skip location lookup.
- A **regular check-in call** (for example, “Call [person] to check in,” without mentioning location) continues naturally as before. It does not ask for location consent.

### Combined NAVER + Kakao search

Using both map services allows the system to find a wider range of places.

| Search target | NAVER Geocoding | Kakao Local |
|---|:---:|:---:|
| Road-name and lot-number addresses (e.g. 110 Sejong-daero) | ✅ | ✅ |
| Station, business, and building names (e.g. Gangnam Station, a hospital) | ❌ | ✅ |

- First try **NAVER Geocoding** (accurate for road-name and lot-number addresses).
- If not found, fall back to **Kakao Local keyword search** (also supports station, business, and building names).
- Map images use Google hybrid satellite imagery (if no Google key is configured, fall back to NAVER Static Map standard maps).

> NAVER has discontinued its Local Search API, so geocoding cannot find station or business names. Using Kakao Local as a fallback makes answers such as “Gangnam Station” convertible to coordinates. Without a Kakao key, only road-name and lot-number addresses are recognized. If a location cannot be found, the person is asked to provide a nearby neighborhood, large building, or road-name address.

### Map images — Google satellite imagery (optional)

NAVER/Kakao resolve coordinates; the **final map image** can be generated using Google hybrid satellite imagery (satellite image + place labels). Add a Google Maps key to make Telegram map reports use satellite imagery.

- **Google key configured** → Google hybrid satellite imagery (building roofs/real terrain + road and place labels).
- **Google key missing or request fails** → automatic fallback to NAVER standard maps (safety fallback).

> Hybrid overlays place and road labels on satellite imagery, making it easier to identify a location. To use pure satellite imagery without labels, change `"maptype": "hybrid"` to `"satellite"` in the code.

**Obtain a Google Maps API key:**

1. Sign in to [Google Cloud Console](https://console.cloud.google.com) and select or create a project.
2. Open **APIs & Services → Library**, search for **Maps Static API**, and enable it.
3. **Link a billing account** (required). Google provides $200 in monthly free credit; for this location-lookup use case, usage is expected to be effectively free.
4. Go to **APIs & Services → Credentials → Create API key** and copy the `AIza…` key.
5. (Recommended) Restrict the key under **API restrictions → Maps Static API only** to prevent misuse.

> ⚠️ The Google key is linked to billing, so a leaked key may incur charges. We recommend restricting the API key and setting usage/budget alerts.

### Prerequisites — obtain API keys

**1) NAVER Maps (required)** — coordinate lookup + map fallback

1. Sign in to [NAVER Cloud Platform](https://console.ncloud.com), search for **Maps** in the top search field, and open the service.
2. Register an **Application** and request **Geocoding** and **Static Map**.
3. Find the **Client ID** and **Client Secret** under authentication information.
   - API calls use `maps.apigw.ntruss.com` (not the old `naveropenapi.apigw.ntruss.com`).
   - Geocoding and Static Map each provide a generous monthly free quota.

**2) Kakao REST API (optional; for station-name search)**

1. Sign in to [Kakao Developers](https://developers.kakao.com) → **My Applications → Add an Application**.
2. Open the app you created → copy the **REST API key** under **App Keys**.
3. Select **Kakao Map** in the left menu → turn **Activation Settings** ON.
   - Kakao Local API provides a generous daily free request quota and does not require a payment method.

**3) Google Maps (optional; for satellite map images)**

1. Sign in to [Google Cloud Console](https://console.cloud.google.com) and select or create a project.
2. Enable **Maps Static API** and **link a billing account** (monthly $200 free credit).
3. Create an **API key** (`AIza…`) and (recommended) restrict it to Maps Static API.
   - With the key, maps arrive as Google hybrid satellite images; without it, NAVER standard maps are used. See [Map Images — Google Satellite Imagery](#map-images--google-satellite-imagery-optional).

### Enter keys during installation or later

During installation, answer `y` to “Enable NAVER map location lookup?” and enter the NAVER Client ID/Secret, followed by the optional Kakao REST API key and optional Google Maps API key. Keys are stored securely in **Docker Secrets files**.

To enable the feature later or replace keys, write the secrets files and restart the service:

```bash
cd ~/HackyHappy-OpenWebUI
# NAVER
echo -n "your_NAVER_Client_ID"     >  secrets/naver_maps_client_id       2>/dev/null || true
echo -n "your_NAVER_Client_Secret" >  secrets/naver_maps_client_secret
# Kakao (optional)
echo -n "your_Kakao_REST_API_key"   >  secrets/kakao_rest_api_key
# Google satellite map (optional)
echo -n "your_Google_Maps_API_key"  >  secrets/google_maps_api_key
# Enable location features in .env (append if missing)
grep -q NAVER_LOCATION_ENABLED .env || echo "NAVER_LOCATION_ENABLED=true" >> .env
docker compose up -d --build twilio-bot
```

> `NAVER_MAPS_CLIENT_ID` is managed as an environment variable in `.env`; the NAVER Secret, Kakao key, and Google key are managed as files under `secrets/`. The code reads environment variables first and then secrets files, so it can safely load keys from files even if a Gunicorn worker does not inherit the environment.

### Verify

Send a direct request to the running bot to test location lookup and Telegram map delivery:

```bash
docker exec twilio-bot python3 -c "
import requests
sec = open('/run/secrets/api_secret').read().strip()
r = requests.post('http://localhost:5000/naver-location',
    headers={'X-API-Secret': sec, 'Content-Type':'application/json'},
    json={'place':'서울특별시 중구 세종대로 110', 'report_to_telegram':True, 'contact_name':'Test'}, timeout=20)
print(r.status_code); print(r.text[:300])
"
```

The test is successful if the response contains `ok:true` and an address, and a map image arrives in Telegram.

---

## 🛰️ GPS Location Sharing (Elderly Safety)

Unlike Location Lookup (NAVER/Kakao/Google), which uses a location **spoken during a call**, the GPS Location Sharing tool sends the administrator **live GPS coordinates only after the recipient personally taps Allow**. It is intended for elderly-safety use cases that require an accurate, real-time location, such as checking on an elderly parent living alone.

> ⚠️ **Why use a link?** An ordinary voice call cannot access the GPS sensor on the other person's phone (a physical limitation of phone systems). This feature therefore uses an **SMS link + browser location permission**. Coordinates are sent only after the recipient opens the link and grants location permission, so **the person's consent is always required**.

### Workflow

```
① Administrator: “Check Park Ikje's GPS location” (or specify a phone number)
   ↓
② System sends the recipient a phone call and SMS
   Call: “The administrator would like to check your location. Please tap the link in the text message.”
   SMS: “Location sharing: https://<domain>/gps-share/<token>”
   ↓
③ Recipient opens the link and sees an information page →
   Notice: “This location will be sent to the administrator once” + [📍 Send My Location] button
   ↓
④ Recipient taps the button → browser asks “Allow location access?” → [Allow]
   ↓
⑤ Live GPS coordinates → sent to administrator via Telegram (map image) + SMS (coordinates/map link) ✅
```

From the recipient's perspective, the process is simply: **answer the call → tap the SMS link → tap “Send Location” → tap “Allow.”**

### How to use

Make a natural-language request in OpenWebUI chat or an administrator call:

- `"Check Park Ikje's GPS location"` → find the number in Contacts and send the link.
- `"Send a location-sharing link to 010-1234-5678"` → send directly to the specified number.

After sending, the system reports: “A location-sharing link was sent to [name] (phone + SMS). The location will be sent if consent is given within 30 minutes.”

### Five layers of security

| Layer | Description |
|---|---|
| Random token | Generate a long random string that is difficult to guess for the link URL. |
| One-time use | The link expires immediately after one successful location submission and cannot be reused. |
| Expiration | Automatically expires after 30 minutes by default if unused. |
| HTTPS | Encrypts data in transit when the domain uses HTTPS. |
| Recipient binding | Bind each link to a specific recipient number so the system knows whose location it receives and does not mix it up with another person's. |

> The validity period (30 minutes by default) can be adjusted with `GPS_SHARE_TTL_SEC` in the code.

### Legal and ethical considerations

This feature is designed so that a location is sent **only after the person directly consents (taps Allow) on the link**, following the principle of consent-based location use. Please also observe the following. (This is general information, not legal advice. Consult a qualified professional before deployment.)

- **Clear notice and consent:** The person must understand “what is being sent and to whom” before tapping. The sharing page explains this.
- **Decision-making capacity:** If the person may have impaired capacity to consent (for example, advanced dementia), their consent alone may not be sufficient. Check requirements concerning guardians or legal representatives.
- **No covert tracking:** Obtaining someone's location without their knowledge or by deception is unlawful. Always inform them and obtain consent.
- **Purpose limitation:** Use this only for elderly safety and welfare checks. Do not disclose the data to third parties or use it for other purposes.

### Installation and activation

GPS Location Sharing is **already included in this final integrated installation script as the 14th OpenWebUI tool and Twilio Bot API**. It is not installed by running a separate GPS patch script. The tool is registered automatically for new installations. If you only want to add the feature to an existing server, do not blindly rerun the entire installer; first check whether a separate update patch is available for that server.

After installation, confirm that **Workspace → Tools → “GPS Location Sharing”** is registered in OpenWebUI. The request API requires `API_SECRET` authentication, and the secret file is created at `secrets/api_secret` in the project.

Test the feature (direct invocation):

> ⚠️ The request below is **not** a read-only status check. It sends a real Twilio call and SMS to the recipient and may incur charges. Use only a test contact you control, and confirm recipient consent before using a real name or number.

```bash
curl -s -X POST http://localhost:5000/gps-request \
  -H "X-API-Secret: $(cat secrets/api_secret)" \
  -H "Content-Type: application/json" \
  -d '{"name":"Park Ikje"}'
```

The recipient receives a call and text. If they tap **Allow** on the link, their location arrives through the administrator's Telegram and SMS.

---

## 📹 1:1 Video Calls (Self-Hosted WebRTC)

HackyHappy connects **video and voice calls between two people** using the installed Twilio Bot and a self-hosted WebRTC interface, without depending on an external meeting service. The tool registered in OpenWebUI is **“1:1 Video Call Invitation”**; it can be enabled or disabled using the `enabled` valve in its settings.

### Invitation and connection flow

1. The administrator requests a video call in OpenWebUI chat using a contact name or phone number.
2. The system sends the recipient a video-call invitation SMS, then places an AI voice call explaining how to join.
3. The OpenWebUI chat result displays a **[📹 Join Video Call]** link that the administrator can open in a new tab.
4. The administrator opens the chat link, and the other person opens the link in the SMS.
5. Once both browsers have been granted camera and microphone permissions directly by their users, the WebRTC connection starts.

Example requests:

- `Invite Kim Cheolsu to a video call`
- `Send a video-call invitation to 010-1234-5678`

### Session expiration and call-ending rules

| Situation | Behavior |
|---|---|
| Both participants have not joined within 10 minutes after invitation creation | Invitation session expires automatically. |
| Both participants join and connect | Designed to run without a call-duration limit. |
| Either participant presses End Call or leaves the page | Session ends and the other participant's connection is cleaned up. |
| Browser closes unexpectedly and heartbeat stops | An orphaned participant slot is cleaned up after the 15-second threshold. |
| An ended link is opened again | Show an expired/ended notice; a new invitation is required. |

The call screen includes local and remote video, microphone on/off, camera on/off, and end-call controls. The browser/device must support `getUserMedia`, and the user must grant camera and microphone permissions.

### Self-hosted WebRTC and TURN relay

- **WebRTC** handles real-time audio/video between browsers.
- **Coturn TURN relay** is also configured for network environments where direct connections are difficult.
- TURN ports: UDP/TCP `3478`; media relay UDP `49160-49200`.
- The installer attempts to detect the server's public IPv4 address and apply it to Coturn's external IP configuration.
- No external Jitsi meeting service or external meeting JavaScript SDK is loaded.

You may need to allow the ports above in your firewall. Check both the VPS firewall and the cloud provider's firewall. If the server is behind NAT or public-IP detection fails, check `VIDEO_TURN_PUBLIC_IP` and Coturn's `external-ip` setting.

### Verify after installation

```bash
cd ~/HackyHappy-OpenWebUI

# Check video-call-related containers
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' \
  | grep -E 'twilio-bot|openapi-tools|coturn'

# Check Coturn logs
docker logs --since 10m hackyhappy-coturn

# Check video-call invitation handling in Twilio Bot logs
docker logs --since 10m twilio-bot 2>&1 \
  | grep -Ei 'video-call|video-room|영상전화|초대'
```

In OpenWebUI, go to **Workspace → Tools → “1:1 Video Call Invitation” → Valves** and confirm that `enabled` is on. Sending an invitation requires the Twilio SID, Auth Token, sender number, and a public HTTPS address in `SERVER_DOMAIN`.

> **Note:** The 10-minute period in this README is the validity window for both participants to join after the invitation is created. Once connected, the call is designed to continue without a time limit. SMS delivery success and successful placement of the AI guidance call may be reported separately. Confirm video/audio connectivity using the actual connection status in both browsers.

---

## 🛡️ AI Security Monitoring (SSH, Nginx, CrowdSec)

The installer configures the **HackyHappy AI Security Agent** tool and a separate least-privilege `security-monitor` container. Its purpose is to observe server status and security logs, record events, and send alerts. It is not designed to run arbitrary SET attack modules or collect passwords, sessions, or tokens.

### Monitoring scope

| Area | Behavior in the installer |
|---|---|
| Docker service status | Periodically checks health endpoints for `openapi-tools`, `twilio-bot`, `open-webui`, and `qdrant`. |
| SSH authentication logs | Reads `/var/log/auth.log` and SSH logs exported from the systemd journal. |
| Repeated SSH login failures | Records a candidate HIGH event if the same IP has 5 or more failures within 5 minutes. |
| Nginx access logs | Detects suspicious URI patterns in JSON audit logs. |
| Repeated Nginx error responses | Records a candidate MEDIUM event if the same IP receives 25 or more 401/403/404/444 responses within 2 minutes. |
| CrowdSec | Configures SSH/Nginx collections and queries CrowdSec blocking decisions and recent alerts. |
| Event storage | Stores events in `tools-api/data/security_events.sqlite3`. |

Nginx JSON audit logs record timestamps, IP-related headers, request method, URI, HTTP status, response size/time, User-Agent, Referer, request ID, and other details. The `/video-room/<token>` path is masked as `/video-room/[REDACTED]` so secret video-session tokens are not written to logs. Audit logs are configured for daily rotation, retention for up to 30 days, and compression.

### Alerting and phone-call policy

| Event | Alert policy |
|---|---|
| LOW / MEDIUM | Primarily record the event. |
| HIGH | Send an alert to the configured Telegram account. No automatic Twilio call. |
| CRITICAL | Send a Telegram alert. |
| Verified CRITICAL service failure | Automatically request a Twilio call to the administrator only when a monitored target transitions from healthy to failed. |
| Emergency call explicitly requested by an administrator | Request only when the exact approval phrase `긴급 전화 승인` is supplied through the OpenWebUI tool. |
| Duplicate emergency event | Use `alert_id` to suppress duplicate calls and do not automatically retry requests with an unclear result. |

Suspicious SSH/Nginx patterns or a simple HIGH event do **not** trigger an automatic phone call. Automatic calls are restricted to verified CRITICAL service-failure conditions detected by the security monitor.

### Security monitoring tool in OpenWebUI

The installer registers the **“HackyHappy AI Security Monitoring”** tool and attempts to populate its `SECURITY_API_SECRET` valve automatically. If automatic entry fails, manually enter the `.env` value of `API_SECRET` in that tool's valve. Do not paste secret values into chat or public logs.

Main operations provided by the tool:

- `security_status` — View monitoring configuration, event totals, Telegram/Twilio configuration, and monitoring scope.
- `list_security_events` — List recent security events (1–100).
- `record_security_event` — Record an event for defensive purposes.
- `security_defense_status` — View CrowdSec and Docker security status.
- `security_defense_decisions` — View active CrowdSec blocking decisions.
- `security_defense_alerts` — View recent CrowdSec alerts.
- `request_ip_unban` / `list_ip_unban_requests` — Submit an IP unban request and view pending requests.
- `request_critical_phone_alert` — Request an emergency phone alert when the administrator supplies the approval phrase.
- `prepare_set_awareness_exercise` — Create a security-awareness training plan for use in an authorized isolated lab. It does not provide execution of real attack modules.

### Commands to check status after installation

```bash
cd ~/HackyHappy-OpenWebUI

# Security monitor container status
docker ps --filter name=hackyhappy-security-monitor

# Recent security monitor logs
docker logs --since 30m hackyhappy-security-monitor

# CrowdSec service status
sudo systemctl status crowdsec --no-pager

# Check CrowdSec SSH/Nginx collections
sudo cscli collections list | grep -E 'sshd|nginx'

# Current CrowdSec decisions and recent alerts
sudo cscli decisions list
sudo cscli alerts list

# Check SSH and Nginx audit logs
sudo tail -n 50 /var/log/auth.log
sudo tail -n 50 /var/log/nginx/audit.json.log

# Check the SSH journal export timer
sudo systemctl status hackyhappy-ssh-journal-export.timer --no-pager
```

### Automatic CrowdSec firewall blocking requires separate approval

The installation process configures the CrowdSec detection engine and SSH/Nginx collections. However, **automatic host-firewall blocking through the Firewall Bouncer is skipped by default**. Installation/activation is attempted only if you enter the following exact phrase during installation:

```text
ENABLE CROWDSEC BOUNCER
```

Before enabling automatic blocking, confirm that your current SSH client IP and administrator IP are included in the CrowdSec allowlist. A misconfiguration could block your own remote access. If Bouncer installation or service startup fails, detection and automatic blocking are separate states; check each service status independently.

### Security design limitations and operational notes

- `security-monitor` does not mount the Docker socket; log files are mounted read-only.
- The container uses a non-root user, `read_only`, `no-new-privileges`, dropped capabilities, and memory limits.
- The security API requires the internal network and an API secret. Automatic-call permission is separately checked using `SECURITY_MONITOR_SECRET`.
- The AI tool's IP-unban feature does not directly remove a block; it **only registers a request pending administrator approval**.
- CrowdSec installation, log collection, Nginx configuration, and systemd journal permissions may fail depending on OS and package state. Verify them after installation using the commands above.
- Security event recording and alerts do not guarantee that intrusions will be completely prevented or that the server is secure. Continue to update software, back up data, manage firewalls and SSH keys/accounts, and review logs.

---

## Automatic Ollama Embedding Setup (WSL2)

Memory Anchor and semantic contact search use **Ollama embeddings** (`nomic-embed-text`, 768 dimensions) by default. The installer handles the following **automatically**:

> **You can use OpenAI instead of local Ollama.** If you switch the VoiceMem dual-brain engine to the OpenAI API, you can skip the Ollama setup below (embedding and analysis are processed in the cloud). See [VoiceMem Dual-Brain Architecture](#-voicemem-dual-brain-architecture).

- Install Ollama and download the embedding model.
- Bind **`OLLAMA_HOST=0.0.0.0`** so Docker containers can access Ollama on the host (automatically handles a common WSL2 pitfall).
- Automatically detect the container-to-host IP and test the connection.

The following message during installation indicates success:

```
✅ Ollama connection confirmed (172.17.0.1:11434) — Memory Anchor/semantic search ready
```

**Verification (after installation):**

```bash
docker compose exec twilio-bot python3 -c "import ollama,os; c=ollama.Client(host=os.getenv('OLLAMA_BASE_URL')); print('OK', len(c.embeddings(model='nomic-embed-text', prompt='test')['embedding']), 'dimensions')"
```

If the output is `OK 768 dimensions`, the setup is working.

> If Ollama is unreachable, memories can still be stored (using dummy vectors), but recall quality will be poor. If the logs show `⚠️ Ollama embedding failed — dummy vector`, run Ollama inside WSL2 with `OLLAMA_HOST=0.0.0.0:11434 ollama serve`.

---

## Monthly Call-Time Limit (Cost Protection)

Limit the monthly accumulated duration of calls **placed directly by the administrator to the Twilio number** to prevent unexpected call charges. (Outbound calls placed by the bot and notification calls received by the administrator are not counted.)

- When the monthly limit (300 minutes by default) is exceeded → block incoming administrator calls until the next cycle.
- At 90% (270 minutes by default) → send **one Telegram warning** (fall back to SMS if Telegram is not configured).
- At 100% → send a Telegram alert and block subsequent calls.
- Automatically reset on the **21st of each month** (July 21–August 20 is one cycle).

Adjust the values in `ai_config.py`:

```python
MONTHLY_INBOUND_CALL_LIMIT_MIN = 300   # Monthly limit in minutes; 0 means unlimited
MONTHLY_CALL_WARN_PERCENT      = 90    # Warning threshold (%)
MONTHLY_CALL_LIMIT_ENABLED     = True  # Enable/disable the feature
```

> ⚠️ The Twilio number's **Status Callback URL** must be configured for this feature to work. The “Automatic Twilio Configuration” section below handles this, so manual work is normally unnecessary.

---

## Automatic Twilio Configuration

If Twilio credentials and a public domain (`https://...`) are available during installation, the installer **automatically configures the phone number's webhooks**. You do not need to enter URLs manually in the Twilio Console.

The following items are configured automatically:

- **Voice URL** — `https://<domain>/voice` (receive calls).
- **SMS URL** — `https://<domain>/sms-incoming` (automatically forward incoming text replies).
- **Status Callback URL** — `https://<domain>/call-status` (monthly call-time tracking).

Verify the configuration:

```bash
python3 - <<'PY'
import os
from twilio.rest import Client
env={}
for line in open(os.path.expanduser("~/HackyHappy-OpenWebUI/.env")):
    if "=" in line and not line.startswith("#"):
        k,v=line.strip().split("=",1); env[k]=v
c=Client(env["TWILIO_ACCOUNT_SID"], env["TWILIO_AUTH_TOKEN"])
n=c.incoming_phone_numbers.list(phone_number=env["TWILIO_PHONE_NUMBER"], limit=1)[0]
print("Voice:", n.voice_url); print("SMS:", n.sms_url); print("Status:", n.status_callback)
PY
```

If all three URLs show `https://<domain>/...`, automatic configuration is complete. If it fails, the installation log explains how to configure the URLs manually.

> 💡 If installing the Twilio package on Kali or recent Ubuntu is blocked by `externally-managed-environment`, the installer handles it automatically with `--break-system-packages`. For manual installation, use `pip install twilio --break-system-packages`.

### Voice/SMS report status callbacks (tracking outbound reports)

Twilio sends separate status callbacks to track whether post-call voice reports and SMS reports were submitted, completed, or failed. These URLs are separate from the phone number's primary Voice/SMS URLs.

- **Voice report status callback** — `https://<domain>/report-voice-status`
- **SMS report status callback** — `https://<domain>/report-sms-status`

The Nginx configuration generated by the installer must forward these two paths to the Twilio Bot (internal port 5000), **not** OpenWebUI (port 3000). It uses exact-match `location =` rules and forwards HTTPS proxy information. Flask's `validate_twilio_request` continues to validate `X-Twilio-Signature`. **Do not disable signature validation or allow callbacks without authentication headers.**

After applying the Nginx configuration, test its syntax and reload only if the test succeeds:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Check callback processing logs:

```bash
docker logs --since 10m twilio-bot 2>&1 | \
grep -E 'report-voice-status|report-sms-status|signature validation|TwilioProxy'
```

A real Twilio callback should appear in the application logs as a request to `/report-voice-status` or `/report-sms-status`. In this implementation, the status callback handler may return HTTP `204` after processing.

> **Note:** A callback URL called from a browser or ordinary `curl` without a signature header is expected to return `403`. Do not interpret that alone as a Twilio integration failure. Check signature validation and response status for an actual Twilio request. HTTP `204` means the callback was processed by the server; it does **not** mean the recipient answered the voice report call or read the SMS. Verify final delivery separately using Twilio status and the receiving device.

If a callback returns `405`, check that Nginx forwards the path to the Twilio Bot. If it returns `403`, verify that the request is genuinely from Twilio and that the public HTTPS URL, forwarded proxy headers, and Auth Token match. Do not work around the issue by bypassing authentication.

---

## Cloudflare Tunnel Setup (External HTTPS Access)

Twilio must be able to reach your server through a **public HTTPS address** to send call and SMS webhooks. Cloudflare Tunnel provides secure external HTTPS access **without opening inbound ports**. (No router port forwarding, static IP, or manually managed SSL certificate is required.)

### One-time preparation in the Cloudflare dashboard

1. Add your domain to your Cloudflare account (for example, `yourdomain.com`).
2. Select **Zero Trust → Networks → Tunnels → Create a tunnel**.
3. Enter a tunnel name and create it → a long **tunnel token** is issued. Copy and keep this token.
4. Under **Public Hostnames**, connect your domain (`yourdomain.com`) to an internal service:
   - Subdomain/Domain: `yourdomain.com`
   - Service: `http://localhost:3000` (OpenWebUI), or as appropriate for your setup.

### Configure during installation

When the installer asks the following question, answer `y` and paste the **tunnel token**:

```
☁️  Configure Cloudflare Tunnel? (y/N): y
   Enter token: eyJhIjoi...(your copied token)
```

`cloudflared` is installed as a system service and starts automatically, making the server available externally at `yourdomain.com`.

### Configure later, after installation

You can add it at any time even if you skipped it during installation.

```bash
# Install cloudflared (Debian/Ubuntu/Kali)
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared
sudo mv cloudflared /usr/local/bin/ && sudo chmod +x /usr/local/bin/cloudflared

# Install the tunnel as a system service (token method)
sudo cloudflared service install <tunnel-token>

# Check status
sudo systemctl status cloudflared
sudo journalctl -u cloudflared -f    # Live logs
```

### Verify operation

```bash
# Check external connectivity
curl -I https://yourdomain.com

# Check cloudflared service status
sudo systemctl status cloudflared
```

A response such as `HTTP/2 200` indicates success.

> 💡 **Keep the same domain when moving servers:** cloudflared connects using a **token**, not an IP address. Install cloudflared on the new server using the same token and `yourdomain.com` will automatically point to the new server. Twilio webhooks (which use the domain) will continue to work without reconfiguration.

> ⚠️ **The token is secret.** Do not expose it in logs, screenshots, or repositories. If it is exposed, delete the tunnel in the Cloudflare dashboard and issue a new token.

> With Cloudflare Tunnel, a separate SSL certificate (such as Let's Encrypt) is **not required**. Cloudflare handles HTTPS automatically.

---

## How to Use Each Channel

### Phone

Call the bot from an administrator number and give a natural-language command:

- “Tell me today's schedule.” → Calendar information spoken aloud.
- “Call Kim Cheolsu.” → The bot calls Kim Cheolsu.
- “Call Kim Cheolsu to check in. Ask how they're doing.” → The bot makes the check-in call on your behalf and reports the result.
- “Send Kim Cheolsu a text.” → Send an SMS **by name** (number looked up automatically).

> ⏱️ The monthly call-time limit applies to incoming administrator calls (300 minutes by default, reset on the 21st of each month). For read-only requests, use Telegram/chat instead of a phone call to avoid call time and charges.

### Chat (OpenWebUI)

Enable the tools and use natural language:

- “Tell me today's schedule” / “Show call history.”
- “Text Kim Cheolsu: ‘See you tomorrow at 3.’” → Send a text by name (number looked up automatically).
- “Show contacts.” → Display 15 contacts per page; use “Contacts page 2” / “Next page” to navigate.
- “Change Kim Cheolsu's number to 010-9999-8888.” → Edit a contact.
- “Add a dentist appointment for December 25 at 2, with a reminder one hour before.” → Create an event with a reminder.
- “Move the December 25 meeting to 5 PM.” → Update an event (the reminder is also rescheduled automatically).
- “Delete the December 25 meeting.” → Delete an event (the reminder is also canceled automatically).
- “Am I on a call right now?” / “Tell them I'll visit soon.” → **Real-time whispering** (instruct the AI during a call).
- “Show me the current voice engine settings.” → Check STT/TTS status with the **Voice Engine Settings** tool.
- “What did I talk about with Kim Cheolsu before?” → Recall past calls with **Memory Anchor**.

### Telegram

Send a message to the bot:

- “Tell me today's schedule.” → Calendar lookup (events can also be created, updated, and deleted).
- Send a file (PDF/image) → RAG indexing.
- **Send a voice message** → Automatically transcribed to text (STT) and processed; OpenWebUI STT engine configuration is required.
- For web searches → source URLs appear below the answer as **📚 Source details + 🔗 Related links**.
- `/remind every day 09:00 tell me the weather` → Schedule a reminder.
- **🤫 Real-time whispering during a call:** `이렇게 말해: 곧 찾아뵙겠다고 전해줘` / `/calls` (call list). See [Real-Time Whispering](#real-time-whispering-instructions-during-a-call).

> 💡 To enter speech as text without sending an audio recording, use the **microphone/dictation feature on your phone's keyboard** instead of Telegram's voice-message button.

#### 📨 Receive call reports in Telegram (optional)

To receive check-in and incoming-call reports through Telegram as well as SMS:

1. In Telegram, open `@BotFather` → send `/newbot` → obtain a **bot token** (format like `1234:ABC...`).
2. **Send at least one message to the bot you created.** (⚠️ If you do not, the bot cannot send you messages.)
3. Find your chat ID:
   ```bash
   curl -s "https://api.telegram.org/bot<bot-token>/getUpdates" | grep -o '"id":[0-9]*' | head -1
   ```
4. Enter the values during installation or add them to `.env` later:
   ```bash
   cd ~/HackyHappy-OpenWebUI
   echo "TELEGRAM_BOT_TOKEN=your-bot-token" >> .env
   echo "TELEGRAM_CHAT_ID=your-chat-id" >> .env
   docker compose up -d twilio-bot
   ```

> If reports do not arrive, check the cause (missing values / chat not found / token error, etc.) with `docker compose logs twilio-bot | grep -i telegram`.

### Browser agent

In chat:

- “Find the price on [website].”
- “Tell me today's schedule.” (Calendar method.)

---

## Installation Verification

Run the automatic consistency check after installation:

```bash
chmod +x verify-install.sh
./verify-install.sh
```

Some of the checks include:

- Directory structure / required files / permissions.
- Docker container status / networks.
- Registration of all 16 tools (including the 15th 1:1 video-call invitation and 16th HackyHappy AI security-monitoring tools).
- **Calendar integration** — `/owui-data` mount, shared key, fixed `COMPOSE_FILE`.
- **Security hardening** — requests/urllib3 CVE patches, `trust_env`.
- **Call authentication** — administrator number configuration and operating-mode detection.
- **Real-time voice** — `realtime-voice` container startup and `/twilio-stream` proxy (when real-time mode is enabled).

---

## Troubleshooting and Recurrence Prevention

### The phone assistant announces “fake calendar events”

The cause is usually a **missing calendar volume mount**. The current version permanently addresses this by fixing the mount in the main Compose file and fixing `COMPOSE_FILE` in `.env`. The calendar remains connected regardless of whether you start services with `docker compose up`, restart them, or reboot the server.

Manual checks:

```bash
# Check the mount (should exist)
docker exec twilio-bot ls -la /owui-data/

# Check the shared key (should contain a value)
docker exec twilio-bot cat /owui-data/shared-key/openwebui_api_key
```

If the mount is missing:

```bash
cd ~/HackyHappy-OpenWebUI
./calendar-up.sh
```

### Calendar tool in chat times out after 15 seconds

If the same API responds immediately (0.02 seconds) with `curl`, but only the **Calendar tool in chat** times out after 15 seconds, the cause is a **single-worker self-call deadlock**. OpenWebUI runs the tool on its only worker, but the tool calls OpenWebUI's own API again; no worker remains available to respond, so the request hangs.

Fix — run OpenWebUI with multiple workers (**already applied in the current script**):

```bash
cd ~/HackyHappy-OpenWebUI
# The open-webui service environment in docker-compose.yml should contain:
#   - UVICORN_WORKERS=4
docker compose up -d open-webui   # It should say Started/Recreated, not merely Running

# Verify
docker exec openwebui-open-webui-1 sh -c 'cat /proc/1/environ | tr "\0" "\n" | grep UVICORN_WORKERS'
```

> Each worker uses additional memory. If memory is tight, `UVICORN_WORKERS=2` is also sufficient to resolve the deadlock.

### Messages shown when calendar lookup fails

If lookup fails, the AI reports the actual cause instead of inventing events:

| Situation | Message |
|---|---|
| Key not configured | “The calendar key has not been configured…” |
| Connection failure | “Could not connect to the calendar server…” |
| Key expired (JWT) | “The key may have expired. Please configure a new key.” |

---

## Security

| Area | Details |
|---|---|
| Call authentication | Registered administrator number + 6-digit PIN for sensitive commands (30-minute lock after 3 failed attempts). |
| requests | `>=2.34.2` — patched for CVE-2024-47081 (netrc credential disclosure). |
| urllib3 | `>=2.6.3` — patched for CVE-2026-21441 (DoS). |
| trust_env | Disable environment credentials and block redirects during calendar lookup. |
| Containers | `no-new-privileges` (all services), `cap_drop ALL` (redis, qdrant, tools, twilio-bot, realtime-voice), non-root execution, memory limits. |
| Nginx headers | `server_tokens off`, X-Frame-Options, X-Content-Type-Options (`nosniff`), Referrer-Policy, HSTS, 25 MB upload limit. |
| Fail-closed authentication | If `API_SECRET` is missing, requests are **blocked** (503), not allowed through. Shared by management API and tools API. |
| Secrets | Stored separately using Docker Secrets. |
| Twilio | Webhook request signature validation (`validate_twilio_request`) checks `X-Twilio-Signature`; voice/SMS report status callbacks are forwarded by Nginx to Twilio Bot (port 5000). |
| Calendar permissions | Restricted to administrators, including in Customer mode. |
| Phone-number privacy | During calls, the AI politely refuses requests for administrator/contact phone numbers or personal information. |
| Caller ID privacy | Outbound calls and call forwarding display the Twilio number; the administrator's personal number is not exposed. |
| Port binding | Internal services (Qdrant 6333, twilio-bot 5000, realtime-voice 5001, etc.) bind only to `127.0.0.1`, blocking external access. |
| Real-time voice keys | STT/TTS API keys are masked when saved through the valve and stored in `voice_config.json` (inside the volume). |
| Real-time whispering | Only the registered Telegram administrator chat (`TELEGRAM_CHAT_ID`) can issue instructions. |

> CVE patch versions reflect the time this document was written. Check the latest security advisories again before deployment.

> The Qdrant dashboard (`localhost:6333/dashboard`) is bound to `127.0.0.1`, so it **cannot be accessed from the public internet**. However, users who can log in to the server may be able to open it without separate authentication. If multiple users have server access, configuring a Qdrant API key is recommended.

---

## Project Files

The main installation script below is the reference source for this document. The Browser Agent, Telegram bridge, verification script, and HTML documents can be used only if they are actually included as separate files in the repository; the main installer does not generate these files.

```
.
├── HackyHappy-FULL-INSTALL-DUAL-REPORT-PERSONA-PRESERVE-AICONFIG-20261125-FINAL-VOICE-APPROVAL-RATE-LIMITS-ALEMBIC-ANCESTOR-FIX.sh  # Main installer (Customer/Personal selection; SERVICE_MODE switching)
├── setup-browser-agent-calendar-naver-search-api-only-hackyhappy-paths.sh   # If distributed separately: Browser Agent + Calendar
├── setup-telegram-bridge-calendar-hackyhappy-paths.sh                       # If distributed separately: Telegram bridge + Calendar
├── verify-install.sh                                                        # If distributed separately: installation verification
└── docs/                                                                    # HTML installation guides, if included separately in the repository
    ├── index.html                                                          # Overview · Requirements
    ├── install.html                                                        # Installation · Phone assistant · Calendar · Call authentication
    ├── operations.html                                                     # RAG · Security · Maintenance · Backups
    ├── usage.html                                                          # Telegram bot
    ├── browser-agent.html                                                  # Browser agent
    └── cloud.html                                                          # Cloud deployment (24/7 operation)
```

Main files generated by the final installer (`~/HackyHappy-OpenWebUI/`):

```
~/HackyHappy-OpenWebUI/
├── docker-compose.yml                # Main Compose file (includes calendar mount)
├── docker-compose.calendar.yml       # Calendar backup (usually unnecessary)
├── .env                              # Fixed COMPOSE_FILE (prevents recurrence)
├── calendar-up.sh                    # Restart with Calendar included
├── twilio-bot/                       # Phone bot · ai_config.py
├── tools-api/                        # RAG · OpenWebUI tool API · security event database
├── security-monitor/                 # SSH/Nginx/Docker monitoring container source
├── coturn/                           # WebRTC TURN relay configuration
├── realtime-voice/                   # 🎙️ True real-time voice server (Media Streams)
└── secrets/                          # Docker Secrets and API key files
```

---

## FAQ

**Q. Calendar does not work over the phone.**  
A. Confirm that you ran “Tell me today's schedule” once in chat. This shares the key with the phone bot. If it still does not work, follow the mount checks in [Troubleshooting](#troubleshooting-and-recurrence-prevention).

**Q. My API key starts with `eyJ...` instead of `sk-`.**  
A. That is a JWT token. It works, but it expires. In Settings → Account, use the separate “Create API Key” button to create an `sk-` key and avoid expiration concerns.

**Q. If I save a contact in chat, can that person call the bot?**  
A. No. A contact is only **someone the bot can call**. To let that person call the bot, add their number to **administrator numbers (`ADMIN_NUMBERS`)**.

**Q. If I use Customer mode, can customers see the calendar?**  
A. No. Customers receive general AI support only. Sensitive features such as Calendar, SMS, and commands are restricted to administrators.

**Q. I selected the wrong purpose (Customer/Personal) during installation. Do I need to reinstall?**  
A. No. Change only the `SERVICE_MODE` line in `twilio-bot/ai_config.py` and run `docker compose restart twilio-bot`. You can freely switch between `"customer"` (Customer support) and `"personal"` (Personal assistant) without reinstalling. See [Two Operating Modes](#two-operating-modes).

**Q. Exactly what changes when I switch `SERVICE_MODE` to personal?**  
A. Incoming calls switch to a friendly check-in style, the default greeting changes to a check-in greeting, the operator keypad-0 prompt (`OPERATOR_HINT_ENABLED`) is disabled, and the AI role label changes to “Personal Phone Assistant.” Phone RAG automatically switches to unified search (phone, web, and Telegram use the same documents), and proactive calls (Memory Anchor) can be enabled. The remaining features, including administrator commands and cost protection, work the same in both modes.

**Q. Telegram also has a PIN.**  
A. The Telegram bot PIN is **separate from the phone bot PIN** (it authenticates Telegram users) and is optional. The phone bot PIN is checked only for sensitive commands (calls, SMS, saving contacts, and scheduling); it can be disabled with `ADMIN_PIN_REQUIRED = False` in `ai_config.py`.

**Q. Will the calendar disconnect again when the server reboots?**  
A. No. The recurrence fix pins the mount in the main Compose file and `.env`. The calendar remains connected regardless of how the services are started.

**Q. If I do not press 0, will the administrator not receive the call?**  
A. In standard mode (`BOT_MODE 2`), the caller must press 0 or say “operator” to transfer to a person. Otherwise, the AI continues handling the call. To have a person receive every call unconditionally, set `BOT_MODE=3` during installation or in `.env`.

**Q. How do I completely disable keypad-0 and voice transfer?**  
A. Set `OPERATOR_TRANSFER_ENABLED = False` (keypad 0) and `OPERATOR_VOICE_ENABLED = False` (voice) in `ai_config.py`. External callers will still receive AI support even when both are disabled.

**Q. What happens if I select `N` for real-time mode during installation?**  
A. Installation proceeds with the existing mode. The `realtime-voice` container and tool are installed but remain idle; calls continue to exchange one sentence at a time as before. You can enable it later by setting `REALTIME_MODE=true` in `.env`.

**Q. True Real-Time mode is enabled, but it is not real-time.**  
A. The most common cause is that `SERVER_DOMAIN` is not a public HTTPS address (`https://...`). Twilio must connect over `wss://`, so real-time mode cannot work with localhost and automatically falls back to the existing mode. Obtain a public HTTPS domain using Cloudflare Tunnel or a similar service. Then inspect connections and errors with `docker compose logs -f realtime-voice`.

**Q. How do I change the STT/TTS engine (provider or voice)?**  
A. In OpenWebUI, go to Workspace → Tools → “Voice Engine Settings” → ⚙️ Valves, change the values, and save. Changes are applied immediately. See [Voice Engine Configuration](#voice-engine-configuration-stttts-valves).

**Q. Does real-time whispering work only in real-time mode?**  
A. No. It also works in the default turn-based mode. Instructions take effect faster in True Real-Time mode.

**Q. Memory Anchor does not recall past conversations well.**  
A. Recall quality depends on Ollama embeddings. Check with `docker compose logs twilio-bot | grep 임베딩`. If you see `⚠️ dummy vector`, Ollama is unreachable. Follow [Automatic Ollama Embedding Setup](#automatic-ollama-embedding-setup-wsl2) and expose Ollama with `OLLAMA_HOST=0.0.0.0`.

**Q. How do I make the system place check-in calls automatically?**  
A. Set `MEMORY_AUTOCALL_ENABLED = True` in `twilio-bot/ai_config.py` and run `docker compose restart twilio-bot`. The safe default is “suggest” mode (notify the administrator only). For fully automatic calls, set `MEMORY_AUTOCALL_MODE = "auto"`, but observe costs and frequency for several days before enabling it. → [Memory Anchor](#-memory-anchor-call-recall-and-proactive-calls)

**Q. Call report SMS messages are cut off and too short.**  
A. The latest version increases SMS reports to 250 characters and raises the internal token limit to prevent truncation. Reinstall or rebuild the bot with `docker compose up -d --build twilio-bot`.

**Q. Telegram reports do not arrive, but SMS reports do.**  
A. Check that `.env` contains `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. The most common cause is a missing value or **not sending `/start` to the bot first**. The cause is shown by `docker compose logs twilio-bot | grep -i telegram`. → [Receive Call Reports in Telegram](#-receive-call-reports-in-telegram-optional)

**Q. Can I automatically get the other person's GPS location just by calling them?**  
A. No. An ordinary voice call cannot access the GPS sensor on the other person's device (a physical limitation of phone systems). Instead, the **GPS Location Sharing** tool sends an SMS link; when the recipient taps **Allow** in the browser, live GPS is sent (their consent is required). → [GPS Location Sharing](#️-gps-location-sharing-elderly-safety)

**Q. Can GPS Location Sharing work without the other person's consent?**  
A. No. It is not designed to do so. The recipient must open the link and personally tap **Allow** before the location is sent. Covert or forced tracking is unlawful; use this feature only with consent, for purposes such as elderly safety.

**Q. I want to change the GPS location link's validity period.**  
A. The default is 30 minutes. Change `GPS_SHARE_TTL_SEC` (in seconds) in `twilio-bot/twilio_bot.py`, then rebuild the bot. For security, avoid setting an excessively long period.

**Q. The location report contains coordinates but no map image.**  
A. This may be a permissions issue with the map-image directory (`twilio-bot/data/reports`) or a map API request failure. The latest script fixes this by setting the directory ownership to the bot user during installation. Reinstall or rebuild with `docker compose up -d --build twilio-bot`.

**Q. I want the location report to use satellite imagery.**  
A. Add a Google Maps API key to use Google hybrid satellite imagery (satellite + place labels). Enable NAVER location features during installation and enter the Google key, or put the key in `secrets/google_maps_api_key` and rebuild. Without a Google key, NAVER standard maps are used. → [Map Images — Google Satellite Imagery](#map-images--google-satellite-imagery-optional)

**Q. The satellite map looks like a standard map.**  
A. The default hybrid map overlays road and place labels on satellite imagery. In a dense urban area, the labels and roads may make it look like a standard map at first glance, but building roofs and terrain are actual imagery. For pure satellite imagery without labels, change `"maptype": "hybrid"` to `"satellite"` in the code.

**Q. A location-check call starts with “Where are you?” without a greeting.**  
A. Previously, the administrator's command could become the first utterance. The latest version always starts a location-check call with a greeting such as “Hello, [name]. I'm calling at the administrator's request…” and then asks for location consent. Reinstall or rebuild the bot.

**Q. The AI should ask for a location, but it only asks “How are you?”**  
A. The latest version removes general check-in questions from location-lookup calls and asks for location consent immediately after the greeting. (Regular check-in calls continue to have a normal check-in conversation.) Rebuild the bot to apply the change.

**Q. It cannot find station names such as “Gangnam Station.”**  
A. NAVER Geocoding finds road-name and lot-number addresses, but not station or business names (NAVER Local Search API was discontinued). Add a Kakao REST API key to search station and business names too. → [Location Lookup (NAVER + Kakao + Google)](#-location-lookup-naver--kakao--google)

**Q. The AI keeps repeating the same location-consent question.**  
A. If the person does not clearly answer yes or no, the AI asks again. The latest version limits this to **two attempts** and then skips location lookup. Reinstall or rebuild the bot.

**Q. The call recipient answered, but the report says “No answer/voicemail.”**  
A. Previously, calls with no conversation record were always classified as unanswered. The latest version also checks whether the initial greeting was played (evidence that the call was answered), distinguishing “The person answered but did not speak” from “No answer/voicemail.” Reinstall or rebuild the bot.

**Q. The AI seems impatient (interrupts and moves on too quickly).**  
A. Increase `SPEECH_TIMEOUT_OUTBOUND` (wait time after speech stops) and `TIMEOUT_OUTBOUND` (seconds before ending due to no response) in `twilio-bot/ai_config.py`. The latest defaults are 5 and 8 seconds, respectively, allowing older people time to speak slowly without being interrupted. For a more relaxed pace, increase them to 6 and 10 seconds, then run `docker compose restart twilio-bot`.

---

## License and Contributions

Review the contents of each script before using this repository. Be sure to check the terms and charges of your self-hosted environment and external services (Twilio, Telegram, AI providers).

> ⚠️ This package uses **billable external services**, including phone calls, SMS, and AI APIs. **Excessive calls can result in unexpectedly high phone charges.** Monitor usage and costs regularly.

> 🔒 **Security responsibility notice:** The **installer/operator is solely responsible for security issues arising during installation and operation; the developer accepts no responsibility in this regard.** The installer must personally inspect and manage firewalls, access permissions, secret-key handling, server security, and related matters. In addition, **all legal responsibility for call recordings and records (including consent requirements and compliance with applicable laws) rests entirely with the installer/operator and not with the developer.**
