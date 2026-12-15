#!/usr/bin/env bash
# HackyHappy Browser Agent v1.0 — first install + upgrade installer
# Creator: webmaster@vulva.sex
set -Eeuo pipefail
IFS=$'\n\t'
VERSION="1.0"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OWUI_DIR="${OWUI_DIR:-$HOME/HackyHappy-OpenWebUI}"
AGENT_DIR="$OWUI_DIR/browser-agent"
OVERLAY="$OWUI_DIR/docker-compose.browser-agent.yml"
ENV_FILE="$OWUI_DIR/.env"
MODE="install"
INSTALL_SERVICE_STARTED=false
[[ "${1:-}" == "--dry-run" ]] && MODE="dry-run"
[[ "${1:-}" == "--help" ]] && { echo "Usage: bash install-browser-agent-v${VERSION}.sh [--dry-run]"; exit 0; }

say(){ printf '[%s] %s\n' "$1" "$2"; }
die(){ say ERROR "$1" >&2; exit 1; }

# 본체 설치기와 동일한 비밀값 입력 방식: 입력을 숨기고(read -s) 확인 때 ****로 마스킹하며,
# 's' 를 입력하면 실제값을 잠깐 보여준다. 값은 stdout 으로만 반환하고 안내는 stderr(>&2)로 출력한다.
read_secret(){
  local prompt="$1" value="" confirm masked
  while true; do
    if ! read -r -s -p "$prompt" value; then printf '\n' >&2; return 1; fi
    printf '\n' >&2
    if [[ -z "$value" ]]; then printf '%s' ""; return 0; fi
    masked="$(printf '%s' "$value" | sed 's/./*/g')"
    read -r -p "   입력값: ${masked} (${#value}자) — 맞습니까? (Y/n, s=실제값 보기): " confirm >&2 || true
    case "$confirm" in
      [Ss]) read -r -p "   실제값: ${value} — 맞습니까? (Y/n): " confirm >&2 || true
            [[ "$confirm" =~ ^[Nn]$ ]] && continue ; break ;;
      [Nn]) continue ;;
      *) break ;;
    esac
  done
  printf '%s' "$value"
}

for f in Dockerfile .dockerignore entrypoint.sh agent_server.py openwebui_tool.py; do
  [[ -f "$SCRIPT_DIR/browser-agent/$f" ]] || die "패키지 파일 누락: browser-agent/$f"
done
[[ -d "$SCRIPT_DIR/browser-agent/multi_agent" ]] || die "multi_agent 소스 누락"
[[ -d "$OWUI_DIR" ]] || die "HackyHappy 본체 설치 디렉터리가 없습니다: $OWUI_DIR"
[[ -f "$OWUI_DIR/docker-compose.yml" ]] || die "본체 docker-compose.yml이 없습니다. HackyHappy 본체 설치를 먼저 완료하세요."
[[ -f "$ENV_FILE" ]] || die ".env가 없습니다: $ENV_FILE"
command -v docker >/dev/null 2>&1 || die "Docker 명령을 찾을 수 없습니다."
command -v python3 >/dev/null 2>&1 || die "python3가 필요합니다."
docker compose version >/dev/null 2>&1 || die "Docker Compose 플러그인이 필요합니다."

# Compose chain is read from the base install's .env and retained without dropping layers.
COMPOSE_CHAIN="$(python3 - "$ENV_FILE" "$OWUI_DIR" <<'PY'
from pathlib import Path
import sys
p, base = Path(sys.argv[1]), Path(sys.argv[2])
text = p.read_text(encoding='utf-8')
vals = [x.split('=',1)[1].strip().strip("\"'") for x in text.splitlines() if x.strip().startswith('COMPOSE_FILE=')]
if vals:
    parts=[]
    for val in vals:
        for item in val.split(':'):
            item=item.strip()
            if item and item not in parts: parts.append(item)
else:
    parts=[x for x in ['docker-compose.yml','docker-compose.override.yml','docker-compose.parallel.yml','docker-compose.embedding.yml','docker-compose.embedding-startup.yml','docker-compose.embedding-v2.yml','docker-compose.embedding-v3.yml','docker-compose.security.yml','docker-compose.lockfix.yml'] if (base/x).is_file()]
