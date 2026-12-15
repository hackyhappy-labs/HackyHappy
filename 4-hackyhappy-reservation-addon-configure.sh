#!/usr/bin/env bash
# HackyHappy Reservation Addon first-install integration helper
# Author: webmaster@vulva.sex
# 제작자: webmaster@vulva.sex
set -Eeuo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROJECT="$ROOT/reservation-addon"
BRIDGE_DIR="${TELEGRAM_BRIDGE_DIR:-$HOME/HackyHappy-telegram-openwebui-bridge}"
fail(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
# Idempotent by default (P4): existing credentials, mappings and settings are preserved on re-runs.
# Options: --dry-run (plan only, no writes), --rotate-user-token, --rotate-admin-token,
#          --bridge-token-source addon|bridge (resolve a token mismatch between the two .env files)
#          --openwebui-user-email EMAIL | --openwebui-user-id ID   (which OpenWebUI account will CALL the Tool;
#            looked up through the real OpenWebUI API, never guessed; auto only for a single-admin install)
#          --sync-token (overwrite a stored Tool API_TOKEN Valve with the token file value)
# Environment: HH_SKIP_OWUI_MAPPING=1 skips the user mapping, HH_SKIP_TOOL_REGISTER=1 skips Tool registration.
DRY_RUN=false; HELPER_ARGS=(); MAP_ARGS=(); TOOL_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=true; shift ;;
    --rotate-user-token|--rotate-admin-token) HELPER_ARGS+=("$1"); shift ;;
    --bridge-token-source) [[ -n "${2:-}" ]] || fail "--bridge-token-source needs addon or bridge"; HELPER_ARGS+=("$1" "$2"); shift 2 ;;
    --openwebui-user-email|--openwebui-user-id) [[ -n "${2:-}" ]] || fail "$1 needs a value"; MAP_ARGS+=("$1" "$2"); shift 2 ;;
    --sync-token) TOOL_ARGS+=("$1"); shift ;;
    -h|--help) echo "Usage: configure-integrated-addon.sh [--dry-run] [--rotate-user-token] [--rotate-admin-token] [--bridge-token-source addon|bridge] [--openwebui-user-email EMAIL|--openwebui-user-id ID] [--sync-token]"; exit 0 ;;
    *) fail "Unknown option: $1" ;;
  esac
done
HELPER="$ROOT/lib/configure_addon_env.py"
OWUI_HELPER="$ROOT/lib/register_addon_tool.py"
TOOL_FILE="$ROOT/reservation-addon/openwebui-tool/reservation_addon.py"
[[ -f "$HELPER" ]] || fail "Configuration helper missing: $HELPER"
command -v python3 >/dev/null 2>&1 || fail "python3 is required."
[[ -d "$PROJECT" && -f "$PROJECT/compose.yaml" ]] || fail "Reservation Addon source missing: $PROJECT"
[[ -f "$BRIDGE_DIR/.env" ]] || fail "Telegram Bridge .env missing: $BRIDGE_DIR/.env"
[[ -f "$HOME/HackyHappy-OpenWebUI/.env" ]] || fail "HackyHappy core install not found."
command -v docker >/dev/null 2>&1 || fail "Docker is required."
docker info >/dev/null 2>&1 || fail "Docker is not available to this user."
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required."

# Read only non-secret bridge identifiers; never echo credentials.
ADMIN_IDS="$(sed -n 's/^ALLOWED_USER_IDS=//p' "$BRIDGE_DIR/.env" | tail -1 | tr -d '\r')"
[[ -n "$ADMIN_IDS" ]] || fail "ALLOWED_USER_IDS is missing from Bridge .env."
[[ "$ADMIN_IDS" != *,* ]] || fail "This guided first-install helper configures one Telegram admin ID. Add additional users manually after installation."
[[ "$ADMIN_IDS" =~ ^[0-9]+$ ]] || fail "ALLOWED_USER_IDS must be a numeric Telegram user ID."

