#!/usr/bin/env bash

PROJECT_NAME="hackyhappy-reservation-addon"
VOLUME_NAME="hackyhappy-reservation-addon-data"
NETWORK_NAME="hackyhappy-reservation-addon-net"

fail() {
  printf 'ERROR: %s\n' "$1" >&2
  exit 1
}

require_ubuntu() {
  [[ -r /etc/os-release ]] || fail "Ubuntu could not be identified; install manually on a supported Ubuntu LTS host."
  # shellcheck disable=SC1091
  source /etc/os-release
  [[ "${ID:-}" == "ubuntu" ]] || fail "This installer supports Ubuntu LTS only."
  case "${VERSION_ID:-}" in
    20.04|22.04|24.04|26.04) ;;
    *) fail "Unsupported Ubuntu version. Supported versions: 20.04, 22.04, 24.04, 26.04 LTS." ;;
  esac
}

require_docker_compose() {
  command -v docker >/dev/null 2>&1 || fail "Docker CLI is missing. Install Docker Engine and the Compose plugin first."
  docker info >/dev/null 2>&1 || fail "Docker is unavailable to this user. Start Docker and grant this user Docker access."
  docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 plugin is missing."
  command -v python3 >/dev/null 2>&1 || fail "Python 3 is required for environment and archive validation."
}

validate_env_file() {
  local env_file="$1"
  [[ -f "$env_file" && ! -L "$env_file" ]] || fail "A regular .env file is required at: $env_file"
  chmod 600 "$env_file" || fail "Could not restrict permissions on the .env file."

  if ! python3 - "$env_file" <<'PY'
import hashlib
import hmac
import json
import re
import sys

path = sys.argv[1]
values = {}
try:
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] == "'":
                value = value[1:-1]
            elif len(value) >= 2 and value[0] == value[-1] == '"':
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    pass
            values[key.strip()] = value
except (OSError, UnicodeError):
    print("Could not read the environment file.", file=sys.stderr)
    raise SystemExit(1)

errors = []
admin_token = values.get("RESERVATION_ADMIN_TOKEN", "")
admin_id = values.get("RESERVATION_ADMIN_ID", "admin").strip()
api_token = values.get("RESERVATION_API_TOKEN", "")
api_user_id = values.get("RESERVATION_API_USER_ID", "legacy-user").strip()

if not isinstance(admin_token, str) or len(admin_token) < 32 or admin_token.casefold() in {
    "replace-me", "changeme", "change-me", "your-token-here"
}:
    errors.append("RESERVATION_ADMIN_TOKEN")
if not admin_id or len(admin_id) > 120:
    errors.append("RESERVATION_ADMIN_ID")
if api_token and (
    len(api_token) < 32
    or hmac.compare_digest(api_token, admin_token)
    or len(api_user_id) > 120
):
    errors.append("RESERVATION_API_TOKEN")

raw_hashes = values.get("RESERVATION_USER_TOKEN_HASHES", "{}")
try:
    hashes = json.loads(raw_hashes)
except (TypeError, json.JSONDecodeError):
    hashes = None
if not isinstance(hashes, dict) or not hashes and not api_token:
    errors.append("RESERVATION_USER_TOKEN_HASHES")
elif isinstance(hashes, dict):
    seen_hashes = set()
    for subject, digest in hashes.items():
        if (
            not isinstance(subject, str)
            or not subject
            or subject != subject.strip()
            or len(subject) > 120
            or subject == admin_id
            or not isinstance(digest, str)
            or not re.fullmatch(r"[a-fA-F0-9]{64}", digest)
            or digest.casefold() in seen_hashes
        ):
            errors.append("RESERVATION_USER_TOKEN_HASHES")
            break
        seen_hashes.add(digest.casefold())
    if hashlib.sha256(admin_token.encode("utf-8")).hexdigest() in seen_hashes:
        errors.append("RESERVATION_USER_TOKEN_HASHES")
    if api_token and hashlib.sha256(api_token.encode("utf-8")).hexdigest() in seen_hashes:
        errors.append("RESERVATION_USER_TOKEN_HASHES")

if api_token and (not api_user_id or api_user_id == admin_id):
    errors.append("RESERVATION_API_USER_ID")