for item in parts:
    q=Path(item)
    if not q.is_absolute(): q=base/q
    if not q.is_file():
        raise SystemExit(f'COMPOSE_FILE에 지정된 파일이 없습니다: {item}')
print(':'.join(parts))
PY
)" || die "기존 COMPOSE_FILE 구성을 읽지 못했습니다. .env를 확인하세요."
export COMPOSE_FILE="$COMPOSE_CHAIN"
cd "$OWUI_DIR"
docker compose config -q || die "기존 HackyHappy Compose 구성이 유효하지 않습니다. 변경하지 않고 중단합니다."
SERVICES="$(docker compose config --services)"
printf '%s\n' "$SERVICES" | grep -qx 'open-webui' || die "Compose에 open-webui 서비스가 없습니다. HackyHappy 본체 설치 상태를 확인하세요."

# Naver Search API credentials are OPTIONAL. Existing values are preserved; if missing they are
# requested once (press Enter to skip) and, when provided, verified against the Search API endpoint.
# Skipping never aborts the install — the Browser Agent starts fine and simply returns
# "NAVER keys not configured" for Naver search until keys are added to .env. Set HH_SKIP_NAVER=1
# to skip non-interactively.
if [[ "$MODE" != "dry-run" ]]; then
  read_env_value() {
    python3 - "$ENV_FILE" "$1" <<'PYENV'
from pathlib import Path
import sys
path, key = Path(sys.argv[1]), sys.argv[2]
value = ""
for line in path.read_text(encoding="utf-8").splitlines():
    if line.startswith(key + "="):
        value = line.split("=", 1)[1].strip().strip('\"').strip("'")
print(value)
PYENV
  }
  NAVER_CLIENT_ID="$(read_env_value NAVER_CLIENT_ID)"
  NAVER_CLIENT_SECRET="$(read_env_value NAVER_CLIENT_SECRET)"
  NAVER_READY=false
  if [[ "${HH_SKIP_NAVER:-0}" == "1" ]]; then
    say INFO "HH_SKIP_NAVER=1 — 네이버 Search API 설정을 건너뜁니다(브라우저 에이전트는 설치되며, 네이버 검색은 키 입력 후 사용 가능)."
  else
    # 키가 없으면 1회만 입력받되, 비워 두면(Enter) 건너뛴다. 설치를 중단하지 않는다.
    if [[ -z "$NAVER_CLIENT_ID" || -z "$NAVER_CLIENT_SECRET" ]]; then
      say INFO "네이버 Search API 키는 선택입니다. 없으면 Enter로 건너뛰세요(나중에 .env의 NAVER_CLIENT_ID/NAVER_CLIENT_SECRET에 추가 가능)."
      say INFO "발급: NAVER API HUB에서 Search(webkr) 권한이 있는 Client ID/Secret."
      [[ -n "$NAVER_CLIENT_ID" ]]     || NAVER_CLIENT_ID="$(read_secret "NAVER Client ID (없으면 Enter=건너뜀): ")" || NAVER_CLIENT_ID=""
      [[ -n "$NAVER_CLIENT_SECRET" ]] || NAVER_CLIENT_SECRET="$(read_secret "NAVER Client Secret (없으면 Enter=건너뜀): ")" || NAVER_CLIENT_SECRET=""
    fi
    if [[ -z "$NAVER_CLIENT_ID" || -z "$NAVER_CLIENT_SECRET" ]]; then
      say WARN "네이버 Search API 키가 없어 '네이버 검색 없이' 설치를 계속합니다(나중에 .env에 추가 가능)."
    else
      while true; do
        say INFO "네이버 Search API 인증/권한을 확인합니다(키 값은 출력하지 않습니다)."
        HTTP_CODE="$(curl -sS --get --connect-timeout 5 --max-time 15 \
          -o /dev/null -w '%{http_code}' \
          -H "X-NCP-APIGW-API-KEY-ID: ${NAVER_CLIENT_ID}" \
          -H "X-NCP-APIGW-API-KEY: ${NAVER_CLIENT_SECRET}" \
          --data-urlencode 'query=네이버' --data-urlencode 'display=1' \
          --data-urlencode 'format=json' \
          'https://naverapihub.apigw.ntruss.com/search/v1/webkr' 2>/dev/null || true)"
        if [[ "$HTTP_CODE" == "200" ]]; then
          say OK "네이버 Search API 인증 및 검색 권한 확인 완료"
          NAVER_READY=true
          break
        fi
        say WARN "네이버 Search API 확인 실패(HTTP ${HTTP_CODE:-000}). Client ID/Secret 및 Search API 권한을 확인하세요."
        read -r -p "다시 입력(Y) / 네이버 없이 계속(N)? [N]: " RETRY || true
        if [[ "$RETRY" =~ ^[Yy]$ ]]; then
          NAVER_CLIENT_ID="$(read_secret "NAVER Client ID (없으면 Enter=건너뜀): ")" || NAVER_CLIENT_ID=""
          NAVER_CLIENT_SECRET="$(read_secret "NAVER Client Secret (없으면 Enter=건너뜀): ")" || NAVER_CLIENT_SECRET=""
          if [[ -z "$NAVER_CLIENT_ID" || -z "$NAVER_CLIENT_SECRET" ]]; then
            say WARN "값이 비어 '네이버 검색 없이' 설치를 계속합니다."
            break
          fi
        else
          say WARN "'네이버 검색 없이' 설치를 계속합니다(나중에 .env에 추가 가능)."
          break
        fi
      done
    fi
    # 두 값이 모두 준비된 경우에만 .env에 저장한다.
    if [[ -n "$NAVER_CLIENT_ID" && -n "$NAVER_CLIENT_SECRET" ]]; then
      python3 - "$ENV_FILE" "$NAVER_CLIENT_ID" "$NAVER_CLIENT_SECRET" <<'PYNAVER'
