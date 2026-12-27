# Phone Assistant (Twilio AI Phone Bot) — Settings Guide

This document extracts **only the phone assistant** features of the HackyHappy platform, with the settings you can change and how to use them. Most can be changed **without reinstalling** — a single server command or an OpenWebUI valve.

> The most common request — **turning off the "please hold on a moment" message** — is in [6. Wait message control (please hold on)](#6-wait-message-control-please-hold-on).

---

## Table of Contents

- [0. Three ways to change settings](#0-three-ways-to-change-settings)
- [1. Name, personality, profession (persona)](#1-name-personality-profession-persona)
- [2. AI model, tokens, temperature](#2-ai-model-tokens-temperature)
- [3. Service mode (personal vs customer)](#3-service-mode-personal-vs-customer)
- [4. Language](#4-language)
- [5. Speech timing and barge-in](#5-speech-timing-and-barge-in)
- [6. Wait message control (please hold on)](#6-wait-message-control-please-hold-on)
- [7. Voice engine (STT/TTS, real-time mode)](#7-voice-engine-stttts-real-time-mode)
- [8. Admin PIN and security](#8-admin-pin-and-security)
- [9. Memory (VoiceMem) and proactive auto-calls](#9-memory-voicemem-and-proactive-auto-calls)
- [10. Monthly call-time limit](#10-monthly-call-time-limit)
- [11. Recording and PDF reports](#11-recording-and-pdf-reports)
- [12. Usage examples (voice/chat commands)](#12-usage-examples-voicechat-commands)
- [Appendix. Common server commands](#appendix-common-server-commands)

> *Note: config files and in-call messages ship in Korean (this is a Korean-first build). Korean values below are the actual defaults; keep them or replace with your own language.*

---

## 0. Three ways to change settings

How you change a phone-assistant setting depends on **where** it lives.

| Path | What it changes | How it applies |
|---|---|---|
| **A. OpenWebUI valves** (tool ⚙️) | name, personality, profession, model, temperature, voice engine, wait message | Immediately on Save (no restart) |
| **B. `ai_config.py`** (edit file) | service mode, language, persona, timing, PIN, memory, call limit, messages | After `docker compose restart twilio-bot` |
| **C. Server command (voice_config.json)** | voice engine, wait message | After restart (or automatically on the next call) |

**Common workflow for path B:**

```bash
cd ~/HackyHappy-OpenWebUI
cp twilio-bot/ai_config.py twilio-bot/ai_config.py.bak   # back up first
nano twilio-bot/ai_config.py                              # edit, then Ctrl+O, Ctrl+X
docker compose restart twilio-bot                         # apply
```

> `ai_config.py` is designed as the central config: "editing only this file changes the assistant's personality, messages, and rules."

---

## 1. Name, personality, profession (persona)

Controls how the phone AI introduces itself and what tone it uses.

**Method A — OpenWebUI valve (applies instantly):**
Workspace → Tools → **"전화 어시스턴트" (Phone Assistant)** → ⚙️ Valves
- `Assistant Name` — the name the phone assistant uses
- `Assistant Personality` — conversational tone/style
- `Assistant Profession` — job/role

**Method B — `ai_config.py`:**

```python
AI_NAME_CUSTOM = "해피해키"                 # AI name
AI_ROLE_CUSTOM = "개인 AI 전화 어시스턴트"   # role
AI_PERSONALITY = "자신감 있고 따뜻하며 눈치가 빠른 대화형 조력자. 유머와 공감을 자연스럽게 사용하고, 필요할 때는 단호하고 명확하게 말합니다."
AI_PROFESSION  = "개인 전화 비서 및 커뮤니케이션 코디네이터"
```

These merge into the call persona instruction (`Your name is …, your profession is …, personality: …`).

> 💡 To reduce habitual filler like "one moment", add an instruction to `Assistant Personality` (or `AI_PERSONALITY`) such as "do not repeat unnecessary wait phrases; answer directly." (The mechanical wait message is turned off separately in [section 6](#6-wait-message-control-please-hold-on).)

---

## 2. AI model, tokens, temperature

**Method A — valve:** Phone Assistant ⚙️ Valves
- `Model Provider` — LLM provider (this build is Google Gemini, single API)
- `Model Name` — model ID used for calls
- `Temperature` — response variety 0.0–2.0 (lower = more consistent)
- `Max Tokens` — max length of a phone reply
- `Model Api Key` — **leave empty** (the shared Gemini key is used automatically)

**Method B — `ai_config.py`:**

```python
AI_MAX_TOKENS_CALL = 100   # phone reply length. Shorter = faster and better for calls
CALL_MODEL = ""            # empty = use the .env default model; set a name to override
```

> ⚠️ Phone replies should be **short**. Setting `Max Tokens` (or `AI_MAX_TOKENS_CALL`) too high makes the AI talk longer, dragging out the call and the wait. If responses feel slow and the silence is long, lower this value.

---

## 3. Service mode (personal vs customer)

A **single line** at the top of `ai_config.py` switches the whole persona.

```python
SERVICE_MODE = "customer"   # or "personal"
```

| Mode | Style | Notes |
|---|---|---|
| `customer` (default) | customer-support tone ("How can I help you?") | agent "press 0" transfer prompt ON, proactive auto-calls OFF |
| `personal` | friendly check-in tone ("How have you been?") | "press 0" prompt OFF, memory-based proactive auto-calls available |

After editing, run `docker compose restart twilio-bot`. (This is the value you chose at install; individual items can be fine-tuned further below.)

---

## 4. Language

```python
DEFAULT_LANG = "ko"   # "ko", "en", "ja", "zh"
```

- Auto-detected by the caller's **country code** (+82→Korean, +1/+44→English, +81→Japanese, +86→Chinese)
- Falls back to `DEFAULT_LANG` if detection fails
- Per-language greetings and prompts can be edited phrase-by-phrase in the `MESSAGES` dict in `ai_config.py`

---

## 5. Speech timing and barge-in

Controls how long the AI waits after the caller stops speaking, and how sensitively it accepts an interruption mid-sentence. (`ai_config.py`)

```python
# Time (seconds) to wait after the caller stops before treating speech as "done"
SPEECH_TIMEOUT_ADMIN    = "2"   # admin calls (allow longer commands)
SPEECH_TIMEOUT_INBOUND  = "5"   # inbound calls (relaxed)
SPEECH_TIMEOUT_OUTBOUND = "2"   # outbound (check-in) calls

# Barge-in (interruption) sensitivity
BARGEIN_THRESHOLD   = 0.6   # 0.0–1.0, higher = less sensitive
BARGEIN_MIN_SECONDS = 3.0   # no barge-in is counted before this time
```

- **Higher** values let callers speak slowly without being cut off, but responses come later.
- **Lower** values make the AI react faster but may cut the caller off mid-sentence.
- Also adjustable via environment variables (`os.getenv` supported).

---

## 6. Wait message control (please hold on)

The **filler message** that fills call silence while the AI generates a reply. It's controlled by `wait_filler_mode` in `voice_config.json` (also stored via an OpenWebUI valve).

| Mode | Behavior |
|---|---|
| `every` | announced every turn (original default — repeats a lot) |
| `once` | once per call only |
| **`off`** | **completely off** (no message, brief silence instead) |

### 6-1. Turn it off from the server (fastest)

```bash
docker exec -i twilio-bot python3 - <<'PY'
import json, os
f = "/app/data/voice_config.json"
d = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
d["wait_filler_mode"] = "off"        # or "once" (once per call) / "every"
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("saved:", f, "->", d.get("wait_filler_mode"))
PY

cd ~/HackyHappy-OpenWebUI && docker compose restart twilio-bot
```

- **Other settings (STT/TTS, language, etc.) are preserved** — only `wait_filler_mode` changes.
- The config is re-read on each call, so it effectively applies **from the next call**; the restart just makes it certain.

### 6-2. Verify

```bash
docker exec -i twilio-bot cat /app/data/voice_config.json   # confirm "wait_filler_mode": "off"
docker compose ps twilio-bot                                 # Up (healthy)
```

### 6-3. Prefer a short phrase instead of silence

`off` only removes the message; the processing Pause stays, so there's a **brief silence**. If that feels awkward, use `once` with a short custom text:

```bash
docker exec -i twilio-bot python3 - <<'PY'
import json, os
f = "/app/data/voice_config.json"
d = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
d["wait_filler_mode"] = "once"                 # once per call
d["wait_filler_text"] = "네, 확인 중입니다"     # empty = default "잠시만 기다려 주세요."
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("saved:", d.get("wait_filler_mode"), "/", d.get("wait_filler_text"))
PY

cd ~/HackyHappy-OpenWebUI && docker compose restart twilio-bot
```

### 6-4. Change it via a valve

Workspace → Tools → **"음성엔진 설정 (Voice Engine Settings)"** → ⚙️ Valves → set `wait_filler_mode` to `off`/`once`/`every`, and `wait_filler_text` to your phrase.

---

## 7. Voice engine (STT/TTS, real-time mode)

Speech recognition/synthesis settings used for true real-time calls (barge-in mid-speech). In `voice_config.json` (stored via valve):

```json
{
  "stt_provider": "deepgram",
  "stt_model": "nova-2",
  "tts_provider": "elevenlabs",
  "tts_voice": "21m00Tcm4TlvDq8ikWAM",
  "tts_model": "eleven_flash_v2_5",
  "language": "ko",
  "wait_filler_mode": "off"
}
```

**Via valve:** Workspace → Tools → "Voice Engine Settings" ⚙️ Valves → set STT/TTS provider, keys, voice → applies on Save.

**Also changeable by voice/chat command:**
- "Show me the current voice engine settings" → current STT/TTS
- "Change the TTS voice to abc123" → swap ElevenLabs voice
- "Switch STT to deepgram nova-3" → swap recognition model

**Enable real-time mode:** set `REALTIME_MODE=true` in `~/HackyHappy-OpenWebUI/.env` → `docker compose up -d`. (Needs a public HTTPS domain; localhost falls back.)

---

## 8. Admin PIN and security

When you call from the admin number and try a **sensitive command** (save contact, place a call, send SMS, make a reservation), a PIN is checked once. (`ai_config.py`)

```python
ADMIN_PIN_REQUIRED = True   # False = run by caller number only (no PIN)
# SENSITIVE_CMD_KEYWORDS = ["전화해줘", "문자", "저장해줘", "예약해줘"]  # customize trigger keywords
```

- Authenticate once per call; valid for the rest of that call
- Not asked for normal conversation or lookups like "today's schedule"
- Unregistered numbers (friends/customers) have no command rights, so PIN doesn't apply
- The PIN itself is the 6-digit value set at install

---

## 9. Memory (VoiceMem) and proactive auto-calls

Remembers calls per phone number and, if enabled, lets the AI **initiate** check-in calls. (`ai_config.py`)

```python
EMOTION_ALERT_ENABLED = True    # Telegram alert if signs of depression/anxiety rise (useful for elderly care)
MEMORY_SAVE_MODE = "repeat2"    # all / repeat2 (contact or 2+ calls) / contacts only
RIGHT_BRAIN_ENABLED = True      # adjust tone to the other person's personality

# Proactive auto-calls (OFF by default)
MEMORY_AUTOCALL_ENABLED    = False        # master switch
MEMORY_AUTOCALL_MODE       = "suggest"    # suggest only / auto-dial
MEMORY_AUTOCALL_HOURS      = [10, 20]     # allowed window [start, end]
MEMORY_AUTOCALL_COOLDOWN_DAYS = 7         # min gap before calling the same person again (days)
MEMORY_AUTOCALL_MAX_PER_DAY   = 3         # max per day
```

> Proactive auto-calls only make sense in `personal` mode and are OFF by default. If you enable them, double-check the time window, cooldown, and daily limits.

---

## 10. Monthly call-time limit

Caps the admin's monthly inbound call minutes to avoid bill shock. (`ai_config.py`)

```python
MONTHLY_CALL_LIMIT_ENABLED   = True   # feature on/off
MONTHLY_INBOUND_CALL_LIMIT_MIN = 300  # max minutes/month; calls blocked beyond this
MONTHLY_CALL_WARN_PERCENT    = 90     # send one Telegram warning past this %
```

> Twilio bills per call/SMS. Pair this with a budget alert in the Twilio console.

---

## 11. Recording and PDF reports

Toggled by voice/chat command during or after a call (no file edit needed).

- **Call recording:** "Turn recording on/off", "recording list" → MP3 list
- **PDF call report:** "Turn the report on/off", "report list"
- **Feature status:** "check feature status" → recording/PDF state + file counts

> ⚠️ Call recording may require the **other party's consent / legal compliance** depending on your region. This is the operator's responsibility.

---

## 12. Usage examples (voice/chat commands)

Commands the admin can give via OpenWebUI chat or by phone.

**Place a call / check-in call**
- "Call Kim Cheolsu and check in — ask how he's doing."
- "Call Mom and ask if she's had dinner."

**SMS**
- "Text Kim Cheolsu: there's a meeting tomorrow."
- → when the recipient replies, it's forwarded to the admin automatically

**Contacts**
- "Save Kim Cheolsu's number 010-1111-2222." (also works by voice on a call)

**Calendar**
- "Tell me today's schedule." / "Book a dentist appointment tomorrow at 3pm."

**Real-time whisper (direct the AI mid-call)** — via Telegram or chat:
- "Say this: tell them I'll visit soon."
- "Whisper: make the tone brighter."
- "/calls" or "call list" → see active calls

**RAG document search**
- "Find the refund policy in the PDF documents."

---

## Appendix. Common server commands

```bash
# Go to the phone-bot folder
cd ~/HackyHappy-OpenWebUI

# Edit the config file (persona, mode, language, timing, PIN, memory, call limit, etc.)
cp twilio-bot/ai_config.py twilio-bot/ai_config.py.bak   # back up
nano twilio-bot/ai_config.py
docker compose restart twilio-bot                        # apply

# Turn off the wait message ("please hold on")
docker exec -i twilio-bot python3 -c "import json,os;f='/app/data/voice_config.json';d=json.load(open(f)) if os.path.exists(f) else {};d['wait_filler_mode']='off';json.dump(d,open(f,'w'),ensure_ascii=False,indent=2);print('ok',d['wait_filler_mode'])"
docker compose restart twilio-bot

# Check current voice / wait-message settings
docker exec -i twilio-bot cat /app/data/voice_config.json

# Status and logs
docker compose ps twilio-bot
docker compose logs --tail=60 twilio-bot
```

> 💡 Changes to `ai_config.py` require `docker compose restart twilio-bot` to apply. Valves and `voice_config.json`, by contrast, are re-read on calls and apply sooner.

---

*This document covers only phone-assistant settings. For full platform install/operation see the main README; for the complete source see the source code guide.*
