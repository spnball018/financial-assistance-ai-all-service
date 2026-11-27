#!/usr/bin/env bash
# Deploy the latest main on the server: pull, update submodules, rebuild, wait until healthy.
#
#   deploy/deploy.sh            # profile tunnel (home server behind Cloudflare Tunnel)
#   deploy/deploy.sh public     # profile public (Caddy + Let's Encrypt)
#
# expense-api runs `alembic upgrade head` itself when it starts. Docker needs sudo on some machines:
# set DOCKER="sudo docker" (it is picked automatically when plain `docker` is not allowed).
set -euo pipefail

PROFILE="${1:-tunnel}"
case "$PROFILE" in tunnel | public) ;; *) echo "profile must be tunnel or public, not '$PROFILE'" >&2; exit 2 ;; esac

cd "$(dirname "$0")/.."

if [ -z "${DOCKER:-}" ]; then
  if docker info >/dev/null 2>&1; then DOCKER=docker; else DOCKER="sudo docker"; fi
fi
compose() { $DOCKER compose --profile "$PROFILE" "$@"; }

# Files that are not in git. A missing file mounted as a volume makes docker create a directory instead.
missing=0
for f in .env expense-api/.env credentials.json gmail-service/token.json; do
  if [ ! -f "$f" ]; then echo "missing file: $f" >&2; missing=1; fi
done
[ "$missing" = 0 ] || exit 1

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

# --wait: return once every started service is healthy (or running, for those without a healthcheck)
if ! compose up -d --build --wait --wait-timeout 300; then
  echo "some services did not become healthy; recent logs:" >&2
  compose ps >&2
  compose logs --tail 50 expense-api >&2
  exit 1
fi

compose ps
# old images from previous builds
$DOCKER image prune -f >/dev/null
echo "deployed $after (profile $PROFILE)"