from pathlib import Path
import sys
path = Path(sys.argv[1]); values = dict(zip(("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"), sys.argv[2:]))
lines = path.read_text(encoding="utf-8").splitlines()
seen = set(); out = []
for line in lines:
    key = line.split("=", 1)[0] if "=" in line else ""
    if key in values:
        if key not in seen:
            out.append(key + "=" + values[key]); seen.add(key)
    else:
        out.append(line)
for key, value in values.items():
    if key not in seen: out.append(key + "=" + value)
path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
path.chmod(0o600)
print("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 저장 완료(값 비공개)")
PYNAVER
    fi
  fi
fi


# Avoid colliding with an orphaned container or another process already using the host port.
if ! printf '%s\n' "$SERVICES" | grep -qx 'browser-agent'; then
  ORPHAN="$(docker ps -a --filter 'name=^/browser-agent$' --format '{{.Names}}' 2>/dev/null | head -1 || true)"
  [[ -z "$ORPHAN" ]] || die "Compose에는 browser-agent 서비스가 없지만 동일 이름의 Docker 컨테이너가 있습니다. 기존 컨테이너 상태를 먼저 확인하세요."
  if command -v ss >/dev/null 2>&1 && ss -ltnH 2>/dev/null | awk '{print $4}' | grep -Eq '(^|\])(:|\.)8001$'; then
    die "호스트 TCP 포트 8001이 이미 사용 중입니다. 포트 충돌을 해결한 뒤 다시 실행하세요."
  fi
fi

# If the original Browser Agent service is already present, use the package's guarded updater.
if printf '%s\n' "$SERVICES" | grep -qx 'browser-agent'; then
  say INFO "기존 browser-agent 서비스가 확인되었습니다. v1.0 업그레이드 경로로 진행합니다."
  # Keep the complete Compose chain (including the isolated Browser Agent overlay).
  export OWUI_DIR COMPOSE_FILE="$COMPOSE_CHAIN"
  if [[ "$MODE" == "dry-run" ]]; then
    exec bash "$SCRIPT_DIR/upgrade-browser-agent-v1.0.sh" --dry-run
  fi
  exec bash "$SCRIPT_DIR/upgrade-browser-agent-v1.0.sh"
fi

