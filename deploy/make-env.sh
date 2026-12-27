#!/usr/bin/env bash
# Write deploy/.env with fresh secrets: ./deploy/make-env.sh app.example.com
set -euo pipefail
cd "$(dirname "$0")"
[ $# -eq 1 ] || { echo "usage: $0 <domain>" >&2; exit 1; }
[ ! -e .env ] || { echo ".env exists already; nothing changed." >&2; exit 1; }
umask 077
{
  echo "DOMAIN=$1"
  for name in DB_PASSWORD SESSION_SECRET WEBHOOK_SECRET; do
    echo "$name=$(openssl rand -hex 32)"
  done
} > .env
echo "Wrote deploy/.env, readable only by you."
