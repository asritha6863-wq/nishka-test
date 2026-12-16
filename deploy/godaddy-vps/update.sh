#!/usr/bin/env bash
# Put a new version live:  sudo bash /opt/nishka/deploy/godaddy-vps/update.sh
set -euo pipefail
APP_DIR=/opt/nishka
API_DOMAIN="$(grep -E '^PUBLIC_BASE_URL=' "$APP_DIR/backend/.env" | cut -d= -f2- | sed 's#https\?://##')"
/usr/local/bin/nishka-backup                      # a backup first, always
cd "$APP_DIR"
sudo -u nishka git pull --ff-only
sudo -u nishka backend/.venv/bin/pip install -r backend/requirements.txt
cd frontend
sudo -u nishka npm ci
sudo -u nishka env EXPO_PUBLIC_BACKEND_URL="https://${API_DOMAIN}" npx expo export -p web
systemctl restart nishka-backend
sleep 5
curl -fsS "https://${API_DOMAIN}/api/health" >/dev/null && echo "Updated and running." || { echo "Backend not answering: sudo journalctl -u nishka-backend -n 100"; exit 1; }
