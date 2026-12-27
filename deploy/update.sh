#!/usr/bin/env bash
# Bring the newest version from GitHub live: ./deploy/update.sh
set -euo pipefail
cd "$(dirname "$0")"

old=$(docker compose ps api --format '{{.Image}}' | cut -d: -f2)
[ -z "$old" ] || ./backup.sh
git pull --ff-only
VERSION=$(git rev-parse --short HEAD)
export VERSION
docker compose build api

# Try the new version beside the old one, which keeps running
if ! docker compose run --rm --no-deps -T api \
    python -c "from app.main import create_app; create_app()"; then
  echo "$VERSION does not start. Nothing was changed." >&2
  exit 1
fi

if docker compose up -d --wait --wait-timeout 60; then
  echo "live: $VERSION (before: ${old:-nothing})"
  exit 0
fi
docker compose logs --tail 30 api
if [ -n "$old" ]; then
  VERSION=$old docker compose up -d --wait
  echo "$VERSION is not healthy. $old is running again." >&2
fi
exit 1
