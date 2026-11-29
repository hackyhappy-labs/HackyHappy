#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=lib/common.sh
source "$SCRIPT_DIR/lib/common.sh"

INSTALL_ROOT="${1:-}"
[[ -n "$INSTALL_ROOT" ]] || fail "Usage: $0 /path/to/installed/reservation-addon-release"
[[ -d "$INSTALL_ROOT" ]] || fail "The installed release directory does not exist."
INSTALL_ROOT="$(cd -- "$INSTALL_ROOT" && pwd -P)"

NEW_PROJECT="$SCRIPT_DIR/reservation-addon"
ACTIVE_PROJECT="$INSTALL_ROOT/reservation-addon"
require_project_files "$NEW_PROJECT"
require_project_files "$ACTIVE_PROJECT"
NEW_PROJECT="$(cd -- "$NEW_PROJECT" && pwd -P)"
ACTIVE_PROJECT="$(cd -- "$ACTIVE_PROJECT" && pwd -P)"
[[ "$NEW_PROJECT" != "$ACTIVE_PROJECT" ]] || fail "Stage the new release separately from the active release."
[[ -f "$ACTIVE_PROJECT/.env" && ! -L "$ACTIVE_PROJECT/.env" ]] || fail "The installed .env file is missing or is not a regular file."
[[ ! -e "$NEW_PROJECT/.env" ]] || fail "The update source contains a .env file; refusing to overwrite the installed configuration."

require_docker_compose
validate_env_file "$ACTIVE_PROJECT/.env"
check_network_ownership
check_volume_ownership

services_stopped=0
source_swapped=0
BACKUP_PATH=""

finish_update() {
  local exit_code=$?
  if [[ "$exit_code" -ne 0 && "$services_stopped" == "1" && "$source_swapped" != "1" ]]; then
    if ! compose "$ACTIVE_PROJECT" start api notification-worker; then
      printf '%s\n' "WARNING: Could not restart the add-on services; inspect them manually." >&2
    fi
  elif [[ "$exit_code" -ne 0 && "$source_swapped" == "1" ]]; then
    printf 'The source switch completed but the update did not; keep the backup at %s and follow UPDATE.md recovery steps.\n' "$BACKUP_PATH" >&2
  fi
  return "$exit_code"
}
trap finish_update EXIT

backup_output="$(
  RESERVATION_BACKUP_LEAVE_STOPPED=1 "$SCRIPT_DIR/backup.sh" "$INSTALL_ROOT"
)"
BACKUP_PATH="$(printf '%s\n' "$backup_output" | sed -n 's/^BACKUP_PATH=//p' | tail -n 1)"
[[ -n "$BACKUP_PATH" && -d "$BACKUP_PATH" ]] || fail "A complete pre-update backup could not be confirmed."
services_stopped=1

timestamp="$(date -u +%Y%m%dT%H%M%SZ)-$$"
STAGE_DIR="$INSTALL_ROOT/.reservation-addon-update-stage-$timestamp"
PREVIOUS_PROJECT="$INSTALL_ROOT/.reservation-addon-previous-$timestamp"
[[ ! -e "$PREVIOUS_PROJECT" ]] || fail "The previous-source destination already exists."
mkdir -m 700 -- "$STAGE_DIR"
cp -a -- "$NEW_PROJECT/." "$STAGE_DIR/"
cp -- "$ACTIVE_PROJECT/.env" "$STAGE_DIR/.env"
chmod 600 "$STAGE_DIR/.env"
require_project_files "$STAGE_DIR"
validate_env_file "$STAGE_DIR/.env"

mv -- "$ACTIVE_PROJECT" "$PREVIOUS_PROJECT"
if ! mv -- "$STAGE_DIR" "$ACTIVE_PROJECT"; then
  mv -- "$PREVIOUS_PROJECT" "$ACTIVE_PROJECT" || {
    printf 'Could not restore the previous source directory. Inspect %s and %s manually.\n' "$PREVIOUS_PROJECT" "$ACTIVE_PROJECT" >&2
    exit 1
  }
  fail "Could not activate the new source; the previous source was restored."
fi
source_swapped=1

if ! compose "$ACTIVE_PROJECT" up -d --build; then
  printf 'Update startup failed. No data volume was removed. Backup and previous source: %s\n' "$BACKUP_PATH" >&2
  printf '%s\n' "Review UPDATE.md before restoring. Database migrations may already have run and are not automatically downgraded."
  exit 1
fi

compose "$ACTIVE_PROJECT" ps
services_stopped=0
printf 'UPDATE_BACKUP=%s\n' "$BACKUP_PATH"
printf 'PREVIOUS_SOURCE=%s\n' "$PREVIOUS_PROJECT"
printf '%s\n' "Update commands completed. Review service health and logs; no integration or booking test was run."
