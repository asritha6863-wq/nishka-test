#!/usr/bin/env bash
# Nishka One on a GoDaddy VPS (Ubuntu 22.04 or 24.04) — one-time setup.
# Run as a user with sudo:   bash setup_server.sh
# Before running: point the DNS A records of APP_DOMAIN and API_DOMAIN to this server's IP (GoDaddy → Domain → DNS).
set -euo pipefail

# ------------------------------------------------------------------ fill these in
APP_DOMAIN="app.example.com"        # the web app address
API_DOMAIN="api.example.com"        # the backend address
REPO_URL="https://github.com/OWNER/REPO.git"
BRANCH="main"
ADMIN_EMAIL="it@example.com"        # for the free https certificate (Let's Encrypt)
APP_DIR="/opt/nishka"
# ------------------------------------------------------------------

if [[ "$APP_DOMAIN" == "app.example.com" || "$REPO_URL" == *OWNER* ]]; then
  echo "Edit the values at the top of this file first (domains, repo, e-mail)."; exit 1
fi

echo "== 1. System packages"
sudo apt-get update
sudo apt-get install -y git curl gnupg nginx python3-venv python3-pip certbot python3-certbot-nginx ufw
if ! command -v node >/dev/null || [[ "$(node -v | cut -c2- | cut -d. -f1)" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

echo "== 2. MongoDB 8.0 (listens on this server only)"
if ! command -v mongod >/dev/null; then
  CODENAME="$(. /etc/os-release && echo "$VERSION_CODENAME")"   # jammy (22.04) or noble (24.04)
  curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | sudo gpg --dearmor -o /usr/share/keyrings/mongodb-server-8.0.gpg
  echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu ${CODENAME}/mongodb-org/8.0 multiverse" \
    | sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list
  sudo apt-get update && sudo apt-get install -y mongodb-org
fi
sudo systemctl enable --now mongod

echo "== 3. A system user and the code"
id nishka >/dev/null 2>&1 || sudo useradd --system --create-home --home-dir /home/nishka --shell /usr/sbin/nologin nishka
if [[ ! -d "$APP_DIR/.git" ]]; then
  sudo git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi
sudo chown -R nishka:nishka "$APP_DIR"

echo "== 4. Backend (Python)"
sudo -u nishka python3 -m venv "$APP_DIR/backend/.venv"
sudo -u nishka "$APP_DIR/backend/.venv/bin/pip" install --upgrade pip
sudo -u nishka "$APP_DIR/backend/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"
if [[ ! -f "$APP_DIR/backend/.env" ]]; then
  sudo cp "$APP_DIR/deploy/godaddy-vps/env.example" "$APP_DIR/backend/.env"
  sudo chown nishka:nishka "$APP_DIR/backend/.env"; sudo chmod 600 "$APP_DIR/backend/.env"
  echo ">> Now edit $APP_DIR/backend/.env (copy the secrets from the current server), then run this script again."; exit 0
fi

echo "== 5. Frontend (web build)"
cd "$APP_DIR/frontend"
sudo -u nishka npm ci
sudo -u nishka env EXPO_PUBLIC_BACKEND_URL="https://${API_DOMAIN}" npx expo export -p web

echo "== 6. Backend service (starts on boot, restarts if it stops)"
sudo cp "$APP_DIR/deploy/godaddy-vps/nishka-backend.service" /etc/systemd/system/nishka-backend.service
sudo systemctl daemon-reload
sudo systemctl enable --now nishka-backend

echo "== 7. nginx (web app + backend)"
sed -e "s/APP_DOMAIN/${APP_DOMAIN}/g" -e "s/API_DOMAIN/${API_DOMAIN}/g" -e "s#APP_DIR#${APP_DIR}#g" \
  "$APP_DIR/deploy/godaddy-vps/nginx-nishka.conf" | sudo tee /etc/nginx/sites-available/nishka >/dev/null
sudo ln -sf /etc/nginx/sites-available/nishka /etc/nginx/sites-enabled/nishka
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

echo "== 8. Firewall: only SSH, http, https"
sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw --force enable

echo "== 9. https certificates (free, renew by themselves)"
sudo certbot --nginx --non-interactive --agree-tos -m "$ADMIN_EMAIL" -d "$APP_DOMAIN" -d "$API_DOMAIN" --redirect

echo "== 10. Daily database backup at 02:00 (keeps 14 days)"
sudo install -m 750 "$APP_DIR/deploy/godaddy-vps/backup_mongo.sh" /usr/local/bin/nishka-backup
echo "0 2 * * * root /usr/local/bin/nishka-backup >> /var/log/nishka-backup.log 2>&1" | sudo tee /etc/cron.d/nishka-backup >/dev/null

echo
echo "Done. Web app: https://${APP_DOMAIN}   Backend health: https://${API_DOMAIN}/api/health"
echo "Logs: sudo journalctl -u nishka-backend -f"
