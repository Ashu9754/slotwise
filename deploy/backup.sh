#!/usr/bin/env bash
# Save the database to ~/backups and keep the newest 14 files
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ~/backups
file=~/backups/slotwise-$(date +%F-%H%M%S).dump
docker compose exec -T db pg_dump -U slotwise -Fc slotwise > "$file.part"
mv "$file.part" "$file"
ls -1t ~/backups/slotwise-*.dump | tail -n +15 | xargs -r rm --
echo "saved $file"