mapfile -t NETS < <(docker inspect telegram-openwebui-bridge --format '{{range $name, $cfg := .NetworkSettings.Networks}}{{println $name}}{{end}}' | sed '/^$/d' | sort -u)
[[ ${#NETS[@]} -ge 1 ]] || fail "Could not identify Telegram Bridge Docker network."
# Resolve OpenWebUI by Docker Compose service labels, then require a shared network with
# the already identified Telegram Bridge. Container-name substring matching is intentionally
# avoided: unrelated project names can contain 'openwebui' and create false multiple matches.
BRIDGE_NET_SET="$(printf '%s\n' "${NETS[@]}")"
mapfile -t OWUI_SERVICE_IDS < <(docker ps --filter status=running \
  --filter label=com.docker.compose.service=open-webui --format '{{.ID}}' | sort -u)
WEBUI_CANDIDATES=()
for cid in "${OWUI_SERVICE_IDS[@]}"; do
  mapfile -t candidate_nets < <(docker inspect "$cid" --format '{{range $name, $cfg := .NetworkSettings.Networks}}{{println $name}}{{end}}' 2>/dev/null | sed '/^$/d' | sort -u)
  for net in "${candidate_nets[@]}"; do
    if printf '%s\n' "$BRIDGE_NET_SET" | grep -Fxq "$net"; then
      WEBUI_CANDIDATES+=("$cid")
      break
    fi
  done
done
if [[ ${#WEBUI_CANDIDATES[@]} -gt 1 ]]; then
  # Prefer the Compose project whose working directory is the canonical HackyHappy core path.
  OWUI_DIR_REAL="$(readlink -f "$HOME/HackyHappy-OpenWebUI")"
  PROJECT_MATCHES=()
  for cid in "${WEBUI_CANDIDATES[@]}"; do
    WORKDIR="$(docker inspect "$cid" --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' 2>/dev/null || true)"
    [[ "$(readlink -f "$WORKDIR" 2>/dev/null || printf '%s' "$WORKDIR")" == "$OWUI_DIR_REAL" ]] && PROJECT_MATCHES+=("$cid")
  done
  if [[ ${#PROJECT_MATCHES[@]} -eq 1 ]]; then WEBUI_CANDIDATES=("${PROJECT_MATCHES[0]}"); fi
fi
[[ ${#WEBUI_CANDIDATES[@]} -eq 1 ]] || {
  printf 'OpenWebUI Compose service candidates sharing Bridge network: %s\n' "${#WEBUI_CANDIDATES[@]}" >&2
  fail "Could not uniquely identify the OpenWebUI Compose service container. No container was changed."
}
WEBUI_CID="${WEBUI_CANDIDATES[0]}"
mapfile -t WEBUI_NETS < <(docker inspect "$WEBUI_CID" --format '{{range $name, $cfg := .NetworkSettings.Networks}}{{println $name}}{{end}}' | sed '/^$/d' | sort -u)
COMMON=()
for n in "${NETS[@]}"; do
  if printf '%s\n' "${WEBUI_NETS[@]}" | grep -Fxq "$n"; then COMMON+=("$n"); fi
done
[[ ${#COMMON[@]} -ge 1 ]] || fail "No shared Docker network between Bridge and OpenWebUI."
# Keep the network already stored in the Addon .env when it is still shared (idempotent re-runs).
BRIDGE_NETWORK="$(python3 "$HELPER" choose-network --addon-env "$PROJECT/.env" \
  --common "$(IFS=,; printf '%s' "${COMMON[*]}")" --override "${RESERVATION_BRIDGE_NETWORK:-}")" \
  || fail "Selected network is not shared by Bridge and OpenWebUI."
printf '%s\n' "${COMMON[@]}" | grep -Fxq "$BRIDGE_NETWORK" || fail "Selected network is not shared by Bridge and OpenWebUI."

mkdir -p "$BRIDGE_DIR/secrets"
chmod 700 "$BRIDGE_DIR/secrets"
# The helper plans every change first and aborts (writing nothing) on conflicts. It generates a
# credential only when it is missing, merges JSON maps, keeps comments/unrelated keys, and backs up
# any .env it changes (<file>.backup-<stamp>). No secret value is printed.
helper_run(){
  python3 "$HELPER" configure --addon-env "$PROJECT/.env" --addon-env-example "$PROJECT/.env.example" \
    --bridge-env "$BRIDGE_DIR/.env" --queue-key-file "$BRIDGE_DIR/secrets/reservation_bridge_queue_key" \
    --user-token-file "$HOME/HackyHappy-reservation-addon-user-token.txt" --admin-token-file "$HOME/HackyHappy-reservation-addon-admin-token.txt" \
    --marker "$PROJECT/.integration-configured" --network "$BRIDGE_NETWORK" --telegram-id "$ADMIN_IDS" \
    ${HELPER_ARGS[@]+"${HELPER_ARGS[@]}"} "$@"
}
if [[ "$DRY_RUN" == "true" ]]; then
  helper_run --dry-run || fail "Configuration plan failed; nothing was changed."
  if [[ -f "$OWUI_HELPER" && "${HH_SKIP_OWUI_MAPPING:-0}" != "1" ]]; then
    python3 -I "$OWUI_HELPER" map-user --dry-run --addon-env "$PROJECT/.env" ${MAP_ARGS[@]+"${MAP_ARGS[@]}"} || true
  fi
  echo "dry-run 완료: 파일·컨테이너를 변경하지 않았습니다."
  exit 0
fi
helper_run || fail "Configuration step failed; no credentials or mappings were overwritten."

# OpenWebUI user -> legacy-user mapping from a REAL API lookup (never guessed). Non-fatal: on any problem the
# mapping is left as it was and manual guidance is printed at the end. Runs before compose so the Addon API
# container starts with the final .env.
MAP_OK=false
if [[ "${HH_SKIP_OWUI_MAPPING:-0}" == "1" ]]; then
  echo "HH_SKIP_OWUI_MAPPING=1 — OpenWebUI 사용자 매핑을 건너뜁니다."
elif [[ ! -f "$OWUI_HELPER" ]]; then
  echo "주의: register_addon_tool.py가 없어 OpenWebUI 사용자 매핑을 건너뜁니다."
elif python3 -I "$OWUI_HELPER" map-user --addon-env "$PROJECT/.env" ${MAP_ARGS[@]+"${MAP_ARGS[@]}"}; then
  MAP_OK=true
else
  echo "주의: OpenWebUI 사용자 매핑이 완료되지 않았습니다(Addon 설정은 변경하지 않음). 아래 안내를 확인하세요."
fi

OVERRIDE_SRC="$ROOT/reservation-addon/compose.bridge-network.override.example.yaml"
OVERRIDE_DST="$PROJECT/compose.bridge-network.override.yaml"
if [[ ! -e "$OVERRIDE_DST" ]]; then
  cp "$OVERRIDE_SRC" "$OVERRIDE_DST"
elif ! cmp -s "$OVERRIDE_SRC" "$OVERRIDE_DST"; then
  echo "주의: 기존 compose.bridge-network.override.yaml이 예제와 달라 그대로 유지합니다."
fi

# Compose interpolation reads the selected Bridge network from a temporary env file.
if [[ "$(cat "$PROJECT/.bridge-network.env" 2>/dev/null || true)" != "RESERVATION_BRIDGE_NETWORK=$BRIDGE_NETWORK" ]]; then
  printf 'RESERVATION_BRIDGE_NETWORK=%s\n' "$BRIDGE_NETWORK" > "$PROJECT/.bridge-network.env"
fi
chmod 600 "$PROJECT/.bridge-network.env"
docker compose --project-directory "$PROJECT" --project-name hackyhappy-reservation-addon \
  --env-file "$PROJECT/.bridge-network.env" -f "$PROJECT/compose.yaml" \
  -f "$PROJECT/compose.bridge-network.override.yaml" config --quiet

docker compose --project-directory "$PROJECT" --project-name hackyhappy-reservation-addon \
  --env-file "$PROJECT/.bridge-network.env" -f "$PROJECT/compose.yaml" \
  -f "$PROJECT/compose.bridge-network.override.yaml" up -d --build

# Recreate only the existing Bridge to load the Addon integration variables.
cd "$BRIDGE_DIR"
docker compose up -d --no-deps telegram-bot

for _ in $(seq 1 45); do
  if curl -fsS http://127.0.0.1:8002/health >/dev/null 2>&1; then break; fi
  sleep 2
done
curl -fsS http://127.0.0.1:8002/health >/dev/null || fail "Addon API health check failed; inspect Addon logs."

echo "Reservation Addon 설치 및 Bridge 연결 완료."

# OpenWebUI Tool auto-registration (non-fatal; never deletes a Tool; existing Valve values are preserved).
TOOL_OK=false
if [[ "${HH_SKIP_TOOL_REGISTER:-0}" == "1" ]]; then
  echo "HH_SKIP_TOOL_REGISTER=1 — OpenWebUI Tool 자동 등록을 건너뜁니다."
elif [[ ! -f "$OWUI_HELPER" || ! -f "$TOOL_FILE" ]]; then
  echo "주의: Tool 등록 도우미 또는 Tool 파일이 없어 자동 등록을 건너뜁니다."
elif python3 -I "$OWUI_HELPER" register-tool --addon-env "$PROJECT/.env" --tool-file "$TOOL_FILE" ${TOOL_ARGS[@]+"${TOOL_ARGS[@]}"}; then
  TOOL_OK=true
else
  echo "주의: Tool 자동 등록이 완료되지 않았습니다(Addon 설치 자체는 정상)."
fi

if [[ -s "$HOME/HackyHappy-reservation-addon-user-token.txt" ]]; then
  echo "사용자 API 토큰 파일: $HOME/HackyHappy-reservation-addon-user-token.txt (Valve 설정 시 사용; 값은 출력하지 않음)"
else
  echo "주의: 사용자 API 토큰 파일이 없습니다(저장된 해시에서 평문 복구 불가). 새 토큰이 필요하면 --rotate-user-token으로 다시 실행하세요."
fi
if [[ -s "$HOME/HackyHappy-reservation-addon-admin-token.txt" ]]; then
  echo "관리자 API 토큰 파일: $HOME/HackyHappy-reservation-addon-admin-token.txt (관리자 작업용; 값은 출력하지 않음)"
fi
if [[ "$TOOL_OK" != "true" ]]; then
  echo "수동 등록: 관리자 화면에서 Tool ID hackyhappy_reservation_addon 으로 reservation-addon/openwebui-tool/reservation_addon.py 전체 내용을 등록하세요."
  echo "OpenWebUI Tool Valve API_BASE_URL=http://reservation-addon:8000"
  echo "OpenWebUI Tool Valve API_TOKEN은 HackyHappy-reservation-addon-user-token.txt의 값을 사용하세요."
fi
if [[ "$MAP_OK" != "true" ]]; then
  echo "수동 매핑: OpenWebUI 사용자 ID ↔ legacy-user 매핑은 실제 계정 ID를 확인한 뒤"
  echo "  --openwebui-user-email EMAIL 또는 --openwebui-user-id ID 로 이 스크립트를 다시 실행해 등록하세요."
fi
