#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=lib/common.sh
source "$SCRIPT_DIR/lib/common.sh"

BACKUP_DIR="${1:-}"
INSTALL_ROOT="${2:-$SCRIPT_DIR}"
[[ -n "$BACKUP_DIR" ]] || fail "Usage: $0 /path/to/backup [/path/to/installed/reservation-addon-release]"
[[ -d "$BACKUP_DIR" && ! -L "$BACKUP_DIR" ]] || fail "Backup directory is missing or is not a regular directory."
[[ -d "$INSTALL_ROOT" ]] || fail "The installed release directory does not exist."
BACKUP_DIR="$(cd -- "$BACKUP_DIR" && pwd -P)"
INSTALL_ROOT="$(cd -- "$INSTALL_ROOT" && pwd -P)"
PROJECT_DIR="$INSTALL_ROOT/reservation-addon"

require_docker_compose
require_project_files "$PROJECT_DIR"
validate_env_file "$PROJECT_DIR/.env"
check_network_ownership
check_volume_ownership
[[ -f "$BACKUP_DIR/data.tar.gz" && ! -L "$BACKUP_DIR/data.tar.gz" ]] || fail "The backup data archive is missing or invalid."

if [[ ! -f "$BACKUP_DIR/.env" || -L "$BACKUP_DIR/.env" ]]; then
  fail "The backup environment file is missing or invalid."
fi

python3 - "$BACKUP_DIR/data.tar.gz" <<'PY'
import pathlib
import sys
import tarfile

archive_path = sys.argv[1]
try:
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        names = set()
        total_size = 0
        if not members or len(members) > 200000:
            raise ValueError
        for member in members:
            name = member.name
            while name.startswith("./"):
                name = name[2:]
            path = pathlib.PurePosixPath(name)
            if not name or path.is_absolute() or ".." in path.parts:
                raise ValueError
            if not (member.isfile() or member.isdir()):
                raise ValueError
            total_size += member.size
            if total_size > 100 * 1024**3:
                raise ValueError
            if member.isfile():
                names.add(name.rstrip("/"))
        if "reservations.db" not in names:
            raise ValueError
except (OSError, tarfile.TarError, ValueError):
    print("The backup archive is invalid or does not contain the expected database.", file=sys.stderr)
    raise SystemExit(1)
PY

printf '%s\n' "This replaces the dedicated add-on database and evidence files with the selected backup."
printf '%s' "Type RESTORE to continue: " >/dev/tty || fail "Interactive confirmation is required."
IFS= read -r answer </dev/tty || fail "Interactive confirmation was not received."
[[ "$answer" == "RESTORE" ]] || fail "Restore cancelled; no data was changed."

restore_env=0
printf '%s' "Also replace the current .env with the backed-up settings? [y/N] " >/dev/tty
IFS= read -r answer </dev/tty || fail "Interactive confirmation was not received."
if [[ "$answer" == "y" || "$answer" == "Y" ]]; then
  validate_env_file "$BACKUP_DIR/.env"
  restore_env=1
fi

backup_output="$("$SCRIPT_DIR/backup.sh" "$INSTALL_ROOT")"
CURRENT_BACKUP="$(printf '%s\n' "$backup_output" | sed -n 's/^BACKUP_PATH=//p' | tail -n 1)"
[[ -n "$CURRENT_BACKUP" && -d "$CURRENT_BACKUP" ]] || fail "Could not confirm a pre-restore backup."

RESTORE_STAGE="$(mktemp -d "${TMPDIR:-/tmp}/reservation-addon-restore.XXXXXXXX")"
chmod 700 "$RESTORE_STAGE"
cleanup_stage() {
  rm -rf -- "$RESTORE_STAGE"
}
trap cleanup_stage EXIT

if ! python3 - "$BACKUP_DIR/data.tar.gz" "$RESTORE_STAGE" <<'PY'
import os
import pathlib
import shutil
import sys
import tarfile

archive_path, destination = sys.argv[1:]
root = pathlib.Path(destination).resolve()
try:
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive.getmembers():
            name = member.name
            while name.startswith("./"):
                name = name[2:]
            relative = pathlib.PurePosixPath(name)
            if not name or relative.is_absolute() or ".." in relative.parts:
                raise ValueError
            target = root.joinpath(*relative.parts)
            if os.path.commonpath((str(root), str(target.resolve()))) != str(root):
                raise ValueError
            if member.isdir():
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError
                with source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o600)
            else:
                raise ValueError
except (OSError, tarfile.TarError, ValueError):
    print("Could not safely prepare the selected backup.", file=sys.stderr)
    raise SystemExit(1)
if not (root / "reservations.db").is_file():
    print("The selected backup does not contain the expected database.", file=sys.stderr)
    raise SystemExit(1)
PY
then
  fail "The selected backup could not be safely prepared."
fi

IMAGE_ID="$(compose "$PROJECT_DIR" images -q api | sed -n '1p')"
[[ -n "$IMAGE_ID" ]] || fail "The add-on API image is unavailable."
compose "$PROJECT_DIR" stop api notification-worker

if ! docker run --rm \
  --read-only \
  --user 0:0 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --mount "type=volume,source=$VOLUME_NAME,target=/data" \
  --mount "type=bind,source=$RESTORE_STAGE,target=/restore,readonly" \
  --entrypoint python \
  "$IMAGE_ID" \
  -c 'import os,shutil; root="/data"; [shutil.rmtree(os.path.join(root,n)) if os.path.isdir(os.path.join(root,n)) and not os.path.islink(os.path.join(root,n)) else os.unlink(os.path.join(root,n)) for n in os.listdir(root)]; [shutil.copytree(os.path.join("/restore",n),os.path.join(root,n),dirs_exist_ok=True) if os.path.isdir(os.path.join("/restore",n)) else shutil.copy2(os.path.join("/restore",n),os.path.join(root,n)) for n in os.listdir("/restore")]; [os.chown(os.path.join(dp,n),10001,10001) for dp,dirs,files in os.walk(root) for n in dirs+files]; os.chown(root,10001,10001)'
then
  printf 'Restore failed. The pre-restore backup is preserved at %s. Keep services stopped and investigate before retrying.\n' "$CURRENT_BACKUP" >&2
  exit 1
fi

if [[ "$restore_env" == "1" ]]; then
  cp -- "$BACKUP_DIR/.env" "$PROJECT_DIR/.env"
  chmod 600 "$PROJECT_DIR/.env"
  validate_env_file "$PROJECT_DIR/.env"
fi

compose "$PROJECT_DIR" run --rm migrate
compose "$PROJECT_DIR" up -d api notification-worker
compose "$PROJECT_DIR" ps
printf 'PRE_RESTORE_BACKUP=%s\n' "$CURRENT_BACKUP"
printf '%s\n' "Restore commands completed. Review service health and logs; no external integration was tested."
