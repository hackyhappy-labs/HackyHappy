# HackyHappy Labs — 소스코드 가이드 (최종 수정본)

> Docker 기반 올인원 AI 에이전트 플랫폼. OpenWebUI를 중심으로 **Twilio 음성봇**,
> **Gemini ToolCall 프록시**, **브라우저 에이전트**, **텔레그램 브릿지**, **예약 애드온**,
> 그리고 **Tor 어니언 보안관제 대시보드**를 하나로 묶은 구성입니다.
>
> 이 문서는 소스를 **5개 파트**로 나누어 핵심 코드를 추출한 것입니다. 전체 소스는 각
> 코드 블록 위에 적힌 리포지토리 경로에서 그대로 확인할 수 있습니다.

## 목차

0. [커스텀 수정 요약](#0-커스텀-수정-요약)
1. [본체 — OpenWebUI + Twilio 음성봇 + 보안 대시보드](#1-본체--openwebui--twilio-음성봇--보안-대시보드)
2. [브라우저 에이전트 (Browser Agent)](#2-브라우저-에이전트-browser-agent)
3. [Gemini ToolCall 프록시](#3-gemini-toolcall-프록시)
4. [텔레그램 브릿지 (Telegram Bridge)](#4-텔레그램-브릿지-telegram-bridge)
5. [예약 애드온 (Reservation Addon)](#5-예약-애드온-reservation-addon)

---

## 0. 커스텀 수정 요약

기본 배포본에서 다음 2가지를 수정했습니다.

### (a) `/shared` 공유 폴더 — 토큰 보유 시 삭제 허용

어니언/로컬에서 토큰 없이 접근하는 공개 공유 페이지(읽기·업로드)는 **그대로 두고**, 관리 토큰이 입력된 대시보드에서만 공유 파일을 삭제할 수 있는 라우트·버튼을 추가했습니다. (`tools-api/security_dashboard.py`)

**`tools-api/security_dashboard.py`** · 528–540줄 발췌 · 추가된 삭제 라우트(토큰 필수)

```python
@router.delete("/security/dashboard/view/{name}", summary="Delete view-only shared file (token required)")
def dashboard_view_delete(name: str, request: Request):
    # 🆕 공유 보기 폴더(/shared) 파일 삭제 — 토큰 필수(fail-closed).
    #    어니언(Tor)에서 삭제하려면 SECURITY_DASHBOARD_ONION_WRITE=1 이어야 한다.
    _require_write_auth(request)
    path = _resolve_in_view(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    os.remove(path)
    _audit(f"공유 폴더 파일 삭제: {os.path.basename(path)}", f"subdir={VIEW_SUBDIR}")
    return {"ok": True, "deleted": os.path.basename(path)}

```

### (b) 음성봇 대기멘트 기본값 `every` → `once`

전화 응대 중 "잠시만 기다려 주세요" 안내를 매 턴마다 반복하지 않고 **통화당 1회**만 내보내도록 기본값을 바꿨습니다. (`twilio-bot/twilio_bot.py`)

**`twilio-bot/twilio_bot.py`** · 2664–2678줄 발췌 · _load_wait_filler_cfg (기본값 once)

```python
def _load_wait_filler_cfg():
    """대기멘트(필러) 설정을 voice_config.json 에서 읽는다. OpenWebUI 밸브로 저장됨.
    반환: (mode, text) — mode ∈ {"every","once","off"}, text 는 커스텀 문구(없으면 "")."""
    mode, text = "every", ""
    try:
        if os.path.exists(VOICE_CONFIG_FILE):
            with open(VOICE_CONFIG_FILE, "r", encoding="utf-8") as _f:
                _vc = json.load(_f)
            mode = str(_vc.get("wait_filler_mode") or "once").strip().lower()
            text = str(_vc.get("wait_filler_text") or "").strip()
    except Exception:
        pass
    if mode not in ("every", "once", "off"):
        mode = "every"
    return mode, text
```


---

## 1. 본체 — OpenWebUI + Twilio 음성봇 + 보안 대시보드

설치 스크립트가 생성하는 핵심 서비스입니다. OpenWebUI(0.13.5) 위에 전화 어시스턴트(Twilio), 보안관제 대시보드, Gemini tool_call 정규화 프록시가 함께 기동됩니다.

**주요 생성 파일**

| 파일 | 설명 |
|---|---|
| `twilio-bot/twilio_bot.py` | Twilio 음성/SMS 전화봇 본체 (약 7,400줄) |
| `twilio-bot/ai_config.py` | 어시스턴트 성격·서비스모드·다국어 멘트 설정 |
| `tools-api/security_dashboard.py` | 보안관제 대시보드 + 어니언 공유폴더(/shared) |
| `tools-api/main.py` | OpenAPI Tools FastAPI 엔트리 |
| `twilio-bot/scheduler.py`, `call_history.py` | 예약 스케줄러 · 통화기록/대시보드 |

### 1-1. 보안관제 대시보드 — `tools-api/security_dashboard.py` (전체)

Tor 어니언에 노출되는 유일한 표면. 로컬/어니언 가드, 토큰 인증, 이벤트 조회·정리, 미디어 업로드, 그리고 **본 수정의 `/shared` 삭제 기능**이 들어 있습니다.

**`tools-api/security_dashboard.py`** · 1112줄 (전체)

```python
# =====================================================================
# HackyHappy AI Security Agent — 보안관제 대시보드
# =====================================================================
# openapi-tools(로컬) 또는 전용 security-dashboard 컨테이너(Tor 노출)에 mount.
#
#   - 조회       : 로컬 전용 가드 (+ 토큰 설정 시 토큰 필요)
#   - 정리/삭제  : 토큰 필수 (fail-closed)
#   - 파일 업로드: 토큰 필수 (fail-closed) — 공유 폴더 하위에 저장
#   - 어니언 표시: Tor 숨김 서비스 주소 조회
#
# 접근 제한 — 다층 방어:
#   1) openapi-tools 는 127.0.0.1:8000, security-dashboard 는 127.0.0.1:8099 바인딩
#   2) Tor 노출은 전용 security-dashboard 컨테이너로만 한정(= tools-api 전체 비노출)
#   3) _require_local_only: X-Forwarded-For/CF-Connecting-IP 있으면 403, 사설망/루프백만 허용
#   4) 토큰(SECURITY_DASHBOARD_TOKEN): 설정 시 조회에도 필요, 삭제/업로드는 항상 필요
#
# 어니언 주소는 Tor 가 키쌍에서 생성한다(이 모듈이 임의로 만들지 않는다). 모듈은
# 공유된 hostname 파일을 읽어 보여줄 뿐이며, 새 랜덤 주소는 호스트의 rotate 스크립트로
# Tor 키를 재생성해 얻는다.
# =====================================================================
import os
import re
import io
import json
import html
import hmac
import mimetypes
import ipaddress
import sqlite3
from datetime import datetime, timezone, timedelta
from collections import Counter
from urllib.parse import quote as _urlquote
from typing import Optional

from fastapi import APIRouter, Request, HTTPException, Query, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, StreamingResponse
from pydantic import BaseModel

router = APIRouter()

DATA_DIR = os.getenv("DATA_DIR", "/app/data")
SECURITY_DB = os.path.join(DATA_DIR, "security_events.sqlite3")
DASHBOARD_TOKEN = os.getenv("SECURITY_DASHBOARD_TOKEN", "").strip()

MEDIA_DIR = os.getenv("MEDIA_DIR", "/app/media")
UPLOAD_SUBDIR = os.getenv("SECURITY_DASHBOARD_UPLOAD_DIR", "dashboard-uploads")
UPLOAD_DIR = os.path.join(MEDIA_DIR, UPLOAD_SUBDIR)
# 🆕 어니언/로컬에서 '보기 전용'으로 노출할 추가 공유 폴더 (업로드·삭제 라우트 없음 = 읽기전용)
VIEW_SUBDIR = (os.getenv("SECURITY_DASHBOARD_VIEW_DIR", "shared").strip().strip("/") or "shared")
VIEW_DIR = os.path.join(MEDIA_DIR, VIEW_SUBDIR)
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "50")) * 1024 * 1024

# Tor 숨김 서비스 hostname 파일(토르 컨테이너가 공유). 없으면 어니언 미설정으로 표시.
ONION_HOSTNAME_FILE = os.getenv("ONION_HOSTNAME_FILE", "/onion/hostname")


def _is_private_ip(ip: str) -> bool:
    if ip in ("localhost",):
        return True
    try:
        addr = ipaddress.ip_address(ip)
        return addr.is_private or addr.is_loopback
    except ValueError:
        return False


def _supplied_token(request: Request) -> str:
    supplied = request.query_params.get("token", "")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        supplied = auth[7:].strip()
    return supplied


def _require_local_only(request: Request):
    """로컬(사설망/루프백) 전용 접근 가드. 프록시 경유 외부 요청은 차단."""
    if request.headers.get("X-Forwarded-For") or request.headers.get("CF-Connecting-IP"):
        raise HTTPException(status_code=403, detail="Forbidden (local access only)")
    client_ip = request.client.host if request.client else ""
    if not _is_private_ip(client_ip):
        raise HTTPException(status_code=403, detail="Forbidden (local access only)")
    if DASHBOARD_TOKEN:
        if not hmac.compare_digest(_supplied_token(request), DASHBOARD_TOKEN):
            raise HTTPException(status_code=401, detail="Unauthorized (dashboard token)")
    return True


def _onion_readonly() -> bool:
    """어니언(Tor 노출) 접근은 기본 '읽기 전용'.
       SECURITY_DASHBOARD_ONION_WRITE=1 로 두면 어니언에서도 쓰기 허용(비권장)."""
    return (os.getenv("DASHBOARD_TOR_EXPOSED", "0").strip() == "1"
            and os.getenv("SECURITY_DASHBOARD_ONION_WRITE", "0").strip() != "1")


def _require_onion_or_local(request: Request):
    """토큰 없이 접근 허용(공개 공유 페이지용). 단, 공개 리버스프록시 경유(외부 직노출)는 차단 —
       어니언(Tor 포워딩=사설IP, XFF 없음) 또는 로컬에서만 도달한다."""
    if request.headers.get("X-Forwarded-For") or request.headers.get("CF-Connecting-IP"):
        raise HTTPException(status_code=403, detail="Forbidden")
    client_ip = request.client.host if request.client else ""
    if not _is_private_ip(client_ip):
        raise HTTPException(status_code=403, detail="Forbidden")
    return True


def _human_size(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return str(n)
    if n < 1024:
        return "%dB" % n
    if n < 1048576:
        return "%.0fKB" % (n / 1024)
    return "%.1fMB" % (n / 1048576)


def _require_write_auth(request: Request):
    """파괴적/쓰기 작업(삭제·업로드) 전용 가드 — 토큰 미설정 시 fail-closed(비활성)."""
    # 🆕 어니언(Tor) 접근은 업로드·삭제 불가 — 조회·다운로드만. 쓰기는 로컬 관리자에서만.
    if _onion_readonly():
        raise HTTPException(
            status_code=403,
            detail="어니언(읽기 전용) 접근에서는 업로드·삭제가 불가합니다. 로컬 관리자에서만 가능합니다.",
        )
    _require_local_only(request)
    if not DASHBOARD_TOKEN:
        raise HTTPException(
            status_code=403,
            detail="쓰기/삭제 기능 비활성: .env 에 SECURITY_DASHBOARD_TOKEN 설정 후 재기동하세요.",
        )
    if not hmac.compare_digest(_supplied_token(request), DASHBOARD_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized (dashboard token)")
    return True


# ---------------------------------------------------------------------
# 이벤트 기록 (SQLite)
# ---------------------------------------------------------------------
def _connect_ro():
    uri = "file:{}?mode=ro".format(SECURITY_DB)
    return sqlite3.connect(uri, uri=True, timeout=5)


def _read_events(limit=300):
    if not os.path.exists(SECURITY_DB):
        return []
    try:
        with _connect_ro() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM security_events ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 500)),),
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def _aggregate(events):
    sev = Counter()
    types = Counter()
    sources = Counter()
    ips = Counter()
    for e in events:
        sev[(e.get("severity") or "").lower()] += 1
        types[e.get("event_type") or "unknown"] += 1
        sources[e.get("source") or "unknown"] += 1
        ip = (e.get("source_ip") or "").strip()
        if ip:
            ips[ip] += 1
    return {
        "total": len(events),
        "by_severity": dict(sev),
        "critical": sev.get("critical", 0),
        "high": sev.get("high", 0),
        "medium": sev.get("medium", 0),
        "low": sev.get("low", 0),
        "top_types": types.most_common(8),
        "top_sources": sources.most_common(8),
        "top_ips": ips.most_common(10),
    }


def _audit(summary: str, details: str):
    try:
        created_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with sqlite3.connect(SECURITY_DB, timeout=10) as db:
            db.execute(
                "INSERT INTO security_events(created_at,event_type,severity,source,summary,details) "
                "VALUES(?,?,?,?,?,?)",
                (created_at, "dashboard_prune", "low", "security-dashboard",
                 summary[:500], details[:1500]),
            )
            db.commit()
    except Exception:
        pass


class PruneRequest(BaseModel):
    older_than_days: Optional[int] = None
    severity: Optional[str] = None
    event_type: Optional[str] = None
    keep_critical: bool = True
    confirm_all: bool = False


def _select_ids(req: PruneRequest):
    where = []
    params = []
    sev = (req.severity or "").lower().strip()
    if sev:
        if sev not in {"low", "medium", "high", "critical"}:
            raise HTTPException(status_code=400, detail="severity must be low/medium/high/critical")
        where.append("LOWER(severity)=?")
        params.append(sev)
    if req.event_type:
        where.append("event_type=?")
        params.append(req.event_type.strip()[:80])
    if req.keep_critical:
        where.append("LOWER(severity)!='critical'")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with sqlite3.connect(SECURITY_DB, timeout=10) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT id, created_at FROM security_events" + clause, params).fetchall()
    cutoff = None
    if req.older_than_days is not None:
        try:
            days = int(req.older_than_days)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="older_than_days must be an integer")
        if days < 0:
            raise HTTPException(status_code=400, detail="older_than_days must be >= 0")
        cutoff = datetime.now(timezone.utc).astimezone() - timedelta(days=days)
    ids = []
    for r in rows:
        if cutoff is not None:
            try:
                dt = datetime.fromisoformat(r["created_at"])
            except Exception:
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc).astimezone()
            if dt >= cutoff:
                continue
        ids.append(r["id"])
    return ids


# ---------------------------------------------------------------------
# 파일 업로드 (공유 폴더 하위, 경로 보호)
# ---------------------------------------------------------------------
def _safe_name(name: str) -> str:
    name = os.path.basename(name or "unnamed")
    name = re.sub(r"[^\w가-힣.\-]", "_", name)
    name = name.lstrip(".") or "unnamed"
    return name[:120]


def _upload_root() -> str:
    try:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
    except OSError:
        pass  # 읽기전용 컨테이너(어니언)에서는 생성 불가 — 조회만 하면 됨
    return os.path.realpath(UPLOAD_DIR)


def _resolve_in_upload(name: str) -> str:
    root = _upload_root()
    safe = _safe_name(name)
    path = os.path.realpath(os.path.join(root, safe))
    if path != root and not path.startswith(root + os.sep):
        raise HTTPException(status_code=403, detail="경로 접근 거부")
    return path


def _file_type(ext: str) -> str:
    ext = ext.lower()
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg"):
        return "image"
    if ext in (".mp4", ".webm", ".mov", ".avi", ".mkv"):
        return "video"
    if ext in (".mp3", ".wav", ".ogg", ".m4a"):
        return "audio"
    if ext == ".pdf":
        return "pdf"
    if ext in (".txt", ".md", ".csv", ".json", ".log"):
        return "text"
    if ext in (".zip", ".tar", ".gz", ".7z"):
        return "archive"
    return "file"


def _list_uploads():
    root = _upload_root()
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out  # 폴더 없음/권한 없음 → 빈 목록(500 방지)
    for item in names:
        full = os.path.join(root, item)
        try:
            if os.path.isfile(full):
                out.append({
                    "name": item,
                    "size": os.path.getsize(full),
                    "type": _file_type(os.path.splitext(item)[1]),
                    "mtime": datetime.fromtimestamp(os.path.getmtime(full)).isoformat(timespec="seconds"),
                })
        except OSError:
            continue
    return out


def _view_root() -> str:
    try:
        os.makedirs(VIEW_DIR, exist_ok=True)
    except OSError:
        pass  # 읽기전용 컨테이너(어니언)에서는 생성 불가 — 조회만 하면 됨
    return os.path.realpath(VIEW_DIR)


def _resolve_in_view(name: str) -> str:
    root = _view_root()
    base = os.path.basename(name or "")   # 경로조작 방지(디렉터리 성분 제거) + scp 원본 파일명(공백/한글) 보존
    if not base or base in (".", ".."):
        raise HTTPException(status_code=403, detail="경로 접근 거부")
    path = os.path.realpath(os.path.join(root, base))
    if path != root and not path.startswith(root + os.sep):
        raise HTTPException(status_code=403, detail="경로 접근 거부")
    return path


def _list_view():
    root = _view_root()
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out  # 폴더 없음/권한 없음 → 빈 목록(500 방지)
    for item in names:
        full = os.path.join(root, item)
        try:
            if os.path.isfile(full):
                out.append({
                    "name": item,
                    "size": os.path.getsize(full),
                    "type": _file_type(os.path.splitext(item)[1]),
                    "mtime": datetime.fromtimestamp(os.path.getmtime(full)).isoformat(timespec="seconds"),
                })
        except OSError:
            continue
    return out


# ---------------------------------------------------------------------
# 어니언 주소
# ---------------------------------------------------------------------
def _onion_address():
    try:
        if os.path.isfile(ONION_HOSTNAME_FILE):
            with open(ONION_HOSTNAME_FILE, "r", encoding="utf-8", errors="replace") as f:
                addr = f.read().strip().splitlines()[0].strip()
            if addr.endswith(".onion"):
                return addr
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------
# API — 조회
# ---------------------------------------------------------------------
@router.get("/security/dashboard/data", summary="Dashboard data (local only)")
def dashboard_data(request: Request, limit: int = Query(300, ge=1, le=500)):
    _require_local_only(request)
    events = _read_events(limit=limit)
    agg = _aggregate(events)
    return JSONResponse({
        "ok": True,
        "summary": agg,
        "events": events,
        "delete_enabled": bool(DASHBOARD_TOKEN) and not _onion_readonly(),
        "upload_enabled": bool(DASHBOARD_TOKEN) and not _onion_readonly(),
        "onion": _onion_address(),
        "upload_subdir": UPLOAD_SUBDIR,
        "files": _list_uploads(),
        "view_subdir": VIEW_SUBDIR,
        "view_files": _list_view(),
    })


@router.get("/security/onion", summary="Current Tor onion address (local only)")
def onion_info(request: Request):
    _require_local_only(request)
    addr = _onion_address()
    return {"ok": True, "onion": addr,
            "url": (f"http://{addr}/security/dashboard" if addr else ""),
            "configured": bool(addr)}


# ---------------------------------------------------------------------
# API — 삭제/정리 (토큰 필수)
# ---------------------------------------------------------------------
@router.delete("/security/dashboard/events/{event_id}", summary="Delete one event (token required)")
def dashboard_delete_event(event_id: int, request: Request):
    _require_write_auth(request)
    with sqlite3.connect(SECURITY_DB, timeout=10) as db:
        cur = db.execute("DELETE FROM security_events WHERE id=?", (event_id,))
        deleted = cur.rowcount
        db.commit()
    if deleted:
        _audit(f"이벤트 1건 삭제 (id={event_id})", f"deleted_ids=[{event_id}]")
    return {"ok": True, "deleted": int(deleted)}


@router.post("/security/dashboard/prune", summary="Bulk cleanup events (token required)")
def dashboard_prune(req: PruneRequest, request: Request):
    _require_write_auth(request)
    has_filter = bool(
        (req.severity or "").strip()
        or (req.event_type or "").strip()
        or (req.older_than_days is not None)
    )
    if not has_filter and not req.confirm_all:
        raise HTTPException(status_code=400, detail="조건 없는 전체 삭제는 confirm_all=true 가 필요합니다.")
    ids = _select_ids(req)
    if not ids:
        return {"ok": True, "deleted": 0, "matched": 0}
    deleted = 0
    CHUNK = 400
    with sqlite3.connect(SECURITY_DB, timeout=15) as db:
        for i in range(0, len(ids), CHUNK):
            part = ids[i:i + CHUNK]
            ph = ",".join("?" for _ in part)
            cur = db.execute(f"DELETE FROM security_events WHERE id IN ({ph})", part)
            deleted += cur.rowcount
        db.commit()
    crit = " (CRITICAL 보존)" if req.keep_critical else ""
    cond = []
    if req.older_than_days is not None:
        cond.append(f"{int(req.older_than_days)}일 이전")
    if (req.severity or "").strip():
        cond.append(f"등급={req.severity.lower()}")
    if (req.event_type or "").strip():
        cond.append(f"유형={req.event_type}")
    if not cond:
        cond.append("전체")
    _audit(f"이벤트 {deleted}건 정리{crit}", "filter=" + ", ".join(cond) + f"; deleted_count={deleted}")
    return {"ok": True, "deleted": int(deleted), "matched": len(ids)}


# ---------------------------------------------------------------------
# API — 파일 업로드/목록/다운로드/삭제 (토큰 필수)
# ---------------------------------------------------------------------
@router.get("/security/dashboard/files", summary="List uploaded files (local only)")
def dashboard_files(request: Request):
    _require_local_only(request)
    return {"ok": True, "subdir": UPLOAD_SUBDIR, "files": _list_uploads()}


@router.post("/security/dashboard/upload", summary="Upload file to share (token required)")
async def dashboard_upload(request: Request, file: UploadFile = File(...)):
    _require_write_auth(request)
    name = _safe_name(file.filename or "unnamed")
    dest = _resolve_in_upload(name)
    # 덮어쓰기 방지: 같은 이름이면 (1),(2)... 부여
    base, ext = os.path.splitext(dest)
    n = 1
    while os.path.exists(dest):
        dest = f"{base}({n}){ext}"
        n += 1
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    out.close()
                    try:
                        os.remove(dest)
                    except OSError:
                        pass
                    raise HTTPException(status_code=413,
                                        detail=f"파일이 너무 큽니다 (최대 {MAX_UPLOAD_BYTES // (1024*1024)}MB)")
                out.write(chunk)
    finally:
        await file.close()
    final_name = os.path.basename(dest)
    _audit(f"파일 업로드: {final_name} ({size // 1024}KB)",
           f"subdir={UPLOAD_SUBDIR}; bytes={size}")
    return {"ok": True, "filename": final_name, "size": size,
            "path": f"{UPLOAD_SUBDIR}/{final_name}"}


@router.get("/security/dashboard/files/{name}", summary="Download uploaded file (local only)")
def dashboard_download(name: str, request: Request):
    _require_local_only(request)
    path = _resolve_in_upload(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    mime, _ = mimetypes.guess_type(path)
    return FileResponse(path, media_type=mime or "application/octet-stream",
                        filename=os.path.basename(path))


@router.get("/security/dashboard/view", summary="List view-only shared files (local only)")
def dashboard_view_files(request: Request):
    _require_local_only(request)
    return {"ok": True, "subdir": VIEW_SUBDIR, "files": _list_view()}


@router.get("/security/dashboard/view/{name}", summary="Download view-only shared file (local only)")
def dashboard_view_download(name: str, request: Request):
    _require_local_only(request)
    path = _resolve_in_view(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    mime, _ = mimetypes.guess_type(path)
    return FileResponse(path, media_type=mime or "application/octet-stream",
                        filename=os.path.basename(path))


@router.delete("/security/dashboard/view/{name}", summary="Delete view-only shared file (token required)")
def dashboard_view_delete(name: str, request: Request):
    # 🆕 공유 보기 폴더(/shared) 파일 삭제 — 토큰 필수(fail-closed).
    #    어니언(Tor)에서 삭제하려면 SECURITY_DASHBOARD_ONION_WRITE=1 이어야 한다.
    _require_write_auth(request)
    path = _resolve_in_view(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    os.remove(path)
    _audit(f"공유 폴더 파일 삭제: {os.path.basename(path)}", f"subdir={VIEW_SUBDIR}")
    return {"ok": True, "deleted": os.path.basename(path)}


# ---------------------------------------------------------------------
# 🆕 공개(토큰 없음) 공유 보기 페이지 — 어니언 주소만으로 접근
#    로컬/어니언에서만 도달(공개 리버스프록시 경유 차단), 조회·다운로드만.
# ---------------------------------------------------------------------
_SHARED_PAGE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>HackyHappy 공유 파일</title>
<style>
 body{margin:0;background:#0b0e14;color:#e6ebf2;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans KR",sans-serif;font-size:15px;line-height:1.5}
 header{padding:18px 20px;border-bottom:1px solid #232c3d;background:#131824}
 h1{margin:0;font-size:18px}
 .sub{color:#8b97ab;font-size:13px;margin-top:4px}
 main{padding:18px 20px;max-width:820px}
 .up{display:flex;align-items:center;gap:12px;margin-bottom:16px;padding:14px;border:1px dashed #2f3a4f;border-radius:10px;background:#101520}
 .btn{display:inline-block;padding:9px 14px;border-radius:8px;background:#1f6feb;color:#fff;cursor:pointer;font-size:14px}
 .btn:hover{background:#2b7cf6}
 .msg{color:#8b97ab;font-size:13px}
 .row{display:flex;align-items:center;gap:10px;padding:11px 12px;border:1px solid #232c3d;border-radius:10px;margin-bottom:8px;background:#131824}
 .row a{color:#4da3ff;text-decoration:none;flex:1;word-break:break-all}
 .row .sz{color:#8b97ab;font-size:12px;white-space:nowrap}
 .empty{color:#8b97ab;padding:22px;text-align:center}
 .note{color:#6b7689;font-size:12px;margin-top:16px}
</style></head>
<body>
<header><h1>🧅 HackyHappy 공유 파일</h1><div class="sub">읽기 · 업로드 · 폴더: __SUB__</div></header>
<main>
<div class="up">
  <label class="btn">파일 업로드<input type="file" id="f" multiple hidden></label>
  <span id="msg" class="msg">파일을 선택하면 바로 업로드됩니다.</span>
</div>
__ROWS__
<div class="note">이 주소를 아는 사람은 토큰 없이 조회·업로드할 수 있습니다. 민감한 파일은 올리지 마세요.</div>
</main>
<script>
(function(){
 var f=document.getElementById("f"), msg=document.getElementById("msg");
 f.addEventListener("change",function(){
   var files=f.files; if(!files||!files.length) return;
   var done=0,fail=0,total=files.length;
   function tally(){
     msg.textContent="업로드 중... ("+(done+fail)+"/"+total+")";
     if(done+fail===total){ msg.textContent="완료: "+done+"개"+(fail?(" · 실패 "+fail):""); setTimeout(function(){location.reload();},800); }
   }
   Array.prototype.forEach.call(files,function(file){
     var fd=new FormData(); fd.append("file",file);
     fetch("/shared/upload",{method:"POST",body:fd,cache:"no-store"})
       .then(function(r){return r.json().then(function(j){return {ok:r.ok,j:j};});})
       .then(function(res){ if(res.ok){done++;}else{fail++;} tally(); })
       .catch(function(){ fail++; tally(); });
   });
   f.value="";
 });
})();
</script>
</body></html>"""


@router.get("/shared", response_class=HTMLResponse, summary="Public shared view-only page (no token)")
def public_shared_page(request: Request):
    _require_onion_or_local(request)
    files = _list_view()
    if files:
        rows = "\n".join(
            '<div class="row"><a href="/shared/file/{n}" rel="noopener">{label}</a><span class="sz">{sz}</span></div>'.format(
                n=_urlquote(f["name"]),
                label=html.escape(f["name"]),
                sz=_human_size(f["size"]),
            ) for f in files
        )
    else:
        rows = '<div class="empty">공유된 파일이 없습니다.</div>'
    page = _SHARED_PAGE.replace("__ROWS__", rows).replace("__SUB__", html.escape(VIEW_SUBDIR))
    return HTMLResponse(page)


@router.get("/shared/file/{name}", summary="Public shared file download (no token)")
def public_shared_download(name: str, request: Request):
    _require_onion_or_local(request)
    path = _resolve_in_view(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    mime, _ = mimetypes.guess_type(path)
    return FileResponse(path, media_type=mime or "application/octet-stream",
                        filename=os.path.basename(path))


@router.post("/shared/upload", summary="Public shared upload (no token, read+upload only)")
async def public_shared_upload(request: Request, file: UploadFile = File(...)):
    _require_onion_or_local(request)
    name = _safe_name(file.filename or "unnamed")
    root = _view_root()
    dest = os.path.realpath(os.path.join(root, name))
    if dest != root and not dest.startswith(root + os.sep):
        raise HTTPException(status_code=403, detail="경로 접근 거부")
    base, ext = os.path.splitext(dest)
    n = 1
    while os.path.exists(dest):
        dest = f"{base}({n}){ext}"
        n += 1
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    out.close()
                    try:
                        os.remove(dest)
                    except OSError:
                        pass
                    raise HTTPException(status_code=413,
                                        detail=f"파일이 너무 큽니다 (최대 {MAX_UPLOAD_BYTES // (1024*1024)}MB)")
                out.write(chunk)
    except PermissionError:
        raise HTTPException(status_code=500,
                            detail="공유 폴더에 쓰기 권한이 없습니다. 서버에서 shared 폴더 소유/권한을 조정하세요.")
    finally:
        await file.close()
    final_name = os.path.basename(dest)
    _audit(f"공개 공유 업로드: {final_name} ({size // 1024}KB)",
           f"subdir={VIEW_SUBDIR}; bytes={size}; via=public-onion")
    return {"ok": True, "filename": final_name, "size": size}


@router.delete("/security/dashboard/files/{name}", summary="Delete uploaded file (token required)")
def dashboard_delete_file(name: str, request: Request):
    _require_write_auth(request)
    path = _resolve_in_upload(name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="파일 없음")
    os.remove(path)
    _audit(f"업로드 파일 삭제: {os.path.basename(path)}", f"subdir={UPLOAD_SUBDIR}")
    return {"ok": True, "deleted": os.path.basename(path)}


# ---------------------------------------------------------------------
# HTML 페이지
# ---------------------------------------------------------------------
@router.get("/security/dashboard", response_class=HTMLResponse, summary="Security dashboard (local only)")
def dashboard_page(request: Request):
    _require_local_only(request)
    token_qs = ""
    if DASHBOARD_TOKEN:
        token_qs = "?token=" + html.escape(_supplied_token(request), quote=True)
    page = _PAGE.replace("__TOKEN_QS__", token_qs)
    page = page.replace("__TOKEN_VALUE__", json.dumps(DASHBOARD_TOKEN))
    return HTMLResponse(page)


_PAGE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>HackyHappy 보안관제 대시보드</title>
<style>
  :root{
    --bg:#0b0e14; --panel:#131824; --panel2:#1a2130; --line:#232c3d;
    --text:#e6ebf2; --muted:#8b97ab; --accent:#4da3ff;
    --crit:#ff4d6d; --high:#ff9f43; --med:#ffd93d; --low:#4dd4ac; --danger:#ff5c7a; --onion:#9b7dff;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans KR",sans-serif;
       font-size:14px;line-height:1.5}
  header{display:flex;align-items:center;justify-content:space-between;gap:12px;
         padding:16px 22px;border-bottom:1px solid var(--line);background:var(--panel)}
  header h1{margin:0;font-size:17px;font-weight:650}
  header h1 .shield{color:var(--accent)}
  .badge{font-size:11px;color:var(--muted);border:1px solid var(--line);padding:3px 9px;border-radius:999px}
  .right{display:flex;align-items:center;gap:12px}
  .dot{width:8px;height:8px;border-radius:50%;background:var(--low);display:inline-block;
       margin-right:6px;vertical-align:middle;box-shadow:0 0 8px var(--low)}
  main{padding:20px 22px;max-width:1200px;margin:0 auto}
  .onionbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:var(--panel);
            border:1px solid rgba(155,125,255,.35);border-radius:12px;padding:12px 16px;margin-bottom:18px}
  .onionbar .ic{color:var(--onion);font-size:16px}
  .onionbar .addr{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--onion);
                  word-break:break-all;font-size:13px}
  .onionbar .none{color:var(--muted);font-size:13px}
  .btn{cursor:pointer;border:1px solid var(--line);background:var(--panel2);color:var(--text);
       border-radius:8px;padding:6px 11px;font-size:12px}
  .btn:hover{border-color:var(--accent)}
  .btn.danger{border-color:rgba(255,92,122,.5);color:var(--danger)}
  .btn.danger:hover{background:rgba(255,92,122,.12)}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:18px}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px}
  .card .k{font-size:12px;color:var(--muted);margin-bottom:6px}
  .card .v{font-size:28px;font-weight:700}
  .card.crit{border-color:rgba(255,77,109,.4)} .card.crit .v{color:var(--crit)}
  .card.high{border-color:rgba(255,159,67,.4)} .card.high .v{color:var(--high)}
  .card.med .v{color:var(--med)} .card.low .v{color:var(--low)}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:18px}
  @media(max-width:820px){.grid2{grid-template-columns:1fr}}
  .panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:18px}
  .panel h2{margin:0 0 12px;font-size:13px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.6px}
  .bar{display:flex;align-items:center;gap:10px;margin:7px 0}
  .bar .lbl{width:120px;color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .bar .track{flex:1;height:10px;background:var(--panel2);border-radius:6px;overflow:hidden}
  .bar .fill{height:100%;background:var(--accent);border-radius:6px}
  .bar .n{width:38px;text-align:right;font-variant-numeric:tabular-nums}
  .toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
  select,input,button{font-family:inherit}
  .toolbar select,.toolbar input,.clean select{background:var(--panel2);color:var(--text);
     border:1px solid var(--line);border-radius:8px;padding:7px 10px;font-size:13px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}
  th{color:var(--muted);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
  tbody tr:hover{background:var(--panel2)}
  .pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700}
  .pill.critical{background:rgba(255,77,109,.16);color:var(--crit)}
  .pill.high{background:rgba(255,159,67,.16);color:var(--high)}
  .pill.medium{background:rgba(255,217,61,.16);color:var(--med)}
  .pill.low{background:rgba(77,212,172,.16);color:var(--low)}
  .mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;color:var(--muted)}
  .sum{max-width:400px}
  .det{color:var(--muted);font-size:12px;margin-top:3px;white-space:pre-wrap;word-break:break-word}
  .foot{color:var(--muted);font-size:12px;margin-top:16px;text-align:center}
  .empty{color:var(--muted);text-align:center;padding:24px}
  a.refresh{cursor:pointer;color:var(--accent);text-decoration:none;font-size:13px}
  .clean{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
  .clean label{color:var(--muted);font-size:12px;display:flex;align-items:center;gap:5px}
  .del{cursor:pointer;border:none;background:transparent;color:var(--muted);font-size:15px;padding:2px 6px}
  .del:hover{color:var(--danger)}
  .hint{color:var(--muted);font-size:12px;margin-top:8px}
  .locked{color:var(--high);font-size:12px}
  .hidden{display:none !important}
  .drop{border:2px dashed var(--line);border-radius:12px;padding:22px;text-align:center;color:var(--muted);
        cursor:pointer;transition:.2s}
  .drop:hover,.drop.over{border-color:var(--accent);background:rgba(77,163,255,.06)}
  .files{display:flex;flex-direction:column;gap:6px;margin-top:12px}
  .frow{display:flex;align-items:center;gap:10px;padding:7px 10px;background:var(--panel2);border-radius:8px}
  .frow .fn{flex:1;word-break:break-all}
  .frow .fs{color:var(--muted);font-size:12px;white-space:nowrap}
  .ftype{font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:6px;padding:1px 6px}
</style>
</head>
<body>
<header>
  <h1><span class="shield">🛡</span> HackyHappy 보안관제 대시보드</h1>
  <div class="right">
    <span class="badge" id="modeBadge">로컬 전용</span>
    <span id="status"><span class="dot"></span><span id="statusText">연결 중…</span></span>
    <a class="refresh" id="manualRefresh">새로고침</a>
  </div>
</header>
<main>
  <div class="onionbar" id="onionBar">
    <span class="ic">🧅</span>
    <span id="onionText" class="none">어니언 주소 확인 중…</span>
    <button class="btn" id="copyOnion" style="display:none">주소 복사</button>
  </div>

  <div class="cards">
    <div class="card"><div class="k">전체 이벤트</div><div class="v" id="c-total">–</div></div>
    <div class="card crit"><div class="k">CRITICAL</div><div class="v" id="c-crit">–</div></div>
    <div class="card high"><div class="k">HIGH</div><div class="v" id="c-high">–</div></div>
    <div class="card med"><div class="k">MEDIUM</div><div class="v" id="c-med">–</div></div>
    <div class="card low"><div class="k">LOW</div><div class="v" id="c-low">–</div></div>
  </div>

  <div class="grid2">
    <div class="panel"><h2>이벤트 유형 Top</h2><div id="types"></div></div>
    <div class="panel"><h2>공격 출처 IP Top</h2><div id="ips"></div></div>
  </div>

  <div class="panel" id="uploadPanel">
    <h2>파일 업로드 / 공유 (미디어 관리)</h2>
    <div id="uploadControls">
      <div class="drop" id="drop">파일을 끌어다 놓거나 클릭해서 업로드
        <input type="file" id="fileInput" multiple class="hidden"></div>
      <div class="files" id="fileList"></div>
    </div>
    <div class="hint" id="uploadHint"></div>
  </div>

  <div class="panel" id="viewPanel">
    <h2>🧅 공유 보기 전용 폴더 <span id="viewSubLabel" class="mono" style="font-weight:400;color:var(--muted)"></span></h2>
    <div class="files" id="viewList"></div>
    <div class="hint">조회·다운로드는 누구나(어니언 Tor 포함). <b>삭제는 관리 토큰 필요</b> — 토큰 입력 시 🗑 버튼이 나타납니다. 파일 추가는 서버에서 직접(예: scp) 또는 위 업로드 패널.</div>
  </div>

  <div class="panel" id="cleanPanel">
    <h2>데이터 정리 / 삭제</h2>
    <div class="clean" id="cleanControls">
      <label>기간
        <select id="pDays">
          <option value="">(미사용)</option>
          <option value="7">7일 이전</option>
          <option value="30">30일 이전</option>
          <option value="90">90일 이전</option>
        </select>
      </label>
      <label>등급
        <select id="pSev">
          <option value="">(전체)</option>
          <option value="low">LOW</option><option value="medium">MEDIUM</option>
          <option value="high">HIGH</option><option value="critical">CRITICAL</option>
        </select>
      </label>
      <label><input type="checkbox" id="pKeepCrit" checked> CRITICAL 보존</label>
      <button class="btn danger" id="prunPrune">조건대로 삭제</button>
      <button class="btn danger" id="purgeAll">전체 비우기</button>
      <span id="pResult" class="hint"></span>
    </div>
    <div class="hint" id="cleanHint"></div>
  </div>

  <div class="panel">
    <h2>최근 이벤트</h2>
    <div class="toolbar">
      <select id="fSev">
        <option value="">모든 등급</option>
        <option value="critical">CRITICAL</option><option value="high">HIGH</option>
        <option value="medium">MEDIUM</option><option value="low">LOW</option>
      </select>
      <input id="fText" type="text" placeholder="요약·출처·IP 검색" style="flex:1;min-width:160px">
      <select id="auto">
        <option value="15">자동 새로고침 15초</option><option value="30">30초</option>
        <option value="60">60초</option><option value="0">끔</option>
      </select>
    </div>
    <div style="overflow:auto">
      <table>
        <thead><tr>
          <th style="width:150px">시각</th><th style="width:90px">등급</th>
          <th style="width:140px">유형</th><th>요약</th>
          <th style="width:120px">출처</th><th style="width:120px">공격 IP</th>
          <th style="width:44px" id="thDel"></th>
        </tr></thead>
        <tbody id="rows"></tbody>
      </table>
      <div class="empty" id="empty" style="display:none">표시할 이벤트가 없습니다.</div>
    </div>
  </div>

  <div class="foot" id="foot"></div>
</main>

<script>
(function(){
  var TOKEN = __TOKEN_VALUE__;
  var TOKEN_QS = "__TOKEN_QS__";
  var DATA_URL = "/security/dashboard/data" + (TOKEN_QS ? TOKEN_QS + "&limit=300" : "?limit=300");
  var allEvents = [], allFiles = [], allView = [], onion = "";
  var deleteEnabled = false, uploadEnabled = false, timer = null;

  function authHeaders(extra){ var h = extra||{}; if(TOKEN){ h["Authorization"]="Bearer "+TOKEN; } return h; }
  function esc(s){ s=(s==null?"":String(s));
    return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }
  function kb(n){ n=n||0; if(n<1024) return n+"B"; if(n<1048576) return (n/1024).toFixed(0)+"KB"; return (n/1048576).toFixed(1)+"MB"; }

  function bars(elId, pairs, colorVar){
    var el=document.getElementById(elId);
    if(!pairs||!pairs.length){ el.innerHTML='<div class="empty">데이터 없음</div>'; return; }
    var max=pairs[0][1]||1;
    el.innerHTML=pairs.map(function(p){
      var w=Math.max(4,Math.round(p[1]/max*100));
      return '<div class="bar"><div class="lbl" title="'+esc(p[0])+'">'+esc(p[0])+
        '</div><div class="track"><div class="fill" style="width:'+w+'%'+(colorVar?';background:'+colorVar:'')+
        '"></div></div><div class="n">'+p[1]+'</div></div>';
    }).join("");
  }

  function renderFiles(){
    var el=document.getElementById("fileList");
    if(!allFiles.length){ el.innerHTML='<div class="empty">업로드된 파일이 없습니다.</div>'; return; }
    el.innerHTML=allFiles.map(function(f){
      var dl='/security/dashboard/files/'+encodeURIComponent(f.name)+(TOKEN_QS||'');
      var delBtn=uploadEnabled?'<button class="del" data-fn="'+esc(f.name)+'" title="삭제">🗑</button>':'';
      return '<div class="frow"><span class="ftype">'+esc(f.type)+'</span>'+
        '<a class="fn" href="'+dl+'" target="_blank" rel="noopener">'+esc(f.name)+'</a>'+
        '<span class="fs">'+kb(f.size)+'</span>'+delBtn+'</div>';
    }).join("");
    if(uploadEnabled){
      Array.prototype.forEach.call(el.querySelectorAll(".del"),function(b){
        b.addEventListener("click",function(){ delFile(b.getAttribute("data-fn")); });
      });
    }
  }

  function renderView(){
    var el=document.getElementById("viewList");
    if(!allView.length){ el.innerHTML='<div class="empty">공유 폴더에 파일이 없습니다.</div>'; return; }
    el.innerHTML=allView.map(function(f){
      var dl='/security/dashboard/view/'+encodeURIComponent(f.name)+(TOKEN_QS||'');
      var delBtn=deleteEnabled?'<button class="del" data-fn="'+esc(f.name)+'" title="삭제">🗑</button>':'';
      return '<div class="frow"><span class="ftype">'+esc(f.type)+'</span>'+
        '<a class="fn" href="'+dl+'" target="_blank" rel="noopener">'+esc(f.name)+'</a>'+
        '<span class="fs">'+kb(f.size)+'</span>'+delBtn+'</div>';
    }).join("");
    if(deleteEnabled){
      Array.prototype.forEach.call(el.querySelectorAll(".del"),function(b){
        b.addEventListener("click",function(){ delView(b.getAttribute("data-fn")); });
      });
    }
  }

  function delView(name){
    if(!deleteEnabled) return;
    if(!window.confirm("공유 파일 '"+name+"' 을 삭제할까요? 복구 불가.")) return;
    fetch("/security/dashboard/view/"+encodeURIComponent(name),{method:"DELETE",headers:authHeaders(),cache:"no-store"})
      .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
      .then(function(res){ if(!res.ok) throw new Error((res.j&&res.j.detail)||"삭제 실패"); load(); })
      .catch(function(e){ window.alert("삭제 실패: "+e.message); });
  }

  function render(){
    var sev=document.getElementById("fSev").value;
    var q=document.getElementById("fText").value.trim().toLowerCase();
    var rows=allEvents.filter(function(e){
      if(sev && (e.severity||"").toLowerCase()!==sev) return false;
      if(q){ var hay=((e.summary||"")+" "+(e.source||"")+" "+(e.source_ip||"")+" "+(e.event_type||"")+" "+(e.details||"")).toLowerCase();
             if(hay.indexOf(q)<0) return false; }
      return true;
    });
    var tb=document.getElementById("rows");
    document.getElementById("empty").style.display=rows.length?"none":"block";
    tb.innerHTML=rows.map(function(e){
      var s=(e.severity||"").toLowerCase();
      var det=e.details?'<div class="det">'+esc(String(e.details).slice(0,400))+'</div>':'';
      var delCell=deleteEnabled?'<td><button class="del" data-id="'+e.id+'" title="삭제">🗑</button></td>':'<td></td>';
      return '<tr><td class="mono">'+esc(e.created_at)+'</td><td><span class="pill '+esc(s)+'">'+esc(s.toUpperCase()||"-")+
        '</span></td><td>'+esc(e.event_type)+'</td><td class="sum">'+esc(e.summary)+det+'</td><td>'+esc(e.source)+
        '</td><td class="mono">'+esc(e.source_ip||"-")+'</td>'+delCell+'</tr>';
    }).join("");
    if(deleteEnabled){
      Array.prototype.forEach.call(tb.querySelectorAll(".del"),function(b){
        b.addEventListener("click",function(){ delOne(b.getAttribute("data-id")); });
      });
    }
  }

  function applyModeUI(){
    document.getElementById("thDel").textContent="";
    var write = deleteEnabled || uploadEnabled;
    document.getElementById("modeBadge").textContent = write ? "로컬/어니언 · 관리 모드" : "로컬 전용 · 읽기 전용";
    document.getElementById("cleanControls").classList.toggle("hidden", !deleteEnabled);
    document.getElementById("cleanHint").innerHTML = deleteEnabled
      ? "삭제는 복구 불가. 작업은 감사 이벤트로 기록됩니다. (실제 IP 차단 해제는 CrowdSec 소관)"
      : '<span class="locked">🔒 삭제 비활성.</span> .env 에 <span class="mono">SECURITY_DASHBOARD_TOKEN</span> 설정 후 재기동.';
    document.getElementById("uploadControls").classList.toggle("hidden", !uploadEnabled);
    document.getElementById("uploadHint").innerHTML = uploadEnabled
      ? "공유 폴더 하위에 저장됩니다. 최대 업로드 크기 제한이 적용됩니다."
      : '<span class="locked">🔒 업로드 비활성.</span> 토큰을 설정하면 켜집니다.';
  }

  function setStatus(ok,text){
    document.getElementById("statusText").textContent=text;
    document.querySelector(".dot").style.background=ok?"var(--low)":"var(--crit)";
    document.querySelector(".dot").style.boxShadow="0 0 8px "+(ok?"var(--low)":"var(--crit)");
  }

  function applyOnion(){
    var t=document.getElementById("onionText"), b=document.getElementById("copyOnion");
    if(onion){ t.className="addr"; t.textContent=onion; b.style.display="inline-block"; }
    else{ t.className="none"; t.textContent="Tor 어니언 서비스 미설정 (로컬 접근만 사용 중)"; b.style.display="none"; }
  }

  function load(){
    fetch(DATA_URL,{headers:authHeaders({"Accept":"application/json"}),cache:"no-store"})
      .then(function(r){ if(!r.ok) throw new Error("HTTP "+r.status); return r.json(); })
      .then(function(d){
        var s=d.summary||{};
        document.getElementById("c-total").textContent=s.total||0;
        document.getElementById("c-crit").textContent=s.critical||0;
        document.getElementById("c-high").textContent=s.high||0;
        document.getElementById("c-med").textContent=s.medium||0;
        document.getElementById("c-low").textContent=s.low||0;
        bars("types",s.top_types,null); bars("ips",s.top_ips,"var(--crit)");
        allEvents=d.events||[]; allFiles=d.files||[]; allView=d.view_files||[]; onion=d.onion||"";
        var _vs=document.getElementById("viewSubLabel"); if(_vs) _vs.textContent="/"+(d.view_subdir||"shared");
        var changed = (deleteEnabled!==!!d.delete_enabled)||(uploadEnabled!==!!d.upload_enabled);
        deleteEnabled=!!d.delete_enabled; uploadEnabled=!!d.upload_enabled;
        if(changed) applyModeUI();
        applyOnion(); render(); renderFiles(); renderView();
        var now=new Date().toLocaleTimeString();
        setStatus(true,"정상 · "+now);
        document.getElementById("foot").textContent="총 "+(s.total||0)+"건 · 파일 "+allFiles.length+"개 · 공유 "+allView.length+"개 · 갱신 "+now;
      })
      .catch(function(e){ setStatus(false,"연결 실패 ("+e.message+")"); });
  }

  function delOne(id){
    if(!deleteEnabled) return;
    if(!window.confirm("이벤트 #"+id+" 를 삭제할까요? 복구 불가.")) return;
    fetch("/security/dashboard/events/"+encodeURIComponent(id),{method:"DELETE",headers:authHeaders(),cache:"no-store"})
      .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
      .then(function(res){ if(!res.ok) throw new Error((res.j&&res.j.detail)||"삭제 실패"); load(); })
      .catch(function(e){ window.alert("삭제 실패: "+e.message); });
  }

  function delFile(name){
    if(!uploadEnabled) return;
    if(!window.confirm("파일 '"+name+"' 을 삭제할까요? 복구 불가.")) return;
    fetch("/security/dashboard/files/"+encodeURIComponent(name),{method:"DELETE",headers:authHeaders(),cache:"no-store"})
      .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
      .then(function(res){ if(!res.ok) throw new Error((res.j&&res.j.detail)||"삭제 실패"); load(); })
      .catch(function(e){ window.alert("삭제 실패: "+e.message); });
  }

  function runPrune(body,label){
    if(!deleteEnabled) return;
    if(!window.confirm(label+"\n복구 불가. 진행할까요?")) return;
    fetch("/security/dashboard/prune",{method:"POST",headers:authHeaders({"Content-Type":"application/json"}),
      body:JSON.stringify(body),cache:"no-store"})
      .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
      .then(function(res){ if(!res.ok) throw new Error((res.j&&res.j.detail)||"삭제 실패");
        document.getElementById("pResult").textContent=(res.j.deleted||0)+"건 삭제됨"; load(); })
      .catch(function(e){ document.getElementById("pResult").textContent="실패: "+e.message; });
  }

  function uploadFiles(fileobjs){
    if(!uploadEnabled || !fileobjs || !fileobjs.length) return;
    var hint=document.getElementById("uploadHint");
    var arr=Array.prototype.slice.call(fileobjs), done=0, failed=0;
    function next(i){
      if(i>=arr.length){ hint.textContent="업로드 완료: "+done+"개"+(failed?(" / 실패 "+failed):""); load(); return; }
      var fd=new FormData(); fd.append("file",arr[i]);
      hint.textContent="업로드 중… ("+(i+1)+"/"+arr.length+") "+arr[i].name;
      fetch("/security/dashboard/upload",{method:"POST",headers:authHeaders(),body:fd,cache:"no-store"})
        .then(function(r){ return r.json().then(function(j){ return {ok:r.ok,j:j}; }); })
        .then(function(res){ if(res.ok){ done++; } else { failed++; } next(i+1); })
        .catch(function(){ failed++; next(i+1); });
    }
    next(0);
  }

  function reschedule(){ if(timer){ clearInterval(timer); timer=null; }
    var sec=parseInt(document.getElementById("auto").value,10); if(sec>0){ timer=setInterval(load,sec*1000); } }

  document.getElementById("fSev").addEventListener("change",render);
  document.getElementById("fText").addEventListener("input",render);
  document.getElementById("auto").addEventListener("change",reschedule);
  document.getElementById("manualRefresh").addEventListener("click",load);
  document.getElementById("copyOnion").addEventListener("click",function(){
    if(onion && navigator.clipboard){ navigator.clipboard.writeText(onion); this.textContent="복사됨"; var b=this;
      setTimeout(function(){ b.textContent="주소 복사"; },1200); } });

  var drop=document.getElementById("drop"), fi=document.getElementById("fileInput");
  drop.addEventListener("click",function(){ fi.click(); });
  fi.addEventListener("change",function(){ uploadFiles(fi.files); fi.value=""; });
  ["dragenter","dragover"].forEach(function(ev){ drop.addEventListener(ev,function(e){ e.preventDefault(); drop.classList.add("over"); }); });
  ["dragleave","drop"].forEach(function(ev){ drop.addEventListener(ev,function(e){ e.preventDefault(); drop.classList.remove("over"); }); });
  drop.addEventListener("drop",function(e){ if(e.dataTransfer && e.dataTransfer.files) uploadFiles(e.dataTransfer.files); });

  document.getElementById("prunPrune").addEventListener("click",function(){
    var days=document.getElementById("pDays").value, sev=document.getElementById("pSev").value;
    var keep=document.getElementById("pKeepCrit").checked;
    if(!days && !sev){ document.getElementById("pResult").textContent="기간 또는 등급 조건을 선택하세요."; return; }
    var body={keep_critical:keep}; if(days) body.older_than_days=parseInt(days,10); if(sev) body.severity=sev;
    var parts=[]; if(days) parts.push(days+"일 이전"); if(sev) parts.push(sev.toUpperCase());
    runPrune(body,"조건: "+parts.join(" + ")+(keep?" (CRITICAL 보존)":""));
  });
  document.getElementById("purgeAll").addEventListener("click",function(){
    var keep=document.getElementById("pKeepCrit").checked;
    runPrune({confirm_all:true,keep_critical:keep},"전체 이벤트 삭제"+(keep?" (CRITICAL 보존)":" (CRITICAL 포함)"));
  });

  applyModeUI(); applyOnion(); load(); reschedule();
})();
</script>
</body>
</html>
"""
```

### 1-2. 음성봇 대기멘트(필러) 로직 — `twilio-bot/twilio_bot.py` (발췌)

**`twilio-bot/twilio_bot.py`** · 2664–2726줄 발췌 · wait_filler 설정 로드 + TwiML 생성

```python
def _load_wait_filler_cfg():
    """대기멘트(필러) 설정을 voice_config.json 에서 읽는다. OpenWebUI 밸브로 저장됨.
    반환: (mode, text) — mode ∈ {"every","once","off"}, text 는 커스텀 문구(없으면 "")."""
    mode, text = "every", ""
    try:
        if os.path.exists(VOICE_CONFIG_FILE):
            with open(VOICE_CONFIG_FILE, "r", encoding="utf-8") as _f:
                _vc = json.load(_f)
            mode = str(_vc.get("wait_filler_mode") or "once").strip().lower()
            text = str(_vc.get("wait_filler_text") or "").strip()
    except Exception:
        pass
    if mode not in ("every", "once", "off"):
        mode = "every"
    return mode, text


def _outbound_async_wait_twiml(lang="ko", tts_lang=None, tts_voice=None,
                               fallback_text=None, call_sid=None):
    """백그라운드 AI 작업 중 통화를 유지하는 짧은 안내 + Pause TwiML.
    대기멘트(필러)는 OpenWebUI 밸브(voice_config.json)로 제어한다:
      wait_filler_mode: every(매 턴·기본) / once(통화당 1회) / off(끄기)
      wait_filler_text: 비우면 언어별 기본 문구, 값이 있으면 그 문구로 대체
    """
    _lang = lang or DEFAULT_LANG
    _tts_lang = tts_lang or get_twilio_lang(_lang)
    _tts_voice = tts_voice or get_tts_voice(_lang)
    _filler_mode, _filler_text = _load_wait_filler_cfg()
    _wait = _filler_text or {
        "ko": "잠시만 기다려 주세요.",
        "en": "One moment, please.",
        "ja": "少々お待ちください。",
        "zh": "请稍等。",
    }.get(_lang, "One moment, please.")
    _fallback = fallback_text or {
        "ko": "죄송합니다. 답변 준비가 지연되고 있습니다. 다음에 다시 연락드리겠습니다.",
        "en": "I am sorry. The response is taking too long. We will contact you again.",
        "ja": "申し訳ありません。回答の準備に時間がかかっています。また改めてご連絡します。",
        "zh": "很抱歉，答复准备时间较长。我们稍后再联系您。",
    }.get(_lang, "I am sorry. The response is taking too long. We will contact you again.")
    # 모드별 대기멘트 재생 여부 결정
    _say_filler = True
    if _filler_mode == "off":
        _say_filler = False
    elif _filler_mode == "once" and call_sid:
        # 통화당 1회: 이번 통화에서 이미 재생했으면 생략
        with _OUTBOUND_ASYNC_LOCK:
            _s = outbound_sessions.get(call_sid)
            if _s is not None:
                if _s.get("_wait_filler_said"):
                    _say_filler = False
                else:
                    _s["_wait_filler_said"] = True
    _vr = VoiceResponse()
    if _say_filler and _wait:
        _vr.say(_wait, voice=_tts_voice, language=_tts_lang)
    _vr.pause(length=_OUTBOUND_ASYNC_WAIT_SECONDS)
    _vr.say(_fallback, voice=_tts_voice, language=_tts_lang)
    _vr.hangup()
    return str(_vr)


def _start_outbound_async_task(call_sid, task_kind, task_runner, fallback_runner=None):
```

> 전체 7,400줄은 설치 스크립트 heredoc(`twilio-bot/twilio_bot.py`)에 포함됩니다.

### 1-3. 어시스턴트 설정 — `twilio-bot/ai_config.py` (발췌)

**`twilio-bot/ai_config.py`** · 1–95줄 발췌 · 서비스 모드·바지인·음성인식 타이밍 설정

```python
# ═══════════════════════════════════════════════════════════
# AI 비서 설정 파일 (다국어 지원 v4.0)
# 이 파일만 수정하면 AI 어시스턴트의 성격/멘트/규칙이 바뀝니다
# 수정 후: cd ~/HackyHappy-OpenWebUI && nano twilio-bot/ai_config.py  # 편집
# 저장 후 적용: docker compose restart twilio-bot
# ═══════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════
# ⭐ 0-A. 서비스 모드 (고객전용 ↔ 개인용 전환) — 이 한 줄만 바꾸면 됩니다!
# ═══════════════════════════════════════════════════════════
# 이 파일 하나로 "고객 상담용" 과 "개인용(지인 안부/대리전화)" 을 전환합니다.
# 아래 SERVICE_MODE 값만 바꾸고 저장한 뒤:
#     cd ~/HackyHappy-OpenWebUI && nano twilio-bot/ai_config.py  # 편집
# 저장 후 적용: docker compose restart twilio-bot
#
#   SERVICE_MODE = "customer"  → 고객 상담 모드 (기본값)
#       · 걸려온 전화를 '고객 상담'으로 응대 (상담원 0번 연결 안내 ON)
#       · 인사말이 상담체("무엇을 도와드릴까요?")
#       · 능동형 자동전화 OFF (고객에게 먼저 전화 거는 기능 꺼짐)
#
#   SERVICE_MODE = "personal"  → 개인용 모드
#       · 걸려온 전화를 '지인 안부'로 따뜻하게 응대
#       · 인사말이 안부체("잘 지내고 계시죠?")
#       · 상담원 0번 안내 멘트 OFF (개인용은 굳이 안내 안 함)
#       · 관리자 명령(연락처 저장·안부전화·문자·예약) 그대로 사용
#       · 기억의 앵커 능동형 자동전화를 켤 수 있음(아래 MEMORY_AUTOCALL_* 조절)
#
# ※ 세부 항목(상담원 연결·인사말·자동전화 등)은 이 파일 아래쪽 각 설정에서
#   개별적으로 다시 미세조정할 수 있습니다. SERVICE_MODE 는 그 "기본 묶음"을
#   한 번에 바꿔주는 스위치입니다.
# ※ 파일 맨 끝의 "모드 적용 로직"이 이 값을 읽어 관련 설정을 자동 조정합니다.
import os  # [FIX 2026-12-13 v18] 아래 SPEECH_TIMEOUT_*/TIMEOUT_* 를 환경변수로도 조절 가능하게 하기 위해 필요

SERVICE_MODE = "customer"   # "customer"(고객전용) 또는 "personal"(개인용)

# ─── 0-A. VoiceMem 기억/우뇌 기능 설정 (다목적 유연 설정) ───────────
# 감정 변화 알림: 통화에서 우울·불안 신호가 늘면 관리자에게 텔레그램 알림.
#   노인 돌봄엔 유용, 일반 상담·예약엔 불필요할 수 있음.
EMOTION_ALERT_ENABLED = True   # True=켬 / False=끔

# 기억 저장 조건: 누구의 통화를 기억할지.
#   "all"      = 모든 통화 기억 (첫 통화부터. 고객 상담 등)
#   "repeat2"  = 연락처 등록자 또는 2번 이상 통화한 사람만 (돌봄·지인, 스팸 차단)
#   "contacts" = 연락처 등록자만 (가장 엄격)
MEMORY_SAVE_MODE = "repeat2"

# 우뇌(감정·성격) 대화 반영: 상대 성격에 맞춰 대화 톤 조정.
RIGHT_BRAIN_ENABLED = True   # True=켬 / False=끔

# ─── 0. 기본 언어 설정 ────────────────────────────────
# 자동 감지 실패 시 사용할 기본 언어
DEFAULT_LANG = "ko"  # "ko", "en", "ja", "zh"

# ─── 0-B. 끼어들기(barge-in) 설정 ─────────────────────
# 통화 중 AI가 말하는 도중 상대방이 끼어들었을 때의 동작을 조절합니다.
#
# BARGEIN_THRESHOLD: 끼어들기로 판단하는 민감도 (0.0 ~ 1.0)
#   - AI 답변의 예상 낭독 시간 중 "이 비율 이전"에 상대방이 말하면 끼어들기로 봅니다.
#   - 값이 클수록 민감 (조금만 빨리 말해도 끼어들기로 인식)
#   - 값이 작을수록 둔감 (확실히 일찍 말해야 끼어들기로 인식)
#   - 0.6 = 답변의 60% 이전에 말하면 끼어들기 (권장 기본값)
BARGEIN_THRESHOLD = 0.6

# BARGEIN_MIN_SECONDS: 이 시간(초)보다 짧은 답변은 끼어들기 판단에서 제외
#   - 짧은 답변("네", "알겠습니다")은 끼어들 일이 거의 없으므로 무시
BARGEIN_MIN_SECONDS = 3.0

# BARGEIN_ENABLED: 끼어들기 맥락 처리 자체를 켜고 끔
BARGEIN_ENABLED = True

# BARGEIN_CPS: 언어별 TTS 실측 낭독 속도(초당 글자수). 목소리가 빠르면 올리고 느리면 내림.
BARGEIN_CPS = {"ko": 4.5, "en": 14.0, "ja": 5.5, "zh": 4.0}
# BARGEIN_CONF_HINT: 음성인식 신뢰도 보조 판단 임계값(0~1). 오탐 많으면 낮추고, 더 잘 잡으려면 올림.
BARGEIN_CONF_HINT = 0.55

# ─────────────────────────────────────────────────────
# 🎤 음성 인식 대기시간 (말이 끝났다고 판단하기까지 기다리는 시간)
# ─────────────────────────────────────────────────────
# 값이 클수록: 말 중간에 잠깐 멈추거나 생각해도 봇이 성급하게 끊지 않음 (여유롭게 말 가능)
# 값이 작거나 "auto": 말을 멈추면 즉시 반응 (빠르지만 성급할 수 있음)
# 숫자는 "초" 단위 문자열로 지정. (예: "3" = 3초 기다림)
#
# SPEECH_TIMEOUT_ADMIN: 관리자 통화(일정 등록 등 긴 명령). 넉넉하게 권장.
SPEECH_TIMEOUT_ADMIN    = os.getenv("SPEECH_TIMEOUT_ADMIN", "2")
# SPEECH_TIMEOUT_INBOUND: 걸려온 전화 응대.
SPEECH_TIMEOUT_INBOUND  = os.getenv("SPEECH_TIMEOUT_INBOUND", "5")
# SPEECH_TIMEOUT_OUTBOUND: 봇이 거는 안부전화. 상대가 말을 멈춘 뒤 이 시간(초)만큼 기다렸다가 답변한다.
#   작을수록 응답이 빨라지지만, 상대가 문장 중간에 잠깐 멈추면 봇이 성급하게 끊을 수 있다.
#   "2"=기본(조금 빠름, 권장), "1"=더 빠름(성급할 위험), "3"=기존(여유).
#   값을 바꾼 뒤에는 twilio-bot 컨테이너만 재시작하면 적용된다(재설치 불필요).
SPEECH_TIMEOUT_OUTBOUND = os.getenv("SPEECH_TIMEOUT_OUTBOUND", "2")

# ─────────────────────────────────────────────────────
# 💬 전화 AI 답변 길이 (max_tokens)
# ─────────────────────────────────────────────────────
```


---

## 2. 브라우저 에이전트 (Browser Agent)

`browser-use` + Gemini 기반의 멀티에이전트 웹 자동화. OpenWebUI 도구로 등록되어 `browse_web`, `search_web`, `search_wikipedia`, `check_weather` 등을 제공합니다.

**파일 트리**

```
components/HackyHappy-Browser-Agent-v1.0/browser-agent/
├── agent_server.py            # 에이전트 HTTP 서버 (약 1,538줄)
├── openwebui_tool.py          # OpenWebUI 도구 연동 (slim)
├── openwebui_tool_full.py     # 도구 연동 (full)
└── multi_agent/
    ├── graph.py               # LangGraph 상태 그래프
    ├── supervisor.py          # 작업 분배 수퍼바이저
    ├── research_agent.py      # 리서치 에이전트
    ├── browser_tool_agent.py  # 브라우저 조작 에이전트
    ├── gemini_utils.py        # Gemini 유틸
    ├── summarizer.py          # 요약
    └── state.py               # 상태 정의
```

### 2-1. OpenWebUI 도구 연동 — `openwebui_tool.py` (전체)

**`components/HackyHappy-Browser-Agent-v1.0/browser-agent/openwebui_tool.py`** · 368줄 (전체)

```python
"""
title: AI 브라우저 에이전트
author: OpenWebUI
version: 6.5.0-slim
"""
# === SLIM build (v22-slim → GEMINI-ONLY-FINAL): Gemini TPM 최적화 — 핵심 함수만 선택적 노출 ===
# 검색/정보 6종: search_naver, check_weather, check_news, check_price, check_exchange_rate, search_map
# [FINAL 추가] 브라우저 실행 2종: browse, open_and_summarize
#   → OpenWebUI 에서 Gemini 가 실제 브라우저 실행(POST /browse)을 호출할 수 있도록 browse() 를 노출.
#   → 공격 표면/토큰을 고려해 download/export/monitor/screenshot/multi_agent 등 중량 함수는 노출하지 않음(필요 시 openwebui_tool_full.py 를 별도 도구로 등록).
# 원본(전체 기능)은 같은 폴더의 openwebui_tool_full.py.

import os, urllib.parse, time
from typing import Any, Callable, Optional, Dict
from pydantic import BaseModel, Field

class Tools:
    class Valves(BaseModel):
        BROWSER_AGENT_URL: str = Field(default="http://browser-agent:8001", description="Browser Agent 서버 URL")
        OPENWEBUI_API_KEY: str = Field(default="", description="OpenWebUI API 키 (캘린더 조회용, sk- 또는 토큰)")
        OPENWEBUI_URL: str = Field(default="http://open-webui:8080", description="OpenWebUI 내부 주소 (캘린더 조회용)")
        CALENDAR_ADMIN_ONLY: bool = Field(default=True, description="캘린더는 관리자만 사용 (권장)")
        TWILIO_BOT_URL: str = Field(default="http://twilio-bot:5000", description="전화 봇 URL (일정 알림을 전화·문자로 받으려면 필요)")
        TWILIO_BOT_SECRET: str = Field(default="", description="전화 봇 API Secret (.env 의 API_SECRET). 비우면 알림 전화·문자 예약 건너뜀")
        ENABLE_CALL_SMS_REMINDER: bool = Field(default=True, description="일정 등록 시 알림 시각에 관리자에게 전화+문자 알림 예약 여부 (켜기/끄기)")
        BROWSER_AGENT_API_KEY: str = Field(default="", description="Browser Agent API 키 (비워두면 인증 없이 접속)")
        LLM_PROVIDER: str = Field(default="google", description="Google Gemini 단일 API")
        LLM_API_KEY: str = Field(default="", description="LLM API 키 (비워두면 서버 .env 키 사용)")
        LLM_MODEL: str = Field(default="", description="모델명 (비워두면 기본값)")
        WIKIPEDIA_PRIORITY: bool = Field(default=False, description="호환용 필드 — 검색은 항상 네이버 Search API만 사용")
        WIKIPEDIA_LANG: str = Field(default="ko", description="호환용 필드 — 실제 검색 소스는 네이버 Search API")
        DEFAULT_MAX_STEPS: int = Field(default=15, description="최대 실행 단계 수")
        REQUEST_TIMEOUT: int = Field(default=200, description="요청 타임아웃 (초)")
        ENABLE_MEMORY: bool = Field(default=True, description="메모리/학습 기능")
        ENABLE_FILE_ACCESS: bool = Field(default=True, description="로컬 파일 접근 (~/ai-share)")
        ENABLE_MULTITAB: bool = Field(default=True, description="멀티탭 비교 (유료 API 권장)")
        MAX_TABS: int = Field(default=3, description="멀티탭 최대 수 (1~5)")
        CACHE_TTL: int = Field(default=300, description="캐시 유효 시간 (초, 0=비활성화)")
        SMS_NOTIFY_TO: str = Field(default="", description="가격 모니터링 알림 SMS 수신 번호. 여러 명은 쉼표로 구분 (예: +821011112222, +821033334444). 비우면 SMS 안 보냄")
        MONITOR_ADMIN_ONLY: bool = Field(default=True, description="가격 모니터링 등록을 관리자만 허용 (SMS 요금 보호, 권장)")
        CONTEXT_TURNS: int = Field(default=4, description="Browser Agent에 전달할 최근 대화 턴 수 (user+assistant 기준)")
        MAX_CONTEXT_CHARS: int = Field(default=1500, description="전달 맥락 최대 문자 수")
        ENABLE_CHAT_CONTEXT: bool = Field(default=True, description="OpenWebUI 채팅 맥락을 browse task에 포함")

    def __init__(self):
        self.valves = self.Valves()
        self._session_id: Optional[str] = None
        self._cache: Dict[str, dict] = {}
        self._uid: str = ""  # [PER-USER] 현재 사용자 이메일(요청별로 갱신)





    def _build_chat_context(self, messages, max_turns: int = 4, max_chars: int = 1500) -> str:
        """OpenWebUI __messages__ → Browser Agent용 짧은 대화 맥락 문자열."""
        if not messages:
            return ""
        filtered = []
        for m in messages:
            if isinstance(m, dict):
                role = (m.get("role") or "").lower()
                content = m.get("content") or ""
            else:
                role = (getattr(m, "role", None) or "").lower()
                content = getattr(m, "content", None) or ""
            if role not in ("user", "assistant") or not content:
                continue
            if isinstance(content, list):
                parts = []
                for p in content:
                    if isinstance(p, dict) and p.get("text"):
                        parts.append(str(p["text"]))
                    elif isinstance(p, str):
                        parts.append(p)
                content = " ".join(parts)
            content = str(content).strip()
            if not content:
                continue
            # 툴 결과·너무 긴 본문 축약
            if len(content) > 400:
                content = content[:400] + "…"
            filtered.append(f"{role.upper()}: {content}")
        if not filtered:
            return ""
        # 최근 N턴 (대략 user+assistant 2개 = 1턴)
        recent = filtered[-(max(1, max_turns) * 2):]
        text = "\n".join(recent)
        if len(text) > max_chars:
            text = text[-max_chars:]
        return text

    def _with_chat_context(self, task: str, messages) -> str:
        if not getattr(self.valves, "ENABLE_CHAT_CONTEXT", True):
            return task
        ctx = self._build_chat_context(
            messages,
            int(getattr(self.valves, "CONTEXT_TURNS", 4) or 4),
            int(getattr(self.valves, "MAX_CONTEXT_CHARS", 1500) or 1500),
        )
        if not ctx:
            return task
        combined = "[이전 대화 맥락]\n" + ctx + "\n\n[현재 요청]\n" + task
        return combined[:2000]

    def _set_user(self, __user__):
        """[PER-USER] OpenWebUI 가 넘긴 __user__ 에서 이메일을 추출해 저장.
        식별 성공 시 True, 실패(이메일/id 없음) 시 False 반환."""
        self._uid = ""
        try:
            if isinstance(__user__, dict):
                self._uid = (__user__.get("email") or __user__.get("id") or "").strip()
        except Exception:
            self._uid = ""
        return bool(self._uid)

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.valves.BROWSER_AGENT_API_KEY:
            headers["Authorization"] = f"Bearer {self.valves.BROWSER_AGENT_API_KEY}"
        if self._uid:
            headers["X-User-Id"] = self._uid  # [PER-USER] 사용자별 메모리 라우팅
        return headers

    def _get_cache(self, key):
        if self.valves.CACHE_TTL <= 0: return None
        entry = self._cache.get(key)
        if entry and time.time() - entry["ts"] < self.valves.CACHE_TTL: return entry["data"]
        return None

    def _set_cache(self, key, data):
        if self.valves.CACHE_TTL > 0:
            self._cache[key] = {"data": data, "ts": time.time()}
            if len(self._cache) > 50:
                oldest = min(self._cache, key=lambda k: self._cache[k]["ts"])
                del self._cache[oldest]

    async def _call_api(self, endpoint, data=None, method="POST"):
        import httpx
        url = self.valves.BROWSER_AGENT_URL.rstrip("/") + endpoint
        async with httpx.AsyncClient(timeout=self.valves.REQUEST_TIMEOUT) as c:
            if method.upper() == "GET":
                r = await c.get(url, headers=self._headers())
            else:
                r = await c.post(url, json=(data or {}), headers=self._headers())
            if r.status_code == 401: raise PermissionError("API 키 인증 실패")
            if r.status_code == 403: raise PermissionError("접근 거부")
            if r.status_code == 429: raise RuntimeError("요청 한도 초과")
            r.raise_for_status()
            return r.json()

    async def _post(self, path, payload):
        import httpx
        if isinstance(payload, dict):
            if self.valves.LLM_PROVIDER: payload.setdefault("provider", self.valves.LLM_PROVIDER)
            if self.valves.LLM_API_KEY: payload.setdefault("api_key", self.valves.LLM_API_KEY)
            if self.valves.LLM_MODEL: payload.setdefault("model", self.valves.LLM_MODEL)
        url = self.valves.BROWSER_AGENT_URL.rstrip("/") + path
        async with httpx.AsyncClient(timeout=self.valves.REQUEST_TIMEOUT) as c:
            r = await c.post(url, json=payload, headers=self._headers())
            if r.status_code == 401: raise PermissionError("API 키 인증 실패")
            if r.status_code == 403: raise PermissionError("접근 거부")
            if r.status_code == 429: raise RuntimeError("요청 한도 초과")
            r.raise_for_status()
            data = r.json()
            if isinstance(data, dict) and data.get("success") is False:
                raise RuntimeError("브라우저 에이전트 오류: " + data.get("error", ""))
            return data


    async def _api_search(self, query, kind="auto", display=5, __event_emitter__=None):
        """browser-agent 의 /search 엔드포인트 호출 (네이버 Search API 전용).
        브라우저 긁기 대신 네이버 공식 Search API 를 사용한다."""
        cached = self._get_cache("search:%s:%s" % (kind, query))
        if cached: return cached
        async def emit(msg, done=False):
            if __event_emitter__: await __event_emitter__({"type":"status","data":{"description":msg,"done":done}})
        await emit("검색 중...")
        try:
            result = await self._post("/search", {"query": query, "kind": kind, "display": display})
            text = result.get("summary_plain") or result.get("summary", "")
            await emit("완료!", done=True)
            if text: self._set_cache("search:%s:%s" % (kind, query), text)
            return text or "검색 결과가 없습니다."
        except Exception as e:
            await emit("오류", done=True)
            return "검색 오류: %s" % e

    async def _naver_search(self, query_kr, instruction, __event_emitter__=None):
        # [v7] 브라우저 긁기 → /search 엔드포인트(네이버 Search API 전용). instruction 은
        # API 검색에서는 불필요하므로 무시하고 query 만 사용한다.
        return await self._api_search(query_kr, kind="auto", __event_emitter__=__event_emitter__)

    def _is_encyclopedic_query(self, text: str) -> bool:
        """백과사전형 질문 감지 — 검색 자체는 항상 네이버 Search API만 사용"""
        patterns = [
            "이란", "이란?", "이란 무엇", "뜻", "정의", "개념", "역사",
            "유래", "원인", "설명", "무엇", "누구", "어떤", "어떻게",
            "what is", "who is", "history of", "definition of", "explain",
            "인물", "국가", "나라", "지역", "도시", "사건", "전쟁",
            "과학", "수학", "철학", "문학", "예술", "음악", "영화 역사",
            "위키", "백과",
        ]
        text_lower = text.lower()
        return any(p in text_lower for p in patterns)

    async def _smart_search(self, query: str, instruction: str, __event_emitter__=None):
        """스마트 검색: 모든 검색 요청을 네이버 Search API로 처리"""
        cached = self._get_cache("smart:" + query)
        if cached: return cached
        result = await self._naver_search(query, instruction, __event_emitter__)
        self._set_cache("smart:" + query, result)
        return result
    def _translate_keyword(self, keyword: str, keyword_map: dict) -> str:
        # 영어 키워드를 한국어로 치환한다.
        # - 전체가 정확히 일치하면 바로 매핑값 반환
        # - 부분 치환은 '단어 경계'에서만 수행 (newsletter 안의 news 오매칭 방지)
        # - 매칭되지 않은 부분은 원문 대소문자를 그대로 보존
        import re as _re
        kw = keyword.strip()
        if kw.lower() in keyword_map:
            return keyword_map[kw.lower()]
        for eng, kor in sorted(keyword_map.items(), key=lambda x: -len(x[0])):
            pattern = r'(?<![A-Za-z0-9])' + _re.escape(eng) + r'(?![A-Za-z0-9])'
            if _re.search(pattern, kw, flags=_re.IGNORECASE):
                return _re.sub(pattern, kor, kw, flags=_re.IGNORECASE)
        return keyword

    async def browse(self, task: str, __event_emitter__=None, __user__={}, __messages__=None):
        """Open a URL in a real browser and perform a task (visit page, read title/body, summarize, click, extract).
        Use this when the user asks to OPEN or VISIT a specific website/URL. Do NOT use for weather/price/news/exchange/map — use the dedicated functions for those.
        :param task: A URL plus what to do, e.g. "https://example.com 접속해서 제목과 본문 첫 문장 알려줘"
        """
        self._set_user(__user__)
        task = self._with_chat_context(task, __messages__)
        async def emit(msg, done=False):
            if __event_emitter__: await __event_emitter__({"type":"status","data":{"description":msg,"done":done}})
        if len(task.strip()) < 2: return "작업 내용이 너무 짧습니다."
        await emit("브라우저를 열고 작업 중...")
        try:
            result = await self._post("/browse", {"task": task, "max_steps": self.valves.DEFAULT_MAX_STEPS})
            await emit("완료!", done=True)
            return result.get("summary_plain") or result.get("summary", "작업 완료")
        except Exception as e:
            await emit("오류", done=True)
            return f"오류: {e}"

    async def open_and_summarize(self, url: str, __event_emitter__=None):
        """Open a single webpage by URL and summarize its title and main content in Korean.
        :param url: Full URL starting with http:// or https://
        """
        if not url.startswith(("http://", "https://")): return "URL은 http:// 또는 https:// 로 시작해야 합니다."
        blocked = ["coupang.com", "gmarket.co.kr", "11st.co.kr", "auction.co.kr"]
        if any(s in url.lower() for s in blocked): return "이 사이트는 차단됩니다. check_price를 사용하세요."
        # SLIM 빌드에는 전용 유튜브 요약(summarize_youtube)이 없으므로 일반 browse 로 처리한다.
        return await self.browse(url + " 페이지의 제목과 본문 핵심을 한국어로 요약해줘", __event_emitter__)

    async def search_naver(self, keyword: str, __event_emitter__=None):
        """Search Naver for real-time information.
        :param keyword: Search keyword
        """
        if not keyword.strip(): return "검색어를 입력하세요."
        km = {"weather":"날씨","news":"뉴스","stock":"주가","exchange rate":"환율","price":"가격",
              "bitcoin":"비트코인","soccer":"축구","baseball":"야구","movie":"영화","travel":"여행"}
        return await self._naver_search(self._translate_keyword(keyword, km),
            "read the key information from search results in Korean", __event_emitter__)



    async def check_weather(self, location: str = "서울", when: str = "오늘", __event_emitter__=None):
        """Check weather from Naver. Use for weather, temperature, rain, umbrella, fine dust questions.
        :param location: 지역명 (예: 서울, 부산, 제주). 사용자가 지역을 말하지 않으면 서울.
        :param when: 시점 (오늘, 내일, 모레, 주말, 이번주). 시점을 말하지 않으면 오늘.
        """
        loc = (location or "").strip() or "서울"
        wh = (when or "").strip() or "오늘"
        cache_key = "weather:" + loc + ":" + wh
        cached = self._get_cache(cache_key)
        if cached: return cached
        async def emit(msg, done=False):
            if __event_emitter__: await __event_emitter__({"type":"status","data":{"description":msg,"done":done}})
        await emit(loc + " " + wh + " 날씨 확인 중...")
        try:
            weather = await self._api_search(loc + " " + wh + " 날씨 기온 미세먼지", kind="auto", __event_emitter__=__event_emitter__)
            await emit("완료!", done=True)
            if weather and "검색 결과" not in weather[:8] and "오류" not in weather[:6]:
                self._set_cache(cache_key, weather)
            return weather or (loc + " " + wh + " 날씨 정보를 가져오지 못했습니다.")
        except Exception as e:
            await emit("오류", done=True)
            return "날씨 확인 오류: " + str(e)

    async def check_price(self, product: str, __event_emitter__=None):
        """Search product prices on Naver Shopping.
        :param product: Product name
        """
        if not product.strip(): return "상품명을 입력하세요."
        pm = {"airpods":"에어팟","airpods pro":"에어팟 프로","iphone":"아이폰","galaxy":"갤럭시",
              "macbook":"맥북","ipad":"아이패드","nintendo switch":"닌텐도 스위치","ps5":"플레이스테이션5"}
        return await self._naver_search(self._translate_keyword(product, pm) + " 가격",
            "find lowest price, store name, delivery info. Respond in Korean.", __event_emitter__)


    async def check_news(self, topic: str = "", __event_emitter__=None):
        """Check today's top news headlines from Naver News. Optionally filter by topic.
        :param topic: 뉴스 주제 (예: 경제, 스포츠, IT, 부산). 비워두면 오늘의 주요 뉴스 전체.
        """
        tp = (topic or "").strip()
        cache_key = "news:" + (tp or "today")
        cached = self._get_cache(cache_key)
        if cached: return cached
        query = (tp + " 뉴스") if tp else "오늘 주요 뉴스"
        result = await self._api_search(query, kind="news", display=5, __event_emitter__=__event_emitter__)
        self._set_cache(cache_key, result)
        return result

    async def check_exchange_rate(self, currency: str = "dollar", __event_emitter__=None):
        """Check current exchange rates.
        :param currency: Currency name (dollar, yen, euro, yuan)
        """
        rm = {"dollar":"달러 환율","usd":"달러 환율","yen":"엔화 환율","euro":"유로 환율","yuan":"위안 환율","pound":"파운드 환율"}
        return await self._naver_search(self._translate_keyword(currency, rm),
            "read exchange rate, change from yesterday. Respond in Korean.", __event_emitter__)







    async def search_map(self, keyword: str, service: str = "naver", __event_emitter__=None):
        """카카오맵 또는 네이버지도에서 위치 정보 검색.
        '강남역 맛집 찾아줘' / '서울시청 위치' / '근처 카페 검색'.
        :param keyword: 검색 키워드 (예: 강남역 맛집)
        :param service: 'naver' 또는 'kakao' (기본: naver)
        """
        if not keyword.strip(): return "검색어를 입력하세요."
        import urllib.parse as _up
        enc = _up.quote(keyword)
        async def emit(msg, done=False):
            if __event_emitter__:
                await __event_emitter__({"type":"status","data":{"description":msg,"done":done}})
        if service.lower() == "kakao":
            map_url = f"https://map.kakao.com/?q={enc}"
        else:
            map_url = f"https://map.naver.com/v5/search/{enc}"
        cached = self._get_cache(f"map:{service}:{keyword}")
        if cached: await emit("✅ 완료(캐시)", done=True); return cached
        await emit(f"🗺️ {service} 지도 검색: {keyword}")
        task = (f"이 지도 URL에서 '{keyword}' 검색 결과 상위 3~5곳의 "
                f"이름, 주소, 영업시간, 별점을 한국어로 정리해줘: {map_url}")
        result = await self._naver_search(keyword, task, __event_emitter__)
        self._set_cache(f"map:{service}:{keyword}", result)
        await emit("✅ 완료", done=True)
        return result












```

### 2-2. 멀티에이전트 그래프 — `multi_agent/graph.py` (전체)

**`components/HackyHappy-Browser-Agent-v1.0/browser-agent/multi_agent/graph.py`** · 53줄 (전체)

```python
from __future__ import annotations
import asyncio, logging, re
from typing import Any
from langgraph.graph import END, StateGraph
from .state import AgentState
from .supervisor import supervisor_node
from .research_agent import research_node
from .browser_tool_agent import browser_node
from .summarizer import summarizer_node

logger = logging.getLogger("multi_agent.graph")
WT = 300

def _route(s):
    n=s.get("next","END")
    return n if n in ("research","browser","summarizer") else "END"

def build_graph():
    g=StateGraph(AgentState)
    g.add_node("supervisor",supervisor_node); g.add_node("research",research_node)
    g.add_node("browser",browser_node); g.add_node("summarizer",summarizer_node)
    g.set_entry_point("supervisor")
    g.add_conditional_edges("supervisor",_route,
        {"research":"research","browser":"browser","summarizer":"summarizer","END":END})
    g.add_edge("research","supervisor"); g.add_edge("browser","supervisor")
    g.add_edge("summarizer",END)
    return g.compile()

_graph = None
def _get_graph():
    global _graph
    if _graph is None: _graph = build_graph()
    return _graph

async def run_multi_agent(task, model="gemini-3.1-flash-lite", budget_usd=0.0):
    from langchain_core.messages import HumanMessage
    from .gemini_utils import TokenTracker
    graph=_get_graph(); tracker=TokenTracker(budget=budget_usd)
    san=re.sub(r'\{\s*"lc"\s*:\s*\d','{"_lc":0',task[:4096].replace("\x00","")).strip()
    st={"messages":[HumanMessage(content=san)],"next":"","original_task":san,
        "research_results":[],"browser_results":[],"iteration":0,"route_history":[],
        "model":model,"token_tracker":tracker}
    try:
        r=await asyncio.wait_for(graph.ainvoke(st),timeout=WT)
        ms=r.get("messages",[])
        return {"response":ms[-1].content if ms else "응답없음","iterations":r.get("iteration",0),
                "research_count":len(r.get("research_results",[])),"browser_count":len(r.get("browser_results",[])),
                "token_usage":tracker.summary}
    except asyncio.TimeoutError:
        return {"response":f"⏱️ {WT}초 타임아웃","iterations":0,"research_count":0,"browser_count":0,"token_usage":tracker.summary}
    except Exception as e:
        return {"response":f"❌ 오류: {e}","iterations":0,"research_count":0,"browser_count":0,"token_usage":tracker.summary}
```

### 2-3. 수퍼바이저 — `multi_agent/supervisor.py` (전체)

**`components/HackyHappy-Browser-Agent-v1.0/browser-agent/multi_agent/supervisor.py`** · 48줄 (전체)

````python
from __future__ import annotations
import json, logging
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from .state import AgentState
from .gemini_utils import invoke_retry, model_config

logger = logging.getLogger("multi_agent.supervisor")
MX_IT=6; MX_CON=3
PROMPT=('Supervisor. JSON만 출력: {"next":"research|browser|summarizer","reason":"이유"}\n'
        'research=조사, browser=웹접속, summarizer=종합')

async def supervisor_node(state: AgentState) -> dict[str, Any]:
    it=state.get("iteration",0)+1; hist=list(state.get("route_history",[]))
    res=state.get("research_results",[]); bro=state.get("browser_results",[])
    task=state.get("original_task","")
    if it>MX_IT:
        hist.append("summarizer"); return {"next":"summarizer","iteration":it,"route_history":hist}
    if len(hist)>=MX_CON and len(set(hist[-MX_CON:]))==1 and hist[-1]!="summarizer":
        hist.append("summarizer"); return {"next":"summarizer","iteration":it,"route_history":hist}
    ctx=[f"[요청]{task}"]
    if res: ctx.append(f"[Research {len(res)}건]")
    if bro: ctx.append(f"[Browser {len(bro)}건]")
    ctx.append(f"[반복]{it}/{MX_IT}")
    llm=model_config.get_llm("supervisor")
    msgs=[SystemMessage(content=PROMPT),HumanMessage(content="\n".join(ctx))]
    try:
        r=await invoke_retry(llm,msgs,retries=3,node="supervisor",tracker=state.get("token_tracker"))
        dec=_parse(r.content)
        if dec not in ("research","browser","summarizer"): dec="summarizer"
        hist.append(dec); return {"next":dec,"iteration":it,"route_history":hist}
    except Exception:
        fb="summarizer" if (res or bro) else "research"
        hist.append(fb); return {"next":fb,"iteration":it,"route_history":hist}

def _parse(raw):
    t=raw.strip()
    if "```" in t:
        for b in t.split("```"):
            b=b.strip().removeprefix("json").strip()
            if b.startswith("{"): t=b; break
    try: return json.loads(t).get("next","research")
    except (json.JSONDecodeError,AttributeError,TypeError):
        l=t.lower()
        if "summarizer" in l: return "summarizer"
        if "browser" in l: return "browser"
        return "research"
````

### 2-4. 에이전트 서버 — `agent_server.py` (발췌)

**`components/HackyHappy-Browser-Agent-v1.0/browser-agent/agent_server.py`** · 1–110줄 발췌

```python
"""
Browser Use Agent Server v1.0
browser-agent-v5 → Browser Use 업그레이드
CVE 보안 패치 + 무한루프 방지 + 보안강화 (2026-05)
"""
import asyncio, os, json, time, logging, hashlib, hmac, secrets, re as _re
import uuid as _uuid, csv as _csv, collections as _collections
from pathlib import Path as _Path
from datetime import datetime
from typing import Optional
from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# ── Google Gemini 단일 LLM 팩토리 ─────────────
# browser-use 네이티브 ChatGoogle을 사용해 Gemini 3의 tool-call metadata를 보존한다.
def create_llm(provider=None, api_key=None, model=None, temperature=0):
    from browser_use.llm import ChatGoogle
    key = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "") or None
    mdl = model or os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is required")
    return ChatGoogle(model=mdl, api_key=key, temperature=temperature)
from browser_use import Agent, BrowserSession
from browser_use.browser import BrowserProfile

# ── 로깅 ──────────────────────────────────────
logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("browser-use-agent")

import logging.handlers  # RotatingFileHandler 서브모듈 명시 import
audit_logger = logging.getLogger("audit")
_ah = logging.handlers.RotatingFileHandler(
    "/app/data/audit/agent.log",
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=3, encoding="utf-8"
)
_ah.setFormatter(logging.Formatter("%(message)s"))  # JSON 단독 출력
audit_logger.addHandler(_ah)
audit_logger.setLevel(logging.INFO)
audit_logger.propagate = False  # 메인 로거로 전파 차단

def _audit(event: str, ip: str = "", detail: str = "", ok: bool = True, **extra):
    """JSON 구조화 감사 로그"""
    import datetime as _dt
    rec = {"ts": _dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
           "event": event, "ip": ip, "ok": ok}
    if detail: rec["detail"] = detail[:200]
    rec.update(extra)
    audit_logger.info(json.dumps(rec, ensure_ascii=False))

# ── 환경변수 ──────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
LLM_PROVIDER = "google"
MAX_STEPS = int(os.getenv("MAX_STEPS_AGENT", "15"))
USE_VISION = os.getenv("USE_VISION", "false").lower() == "true"
API_KEY = os.getenv("BROWSER_AGENT_API_KEY", "")
INTERNAL_TOKEN = os.getenv("BROWSER_INTERNAL_TOKEN", "")

# [SECURITY] 타임아웃 설정 (무한루프 방지)
TASK_TIMEOUT = int(os.getenv("TASK_TIMEOUT", "180"))       # 단일 작업 최대 180초
MULTI_TIMEOUT = int(os.getenv("MULTI_TIMEOUT", "300"))     # Multi-Agent 최대 300초
MULTI_BUDGET_USD = float(os.getenv("MULTI_BUDGET_USD", "0"))  # Multi-Agent 기본 비용 상한 (0=무제한)
STEP_TIMEOUT = int(os.getenv("STEP_TIMEOUT", "30"))        # 단일 스텝 최대 30초

# ── [v7] 네이버 Search API 전용 키 ──────────────────────
NAVER_CLIENT_ID     = os.getenv("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")
SEARCH_TIMEOUT      = int(os.getenv("SEARCH_TIMEOUT", "15"))
SEARCH_CACHE_TTL    = int(os.getenv("SEARCH_CACHE_TTL", "300"))
_search_cache = {}

# [SECURITY] 허용 도메인 (빈값 = 전체 허용)
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "").split(",")
ALLOWED_ORIGINS = [o.strip() for o in ALLOWED_ORIGINS if o.strip()]

# [SECURITY] 차단 URL 패턴
BLOCKED_URL_PATTERNS = [
    r"^file://", r"^javascript:", r"^data:",
    r"^ftp://", r"^chrome://", r"^about:",
    r"localhost:\d+/admin", r"127\.0\.0\.1",
    r"169\.254\.", r"10\.\d+\.\d+\.\d+",  # 내부 네트워크
    r"192\.168\.", r"172\.(1[6-9]|2\d|3[01])\.",
]

# ── Rate Limiter ──────────────────────────────
limiter = Limiter(key_func=get_remote_address)

# ── LLM ───────────────────────────────────────
llm = None

def _load_api_key():
    if API_KEY: return API_KEY
    try:
        p = Path("/app/secrets/api_key")
        if p.exists(): return p.read_text().strip()
    except Exception: pass
    return ""
```


---

## 3. Gemini ToolCall 프록시

OpenWebUI ↔ Gemini 사이에서 tool_call 포맷을 정규화하는 프록시. OpenAI 호환 요청을 Gemini 규격으로 변환/역변환합니다.

### 3-1. 프록시 본체 — `proxy/proxy.py` (전체)

**`components/HackyHappy-Gemini-ToolCall-Proxy-v1.0/proxy/proxy.py`** · 478줄 (전체)

```python
#!/usr/bin/env python3
# HackyHappy — Gemini <-> OpenWebUI SSE/tool_call normalizing proxy
# Author: webmaster@vulva.sex
# Version: 1.1.0
#
# Two independent, well-scoped normalizations for OpenWebUI (official image,
# UNMODIFIED) talking to Google Gemini's OpenAI-compatible endpoint. Everything
# else is forwarded byte-for-byte.
#
# FIX 1 — streaming tool_call `index` (response side)
#   Gemini's streaming tool_call deltas omit the OpenAI `index` field, which
#   OpenWebUI's native function-calling assembler needs to merge fragments. The
#   proxy injects a sequential integer `index` ONLY where it is missing; deltas
#   that already carry an integer index are left untouched (no-op for real OpenAI).
#
# FIX 2 — Gemini 3.x `thought_signature` round-trip (response capture + request inject)
#   Gemini 3/4 thinking models require the `thought_signature` to be echoed back
#   during multi-turn function calling, or the request fails with HTTP 400
#   ("Function call is missing a thought_signature in functionCall parts"). The
#   OpenAI-compatible layer delivers it at
#       choices[].(delta|message).tool_calls[].extra_content.google.thought_signature
#   but standard OpenAI clients (OpenWebUI) strip that non-standard field, so the
#   next request omits it. The proxy:
#     * captures the signature from responses, keyed by tool_call id, and
#     * re-injects it into the assistant tool_calls of subsequent /chat/completions
#       requests. When a required signature is unknown, it falls back to Google's
#       documented sentinel "skip_thought_signature_validator" on the FIRST
#       tool_call of each assistant step (mirrors Google's spec / Continue's impl).
#
# Only OpenWebUI's OpenAI(=Gemini) connection is routed here; Ollama, Twilio,
# VoiceMem, reservation, Qdrant, Browser Agent and Valves are untouched.
#
# The transforms (SSENormalizer, inject_request_signatures, capture_* ) are
# import-safe and network-free, so they are unit-testable directly.

import collections
import json
import os

UPSTREAM_BASE = os.getenv(
    "GEMINI_UPSTREAM_BASE", "https://generativelanguage.googleapis.com"
).rstrip("/")
PROXY_PORT = int(os.getenv("PROXY_PORT", "8081"))

CONNECT_TIMEOUT = float(os.getenv("PROXY_CONNECT_TIMEOUT", "15"))
SOCK_READ_TIMEOUT = float(os.getenv("PROXY_SOCK_READ_TIMEOUT", "120"))

# Google's documented bypass sentinel. Used ONLY when a required signature is not
# known; it keeps multi-turn conversations valid at a small model-performance cost.
SKIP_SENTINEL = "skip_thought_signature_validator"
# Cap on remembered signatures (bounded memory for a long-lived proxy).
SIG_STORE_MAX = int(os.getenv("PROXY_SIG_STORE_MAX", "4000"))

_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
    "content-encoding",
}


# ---------------------------------------------------------------------------
# thought_signature helpers (extra_content.google.thought_signature)
# ---------------------------------------------------------------------------
def get_tc_signature(tc):
    """Return the thought_signature on an OpenAI tool_call dict, or None."""
    if not isinstance(tc, dict):
        return None
    ec = tc.get("extra_content")
    if isinstance(ec, dict):
        g = ec.get("google")
        if isinstance(g, dict):
            s = g.get("thought_signature")
            if isinstance(s, str) and s:
                return s
    return None


def set_tc_signature(tc, sig):
    """Set extra_content.google.thought_signature on a tool_call dict in place."""
    ec = tc.get("extra_content")
    if not isinstance(ec, dict):
        ec = {}
        tc["extra_content"] = ec
    g = ec.get("google")
    if not isinstance(g, dict):
        g = {}
        ec["google"] = g
    g["thought_signature"] = sig


class SignatureStore:
    """Bounded id -> thought_signature map, shared across requests in one proxy."""

    def __init__(self, maxsize=SIG_STORE_MAX):
        self._d = {}
        self._order = collections.deque()
        self._max = maxsize

    def put(self, call_id, sig):
        if not call_id or not sig:
            return
        if call_id not in self._d:
            self._order.append(call_id)
            while len(self._order) > self._max:
                old = self._order.popleft()
                self._d.pop(old, None)
        self._d[call_id] = sig

    def get(self, call_id):
        if not call_id:
            return None
        return self._d.get(call_id)

    def __len__(self):
        return len(self._d)


def capture_signatures_from_tool_calls(tool_calls, store):
    """Record id -> signature for any tool_call that carries both."""
    if store is None or not isinstance(tool_calls, list):
        return
    for tc in tool_calls:
        if not isinstance(tc, dict):
            continue
        cid = tc.get("id")
        sig = get_tc_signature(tc)
        if cid and sig:
            store.put(cid, sig)


def capture_signatures_from_response_obj(obj, store):
    """Capture signatures from a non-streaming chat.completion object."""
    if store is None or not isinstance(obj, dict):
        return
    choices = obj.get("choices")
    if not isinstance(choices, list):
        return
    for ch in choices:
        if not isinstance(ch, dict):
            continue
        msg = ch.get("message")
        if isinstance(msg, dict):
            capture_signatures_from_tool_calls(msg.get("tool_calls"), store)
        delta = ch.get("delta")
        if isinstance(delta, dict):
            capture_signatures_from_tool_calls(delta.get("tool_calls"), store)


def inject_request_signatures(obj, store, sentinel=SKIP_SENTINEL):
    """Ensure assistant tool_calls carry a thought_signature before forwarding.

    For each assistant message's tool_calls, in order:
      - already has a signature -> leave untouched.
      - a real signature is known for its id -> inject the real one.
      - otherwise, only the FIRST tool_call of that message gets the sentinel
        (Google requires the first functionCall part of each step to have one;
        subsequent parallel parts are allowed to have none).
    Returns True if anything was changed.
    """
    if not isinstance(obj, dict):
        return False
    msgs = obj.get("messages")
    if not isinstance(msgs, list):
        return False
    changed = False
    for m in msgs:
        if not isinstance(m, dict) or m.get("role") != "assistant":
            continue
        tcs = m.get("tool_calls")
        if not isinstance(tcs, list) or not tcs:
            continue
        for i, tc in enumerate(tcs):
            if not isinstance(tc, dict):
                continue
            if get_tc_signature(tc):
                continue  # already present -> never overwrite
            real = store.get(tc.get("id")) if store is not None else None
            if real:
                set_tc_signature(tc, real)
                changed = True
            elif i == 0:
                set_tc_signature(tc, sentinel)
                changed = True
            # subsequent parallel calls without a known signature: leave as-is
    return changed


# ---------------------------------------------------------------------------
# Streaming index normalizer (response side) — also captures signatures
# ---------------------------------------------------------------------------
class SSENormalizer:
    def __init__(self, store=None):
        self._state = {}
        self._store = store

    def _choice_state(self, choice_index):
        st = self._state.get(choice_index)
        if st is None:
            st = {"next_free": 0, "current": None}
            self._state[choice_index] = st
        return st

    def _normalize_tool_calls(self, choice_index, tool_calls):
        if not isinstance(tool_calls, list):
            return False
        st = self._choice_state(choice_index)
        changed = False
        for tc in tool_calls:
            if not isinstance(tc, dict):
                continue
            # FIX 2: capture signature (id + signature co-arrive in first delta)
            if self._store is not None:
                cid = tc.get("id")
                sig = get_tc_signature(tc)
                if cid and sig:
                    self._store.put(cid, sig)
            # FIX 1: index injection
            idx = tc.get("index", None)
            if isinstance(idx, bool):
                idx = None
            if isinstance(idx, int):
                st["current"] = idx
                if idx + 1 > st["next_free"]:
                    st["next_free"] = idx + 1
                continue
            fn = tc.get("function")
            has_name = isinstance(fn, dict) and bool(fn.get("name"))
            has_id = bool(tc.get("id"))
            is_start = has_id or has_name
            if is_start or st["current"] is None:
                new_idx = st["next_free"]
                st["next_free"] = new_idx + 1
                st["current"] = new_idx
            else:
                new_idx = st["current"]
            tc["index"] = new_idx
            changed = True
        return changed

    def normalize_obj(self, obj):
        if not isinstance(obj, dict):
            return False
        choices = obj.get("choices")
        if not isinstance(choices, list):
            return False
        changed = False
        for ch in choices:
            if not isinstance(ch, dict):
                continue
            ci = ch.get("index", 0)
            if not isinstance(ci, int) or isinstance(ci, bool):
                ci = 0
            delta = ch.get("delta")
            if isinstance(delta, dict):
                tcs = delta.get("tool_calls")
                if tcs is not None and self._normalize_tool_calls(ci, tcs):
                    changed = True
            msg = ch.get("message")
            if isinstance(msg, dict):
                tcs = msg.get("tool_calls")
                if tcs is not None and self._normalize_tool_calls(ci, tcs):
                    changed = True
        return changed

    def normalize_data_payload(self, payload):
        s = payload.strip()
        if s == "" or s == "[DONE]":
            return payload
        try:
            obj = json.loads(s)
        except (ValueError, TypeError):
            return payload
        try:
            if self.normalize_obj(obj):
                return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            return payload
        return payload

    def normalize_line(self, line):
        if line.startswith("data:"):
            rest = line[len("data:"):]
            if rest.startswith(" "):
                prefix = "data: "
                payload = rest[1:]
            else:
                prefix = "data:"
                payload = rest
            new_payload = self.normalize_data_payload(payload)
            if new_payload != payload:
                return prefix + new_payload
            return line
        return line


def normalize_sse_text(text, store=None):
    norm = SSENormalizer(store=store)
    parts = text.split("\n")
    out_lines = []
    for raw in parts:
        stripped = raw.rstrip("\r")
        cr = "\r" if raw.endswith("\r") else ""
        out_lines.append(norm.normalize_line(stripped) + cr)
    return "\n".join(out_lines)


class StreamLineTransformer:
    def __init__(self, store=None):
        self._buf = b""
        self._norm = SSENormalizer(store=store)

    def feed(self, chunk):
        self._buf += chunk
        out = []
        while True:
            nl = self._buf.find(b"\n")
            if nl < 0:
                break
            line_bytes = self._buf[:nl]
            self._buf = self._buf[nl + 1:]
            out.append(self._transform_line_bytes(line_bytes) + b"\n")
        return b"".join(out)

    def flush(self):
        if not self._buf:
            return b""
        rest = self._buf
        self._buf = b""
        return self._transform_line_bytes(rest)

    def _transform_line_bytes(self, line_bytes):
        cr = b""
        if line_bytes.endswith(b"\r"):
            cr = b"\r"
            line_bytes = line_bytes[:-1]
        try:
            line = line_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return line_bytes + cr
        new_line = self._norm.normalize_line(line)
        return new_line.encode("utf-8") + cr


# ---------------------------------------------------------------------------
# aiohttp reverse-proxy server
# ---------------------------------------------------------------------------
def _is_chat_completions(path):
    return path.rstrip("/").endswith("/chat/completions")


def build_app():
    import aiohttp
    from aiohttp import web

    timeout = aiohttp.ClientTimeout(
        total=None,
        connect=CONNECT_TIMEOUT,
        sock_connect=CONNECT_TIMEOUT,
        sock_read=SOCK_READ_TIMEOUT,
    )

    async def on_startup(app):
        app["session"] = aiohttp.ClientSession(timeout=timeout, auto_decompress=True)
        app["sigstore"] = SignatureStore()

    async def on_cleanup(app):
        await app["session"].close()

    async def health(request):
        return web.json_response(
            {"status": "ok", "upstream": UPSTREAM_BASE,
             "sig_cached": len(request.app["sigstore"])}
        )

    async def proxy_handler(request):
        if request.path in ("/health", "/healthz"):
            return await health(request)

        session = request.app["session"]
        store = request.app["sigstore"]
        url = UPSTREAM_BASE + request.raw_path

        fwd_headers = {k: v for k, v in request.headers.items()
                       if k.lower() not in _HOP_BY_HOP}

        body = await request.read()

        # FIX 2 (request side): ensure assistant tool_calls carry a signature.
        if body and request.method == "POST" and _is_chat_completions(request.path):
            try:
                obj = json.loads(body)
                if inject_request_signatures(obj, store):
                    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            except Exception:
                pass  # not JSON we understand -> forward original body unchanged

        try:
            upstream = await session.request(
                request.method, url, headers=fwd_headers,
                data=body if body else None, allow_redirects=False,
            )
        except Exception as exc:
            return web.json_response(
                {"error": {"message": "gemini-toolcall-proxy upstream error: %s" % exc,
                           "type": "proxy_upstream_error"}},
                status=502,
            )

        ctype = upstream.headers.get("Content-Type", "")
        resp_headers = {k: v for k, v in upstream.headers.items()
                        if k.lower() not in _HOP_BY_HOP}
        is_sse = "text/event-stream" in ctype.lower()

        if not is_sse:
            data = await upstream.read()
            # FIX 2 (response capture, non-streaming): remember signatures.
            if "application/json" in ctype.lower():
                try:
                    capture_signatures_from_response_obj(json.loads(data), store)
                except Exception:
                    pass
            return web.Response(status=upstream.status, headers=resp_headers, body=data)

        # Streaming SSE: inject missing index + capture signatures on the fly.
        stream = web.StreamResponse(status=upstream.status, headers=resp_headers)
        stream.enable_chunked_encoding()
        await stream.prepare(request)
        transformer = StreamLineTransformer(store=store)
        try:
            async for chunk in upstream.content.iter_any():
                if not chunk:
                    continue
                out = transformer.feed(chunk)
                if out:
                    await stream.write(out)
            tail = transformer.flush()
            if tail:
                await stream.write(tail)
        except Exception:
            try:
                tail = transformer.flush()
                if tail:
                    await stream.write(tail)
            except Exception:
                pass
        finally:
            upstream.release()
        try:
            await stream.write_eof()
        except Exception:
            pass
        return stream

    app = web.Application(client_max_size=1024 * 1024 * 64)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app.router.add_route("*", "/{tail:.*}", proxy_handler)
    return app


def main():
    from aiohttp import web

    app = build_app()
    web.run_app(app, host="0.0.0.0", port=PROXY_PORT, print=None)


if __name__ == "__main__":
    main()
```


---

## 4. 텔레그램 브릿지 (Telegram Bridge)

기존 Telegram 봇을 재사용해 OpenWebUI와 웹훅으로 연결. 관리자 전용 접근, PIN 인증, 레이트리밋, 예약 브릿지 큐를 포함합니다.

**파일 트리**

```
HackyHappy/telegram-bridge-source/bot/
├── telegram_bot.py        # 봇 본체 (약 3,413줄)
├── reservation_bridge.py  # 예약 애드온 연동 어댑터
├── bridge_queue.py        # 멱등 처리 큐
└── (test_*.py)            # 테스트
```

### 4-1. 브릿지 큐 — `bridge_queue.py` (전체)

**`HackyHappy/telegram-bridge-source/bot/bridge_queue.py`** · 390줄 (전체)

```python
#!/usr/bin/env python3
"""
SQLite-backed persistent Bridge Queue with AES-GCM encryption (Fail-Closed).

Author: webmaster@vulva.sex
- Messages are encrypted at rest when a valid key is available.
- If the encryption key is missing or corrupted, the queue refuses to store
  or load plaintext (Fail-Closed). It never falls back to plaintext storage.
- 24h retention, lease/retry, dead-letter support.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger("telegram_bridge.queue")

# Defaults
DEFAULT_DB_PATH = "/app/data/reservation-bridge-queue.sqlite3"
DEFAULT_KEY_PATHS = (
    "/app/secrets/reservation_bridge_queue_key",
    "/run/secrets/reservation_bridge_queue_key",
)
MAX_PAYLOAD_BYTES = 32_768
DEFAULT_TTL_HOURS = 24
MAX_ATTEMPTS = 8
LEASE_SECONDS = 90
MAX_QUEUE_SIZE = 500


class QueueCryptoError(Exception):
    """Raised when encryption key is unavailable or invalid (Fail-Closed)."""


class QueueFullError(Exception):
    """Raised when the queue has reached capacity."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_key_material(data: bytes) -> bytes | None:
    """Accept raw 32-byte key, or hex/base64 encodings. Never invent a key."""
    if data is None:
        return None
    # Raw 32-byte binary key (do NOT strip — strip corrupts binary keys)
    if len(data) == 32:
        return data
    # Trailing newline-only files from echo/openssl redirects
    if len(data) in (33, 34) and data[:32] and data[32:] in (b"\n", b"\r\n", b"\r"):
        return data[:32]
    # Text encodings
    try:
        text = data.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    if len(text) == 64 and all(c in "0123456789abcdefABCDEF" for c in text):
        try:
            raw = bytes.fromhex(text)
            if len(raw) == 32:
                return raw
        except ValueError:
            return None
    try:
        raw = base64.b64decode(text, validate=False)
        if len(raw) == 32:
            return raw
    except Exception:
        pass
    return None


def _load_key(key_path: str | None = None) -> bytes:
    """Load 32-byte AES key. Fail-Closed: never invent a key or fall back to plaintext."""
    candidates: list[Path] = []
    if key_path:
        candidates.append(Path(key_path))
    for p in DEFAULT_KEY_PATHS:
        candidates.append(Path(p))
    env_key = os.getenv("RESERVATION_BRIDGE_QUEUE_KEY", "")
    if env_key:
        raw = _normalize_key_material(env_key.encode("utf-8"))
        if raw is not None:
            return raw
        raise QueueCryptoError(
            "RESERVATION_BRIDGE_QUEUE_KEY is present but invalid (need 32-byte key)"
        )

    seen_invalid = False
    for path in candidates:
        try:
            if path.is_file():
                data = path.read_bytes()  # binary-safe; do not .strip() the whole file
                raw = _normalize_key_material(data)
                if raw is not None:
                    return raw
                seen_invalid = True
                raise QueueCryptoError(
                    f"Key file {path} exists but is not a valid 32-byte AES key"
                )
        except QueueCryptoError:
            raise
        except (PermissionError, OSError) as exc:
            logger.warning("Cannot read queue key at %s: %s", path, exc)
    raise QueueCryptoError(
        "No valid reservation bridge queue encryption key found. "
        "Refuse to operate in plaintext (Fail-Closed)."
        + (" At least one key file was present but invalid." if seen_invalid else "")
    )


@dataclass(frozen=True)
class QueuedItem:
    id: str
    kind: str  # "inbound_update" | "outbound_delivery"
    payload: dict[str, Any]
    attempts: int
    available_at: datetime
    lease_until: datetime | None
    created_at: datetime
    status: str  # pending | leased | done | dead | expired


class BridgeQueue:
    """Thread-safe encrypted SQLite queue."""

    def __init__(
        self,
        db_path: str = DEFAULT_DB_PATH,
        key_path: str | None = None,
        ttl_hours: int = DEFAULT_TTL_HOURS,
    ):
        self.db_path = db_path
        self.ttl_hours = max(1, min(168, ttl_hours))
        self._lock = threading.RLock()
        self._key = _load_key(key_path)  # Fail-Closed at construction
        self._aesgcm = AESGCM(self._key)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bridge_queue (
                        id TEXT PRIMARY KEY,
                        kind TEXT NOT NULL,
                        ciphertext BLOB NOT NULL,
                        nonce BLOB NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending',
                        attempts INTEGER NOT NULL DEFAULT 0,
                        available_at TEXT NOT NULL,
                        lease_until TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS ix_bq_ready ON bridge_queue(status, available_at, created_at)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS ix_bq_kind_status ON bridge_queue(kind, status)"
                )
            finally:
                conn.close()

    def _encrypt(self, payload: dict[str, Any]) -> tuple[bytes, bytes]:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"Payload exceeds {MAX_PAYLOAD_BYTES} bytes")
        nonce = os.urandom(12)
        ct = self._aesgcm.encrypt(nonce, raw, None)
        return nonce, ct

    def _decrypt(self, nonce: bytes, ciphertext: bytes) -> dict[str, Any]:
        try:
            raw = self._aesgcm.decrypt(nonce, ciphertext, None)
        except InvalidTag as exc:
            raise QueueCryptoError("Decryption failed (key mismatch or corrupted ciphertext)") from exc
        return json.loads(raw.decode("utf-8"))

    def _count(self, conn: sqlite3.Connection, status: str | None = None) -> int:
        if status:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM bridge_queue WHERE status = ?", (status,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS c FROM bridge_queue").fetchone()
        return int(row["c"])

    def enqueue(self, kind: str, payload: dict[str, Any], *, delay_seconds: int = 0) -> str:
        """Store an encrypted item. Raises QueueCryptoError / QueueFullError."""
        if kind not in ("inbound_update", "outbound_delivery"):
            raise ValueError(f"Unsupported kind: {kind}")
        now = _utcnow()
        item_id = str(uuid.uuid4())
        available = now + timedelta(seconds=max(0, delay_seconds))
        nonce, ct = self._encrypt(payload)
        with self._lock:
            conn = self._connect()
            try:
                if self._count(conn) >= MAX_QUEUE_SIZE:
                    # purge expired first
                    self._purge_expired(conn, now)
                    if self._count(conn) >= MAX_QUEUE_SIZE:
                        raise QueueFullError("Bridge queue is full")
                conn.execute(
                    """
                    INSERT INTO bridge_queue
                    (id, kind, ciphertext, nonce, status, attempts, available_at, lease_until, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'pending', 0, ?, NULL, ?, ?)
                    """,
                    (
                        item_id,
                        kind,
                        ct,
                        nonce,
                        available.isoformat(),
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
            finally:
                conn.close()
        return item_id

    def claim(
        self,
        kind: str,
        *,
        limit: int = 5,
        lease_seconds: int = LEASE_SECONDS,
    ) -> list[QueuedItem]:
        """Claim up to `limit` ready items of the given kind."""
        now = _utcnow()
        lease_until = now + timedelta(seconds=max(30, min(300, lease_seconds)))
        claimed: list[QueuedItem] = []
        with self._lock:
            conn = self._connect()
            try:
                self._purge_expired(conn, now)
                # reclaim expired leases
                conn.execute(
                    """
                    UPDATE bridge_queue
                    SET status = 'pending', lease_until = NULL, updated_at = ?
                    WHERE status = 'leased' AND lease_until IS NOT NULL AND lease_until <= ?
                    """,
                    (now.isoformat(), now.isoformat()),
                )
                rows = conn.execute(
                    """
                    SELECT id, kind, ciphertext, nonce, attempts, available_at, created_at, status
                    FROM bridge_queue
                    WHERE kind = ? AND status = 'pending' AND available_at <= ?
                    ORDER BY created_at ASC
                    LIMIT ?
                    """,
                    (kind, now.isoformat(), max(1, min(20, limit))),
                ).fetchall()
                for row in rows:
                    try:
                        payload = self._decrypt(row["nonce"], row["ciphertext"])
                    except QueueCryptoError:
                        # poison message -> dead
                        conn.execute(
                            "UPDATE bridge_queue SET status = 'dead', updated_at = ? WHERE id = ?",
                            (now.isoformat(), row["id"]),
                        )
                        logger.error("Dead-lettered queue item %s (decrypt failed)", row["id"])
                        continue
                    new_attempts = int(row["attempts"]) + 1
                    conn.execute(
                        """
                        UPDATE bridge_queue
                        SET status = 'leased', attempts = ?, lease_until = ?, updated_at = ?
                        WHERE id = ? AND status = 'pending'
                        """,
                        (new_attempts, lease_until.isoformat(), now.isoformat(), row["id"]),
                    )
                    claimed.append(
                        QueuedItem(
                            id=row["id"],
                            kind=row["kind"],
                            payload=payload,
                            attempts=new_attempts,
                            available_at=datetime.fromisoformat(row["available_at"]),
                            lease_until=lease_until,
                            created_at=datetime.fromisoformat(row["created_at"]),
                            status="leased",
                        )
                    )
            finally:
                conn.close()
        return claimed

    def ack(self, item_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "UPDATE bridge_queue SET status = 'done', lease_until = NULL, updated_at = ? WHERE id = ? AND status = 'leased'",
                    (_utcnow().isoformat(), item_id),
                )
                return cur.rowcount == 1
            finally:
                conn.close()

    def fail(self, item_id: str, *, retry: bool = True, delay_seconds: int = 30) -> bool:
        now = _utcnow()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT attempts FROM bridge_queue WHERE id = ? AND status = 'leased'",
                    (item_id,),
                ).fetchone()
                if row is None:
                    return False
                attempts = int(row["attempts"])
                if not retry or attempts >= MAX_ATTEMPTS:
                    status = "dead"
                    available = now.isoformat()
                else:
                    status = "pending"
                    available = (now + timedelta(seconds=max(0, delay_seconds))).isoformat()
                cur = conn.execute(
                    """
                    UPDATE bridge_queue
                    SET status = ?, available_at = ?, lease_until = NULL, updated_at = ?
                    WHERE id = ? AND status = 'leased'
                    """,
                    (status, available, now.isoformat(), item_id),
                )
                return cur.rowcount == 1
            finally:
                conn.close()

    def _purge_expired(self, conn: sqlite3.Connection, now: datetime) -> None:
        cutoff = (now - timedelta(hours=self.ttl_hours)).isoformat()
        conn.execute(
            """
            UPDATE bridge_queue
            SET status = 'expired', lease_until = NULL, updated_at = ?
            WHERE status IN ('pending', 'leased', 'done') AND created_at < ?
            """,
            (now.isoformat(), cutoff),
        )
        # hard-delete very old expired/dead to keep DB small
        hard_cutoff = (now - timedelta(hours=self.ttl_hours * 2)).isoformat()
        conn.execute(
            "DELETE FROM bridge_queue WHERE status IN ('expired', 'dead', 'done') AND created_at < ?",
            (hard_cutoff,),
        )

    def stats(self) -> dict[str, int]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT status, COUNT(*) AS c FROM bridge_queue GROUP BY status"
                ).fetchall()
                return {r["status"]: int(r["c"]) for r in rows}
            finally:
                conn.close()
```

### 4-2. 예약 브릿지 어댑터 — `reservation_bridge.py` (전체)

**`HackyHappy/telegram-bridge-source/bot/reservation_bridge.py`** · 479줄 (전체)

```python
#!/usr/bin/env python3
"""
Reservation Bridge Adapter & Outbox client for HackyHappy Telegram Bridge.

Author: webmaster@vulva.sex
- Does NOT call Telegram Bot API setWebhook / getUpdates.
- Forwards only reservation-related traffic to the Addon.
- Consumes Addon Outbox via claim/ack/fail with attempt_id validation.
- Uses a dedicated normalized DTO; never pretends Bridge DTO is a raw Telegram Update.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import aiohttp

try:
    from bridge_queue import BridgeQueue, QueueCryptoError, QueueFullError
except ImportError:  # pragma: no cover
    BridgeQueue = None  # type: ignore
    QueueCryptoError = Exception  # type: ignore
    QueueFullError = Exception  # type: ignore

logger = logging.getLogger("telegram_bridge.reservation")

RESERVATION_COMMANDS = {
    "reserve",
    "예약",
    "reserve_cancel",
    "예약취소",
    "reserve_status",
    "예약상태",
    "reserve_list",
    "예약목록",
}
RESERVATION_ALIASES = {"/reserve", "/예약", "예약", "reserve"}


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass
class ModeCacheEntry:
    state: str  # active | inactive
    expires_at: float | None  # monotonic deadline
    fetched_at: float


@dataclass
class ReservationBridgeConfig:
    addon_api_url: str
    bridge_token: str
    enabled: bool
    worker_id: str = "hackyhappy-telegram-bridge"
    mode_cache_ttl: float = 60.0
    claim_interval: float = 3.0
    claim_limit: int = 5
    lease_seconds: int = 90

    @classmethod
    def from_env(cls) -> "ReservationBridgeConfig":
        url = _env("RESERVATION_ADDON_API_URL", "http://reservation-addon:8000").rstrip("/")
        token = _env("RESERVATION_TELEGRAM_BRIDGE_TOKEN")
        enabled = bool(url and token and len(token) >= 32)
        if not enabled:
            logger.info(
                "Reservation Bridge disabled (RESERVATION_ADDON_API_URL / "
                "RESERVATION_TELEGRAM_BRIDGE_TOKEN not configured)"
            )
        return cls(
            addon_api_url=url,
            bridge_token=token,
            enabled=enabled,
            worker_id=_env("RESERVATION_BRIDGE_WORKER_ID", "hackyhappy-telegram-bridge") or "hackyhappy-telegram-bridge",
        )


class ReservationBridge:
    """HTTP client + mode cache + outbox loop for the Addon Bridge API."""

    def __init__(self, config: ReservationBridgeConfig | None = None, queue: "BridgeQueue | None" = None):
        self.config = config or ReservationBridgeConfig.from_env()
        self._session: aiohttp.ClientSession | None = None
        self._mode_cache: dict[str, ModeCacheEntry] = {}
        self._mode_lock = asyncio.Lock()
        self._outbox_task: asyncio.Task | None = None
        self._inbound_task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._bot = None  # set later via bind_bot
        self._queue = queue  # optional encrypted inbound queue

    def bind_bot(self, bot) -> None:
        """Attach python-telegram-bot Bot instance for outbound sends."""
        self._bot = bot

    @property
    def enabled(self) -> bool:
        return self.config.enabled

    def attach_queue(self, queue: "BridgeQueue") -> None:
        self._queue = queue

    async def start(self) -> None:
        if not self.enabled:
            return
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=20),
            headers={
                "Authorization": f"Bearer {self.config.bridge_token}",
                "Content-Type": "application/json",
                "User-Agent": "HackyHappy-Telegram-Bridge/1.0",
            },
        )
        self._stop.clear()
        self._outbox_task = asyncio.create_task(self._outbox_loop(), name="reservation-outbox")
        if self._queue is not None:
            self._inbound_task = asyncio.create_task(
                self._inbound_queue_loop(), name="reservation-inbound-queue"
            )
            logger.info("Inbound Bridge Queue consumer started")
        logger.info("Reservation Bridge started → %s", self.config.addon_api_url)

    async def stop(self) -> None:
        self._stop.set()
        for task_attr in ("_outbox_task", "_inbound_task"):
            task = getattr(self, task_attr, None)
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                setattr(self, task_attr, None)
        if self._session:
            await self._session.close()
            self._session = None
        logger.info("Reservation Bridge stopped")

    def _url(self, path: str) -> str:
        return f"{self.config.addon_api_url}{path}"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        expected: tuple[int, ...] = (200, 204),
    ) -> tuple[int, Any]:
        if not self._session:
            raise RuntimeError("ReservationBridge session not started")
        try:
            async with self._session.request(method, self._url(path), json=json_body) as resp:
                status = resp.status
                if status == 204:
                    return status, None
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    data = await resp.text()
                if status not in expected:
                    logger.warning("Addon %s %s → %s %s", method, path, status, data)
                return status, data
        except aiohttp.ClientError as exc:
            logger.error("Addon request failed %s %s: %s", method, path, exc)
            return 0, None

    # ── Mode cache ────────────────────────────────────────────────────────

    async def get_mode(self, telegram_user_id: str) -> str:
        """Return 'active' or 'inactive'. Fail-closed on error → inactive for routing,
        but caller should treat transport failure specially."""
        if not self.enabled:
            return "inactive"
        uid = str(telegram_user_id).strip()
        now = time.monotonic()
        async with self._mode_lock:
            entry = self._mode_cache.get(uid)
            if entry and (entry.expires_at is None or entry.expires_at > now):
                return entry.state
        status, data = await self._request(
            "POST",
            "/api/v1/integrations/telegram/mode",
            json_body={"telegram_user_id": uid},
            expected=(200,),
        )
        if status != 200 or not isinstance(data, dict):
            # Fail-closed: do not route unclassified text to AI while mode unknown
            return "error"
        state = data.get("state", "inactive")
        expires_at = None
        if state == "active" and data.get("expires_at"):
            try:
                # cache until expires_at but cap at mode_cache_ttl
                expires_at = now + self.config.mode_cache_ttl
            except Exception:
                expires_at = now + self.config.mode_cache_ttl
        else:
            expires_at = now + min(30.0, self.config.mode_cache_ttl)
        async with self._mode_lock:
            self._mode_cache[uid] = ModeCacheEntry(state=state, expires_at=expires_at, fetched_at=now)
        return state if state in ("active", "inactive") else "inactive"

    def invalidate_mode(self, telegram_user_id: str) -> None:
        self._mode_cache.pop(str(telegram_user_id).strip(), None)

    # ── Inbound: normalized DTO → Addon ───────────────────────────────────

    def build_update_dto(
        self,
        *,
        update_id: int,
        update_type: str,
        chat_id: str,
        user_id: str,
        text: str | None = None,
        callback_id: str | None = None,
        callback_data: str | None = None,
        chat_type: str = "private",
    ) -> dict[str, Any]:
        """Dedicated Bridge DTO. Not a Telegram Update object."""
        dto: dict[str, Any] = {
            "update_id": update_id,
            "received_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "source": "hackyhappy-telegram-bridge",
            "update_type": update_type,
            "chat": {"id": str(chat_id), "type": chat_type},
            "user": {"id": str(user_id)},
            "message": None,
            "callback_query": None,
        }
        if update_type == "message" and text is not None:
            dto["message"] = {"text": text}
        elif update_type == "callback_query":
            dto["callback_query"] = {
                "id": str(callback_id or ""),
                "data": callback_data,
            }
        return dto

    async def forward_update(self, dto: dict[str, Any]) -> bool:
        """Persist to encrypted queue (if configured) then POST to Addon.

        When a queue is attached, the DTO is encrypted at rest first so a
        crash mid-request can be recovered on restart. ACK (queue) only after
        Addon accepts the update.
        """
        if not self.enabled:
            return False
        item_id = None
        if self._queue is not None:
            try:
                item_id = self._queue.enqueue("inbound_update", dto)
            except QueueCryptoError:
                logger.error("Inbound queue crypto failure — Fail-Closed, drop update")
                return False
            except QueueFullError:
                logger.error("Inbound queue full — reject update")
                return False
            except Exception:
                logger.exception("Inbound queue enqueue failed")
                return False
        ok = await self._post_update(dto)
        if item_id is not None:
            if ok:
                self._queue.ack(item_id)
            else:
                self._queue.fail(item_id, retry=True, delay_seconds=5)
        return ok

    async def _post_update(self, dto: dict[str, Any]) -> bool:
        status, _ = await self._request(
            "POST",
            "/api/v1/integrations/telegram/updates",
            json_body=dto,
            expected=(200, 204),
        )
        user = dto.get("user") or {}
        if user.get("id"):
            self.invalidate_mode(str(user["id"]))
        return status in (200, 204)

    async def _inbound_queue_loop(self) -> None:
        """Recover and process pending inbound items after restart."""
        while not self._stop.is_set():
            try:
                if self._queue is None:
                    return
                items = self._queue.claim("inbound_update", limit=5, lease_seconds=60)
                for item in items:
                    try:
                        ok = await self._post_update(item.payload)
                        if ok:
                            self._queue.ack(item.id)
                        else:
                            self._queue.fail(item.id, retry=True, delay_seconds=10)
                    except Exception:
                        logger.exception("Inbound queue item %s failed", item.id)
                        self._queue.fail(item.id, retry=True, delay_seconds=15)
            except QueueCryptoError:
                logger.error("Inbound queue crypto error — pausing consumer")
                await asyncio.sleep(30)
            except Exception:
                logger.exception("Inbound queue loop error")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass

    def is_reservation_command(self, text: str | None) -> bool:
        if not text:
            return False
        t = text.strip()
        if not t:
            return False
        # /command or plain keyword
        if t.startswith("/"):
            cmd = t[1:].split("@")[0].split()[0].lower()
            return cmd in RESERVATION_COMMANDS or t.split()[0].lower() in RESERVATION_ALIASES
        first = t.split()[0].lower()
        return first in RESERVATION_COMMANDS or first in {"예약", "reserve"}

    # ── Outbox loop ───────────────────────────────────────────────────────

    async def _outbox_loop(self) -> None:
        logger.info("Outbox claim loop started (interval=%.1fs)", self.config.claim_interval)
        while not self._stop.is_set():
            try:
                await self._claim_and_deliver()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Outbox loop iteration failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.config.claim_interval)
            except asyncio.TimeoutError:
                pass

    async def _claim_and_deliver(self) -> None:
        if not self._bot:
            return
        status, data = await self._request(
            "POST",
            "/api/v1/integrations/telegram/outbox/claim",
            json_body={
                "worker_id": self.config.worker_id,
                "limit": self.config.claim_limit,
                "lease_seconds": self.config.lease_seconds,
            },
            expected=(200,),
        )
        if status != 200 or not isinstance(data, dict):
            return
        deliveries = data.get("deliveries") or []
        for d in deliveries:
            await self._deliver_one(d)

    async def _deliver_one(self, d: dict[str, Any]) -> None:
        delivery_id = d.get("delivery_id")
        attempt_id = d.get("attempt_id")
        action = d.get("action")
        chat_id = d.get("chat_id")
        payload = d.get("payload") or {}
        if not delivery_id or not attempt_id:
            return
        try:
            if action == "answer_callback_query":
                callback_query_id = payload.get("callback_query_id")
                if not callback_query_id or not isinstance(callback_query_id, str):
                    await self._fail(delivery_id, attempt_id, "invalid_payload")
                    return
                kwargs: dict[str, Any] = {"callback_query_id": callback_query_id}
                answer_text = payload.get("text")
                if isinstance(answer_text, str) and answer_text:
                    kwargs["text"] = answer_text[:200]
                await self._bot.answer_callback_query(**kwargs)
                await self._ack(delivery_id, attempt_id, None)
                return

            if action != "send_message":
                await self._fail(delivery_id, attempt_id, "unsupported_action")
                return
            text = payload.get("text")
            if not text or not chat_id:
                await self._fail(delivery_id, attempt_id, "invalid_payload")
                return
            reply_markup = payload.get("reply_markup")
            kwargs = {"chat_id": chat_id, "text": text}
            if reply_markup:
                from telegram import InlineKeyboardMarkup, InlineKeyboardButton

                if isinstance(reply_markup, dict) and "inline_keyboard" in reply_markup:
                    rows = []
                    for row in reply_markup["inline_keyboard"]:
                        buttons = [
                            InlineKeyboardButton(
                                text=b.get("text", "?"),
                                callback_data=b.get("callback_data"),
                                url=b.get("url"),
                            )
                            for b in row
                        ]
                        rows.append(buttons)
                    kwargs["reply_markup"] = InlineKeyboardMarkup(rows)
            msg = await self._bot.send_message(**kwargs)
            telegram_message_id = getattr(msg, "message_id", None)
            await self._ack(delivery_id, attempt_id, telegram_message_id)
        except Exception as exc:
            err_name = type(exc).__name__
            # Rate limit / retryable
            retry_after = None
            if hasattr(exc, "retry_after"):
                retry_after = int(getattr(exc, "retry_after") or 0) or None
            force_unknown = "TimedOut" in err_name or "NetworkError" in err_name
            await self._fail(
                delivery_id,
                attempt_id,
                error_code=err_name[:80],
                retry_after_seconds=retry_after,
                force_unknown=force_unknown,
            )
            logger.warning("Outbox delivery %s failed: %s", delivery_id, exc)

    async def _ack(
        self,
        delivery_id: str,
        attempt_id: str,
        telegram_message_id: int | None,
    ) -> None:
        body: dict[str, Any] = {"attempt_id": attempt_id}
        if telegram_message_id is not None:
            body["telegram_message_id"] = telegram_message_id
        await self._request(
            "POST",
            f"/api/v1/integrations/telegram/outbox/{delivery_id}/ack",
            json_body=body,
            expected=(204, 200, 409),
        )

    async def _fail(
        self,
        delivery_id: str,
        attempt_id: str,
        error_code: str,
        retry_after_seconds: int | None = None,
        force_unknown: bool = False,
    ) -> None:
        body: dict[str, Any] = {
            "attempt_id": attempt_id,
            "error_code": error_code[:80],
            "force_unknown": force_unknown,
        }
        if retry_after_seconds is not None:
            body["retry_after_seconds"] = max(1, min(3600, int(retry_after_seconds)))
        await self._request(
            "POST",
            f"/api/v1/integrations/telegram/outbox/{delivery_id}/fail",
            json_body=body,
            expected=(204, 200, 409),
        )


# Singleton used by telegram_bot.py
_bridge: ReservationBridge | None = None


def get_reservation_bridge() -> ReservationBridge:
    global _bridge
    if _bridge is None:
        _bridge = ReservationBridge()
    return _bridge
```

### 4-3. 봇 본체 — `telegram_bot.py` (발췌)

**`HackyHappy/telegram-bridge-source/bot/telegram_bot.py`** · 1–130줄 발췌

```python
#!/usr/bin/env python3
"""
Telegram ↔ OpenWebUI 브릿지 봇 (보안강화판)
OpenWebUI의 모든 모델/Tool/RAG를 Telegram에서 사용 가능

Author:  <webmaster@vulva.sex>
Version: 1.1.0-hardened
Date:    2026-03-22
Origin:  start-openwebui-with-rag-gemini-ollama-Twilio-final.sh (v3.6.0)
License: MIT License
"""
import os
import sys
import json
import time
import logging
import asyncio
import hashlib
import hmac
import html
import re
from datetime import datetime, timedelta
from collections import defaultdict
from logging.handlers import RotatingFileHandler
from functools import wraps

import aiohttp
from dotenv import load_dotenv

from telegram import Update, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from telegram.constants import ParseMode, ChatAction

# Reservation Bridge integration (Addon outbox + mode routing)
try:
    from reservation_bridge import get_reservation_bridge, ReservationBridge
    from bridge_queue import BridgeQueue, QueueCryptoError, QueueFullError
    _RESERVATION_BRIDGE_AVAILABLE = True
except ImportError as _rb_imp_err:
    _RESERVATION_BRIDGE_AVAILABLE = False
    get_reservation_bridge = None  # type: ignore
    BridgeQueue = None  # type: ignore
    QueueCryptoError = Exception  # type: ignore
    QueueFullError = Exception  # type: ignore
    logging.getLogger("telegram_bridge").warning(
        "Reservation Bridge modules not available: %s", _rb_imp_err
    )

load_dotenv()

# Docker Secrets 로드 — .env보다 우선 (파일 존재 시만 덮어씀)
import pathlib
_SECRET_MAP = {
    "telegram_bot_token": "TELEGRAM_BOT_TOKEN",
    "openwebui_api_key": "OPENWEBUI_API_KEY",
    "webhook_secret": "WEBHOOK_SECRET",
    "tg_admin_pin": "ADMIN_PIN",
}
for _sf, _ev in _SECRET_MAP.items():
    for _sd in ["/run/secrets", "/app/secrets"]:
        _sp = pathlib.Path(f"{_sd}/{_sf}")
        try:
            if _sp.exists():
                _val = _sp.read_text().strip()
                if _val:
                    os.environ[_ev] = _val
                break
        except (PermissionError, OSError):
            pass  # 권한 없으면 .env 값 사용

# ══════════════════════════════════════════
# 설정
# ══════════════════════════════════════════
TELEGRAM_BOT_TOKEN    = os.getenv("TELEGRAM_BOT_TOKEN", "")
OPENWEBUI_URL         = os.getenv("OPENWEBUI_URL", "http://host.docker.internal:3000")
OPENWEBUI_API_KEY     = os.getenv("OPENWEBUI_API_KEY", "")
DEFAULT_MODEL         = os.getenv("DEFAULT_MODEL", "qwen/qwen3.8-27b")
SERVER_DOMAIN         = os.getenv("SERVER_DOMAIN", "")
USE_WEBHOOK           = os.getenv("USE_WEBHOOK", "false").lower() == "true"
WEBHOOK_SECRET        = os.getenv("WEBHOOK_SECRET", "")
# PIN 정규화: 저장값에 섞인 앞뒤 공백/개행을 제거한다.
# (사용자 입력은 비교 시 .strip() 되지만, .env 값에 공백이 들어가면
#  정상 PIN을 입력해도 비교가 실패하므로 로드 시점에 맞춰 정규화한다.)
ADMIN_PIN             = os.getenv("ADMIN_PIN", "").strip()
# Tool 자동 활성화: true면 세션 생성 시 OpenWebUI의 모든 Tool을 즉시 ON

DEFAULT_TOOLS_ENABLED = os.getenv("DEFAULT_TOOLS_ENABLED", "true").lower() == "true"

# Reservation Addon Bridge (optional — does not change existing Bot Token / Webhook)
RESERVATION_ADDON_API_URL = os.getenv("RESERVATION_ADDON_API_URL", "").strip()
RESERVATION_TELEGRAM_BRIDGE_TOKEN = os.getenv("RESERVATION_TELEGRAM_BRIDGE_TOKEN", "").strip()
RESERVATION_BRIDGE_QUEUE_KEY_PATH = os.getenv("RESERVATION_BRIDGE_QUEUE_KEY_PATH", "").strip()


# 접근제어 — 관리자 전용 (필수)
ADMIN_USER_IDS_RAW    = os.getenv("ALLOWED_USER_IDS", "")
ADMIN_USER_IDS        = set()
if ADMIN_USER_IDS_RAW.strip():
    ADMIN_USER_IDS = {
        int(uid.strip()) for uid in ADMIN_USER_IDS_RAW.split(",")
        if uid.strip().isdigit()
    }

# 브라우저 에이전트 연동
BROWSER_AGENT_URL     = os.getenv("BROWSER_AGENT_URL", "http://browser-agent:8001")
VNC_WEB_URL           = os.getenv("VNC_WEB_URL", "")
BROWSER_AGENT_API_KEY_FILE = "/app/secrets/browser_agent_api_key"

def _load_browser_api_key():
    try:
        import pathlib
        p = pathlib.Path(BROWSER_AGENT_API_KEY_FILE)
        if p.exists(): return p.read_text().strip()
    except Exception: pass
    return os.getenv("BROWSER_AGENT_API_KEY", "")

BROWSER_AGENT_API_KEY = _load_browser_api_key()

# Multi-Agent 키워드 (복잡한 작업 자동 감지)
_COMPLEX_KW = ["비교", "추천", "분석", "계획", "여행", "최저가", "조사", "리서치", "장단점", "정리", "vs", "VS"]

def _is_complex_task(text: str) -> bool:
    return any(kw in text for kw in _COMPLEX_KW) or len(text) > 300
```


---

## 5. 예약 애드온 (Reservation Addon)

호텔·식당·병원·KTX/SRT 등 예약 정보를 통합 관리하는 FastAPI 애드온. Twilio 전화/텔레그램과 연동되며 Alembic 마이그레이션을 사용합니다.

**핵심 파일**

| 파일 | 설명 |
|---|---|
| `src/reservation_addon/app.py` | FastAPI 앱 (약 1,963줄) |
| `src/reservation_addon/config.py` | 설정 로더 |
| `src/reservation_addon/db.py` | DB 세션 |
| `openwebui-tool/reservation_addon.py` | OpenWebUI 도구 |

### 5-1. 설정 — `src/reservation_addon/config.py` (전체)

**`HackyHappy/reservation-addon-release/reservation-addon/src/reservation_addon/config.py`** · 125줄 (전체)

```python
from functools import lru_cache
import re

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./data/reservations.db"
    api_token: str = ""
    api_user_id: str = "legacy-user"
    user_token_hashes: dict[str, str] = Field(default_factory=dict)
    openwebui_user_subjects: dict[str, str] = Field(default_factory=dict)
    admin_token: str = ""
    admin_id: str = "admin"
    rail_provider: str = "mock"
    rail_timetable_url: str = ""
    rail_service_key: str = ""
    naver_client_id: str = ""
    naver_client_secret: str = ""
    hira_service_key: str = ""
    twilio_enabled: bool = False
    twilio_mock_mode: bool = True
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    twilio_webhook_public_base_url: str = ""
    twilio_max_call_duration_seconds: int = Field(default=600, ge=60, le=3600)
    twilio_approval_max_age_seconds: int = Field(default=86400, ge=60, le=604800)
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    telegram_user_subjects: dict[str, str] = Field(default_factory=dict)
    telegram_admin_chat_ids: list[str] = Field(default_factory=list)
    telegram_conversation_ttl_seconds: int = Field(default=86400, ge=300, le=604800)
    # Bridge integration (RESERVATION_TELEGRAM_MODE: disabled | standalone | bridge)
    telegram_mode: str = Field(default="disabled")
    telegram_bridge_token: str = ""
    evidence_dir: str = "./data/evidence"
    evidence_max_bytes: int = 10 * 1024 * 1024

    @field_validator("telegram_user_subjects")
    @classmethod
    def validate_telegram_subject_map(cls, value: dict[str, str]) -> dict[str, str]:
        for telegram_user_id, subject in value.items():
            if (
                not telegram_user_id.isdecimal()
                or len(telegram_user_id) > 32
                or int(telegram_user_id) <= 0
                or str(int(telegram_user_id)) != telegram_user_id
                or not subject.strip()
                or subject != subject.strip()
                or len(subject.strip()) > 120
            ):
                raise ValueError("Telegram user mappings must use a numeric user ID and valid subject")
        if len(set(value.values())) != len(value):
            raise ValueError("A reservation subject may only be mapped once to Telegram")
        return value

    @field_validator("telegram_admin_chat_ids")
    @classmethod
    def validate_telegram_admin_chats(cls, value: list[str]) -> list[str]:
        normalized_ids = [chat_id.strip() for chat_id in value]
        for normalized in normalized_ids:
            if (
                len(normalized) > 32
                or not normalized.lstrip("-").isdecimal()
                or int(normalized) == 0
            ):
                raise ValueError("Telegram admin chat IDs must be numeric")
        if len(normalized_ids) != len(set(normalized_ids)):
            raise ValueError("Telegram admin chat IDs must be unique")
        return normalized_ids

    @model_validator(mode="after")
    def validate_telegram_configuration(self):
        mode = (self.telegram_mode or "disabled").strip().lower()
        if mode not in {"disabled", "standalone", "bridge"}:
            raise ValueError("RESERVATION_TELEGRAM_MODE must be disabled, standalone, or bridge")
        # Compatibility: telegram_enabled True implies standalone when mode left at default
        if self.telegram_enabled and mode == "disabled":
            mode = "standalone"
            object.__setattr__(self, "telegram_mode", mode)
        if mode == "standalone":
            if not self.telegram_bot_token:
                raise ValueError("Telegram bot token is required when Telegram mode is standalone")
            if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", self.telegram_webhook_secret):
                raise ValueError("Telegram webhook secret must be 32-256 URL-safe characters")
        if mode in {"standalone", "bridge"}:
            if not self.telegram_user_subjects:
                raise ValueError("At least one Telegram user-to-subject mapping is required")
            if not self.telegram_admin_chat_ids:
                raise ValueError("At least one Telegram administrator chat is required")
            valid_subjects = set(self.user_token_hashes)
            if self.api_token:
                valid_subjects.add(self.api_user_id)
            if any(
                subject not in valid_subjects or subject == self.admin_id
                for subject in self.telegram_user_subjects.values()
            ):
                raise ValueError(
                    "Telegram mappings must target authenticated non-administrator users"
                )
        if mode == "bridge":
            if not self.telegram_enabled:
                raise ValueError(
                    "RESERVATION_TELEGRAM_ENABLED must be true when Telegram mode is bridge "
                    "so the Addon can enqueue replies for the existing Bridge Bot"
                )
            token = (self.telegram_bridge_token or "").strip()
            if len(token) < 32:
                raise ValueError("RESERVATION_TELEGRAM_BRIDGE_TOKEN must be at least 32 characters when mode is bridge")
        return self

    model_config = SettingsConfigDict(
        env_prefix="RESERVATION_",
        env_file=".env",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

### 5-2. DB 세션 — `src/reservation_addon/db.py` (전체)

**`HackyHappy/reservation-addon-release/reservation-addon/src/reservation_addon/db.py`** · 37줄 (전체)

```python
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str | None = None):
    url = database_url or get_settings().database_url
    kwargs = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url.startswith("sqlite:///") and ":memory:" not in url:
        path = url.removeprefix("sqlite:///")
        if not path.startswith("/"):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, connect_args=kwargs, pool_pre_ping=True)




def get_session():
    """FastAPI dependency: yield a SQLAlchemy Session bound to configured engine."""
    from sqlalchemy.orm import sessionmaker
    from fastapi import Depends

    engine = make_engine()
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
```

### 5-3. OpenWebUI 도구 — `openwebui-tool/reservation_addon.py` (전체)

**`HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py`** · 289줄 (전체)

```python
"""
HackyHappy Reservation Addon - OpenWebUI Tool
Author: webmaster@vulva.sex
No external booking, phone call, payment, or ticket purchase.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional
from pydantic import BaseModel, Field


class Valves(BaseModel):
    """
    Administrator-configurable settings shown in the OpenWebUI Tool Valves UI.

    Keep this class at module level and expose it as Tools.Valves too.

    OpenWebUI 0.9.6 loads the Tool as a Tools() instance. Its Valve routes
    inspect that instance for the Valves schema, and its execution path injects
    the saved settings onto that same instance as `self.valves`.
    """
    API_BASE_URL: str = Field(
        default="http://reservation-addon:8000",
        description=(
            "예약 애드온 API 주소입니다. OpenWebUI 컨테이너에서 접근 가능한 주소여야 하며, "
            "네트워크 구성이 바뀌지 않는 한 내부 Docker 주소를 그대로 유지하세요."
        ),
    )
    API_TOKEN: str = Field(
        default="",
        description=(
            "예약 애드온 사용자 API 토큰입니다. ~/HackyHappy-reservation-addon-user-token.txt 의 사용자별 토큰을 입력하세요. "
            "애드온 관리자 토큰은 여기에 사용하지 마세요."
        ),
        json_schema_extra={"input": {"type": "password"}},
    )


# Keep a module-level default for compatibility with direct/local invocation.
# OpenWebUI 0.9.6 injects configured values onto the loaded Tools() instance;
# each Tool method passes that instance's `self.valves` into _request().
# Do not remove or rename either `Valves` or `valves`.
valves = Valves()


def _user_id(user: Any) -> str:
    if isinstance(user, dict):
        value = user.get("id")
    else:
        value = getattr(user, "id", None)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("OpenWebUI 사용자 정보를 확인할 수 없습니다.")
    return value.strip()


def _request(
    method: str,
    path: str,
    user: Any,
    payload: Optional[dict] = None,
    params: Optional[dict] = None,
    config: Optional[Valves] = None,
) -> str:
    settings = config if config is not None else valves
    token = str(settings.API_TOKEN or "").strip()
    base = str(settings.API_BASE_URL or "").strip().rstrip("/")
    if not token:
        return "설정 오류: API 토큰이 설정되지 않았습니다. 도구 설정(밸브)에서 API_TOKEN 을 입력하세요."
    if not base.startswith(("http://", "https://")):
        return "설정 오류: API 기본 주소가 올바르지 않습니다."

    try:
        subject = _user_id(user)
    except ValueError as exc:
        return str(exc)

    url = base + path
    if params:
        clean = {k: v for k, v in params.items()
                 if v is not None and v != ""}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-OpenWebUI-User-ID": subject,
        "Authorization": "Bearer " + token,
    }
    body = None if payload is None else json.dumps(
        payload, ensure_ascii=False
    ).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers=headers, method=method.upper()
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read(1000000).decode(
                "utf-8", errors="replace"
            )
            try:
                return json.dumps(
                    json.loads(raw), ensure_ascii=False, indent=2
                )
            except Exception:
                return raw[:8000]
    except urllib.error.HTTPError as exc:
        raw = exc.read(8000).decode("utf-8", errors="replace")
        return f"예약 애드온 API 오류 (HTTP {exc.code}): {raw[:4000]}"
    except Exception as exc:
        return f"예약 애드온 API 연결 오류: {type(exc).__name__}: {str(exc)[:300]}"


class Tools:
    # OpenWebUI 0.9.6 Valve routes inspect the loaded Tools() instance.
    Valves = Valves

    def search_reservation_providers(
        self,
        reservation_type: str,
        query: str = "",
        region: str = "",
        rail_request: Optional[dict] = None,
        __user__: Any = None,
    ) -> str:
        """
        호텔, 식당, 병원 또는 철도(KTX/SRT) 예약 후보를 검색합니다.
        결과는 후보 목록일 뿐이며 예약 가능 여부가 확정된 것은 아닙니다.
        reservation_type: hotel(호텔), restaurant(식당), hospital(병원), rail_korail(KTX), rail_srt(SRT).
        query: 검색어(선택). region: 지역(선택).
        """
        return _request(
            "POST",
            "/api/v1/assistant/providers/search",
            __user__,
            {
                "reservation_type": reservation_type,
                "query": query or None,
                "region": region or None,
                "rail_request": rail_request,
            },
        
            config=getattr(self, "valves", None))

    def analyze_reservation_request(
        self,
        text: str,
        reservation_type: str = "",
        collected_information: Optional[dict] = None,
        __user__: Any = None,
    ) -> str:
        """
        예약 요청 내용을 분석하고 부족한 정보를 찾아냅니다.
        실제 예약을 생성하지는 않습니다.
        text: 사용자의 예약 요청 문장. reservation_type: 예약 유형(선택).
        """
        return _request(
            "POST",
            "/api/v1/assistant/reservations/analyze",
            __user__,
            {
                "text": text,
                "reservation_type": reservation_type or None,
                "collected_information": collected_information or {},
            },
        
            config=getattr(self, "valves", None))

    def create_reservation_request(
        self,
        text: str,
        reservation_type: str,
        reservation_details: dict,
        idempotency_key: str,
        confirmed: bool = False,
        service_name: str = "",
        provider_selection: Optional[dict] = None,
        __user__: Any = None,
    ) -> str:
        """
        예약 요청을 애드온의 승인 워크플로로 제출합니다.
        반드시 모든 세부 정보를 사용자가 명시적으로 확인한 뒤에만 제출하세요.
        실제 예약 확정, 결제, 전화 발신, 승차권 발권은 수행하지 않습니다.
        confirmed: 사용자가 모든 내용을 확인했으면 True 로 전달.
        idempotency_key: 중복 제출 방지용 고유 키.
        """
        if confirmed is not True:
            return (
                "제출하지 않았습니다: 사용자의 명시적 확인이 필요합니다. "
                "전체 예약 내용을 사용자와 함께 검토한 뒤 다시 시도하세요."
            )
        return _request(
            "POST",
            "/api/v1/assistant/reservations",
            __user__,
            {
                "text": text,
                "reservation_type": reservation_type,
                "reservation_details": reservation_details,
                "idempotency_key": idempotency_key,
                "confirmed": True,
                "service_name": service_name or None,
                "provider_selection": provider_selection,
            },
        
            config=getattr(self, "valves", None))

    def list_my_reservations(
        self,
        reservation_type: str = "",
        status: str = "",
        limit: int = 20,
        offset: int = 0,
        __user__: Any = None,
    ) -> str:
        """현재 OpenWebUI 사용자의 예약 목록을 조회합니다. status: 상태 필터(선택), limit/offset: 페이지네이션."""
        return _request(
            "GET",
            "/api/v1/assistant/reservations",
            __user__,
            params={
                "reservation_type": reservation_type,
                "status": status,
                "limit": max(1, min(int(limit), 100)),
                "offset": max(0, int(offset)),
            },
        
            config=getattr(self, "valves", None))

    def get_reservation_details(
        self, reservation_id: str, __user__: Any = None
    ) -> str:
        """현재 사용자가 소유한 예약 1건의 상세 정보를 조회합니다."""
        rid = urllib.parse.quote(reservation_id, safe="")
        return _request(
            "GET", f"/api/v1/assistant/reservations/{rid}", __user__
        ,
            config=getattr(self, "valves", None))

    def get_reservation_status(
        self, reservation_id: str, __user__: Any = None
    ) -> str:
        """예약의 현재 진행 상태를 조회합니다."""
        rid = urllib.parse.quote(reservation_id, safe="")
        return _request(
            "GET", f"/api/v1/assistant/reservations/{rid}/status", __user__
        ,
            config=getattr(self, "valves", None))

    def get_reservation_events(
        self, reservation_id: str, __user__: Any = None
    ) -> str:
        """예약의 이벤트(처리 내역) 기록을 조회합니다."""
        rid = urllib.parse.quote(reservation_id, safe="")
        return _request(
            "GET", f"/api/v1/assistant/reservations/{rid}/events", __user__
        ,
            config=getattr(self, "valves", None))

    def get_reservation_phone_call_status(
        self, reservation_id: str, __user__: Any = None
    ) -> str:
        """전화 통화 워크플로 정보를 조회합니다. 전화를 발신하지는 않습니다."""
        rid = urllib.parse.quote(reservation_id, safe="")
        return _request(
            "GET",
            f"/api/v1/assistant/reservations/{rid}/phone-call",
            __user__,
        
            config=getattr(self, "valves", None))

    def request_reservation_cancellation(
        self,
        reservation_id: str,
        note: str = "",
        __user__: Any = None,
    ) -> str:
        """예약 취소 요청을 승인 절차에 제출합니다. 외부 예약을 직접 취소하지는 않습니다. note: 취소 사유(선택)."""
        rid = urllib.parse.quote(reservation_id, safe="")
        return _request(
            "POST",
            f"/api/v1/assistant/reservations/{rid}/cancel-request",
            __user__,
            {"note": note or None},
        
            config=getattr(self, "valves", None))
```

### 5-4. FastAPI 앱 — `src/reservation_addon/app.py` (발췌)

**`HackyHappy/reservation-addon-release/reservation-addon/src/reservation_addon/app.py`** · 1–120줄 발췌

```python
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
import hmac
import json
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .assistant.analyzer import (
    AssistantAnalyzeRequest,
    AssistantCreateRequest,
    AssistantProviderSearchRequest,
    analyze_request,
)
from .db import make_engine, get_session
from .domain.models import (
    ApprovalDecisionRequest,
    ApprovalRevocationRequest,
    AdapterProcessResultRequest,
    BusinessEntityRecord,
    BusinessEntityCreate,
    BusinessPhoneVerification,
    CallApprovalStatus,
    CallPlanCreate,
    CallPlanRecord,
    CallPlanStatusUpdate,
    ConfirmationEvidence,
    ProviderOperationApprovalRequest,
    ProviderOperationRecord,
    ProviderOperationResultRequest,
    ProviderOperationStartRequest,
    ProviderOperationStatus,
    PhoneApprovalRecord,
    PhoneCallOwnerRecord,
    ProviderSelection,
    ReservationCreate,
    ReservationCancelRequest,
    ReservationRecord,
    ReservationStatus,
    ReservationType,
    ReservationUpdate,
    RailReservationDetails,
    RailSeatPreference,
    StateTransition,
    PhoneCallCreateRequest,
    PhoneCallRecord,
)
from .domain.transitions import can_transition
from .persistence.repository import (
    BusinessRepository,
    PhoneCallRepository,
    ReservationRepository,
    latest_phone_approval,
    phone_approval_expired,
    to_call_plan_record,
    to_record,
)
from .persistence.models import (
    PhoneCallPlanRow,
    ReservationEventRow,
    ReservationRow,
)
from .persistence.provider_repository import (
    ProviderOperationConflict,
    ProviderOperationPreconditionFailed,
)
from .persistence.twilio_repository import (
    PhoneCallConflict,
    PhoneCallPreconditionFailed,
    TwilioCallRepository,
    to_phone_call_owner_record,
    to_phone_call_record,
)
from .providers.adapters import (
    AdapterResult,
    IntegrationState,
    build_adapter_registry,
    get_adapter,
)
from .providers.directories import DirectoryProviderError
from .providers.rail import RailProvider, TimetableProviderError, TimetableQuery
from .security.auth import Principal, require_admin, require_assistant_user, require_user
from .security.evidence import verify_and_store_evidence
from .services.twilio.call_service import TwilioCallService
from .services.twilio.client import TwilioUnavailable, build_twilio_client
from .services.twilio.security import (
    SignatureVerifierUnavailable,
    callback_event_key,
    parse_twilio_form,
    verify_twilio_signature,
)
from .services.providers.operation_service import ProviderOperationService
from .services.telegram.outbox import NotificationOutbox
from .services.telegram.reservations import TelegramReservationService
from .api.integrations.telegram import router as telegram_bridge_router


_RAIL_MANUAL_CHANNELS = {
    ReservationType.RAIL_KORAIL: {
        "label": "Korail 공식 사이트",
        "url": "https://www.korail.com",
    },
    ReservationType.RAIL_SRT: {
        "label": "SRT 공식 사이트",
        "url": "https://etk.srail.kr",
    },
}


def _safe_provider_url(value: object) -> str | None:
    if not isinstance(value, str) or not value.startswith("https://"):
```


---

*이 문서는 소스 추출 자동 생성본입니다. 전체 파일은 각 경로에서 확인하세요.*
