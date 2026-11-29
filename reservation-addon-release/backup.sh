#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=lib/common.sh
source "$SCRIPT_DIR/lib/common.sh"

INSTALL_ROOT="${1:-$SCRIPT_DIR}"
BACKUP_ROOT="${2:-${HOME}/reservation-addon-backups}"
PROJECT_DIR="$INSTALL_ROOT/reservation-addon"
ENV_FILE="$PROJECT_DIR/.env"
LEAVE_STOPPED="${RESERVATION_BACKUP_LEAVE_STOPPED:-0}"

require_docker_compose
require_project_files "$PROJECT_DIR"
validate_env_file "$ENV_FILE"
check_network_ownership
check_volume_ownership

PROJECT_DIR="$(cd -- "$PROJECT_DIR" && pwd -P)"
if [[ -e "$BACKUP_ROOT" ]]; then
  [[ -d "$BACKUP_ROOT" && ! -L "$BACKUP_ROOT" ]] || fail "The backup destination must be a regular directory, not a symlink."
  if ! python3 - "$BACKUP_ROOT" <<'PY'
import os
import stat
import sys

try:
    permissions = stat.S_IMODE(os.stat(sys.argv[1], follow_symlinks=False).st_mode)
except OSError:
    raise SystemExit(1)
if permissions & 0o077:
    print("The backup destination must not be accessible to group or other users.", file=sys.stderr)
    raise SystemExit(1)
PY
  then
    fail "The backup destination is not private; restrict its permissions before continuing."
  fi
else
  mkdir -m 700 -p -- "$BACKUP_ROOT"
fi
BACKUP_ROOT="$(cd -- "$BACKUP_ROOT" && pwd -P)"
case "$BACKUP_ROOT/" in
  "$PROJECT_DIR/"*) fail "Backups must be stored outside the application directory." ;;
esac

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="$BACKUP_ROOT/reservation-addon-backup-$timestamp-$$"
mkdir -m 700 -- "$BACKUP_DIR" || fail "Could not create a unique backup directory."

IMAGE_ID="$(compose "$PROJECT_DIR" images -q api | sed -n '1p')"
[[ -n "$IMAGE_ID" ]] || fail "The add-on API image is unavailable; build/install the add-on before backing up."
docker volume inspect "$VOLUME_NAME" >/dev/null 2>&1 || fail "The dedicated add-on data volume was not found."

services_stopped=0
backup_complete=0
restart_services() {
  if [[ "$services_stopped" == "1" && ( "$LEAVE_STOPPED" != "1" || "$backup_complete" != "1" ) ]]; then
    if ! compose "$PROJECT_DIR" start api notification-worker; then
      printf '%s\n' "WARNING: Could not restart the add-on services; inspect them manually." >&2
    fi
  fi
}
trap restart_services EXIT

compose "$PROJECT_DIR" stop api notification-worker
services_stopped=1

cp -- "$ENV_FILE" "$BACKUP_DIR/.env"
chmod 600 "$BACKUP_DIR/.env"
tar -czf "$BACKUP_DIR/source.tar.gz" \
  --exclude='./.env' \
  --exclude='./.venv' \
  --exclude='./data' \
  --exclude='./dev' \
  --exclude='./.git' \
  --exclude='*/__pycache__' \
  --exclude='./.pytest_cache' \
  -C "$PROJECT_DIR" .

docker run --rm \
  --read-only \
  --user 0:0 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --mount "type=volume,source=$VOLUME_NAME,target=/data,readonly" \
  --mount "type=bind,source=$BACKUP_DIR,target=/backup" \
  --entrypoint python \
  "$IMAGE_ID" \
  -c 'import os,tarfile; archive=tarfile.open("/backup/data.tar.gz","w:gz"); [archive.add(os.path.join("/data",name),arcname=name,recursive=True) for name in sorted(os.listdir("/data"))]; archive.close()'

cat >"$BACKUP_DIR/BACKUP-METADATA.txt" <<EOF
Created UTC: $timestamp
Compose project: $PROJECT_NAME
Data volume: $VOLUME_NAME
Contents: data.tar.gz, source.tar.gz, .env
EOF
chmod 600 "$BACKUP_DIR/BACKUP-METADATA.txt" "$BACKUP_DIR/data.tar.gz" "$BACKUP_DIR/source.tar.gz"
backup_complete=1
printf 'BACKUP_PATH=%s\n' "$BACKUP_DIR"
