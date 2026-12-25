# HackyHappy Labs — Tor Onion Security Dashboard Usage Guide

> Audience: HackyHappy Labs platform operator (admin)
> Scope: How to enable the security dashboard over a **Tor onion (.onion)** address and reach it with the **Tor Browser** — full procedure plus troubleshooting
> Last updated: 2026-12-24

---

## 0. At a glance (summary)

| Step | What to do | How |
|---|---|---|
| 1 | Turn onion serving **ON** | OpenWebUI chat "turn the onion on" or check the tool valve `onion_enabled` |
| 2 | Get the **.onion address** | Chat "onion status" or on the server `cat ~/HackyHappy-OpenWebUI/onion-share/hostname` |
| 3 | Get the **token** | On the server `grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env` |
| 4 | Open in the **Tor Browser** | `http://<address>.onion/security/dashboard?token=<token>` |
| 5 | Turn **OFF** when done | Chat "turn the onion off" (recommended) |

Access URL format:
```
http://<32+chars>.onion/security/dashboard?token=<token>
```

> ✅ Current build: with the token, the onion allows **view, download, upload, delete and cleanup** (`SECURITY_DASHBOARD_ONION_WRITE=1` by default). There is also a **token-free** public page `http://<address>.onion/shared` (read + upload) — see section 7.

---

## 1. Concept — what this is

The security dashboard is a human-facing **web page** for the server's security events (Docker / SSH / Nginx / CrowdSec detections). It lets you view events, see severity breakdowns and search, **clean up / delete** records, and **upload files (media management)**.

The dashboard is reachable two ways:

- **Local access (default):** `http://127.0.0.1:8000/security/dashboard?token=<token>` — `openapi-tools` binds only to `127.0.0.1`, so it is unreachable from outside. For remote use, prefer an SSH tunnel (`ssh -L 8000:127.0.0.1:8000 <server>`). (In the current build, with the token the onion also allows upload/delete. Local-only access: see section 6.)
- **Tor onion access (optional, the subject of this guide):** reachable at a **.onion address** through the dedicated `security-dashboard` and `tor-dashboard` containers — no open ports, no public domain, reachable only over the Tor network.

> 🔐 **Why Tor:** to let only the admin reach the dashboard over a hard-to-trace path, with no public IP, domain, or port forwarding. The **only surface exposed over the onion is the token-gated dashboard** — all of `openapi-tools` (8000) is never exposed.

---

## 2. Prerequisites

