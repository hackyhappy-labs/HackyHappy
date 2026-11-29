#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=lib/common.sh
source "$SCRIPT_DIR/lib/common.sh"

require_ubuntu
require_docker_compose

PROJECT_DIR="$SCRIPT_DIR/reservation-addon"
require_project_files "$PROJECT_DIR"
validate_env_file "$PROJECT_DIR/.env"
check_network_ownership
check_volume_ownership

printf '%s\n' "Building and starting only the $PROJECT_NAME Compose project."
compose "$PROJECT_DIR" up -d --build
compose "$PROJECT_DIR" ps

cat <<'EOF'
Compose startup completed. Review the API health state and service logs before connecting clients:
  docker compose --project-directory "reservation-addon" --project-name hackyhappy-reservation-addon -f "reservation-addon/compose.yaml" ps
  docker compose --project-directory "reservation-addon" --project-name hackyhappy-reservation-addon -f "reservation-addon/compose.yaml" logs --tail 50 api migrate notification-worker

The API is bound to 127.0.0.1:8000. Configure an HTTPS reverse proxy separately.
No phone call, provider reservation, payment, or ticket issuance was initiated by this installer.
EOF