# New-install preflight: no Docker/Compose files are changed during dry-run.
if [[ "$MODE" == "dry-run" ]]; then
  say INFO "최초 설치 예정 경로: $AGENT_DIR"
  say INFO "Compose overlay 예정 경로: $OVERLAY"
  say INFO "기존 Compose 계층 유지: $COMPOSE_CHAIN"
  say INFO "변경 대상: Browser Agent 전용 소스, 전용 Compose overlay, .env의 Browser Agent 키와 COMPOSE_FILE 항목"
  say INFO "OpenWebUI/Telegram/Twilio/예약 애드온 컨테이너 및 데이터는 재생성하지 않습니다."
  say OK "최초 설치 사전 점검 완료(--dry-run). 변경 사항은 없습니다."
  exit 0
fi

AGENT_DIR_EXISTED=false
[[ ! -d "$AGENT_DIR" ]] || AGENT_DIR_EXISTED=true
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$HOME/.local/share/hackyhappy-backups/browser-agent-v${VERSION}-install-${STAMP}"
mkdir -p "$BACKUP_DIR"
cp -a "$ENV_FILE" "$BACKUP_DIR/env.before"
[[ ! -e "$OVERLAY" ]] || cp -a "$OVERLAY" "$BACKUP_DIR/compose.browser-agent.before"
if [[ -d "$AGENT_DIR" ]]; then
  tar -czf "$BACKUP_DIR/browser-agent-code.before.tar.gz" -C "$AGENT_DIR" \
    --exclude='./data' --exclude='./secrets' --exclude='./logs' . 2>/dev/null || true
fi

