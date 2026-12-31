#!/usr/bin/env bash
# Deploy the latest main on the server: pull, update submodules, rebuild, wait until healthy.
#
#   deploy/deploy.sh            # profile tunnel (home server behind Cloudflare Tunnel)
#   deploy/deploy.sh public     # profile public (Caddy + Let's Encrypt)
#
# expense-api runs `alembic upgrade head` itself when it starts. Uses `docker-compose` when it is
# installed, otherwise `docker compose`; set COMPOSE to choose (e.g. COMPOSE="docker compose").
# Docker needs sudo on some machines: sudo is added when plain `docker` is not allowed (or set SUDO).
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
echo "using: ${SUDO:+$SUDO }$COMPOSE ($($SUDO $COMPOSE version --short 2>/dev/null || echo '?'))"

# Every container of the project running, and healthy where it has a healthcheck. docker-compose v1
# has no `up --wait`, so this polls `docker inspect` (works with both).
# Prints what it is still waiting for whenever that changes; on timeout leaves the service names of
# the containers that are not ready in $not_ready.
not_ready=""
wait_healthy() {
  local deadline=$((SECONDS + 300)) ids name svc status health bad last=""
  while :; do
    ids=$(compose ps -q)
    bad="" not_ready=""
    if [ -z "$ids" ]; then bad="  no containers"; else
      while read -r name svc status health; do
        [ "$status" = running ] && { [ -z "$health" ] || [ "$health" = healthy ]; } && continue
        bad="$bad  ${name#/}: $status${health:+ ($health)}"$'\n'
        not_ready="$not_ready $svc"
      done < <($SUDO docker inspect --format \
        '{{.Name}} {{index .Config.Labels "com.docker.compose.service"}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' $ids)
    fi
    [ -z "$bad" ] && return 0
    if [ "$bad" != "$last" ]; then echo "  waiting ($((SECONDS - deadline + 300))s):"; printf '%s' "$bad"; last=$bad; fi
    if [ $SECONDS -ge $deadline ]; then echo "not ready after 5 minutes:" >&2; printf '%s' "$bad" >&2; return 1; fi
    sleep 5
  done
}

# Files that are not in git. A missing file mounted as a volume makes docker create a directory instead.
missing=0
for f in .env expense-api/.env credentials.json; do
  if [ ! -f "$f" ]; then echo "missing file: $f" >&2; missing=1; fi
done
[ "$missing" = 0 ] || exit 1
# token.json is only for calls to gmail-service without a Bearer token (the chatbot / langgraph);
# expense-api sends each user's own token. Without it docker mounts an empty directory there.
if [ ! -f gmail-service/token.json ]; then
  echo "note: no gmail-service/token.json; the web app does not need it, the chatbot does" \
       "(docker compose --profile manual up --build gmail-auth)" >&2
fi

# The server should never carry local edits to tracked files: a pull on top of them can fail halfway.
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "the working tree has local changes; commit, stash or discard them first:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

before=$(git rev-parse --short HEAD)
git pull --ff-only
git submodule update --init --recursive
after=$(git rev-parse --short HEAD)
if [ "$before" = "$after" ]; then
  echo "already at $after; rebuilding anyway"
else
  echo "updating $before -> $after:"
  git log --oneline "$before..$after"
fi

compose up -d --build
echo "waiting for the services to be healthy..."
if ! wait_healthy; then
  echo "some services did not become healthy; recent logs:" >&2
  compose ps >&2
  for svc in $(printf '%s\n' $not_ready | sort -u); do
    echo "--- logs: $svc ---" >&2
    compose logs --tail 50 "$svc" >&2
  done
  exit 1
fi

compose ps
# old images from previous builds
$SUDO docker image prune -f >/dev/null
echo "deployed $after (profile $PROFILE)"
