#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=lib/common.sh
source "$SCRIPT_DIR/lib/common.sh"

INSTALL_ROOT="${1:-$SCRIPT_DIR}"
[[ -d "$INSTALL_ROOT" ]] || fail "The installed release directory does not exist."
INSTALL_ROOT="$(cd -- "$INSTALL_ROOT" && pwd -P)"
PROJECT_DIR="$INSTALL_ROOT/reservation-addon"
require_docker_compose
require_project_files "$PROJECT_DIR"
check_network_ownership
check_volume_ownership

printf '%s\n' "This stops and removes only containers and the dedicated network for $PROJECT_NAME."
printf '%s\n' "The application directory, .env, named data volume, and backups are retained by default."
printf '%s' "Type UNINSTALL to continue: " >/dev/tty || fail "Interactive confirmation is required."
IFS= read -r answer </dev/tty || fail "Interactive confirmation was not received."
[[ "$answer" == "UNINSTALL" ]] || fail "Uninstall cancelled; no resources were changed."

remove_data=0
if docker volume inspect "$VOLUME_NAME" >/dev/null 2>&1; then
  printf '%s' "Also permanently remove the dedicated reservation data volume? Type DELETE-DATA to confirm: " >/dev/tty
  IFS= read -r answer </dev/tty || fail "Interactive confirmation was not received."
  [[ "$answer" == "DELETE-DATA" ]] && remove_data=1
fi

compose "$PROJECT_DIR" down --timeout 30

if [[ "$remove_data" == "1" ]]; then
  check_volume_ownership
  docker volume rm "$VOLUME_NAME"
  printf '%s\n' "The dedicated add-on data volume was removed after explicit confirmation."
else
  printf '%s\n' "The dedicated data volume and all backups were retained."
fi

printf '%s\n' "The application source, configuration, and release files were not deleted."
