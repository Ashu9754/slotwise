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
trial=$(docker compose run --detach --no-deps api)
trap 'docker rm --force "$trial" >/dev/null' EXIT
for _ in $(seq 30); do
  state=$(docker inspect "$trial" \
    --format '{{.State.Status}}, {{.State.Health.Status}}')
  [ "$state" = "running, starting" ] || break
  sleep 2
done
if [ "$state" != "running, healthy" ]; then
  docker logs --tail 30 "$trial"
  echo "$VERSION did not become healthy ($state). Nothing was changed." >&2
  exit 1
fi

if ! docker compose up -d --wait --wait-timeout 60; then
  [ -z "$old" ] || VERSION=$old docker compose up -d --wait
  echo "$VERSION failed. Running again: ${old:-nothing}" >&2
  exit 1
fi
echo "live: $VERSION (before: ${old:-nothing})"
