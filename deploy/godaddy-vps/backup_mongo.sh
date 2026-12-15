#!/usr/bin/env bash
# Daily MongoDB backup (cron 02:00). Keeps 14 days in /var/backups/nishka. Copy them off the server too (see the guide).
set -euo pipefail
ENV=/opt/nishka/backend/.env
MONGO_URL="$(grep -E '^MONGO_URL=' "$ENV" | cut -d= -f2-)"
DB_NAME="$(grep -E '^DB_NAME=' "$ENV" | cut -d= -f2-)"
DIR=/var/backups/nishka
mkdir -p "$DIR"
STAMP="$(date +%Y-%m-%d_%H%M)"
mongodump --uri="$MONGO_URL" --db="$DB_NAME" --gzip --archive="$DIR/nishka_${STAMP}.archive.gz"
find "$DIR" -name 'nishka_*.archive.gz' -mtime +14 -delete
echo "$(date) backup ok: $DIR/nishka_${STAMP}.archive.gz"