telegram_enabled = values.get("RESERVATION_TELEGRAM_ENABLED", "false").casefold() == "true"
if telegram_enabled:
    if not values.get("RESERVATION_TELEGRAM_BOT_TOKEN"):
        errors.append("RESERVATION_TELEGRAM_BOT_TOKEN")
    if not re.fullmatch(
        r"[A-Za-z0-9_-]{32,256}",
        values.get("RESERVATION_TELEGRAM_WEBHOOK_SECRET", ""),
    ):
        errors.append("RESERVATION_TELEGRAM_WEBHOOK_SECRET")
    try:
        telegram_users = json.loads(values.get("RESERVATION_TELEGRAM_USER_SUBJECTS", "{}"))
    except (TypeError, json.JSONDecodeError):
        telegram_users = None
    valid_subjects = set(hashes) if isinstance(hashes, dict) else set()
    if api_token:
        valid_subjects.add(api_user_id)
    if (
        not isinstance(telegram_users, dict)
        or not telegram_users
        or any(
            not isinstance(user_id, str)
            or not user_id.isdecimal()
            or len(user_id) > 32
            or str(int(user_id)) != user_id
            or not isinstance(subject, str)
            or subject not in valid_subjects
            or subject == admin_id
            for user_id, subject in telegram_users.items()
        )
    ):
        errors.append("RESERVATION_TELEGRAM_USER_SUBJECTS")
    elif len(set(telegram_users.values())) != len(telegram_users):
        errors.append("RESERVATION_TELEGRAM_USER_SUBJECTS")
    try:
        admin_chats = json.loads(values.get("RESERVATION_TELEGRAM_ADMIN_CHAT_IDS", "[]"))
    except (TypeError, json.JSONDecodeError):
        admin_chats = None
    if (
        not isinstance(admin_chats, list)
        or not admin_chats
        or any(
            len(str(chat_id)) > 32
            or not re.fullmatch(r"-?[0-9]+", str(chat_id))
            or int(chat_id) == 0
            for chat_id in admin_chats
        )
    ):
        errors.append("RESERVATION_TELEGRAM_ADMIN_CHAT_IDS")
    elif len({str(chat_id) for chat_id in admin_chats}) != len(admin_chats):
        errors.append("RESERVATION_TELEGRAM_ADMIN_CHAT_IDS")

raw_openwebui = values.get("RESERVATION_OPENWEBUI_USER_SUBJECTS", "{}")
try:
    openwebui_users = json.loads(raw_openwebui)
except (TypeError, json.JSONDecodeError):
    openwebui_users = None
valid_subjects = set(hashes) if isinstance(hashes, dict) else set()
if api_token:
    valid_subjects.add(api_user_id)
if (
    not isinstance(openwebui_users, dict)
    or any(
        not isinstance(user_id, str)
        or not user_id.strip()
        or len(user_id) > 160
        or not isinstance(subject, str)
        or subject not in valid_subjects
        or subject == admin_id
        for user_id, subject in openwebui_users.items()
    )
):
    errors.append("RESERVATION_OPENWEBUI_USER_SUBJECTS")
elif len(set(openwebui_users.values())) != len(openwebui_users):
    errors.append("RESERVATION_OPENWEBUI_USER_SUBJECTS")

if errors:
    print("Invalid required setting(s): " + ", ".join(sorted(set(errors))), file=sys.stderr)
    raise SystemExit(1)
PY
  then
    fail "Environment validation failed. Values were not printed."
  fi
}

check_network_ownership() {
  local owner
  if docker network inspect "$NETWORK_NAME" >/dev/null 2>&1; then
    owner="$(docker network inspect --format '{{ index .Labels "com.docker.compose.project" }}' "$NETWORK_NAME" 2>/dev/null || true)"
    [[ "$owner" == "$PROJECT_NAME" ]] || fail "The dedicated network name is already used by another resource; no network was changed."
  fi
}

check_volume_ownership() {
  local owner
  if docker volume inspect "$VOLUME_NAME" >/dev/null 2>&1; then
    owner="$(docker volume inspect --format '{{ index .Labels "com.docker.compose.project" }}' "$VOLUME_NAME" 2>/dev/null || true)"
    [[ "$owner" == "$PROJECT_NAME" ]] || fail "The dedicated data volume name is already used by another resource; no volume was changed."
  fi
}

compose() {
  local project_dir="$1"
  shift
  docker compose \
    --project-directory "$project_dir" \
    --project-name "$PROJECT_NAME" \
    -f "$project_dir/compose.yaml" \
    "$@"
}

require_project_files() {
  local project_dir="$1"
  [[ -d "$project_dir" ]] || fail "Project directory not found: $project_dir"
  [[ -f "$project_dir/compose.yaml" ]] || fail "Compose file is missing from the project directory."
  [[ -f "$project_dir/Dockerfile" ]] || fail "Dockerfile is missing from the project directory."
  [[ -f "$project_dir/alembic.ini" ]] || fail "Alembic configuration is missing from the project directory."
}