1. **Tor Browser** — a normal browser (Chrome/Edge/Safari) cannot open `.onion`. Install from [torproject.org](https://www.torproject.org/download/).
2. **Onion must be installed/configured** — created automatically at the end of install. If it isn't, on the server run:
   ```bash
   cd ~/HackyHappy-OpenWebUI && ./enable-onion-dashboard.sh
   ```
3. **Dashboard token** (`SECURITY_DASHBOARD_TOKEN`) — see section 4.
4. (If toggling via chat) the OpenWebUI tool **`security_dashboard_onion`** ("보안관제 어니언 대시보드") must be enabled on your model.

---

## 3. Turn onion serving ON (OFF by default)

For safety, **serving is OFF right after install** (so nothing is exposed the moment the server comes online). You must turn it on before connecting.

### Method A — OpenWebUI chat (recommended)

Type in chat:

- Turn on: **"turn the onion on"**
- Status / address: **"onion status"** or **"what's the onion address?"**
- Turn off: **"turn the onion off"**

When it works, it returns something like:
```
🧅 Security dashboard onion address:
xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.onion
Serving: ON
(needs the Tor Browser + the dashboard token)
```

### Method B — tool valve directly

**Workspace → Tools → "보안관제 어니언 대시보드" → ⚙️ Valves → check `onion_enabled` → save.**

> Note: OpenWebUI tools run in a container with no Docker socket, so the valve only allows/blocks serving (soft on/off). To stop the containers entirely, on the server run:
> ```bash
> cd ~/HackyHappy-OpenWebUI && docker compose stop tor-dashboard security-dashboard
> ```

---

## 4. Finding the token

The dashboard **denies access without a token** (fail-closed). The token lives in `.env`:

```bash
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env
```

Example output:
```
SECURITY_DASHBOARD_TOKEN=3f9a1c... (48 hex chars)
```

- The value **after `=`** is the token.
- It is generated at install with **`openssl rand -hex 24`** — a **48-hex-char random value** — and once created it is stored in `.env` and stays **fixed** (survives restarts).

> ⚠️ Never put the token value itself in a public repo, chat, or screenshot. Keep only the **lookup command**; read the value on your own server.

---

## 5. Connect with the Tor Browser

1. Open the **Tor Browser** and click "Connect" to join the Tor network.
2. In the address bar, enter:
   ```
   http://<onion-address>.onion/security/dashboard?token=<token>
   ```
   Example (use your own values):
   ```
   http://xxxxxxxx...xxxx.onion/security/dashboard?token=3f9a1c...
   ```
3. Once the dashboard loads, you can **view and download**, and with the token also **upload, delete, and clean up events**.

> ✅ **In the current build, with the token the onion also allows writes** (upload, delete, cleanup) — `SECURITY_DASHBOARD_ONION_WRITE=1` by default. To make the onion read-only again, set `SECURITY_DASHBOARD_ONION_WRITE=0` in `.env` and restart. For token-free sharing, use the public `/shared` page (section 7).

> 💡 `http://` is correct (Tor encrypts the connection end-to-end, so no `https` certificate is needed). The first load may be a few seconds slow — that's normal for Tor.

---

## 6. Use the admin dashboard from your local PC (SSH tunnel)

The VPS has no desktop browser and the local dashboard (`openapi-tools`, `127.0.0.1:8000`) is not exposed externally, so you bring the port to your PC with an **SSH tunnel** and open it in **your normal browser**. (Writes work on both local and onion when you have the token.)

### 6-1. (VPS) Get the token
```bash
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env
```
→ the value after `=` is the token. (Don't paste it into chats or public repos.)

### 6-2. (Your PC) Open the SSH tunnel
In Windows PowerShell or a macOS/Linux terminal:
```bash
ssh -L 8000:127.0.0.1:8000 <user>@<server-ip>
# e.g. ssh -L 8000:127.0.0.1:8000 ikjepak72@203.0.113.10
```
- After entering the password, **keep this window open** (closing it closes the tunnel).
- Meaning: your PC's `localhost:8000` → the VPS `127.0.0.1:8000`, only inside your encrypted SSH connection (no public port is opened).

### 6-3. (Your PC) Open it in a browser — a normal browser is fine
In the address bar:
```
http://127.0.0.1:8000/security/dashboard?token=<token from 6-1>
```
→ The **admin dashboard** opens. Here you can **view, download, AND upload/delete/clean up** — everything. (Any browser: Chrome/Edge/Safari — not the Tor Browser.)

### 6-4. When done
**Close the SSH window** that opened the tunnel to end the connection.

### Access methods compared
| Access | How | View/download | Upload/delete/clean |
|---|---|---|---|
| **Onion (remote, token)** | Tor Browser `.onion/security/dashboard?token=` | ✅ | ✅ (token required) |
| **Public page (no token)** | Tor Browser `.onion/shared` | ✅ | ⬆️ upload only (no delete) |
| **Local admin** | SSH tunnel → normal browser `127.0.0.1:8000` | ✅ | ✅ |

> 💡 In short: onion + token manages (upload/delete) from outside; `/shared` shares without a token; the SSH tunnel is the local-admin route.

---

## 7. Media folder — upload / view from your local PC (scp)

The actual files the dashboard's "media management" shows live in the VPS host folder **`~/HackyHappy-ai-share/`**. (Dashboard uploads go under **`dashboard-uploads/`**.)

| Purpose | Host path (VPS) | Path inside container |
|---|---|---|
| Media root | `~/HackyHappy-ai-share/` | `/app/media/` |
| Dashboard uploads | `~/HackyHappy-ai-share/dashboard-uploads/` | `/app/media/dashboard-uploads/` |
| 🧅 Onion shared (read-only) | `~/HackyHappy-ai-share/shared/` | `/app/media/shared/` |

> **Ways to upload** — ① the dashboard upload button (onion/local, token) → `dashboard-uploads/`, ② the public `/shared` page (no token) → `shared/`, ③ `scp` straight into the folder below.

### 7-1. (Your PC → VPS) Upload files
**Windows PowerShell:**
```powershell
# a single file
scp "C:\Users\me\Downloads\photo.jpg" <user>@<server-ip>:~/HackyHappy-ai-share/dashboard-uploads/
# a whole folder
scp -r "C:\Users\me\Downloads\media-folder" <user>@<server-ip>:~/HackyHappy-ai-share/
```
**macOS / Linux terminal:**
```bash
scp ~/Downloads/photo.jpg <user>@<server-ip>:~/HackyHappy-ai-share/dashboard-uploads/
scp -r ~/Downloads/media-folder <user>@<server-ip>:~/HackyHappy-ai-share/
```
e.g. `<user>@<server-ip>` = `ikjepak72@203.0.113.10`

### 7-2. (VPS → Your PC) List / download
```bash
# list only (run on your PC)
ssh <user>@<server-ip> "ls -lh ~/HackyHappy-ai-share/dashboard-uploads/"

# download one file (to the current folder)
scp <user>@<server-ip>:~/HackyHappy-ai-share/dashboard-uploads/photo.jpg .

# download the whole folder
scp -r <user>@<server-ip>:~/HackyHappy-ai-share ./HackyHappy-ai-share
```
Windows PowerShell uses the same form (only the local path differs: `.` or `C:\...`).

### 7-3. Which folder shows where (important)

| Folder | Local admin dashboard | Onion (Tor, remote) |
|---|---|---|
| `dashboard-uploads/` | ✅ view · download · upload · delete | ✅ with token: view · download · upload · delete |
| `shared/` | ✅ view · download | ✅ dashboard (token) view·download + public `/shared` (no token) view·upload |

For **token-free** external sharing (view + upload), use `shared/` and the public `/shared` page; for full token-based management, use the onion dashboard.

### 7-4. 🧅 Shared folder `/shared` — view & upload from outside, no token

`shared/` is served by the **token-free public page** `http://<address>.onion/shared`, which allows **view, download, and upload** (no delete). The same files also appear in the dashboard's **"🧅 공유 보기 전용 폴더"** panel.

**Print the full shared-folder URL (on the VPS):**
```bash
echo "http://$(cat ~/HackyHappy-OpenWebUI/onion-share/hostname)/shared"
```
→ Paste the result into the Tor Browser. (Onion serving must be ON.)

**Usage**
1. **Upload**: the "파일 업로드" button on the public `/shared` page (no token), or `scp <file> <user>@<server-ip>:~/HackyHappy-ai-share/shared/`, or copy directly on the VPS.
2. **View / download**: open the URL above in the Tor Browser → click a filename.
3. **View locally**: SSH tunnel (section 6) → `http://127.0.0.1:8000/shared`.
4. **Rename the folder** (optional): add `SECURITY_DASHBOARD_VIEW_DIR=<name>` to `.env`, then `cd ~/HackyHappy-OpenWebUI && docker compose up -d openapi-tools security-dashboard`.

> ⚠️ `/shared` has **no token** — anyone who knows the address can view and upload. Put only shareable files there; rotate with `./rotate-onion.sh` if the address leaks.

> 💡 Permissions note: the paths are under the install user's home (e.g. `ikjepak72`), so `scp` works directly. If the container can't read a file, run once on the VPS: `chmod -R a+r ~/HackyHappy-ai-share`

---

## 8. Turn off / rotate

- **Turn off (recommended, after use):** chat "turn the onion off" or uncheck the valve `onion_enabled`. Onion access then returns `503`.
- **Rotate to a new random address:**
  ```bash
  cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh
  ```
  After rotating, the **old `.onion` address stops working immediately**.
- **Rotate the token:** replace the `SECURITY_DASHBOARD_TOKEN=` value in `.env` with a new one (`openssl rand -hex 24`), then:
  ```bash
  cd ~/HackyHappy-OpenWebUI && docker compose up -d security-dashboard openapi-tools
  ```
  Any URL with the old token stops working immediately.

---

## 9. Troubleshooting

### 9-1. "onion status" returns `401 Unauthorized`

> `onion toggle error: 401 Client Error: Unauthorized for url: http://openapi-tools:8000/security/onion-toggle`

**Cause:** the tool's `security_api_secret` valve does not match the server's `.env` **`API_SECRET`**. (It is auto-set on a fresh install, but a server upgraded from an older bundle needs it set manually.)

**Fix:**
1. Read the value on the server:
   ```bash
   grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env
   ```
2. Paste that value into the valve:
   **Workspace → Tools → "보안관제 어니언 대시보드" → ⚙️ Valves → `security_api_secret`** → save.
3. Run "onion status" again in chat.

> `API_SECRET` (the internal auth secret you paste into the valve) and `SECURITY_DASHBOARD_TOKEN` (the dashboard access token) are **different values** — don't confuse them.
> If it still returns 401 after matching, check that the container holds the same value:
> ```bash
> docker compose exec open-webui printenv API_SECRET
> ```

### 9-2. Symptoms by response

| Symptom | Cause | Action |
|---|---|---|
| `503 Service Unavailable` | Onion serving is OFF | Chat "turn the onion on" or check valve `onion_enabled` |
| `401` / `403` | Token mismatch / missing | Check the URL's `?token=<value>` matches `SECURITY_DASHBOARD_TOKEN` in `.env` |
| Page won't open / connection fails | Tor not connected, or address typo | Check Tor Browser connectivity; re-check the `.onion` (`cat onion-share/hostname`) |
| "onion service is not configured yet" | Onion containers not installed | On the server run `./enable-onion-dashboard.sh` |
| Won't open in a normal browser | `.onion` is Tor-only | Open in the **Tor Browser** |

### 9-3. Upload/delete buttons are missing

- Delete/upload are **token-gated**, so make sure `SECURITY_DASHBOARD_TOKEN` is set in `.env` and passed in the URL as `?token=`.
- If they're missing over the onion: check `SECURITY_DASHBOARD_ONION_WRITE=1` in `.env` (`0`/unset makes the onion read-only).

---

## 10. Security practices

- Deleting, uploading, and onion exposure are all **token-gated**; proxied external requests get `403`, and every deletion is recorded as an **audit event**.
- A **full URL that includes the token** is itself access/delete/upload authority — never share it as a link or screenshot.
- When not in use, **serving OFF** is safest (don't leave it exposed permanently).
- Actual **firewall IP un-banning** is handled by **CrowdSec**, not this dashboard:
  ```bash
  sudo cscli decisions delete --ip <IP>
  ```
- If you suspect a token/secret was exposed, immediately **rotate the token** (section 8) and **rotate the address** (`rotate-onion.sh`).

---

## 11. Quick command reference (on the server)

```bash
# Show the onion address
cat ~/HackyHappy-OpenWebUI/onion-share/hostname

# Print the full shared-folder URL (no token)
echo "http://$(cat ~/HackyHappy-OpenWebUI/onion-share/hostname)/shared"

# Show the dashboard token (used in the URL ?token=)
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env

# Show the internal secret for the tool valve (paste into security_api_secret to fix 401)
grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env

# Install/enable the onion (if not configured)
cd ~/HackyHappy-OpenWebUI && ./enable-onion-dashboard.sh

# Rotate to a new random onion address
cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh

# Stop the onion containers entirely
cd ~/HackyHappy-OpenWebUI && docker compose stop tor-dashboard security-dashboard

# Upload a file to the media folder (from your PC)
scp <file> <user>@<server-ip>:~/HackyHappy-ai-share/dashboard-uploads/

# List / download the whole media folder (from your PC)
ssh <user>@<server-ip> "ls -lh ~/HackyHappy-ai-share/dashboard-uploads/"
scp -r <user>@<server-ip>:~/HackyHappy-ai-share ./HackyHappy-ai-share
```

Final access URL:
```
http://<onion-address>.onion/security/dashboard?token=<SECURITY_DASHBOARD_TOKEN value>
```

---

*Commands and paths in this guide assume the install folder is `~/HackyHappy-OpenWebUI`. For deeper onion add-on behavior, see `onion-dashboard/README-ONION-DASHBOARD-KO.md` in the bundle.*