rollback(){
  rc=$?
  if [[ $rc -ne 0 ]]; then
    say WARN "설치 실패. 설정 백업을 보존했습니다: $BACKUP_DIR"
    if [[ "$INSTALL_SERVICE_STARTED" == "true" ]]; then
      docker compose rm -sf browser-agent >/dev/null 2>&1 || true
    fi
    if [[ -s "$BACKUP_DIR/browser-agent-code.before.tar.gz" ]]; then
      tar -xzf "$BACKUP_DIR/browser-agent-code.before.tar.gz" -C "$AGENT_DIR" 2>/dev/null || true
    elif [[ "$AGENT_DIR_EXISTED" == "false" ]]; then
      rm -f "$AGENT_DIR/Dockerfile" "$AGENT_DIR/.dockerignore" "$AGENT_DIR/entrypoint.sh" "$AGENT_DIR/agent_server.py" "$AGENT_DIR/openwebui_tool.py"
      rm -f "$AGENT_DIR"/multi_agent/*.py 2>/dev/null || true
      rmdir "$AGENT_DIR/multi_agent" 2>/dev/null || true
    fi
    cp -a "$BACKUP_DIR/env.before" "$ENV_FILE" 2>/dev/null || true
    if [[ -f "$BACKUP_DIR/compose.browser-agent.before" ]]; then
      cp -a "$BACKUP_DIR/compose.browser-agent.before" "$OVERLAY" 2>/dev/null || true
    else
      rm -f "$OVERLAY"
    fi
    say WARN "Browser Agent 데이터와 백업은 삭제하지 않았습니다. 컨테이너 상태를 수동 확인하세요."
  fi
}
trap rollback EXIT

mkdir -p "$AGENT_DIR/multi_agent"
# Preserve ownership and contents of any pre-existing Browser Agent data directories.
if [[ ! -d "$AGENT_DIR/data" ]]; then
  if [[ "$EUID" -eq 0 ]]; then install -d -o 1001 -g 1001 -m 0750 "$AGENT_DIR/data";
  elif command -v sudo >/dev/null 2>&1; then sudo install -d -o 1001 -g 1001 -m 0750 "$AGENT_DIR/data";
  else install -d "$AGENT_DIR/data"; chown 1001:1001 "$AGENT_DIR/data" 2>/dev/null || die "data 디렉터리 소유권 설정에 실패했습니다. sudo 권한이 필요합니다."; fi
fi
if [[ ! -d "$AGENT_DIR/data/user_files" ]]; then
  if [[ "$EUID" -eq 0 ]]; then install -d -o 1001 -g 1001 -m 0750 "$AGENT_DIR/data/user_files";
  elif command -v sudo >/dev/null 2>&1; then sudo install -d -o 1001 -g 1001 -m 0750 "$AGENT_DIR/data/user_files";
  else install -d "$AGENT_DIR/data/user_files"; chown 1001:1001 "$AGENT_DIR/data/user_files" 2>/dev/null || die "user_files 디렉터리 소유권 설정에 실패했습니다. sudo 권한이 필요합니다."; fi
fi
if [[ ! -d "$AGENT_DIR/secrets" ]]; then mkdir -p "$AGENT_DIR/secrets"; fi

install -m 0644 "$SCRIPT_DIR/browser-agent/Dockerfile" "$AGENT_DIR/Dockerfile"
install -m 0644 "$SCRIPT_DIR/browser-agent/.dockerignore" "$AGENT_DIR/.dockerignore"
install -m 0755 "$SCRIPT_DIR/browser-agent/entrypoint.sh" "$AGENT_DIR/entrypoint.sh"
install -m 0644 "$SCRIPT_DIR/browser-agent/agent_server.py" "$AGENT_DIR/agent_server.py"
install -m 0644 "$SCRIPT_DIR/browser-agent/openwebui_tool.py" "$AGENT_DIR/openwebui_tool.py"
for f in "$SCRIPT_DIR"/browser-agent/multi_agent/*.py; do install -m 0644 "$f" "$AGENT_DIR/multi_agent/$(basename "$f")"; done

# Generate API credentials only when missing; preserve existing values and all unrelated .env entries.
python3 - "$ENV_FILE" <<'PY'
from pathlib import Path
import secrets, sys
p=Path(sys.argv[1]); lines=p.read_text(encoding='utf-8').splitlines()
keys={}
for line in lines:
    if '=' in line and not line.lstrip().startswith('#'):
        k,v=line.split('=',1); keys[k]=v.strip().strip('\"').strip("'")
changed=False
for k,n in [('BROWSER_AGENT_API_KEY',64),('BROWSER_INTERNAL_TOKEN',32)]:
    if not keys.get(k,'').strip():
        lines.append(f'{k}={secrets.token_hex(n)}'); changed=True
if changed:
    p.write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')
p.chmod(0o600)
print('Browser Agent API 키: 기존 값 유지 또는 신규 생성 완료(값 비공개)')
PY


# Compose overlay is isolated; the base compose and existing override files are not edited.
python3 - "$OVERLAY" <<'PY'
from pathlib import Path
import json, sys
out=Path(sys.argv[1])
content=f'''# HackyHappy Browser Agent v1.0 — isolated service overlay
# Managed by install-browser-agent-v1.0.sh; base compose remains unchanged.
services:
  browser-agent:
    build:
      context: ./browser-agent
    image: hackyhappy/browser-agent:v1.0
    container_name: browser-agent
    restart: unless-stopped
    init: true
    ports:
      - "127.0.0.1:8001:8001"
    environment:
      USE_VISION: "false"
      GEMINI_MODEL: "${{GEMINI_MODEL:-gemini-3.1-flash-lite}}"
      BROWSER_AGENT_API_KEY: "${{BROWSER_AGENT_API_KEY:?Browser Agent API key missing from .env}}"
      BROWSER_INTERNAL_TOKEN: "${{BROWSER_INTERNAL_TOKEN:-}}"
      OPENWEBUI_API_KEY: "${{OPENWEBUI_API_KEY:-}}"
      OPENWEBUI_URL: "http://open-webui:8080"
      WEBUI_URL: "${{SERVER_DOMAIN:-}}"
      LLM_PROVIDER: "google"
      GEMINI_API_KEY: "${{GEMINI_API_KEY:?Gemini API key missing from .env}}"
      GOOGLE_API_KEY: "${{GEMINI_API_KEY:?Gemini API key missing from .env}}"
      NAVER_CLIENT_ID: "${{NAVER_CLIENT_ID:-}}"
      NAVER_CLIENT_SECRET: "${{NAVER_CLIENT_SECRET:-}}"
      SEARCH_TIMEOUT: "${{SEARCH_TIMEOUT:-15}}"
      SEARCH_CACHE_TTL: "${{SEARCH_CACHE_TTL:-300}}"
      TASK_TIMEOUT: "120"
      MULTI_TIMEOUT: "300"
      MULTI_BUDGET_USD: "${{MULTI_BUDGET_USD:-0}}"
      MAX_CONCURRENT: "3"
      MAX_STEPS_AGENT: "${{MAX_STEPS_AGENT:-15}}"
      REQUIRE_USER_ID: "true"
      PLAYWRIGHT_BROWSERS_PATH: "/ms-playwright"
      TZ: "Asia/Seoul"
    volumes:
      - ./browser-agent/data:/app/data
    read_only: true
    user: "1001:1001"
    shm_size: "1gb"
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add:
      - SYS_ADMIN
      - NET_BIND_SERVICE
      - SETUID
      - SETGID
    deploy:
      resources:
        limits:
          cpus: "2.5"
          memory: 4G
          pids: 100
        reservations:
          memory: 512M
    tmpfs:
      - /tmp:size=200M,mode=1777
      - /app/logs:size=32M,uid=1001,gid=1001,mode=0755
      - /home/appuser:size=320M,uid=1001,gid=1001,mode=0755
    healthcheck:
      test: ["CMD", "python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health',timeout=3)"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 45s
'''
out.write_text(content,encoding='utf-8')
out.chmod(0o600)
PY

# Append overlay to COMPOSE_FILE while retaining every existing layer and unrelated .env setting.
python3 - "$ENV_FILE" "$OVERLAY" "$OWUI_DIR" <<'PY'
from pathlib import Path
import sys
p, overlay, base=Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
lines=p.read_text(encoding='utf-8').splitlines()
vals=[]; kept=[]
for line in lines:
    if line.strip().startswith('COMPOSE_FILE='):
        vals.append(line.split('=',1)[1].strip().strip("\"'"))
    else: kept.append(line)
parts=[]
if vals:
    for val in vals:
        for item in val.split(':'):
            item=item.strip()
            if item and item not in parts: parts.append(item)
else:
    defaults=['docker-compose.yml','docker-compose.override.yml','docker-compose.parallel.yml','docker-compose.embedding.yml','docker-compose.embedding-startup.yml','docker-compose.embedding-v2.yml','docker-compose.embedding-v3.yml','docker-compose.security.yml','docker-compose.lockfix.yml']
    parts=[x for x in defaults if (base/x).is_file()]
ov_abs=str(overlay.resolve())
def _resolve(it):
    q=Path(it); return str((q if q.is_absolute() else base/q).resolve())
# Drop any prior reference to this overlay (bare or absolute) so it is never listed
# twice, then append it as an ABSOLUTE path so docker loads it regardless of cwd.
parts=[it for it in parts if _resolve(it)!=ov_abs]
parts.append(ov_abs)
for item in parts:
    q=Path(item); q=q if q.is_absolute() else base/q
    if not q.is_file(): raise SystemExit(f'Compose 파일이 없습니다: {item}')
kept.append('# Browser Agent v1.0 overlay (absolute path; existing layers preserved)')
kept.append('COMPOSE_FILE='+':'.join(parts))
p.write_text('\n'.join(kept).rstrip()+'\n',encoding='utf-8'); p.chmod(0o600)
print('COMPOSE_FILE에 Browser Agent 전용 overlay 연결 완료(기존 계층 보존)')
PY

# Static validation before any container action.
python3 - "$AGENT_DIR" <<'PY'
import ast, pathlib, sys
root=pathlib.Path(sys.argv[1])
for p in [root/'agent_server.py',root/'openwebui_tool.py',*sorted((root/'multi_agent').glob('*.py'))]:
    ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
print('Python AST 검사 통과')
PY

# Activate the overlay for THIS run WITHOUT depending on a fragile .env round-trip:
# reuse the already-validated base chain ($COMPOSE_CHAIN from the preflight) and append
# the overlay's ABSOLUTE path. This guarantees the overlay is merged even if .env parsing,
# working-directory relative-path resolution, or a stale COMPOSE_FILE would otherwise drop it.
case ":$COMPOSE_CHAIN:" in
  *":$OVERLAY:"*) EFFECTIVE_COMPOSE="$COMPOSE_CHAIN" ;;
  *)              EFFECTIVE_COMPOSE="${COMPOSE_CHAIN:+$COMPOSE_CHAIN:}$OVERLAY" ;;
esac
export COMPOSE_FILE="$EFFECTIVE_COMPOSE"
docker compose config -q || die "Browser Agent overlay를 포함한 Compose 검증 실패. 기존 서비스는 시작/재생성하지 않았습니다."
if ! docker compose config --services 2>/dev/null | grep -qx 'browser-agent'; then
  say ERROR "Compose에 browser-agent 서비스가 추가되지 않았습니다. 진단 정보를 출력합니다:"
  say ERROR "  COMPOSE_FILE=$COMPOSE_FILE"
  say ERROR "  작업 디렉터리(cwd)=$PWD"
  say ERROR "  overlay 존재=$([[ -f "$OVERLAY" ]] && echo yes || echo no), 경로=$OVERLAY"
  say ERROR "  현재 인식된 서비스: $(docker compose config --services 2>&1 | tr '\n' ' ')"
  { say ERROR "  overlay 첫 6줄:"; sed -n '1,6p' "$OVERLAY" 2>/dev/null | sed 's/^/    /'; } >&2 || true
  die "overlay가 병합되지 않았습니다. 위 진단을 확인하세요(흔한 원인: COMPOSE_FILE 경로 해석 또는 .env 손상)."
fi

say INFO "Browser Agent v${VERSION} 이미지 빌드"
docker compose build browser-agent
say INFO "Browser Agent만 시작(--no-deps)"
INSTALL_SERVICE_STARTED=true
docker compose up -d --no-deps browser-agent
say INFO "헬스 확인(최대 180초)"
healthy=false
for _ in $(seq 1 60); do
  if docker compose exec -T browser-agent python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health',timeout=3)" >/dev/null 2>&1; then healthy=true; break; fi
  sleep 3
done
$healthy || die "Browser Agent 헬스 확인 실패. 백업 및 소스는 보존되어 있습니다: $BACKUP_DIR"

trap - EXIT
say OK "Browser Agent v${VERSION} 최초 설치 및 헬스 확인 완료"
say INFO "기존 OpenWebUI/Telegram/Twilio/예약 애드온 컨테이너는 이 설치 단계에서 재생성하지 않았습니다."

# OpenWebUI Tool auto-registration (P3). Runs only after the install itself succeeded and is
# NON-FATAL: any failure keeps the installed service and falls back to the manual steps below.
# Opt out with HH_SKIP_TOOL_REGISTER=1. Never deletes a Tool; existing Valve values are preserved.
TOOL_REGISTER_OK=false
if [[ "${HH_SKIP_TOOL_REGISTER:-0}" == "1" ]]; then
  say INFO "HH_SKIP_TOOL_REGISTER=1 — OpenWebUI Tool 자동 등록을 건너뜁니다."
elif [[ ! -f "$SCRIPT_DIR/register_browser_agent_tool.py" ]]; then
  say WARN "register_browser_agent_tool.py가 없어 Tool 자동 등록을 건너뜁니다."
else
  say INFO "OpenWebUI Tool 자동 등록 시도(실패해도 설치는 유지됩니다)"
  if OWUI_DIR="$OWUI_DIR" HH_OWUI_WAIT_SECONDS="${HH_OWUI_WAIT_SECONDS:-120}" python3 -I "$SCRIPT_DIR/register_browser_agent_tool.py"; then
    TOOL_REGISTER_OK=true
  else
    say WARN "Tool 자동 등록이 완료되지 않았습니다(Browser Agent 설치 자체는 정상). 원인은 위 메시지를 확인하고,"
    say WARN "해결 후 'OWUI_DIR=$OWUI_DIR python3 -I $SCRIPT_DIR/register_browser_agent_tool.py'를 다시 실행하세요."
  fi
fi
if [[ "$TOOL_REGISTER_OK" != "true" ]]; then
  say INFO "수동 등록: 관리자 화면에서 browser-agent/openwebui_tool.py 전체 내용을 등록/갱신해야 합니다."
  say INFO "Tool Valve의 BROWSER_AGENT_URL=http://browser-agent:8001, BROWSER_AGENT_API_KEY에는 .env의 키를 설정하세요."
fi
say INFO "Multi-Agent 기능은 Gemini API 키가 있어야 동작합니다."
say INFO "백업: $BACKUP_DIR"
