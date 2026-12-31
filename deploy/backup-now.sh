#!/usr/bin/env bash
# Run one backup round now (the first time, or after changing BACKUP_* in ./.env) and show the result.
#
#   deploy/backup-now.sh            # profile tunnel
#   deploy/backup-now.sh public     # profile public
#
# The backup itself is the db-backup service in docker-compose.yml: it runs a round when it starts and then
# every 24 hours. This script checks the folders in ./.env, restarts db-backup, prints its log until the
# round is done and then the status that Settings > Backup shows. The first round copies every image, so it
# can take a while; later rounds copy only new ones.
set -euo pipefail

PROFILE="${1:-tunnel}"
case "$PROFILE" in tunnel | public) ;; *) echo "profile must be tunnel or public, not '$PROFILE'" >&2; exit 2 ;; esac

cd "$(dirname "$0")/.."

if [ -z "${SUDO+set}" ]; then
  if docker info >/dev/null 2>&1; then SUDO=""; else SUDO="sudo"; fi
fi
if [ -z "${COMPOSE:-}" ]; then
  if command -v docker-compose >/dev/null 2>&1; then COMPOSE=docker-compose
  elif $SUDO docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"
  else echo "neither docker-compose nor docker compose is installed" >&2; exit 1
  fi
fi
compose() { $SUDO $COMPOSE --profile "$PROFILE" "$@"; }

[ -f .env ] || { echo "missing file: .env" >&2; exit 1; }
# a value from ./.env, without surrounding quotes; relative paths are relative to this folder
env_value() {
  local v
  v=$(grep -E "^[[:space:]]*$1=" .env | tail -1 | cut -d= -f2- | sed -E 's/^[[:space:]]*//; s/[[:space:]]*$//')
  v="${v%\"}"; v="${v#\"}"; v="${v%\'}"; v="${v#\'}"
  printf '%s' "$v"
}
abs() { case "$1" in /*) printf '%s' "$1" ;; *) printf '%s' "$PWD/${1#./}" ;; esac; }
disk() { stat -c %d "$1"; }

mkdir -p data/backups data/receipts
copy_dir=$(env_value BACKUP_COPY_DIR)
archive_dir=$(env_value RECEIPTS_ARCHIVE_DIR)
ftp_url=$(env_value BACKUP_FTP_URL)

echo "destinations:"
echo "  local: $PWD/data/backups (database only)"
if [ -n "$ftp_url" ]; then
  echo "  FTP:   $(echo "$ftp_url" | sed -E 's#//[^/@]*@#//#')"
else
  echo "  FTP:   off (BACKUP_FTP_URL)"
fi
# A bind-mounted folder that does not exist is created by docker on the main disk, so check first.
if [ -n "$copy_dir" ]; then
  copy_dir=$(abs "$copy_dir")
  if [ ! -d "$copy_dir" ]; then
    echo "BACKUP_COPY_DIR $copy_dir does not exist: mount the backup disk and create the folder first" >&2
    exit 1
  fi
  if [ "$(disk "$copy_dir")" = "$(disk data/backups)" ]; then
    echo "BACKUP_COPY_DIR $copy_dir is on the same disk as data/backups: is the backup disk mounted?" >&2
    exit 1
  fi
  echo "  HDD:   $copy_dir ($(df -h --output=avail "$copy_dir" | tail -1 | tr -d ' ') free)"
else
  echo "  HDD:   off (BACKUP_COPY_DIR)"
fi
if [ -n "$archive_dir" ]; then
  archive_dir=$(abs "$archive_dir")
  if [ ! -d "$archive_dir" ]; then
    echo "RECEIPTS_ARCHIVE_DIR $archive_dir does not exist: mount the archive disk and create the folder first" >&2
    exit 1
  fi
  if [ "$(disk "$archive_dir")" = "$(disk data/receipts)" ]; then
    echo "note: RECEIPTS_ARCHIVE_DIR $archive_dir is on the same disk as data/receipts (archive disk not mounted?)"
  fi
  echo "images:  data/receipts and $archive_dir"
else
  echo "images:  data/receipts (RECEIPTS_ARCHIVE_DIR off)"
fi
echo

since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "restarting db-backup..."
# recreate, so a changed ./.env or docker-compose.yml is used
compose up -d --force-recreate --no-deps db-backup

echo "waiting for the round to finish (the first one copies every image)..."
start=$SECONDS printed=0 last_note=$SECONDS
while :; do
  log=$(compose logs --no-log-prefix --since "$since" db-backup 2>&1 || true)
  n=0; [ -z "$log" ] || n=$(printf '%s\n' "$log" | grep -c '')
  if [ "$n" -gt "$printed" ]; then
    printf '%s\n' "$log" | tail -n +"$((printed + 1))" | sed 's/^/  | /'
    printed=$n last_note=$SECONDS
  fi
  printf '%s\n' "$log" | grep -q 'backup round done' && break
  state=$($SUDO docker inspect --format '{{.State.Status}}' financial-ai-db-backup 2>/dev/null || echo missing)
  if [ "$state" != running ]; then
    echo "db-backup is $state, not running; its log is above" >&2
    exit 1
  fi
  if [ $((SECONDS - last_note)) -ge 30 ]; then
    echo "  ... still running ($((SECONDS - start))s)"; last_note=$SECONDS
  fi
  sleep 3
done

echo
echo "status (Settings > Backup shows the same):"
failed=0
for t in local ftp1 copy; do
  ok=data/backups/status/$t.ok err=data/backups/status/$t.error
  [ "$t" = local ] || [ -f "data/backups/status/$t.target" ] || continue
  # the newer of .ok and .error is the result of this round
  if [ -f "$err" ] && { [ ! -f "$ok" ] || [ "$err" -nt "$ok" ]; }; then
    echo "  $t: FAILED $(cat "$err")"; failed=1
  elif [ -f "$ok" ]; then
    echo "  $t: ok $(cat "$ok")"
  else
    echo "  $t: no result"; failed=1
  fi
done
echo
ls -lh data/backups/financial-*.dump 2>/dev/null | tail -3 || true
exit $failed
