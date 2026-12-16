# Nishka One on a GoDaddy VPS

Everything on one GoDaddy server: the web app (nginx), the backend (Python, always running) and MongoDB.
Files in this folder: `setup_server.sh` (one-time setup), `update.sh` (put a new version live), `backup_mongo.sh` (daily backup),
`nishka-backend.service`, `nginx-nishka.conf`, `env.example`.

## 1. Buy and prepare the VPS (GoDaddy)
- Product: **VPS hosting**, operating system **Ubuntu 22.04 or 24.04**, at least **2 vCPU, 4 GB RAM, 80 GB disk** (8 GB RAM if many users).
- In the GoDaddy VPS panel: note the **IP address**, set the root password / add your **SSH key**.
- Sign in: `ssh root@<VPS-IP>` and make a sudo user if GoDaddy did not (`adduser deploy && usermod -aG sudo deploy`).

## 2. Domain (GoDaddy → My Products → your domain → DNS)
Add two **A records** pointing to the VPS IP (TTL 600):
| Type | Name | Value |
|---|---|---|
| A | `app` | `<VPS-IP>` |
| A | `api` | `<VPS-IP>` |
Wait until `ping app.yourdomain.com` answers with the VPS IP (10–60 minutes).

## 3. Database user (on the VPS, after MongoDB is installed by the script, or install it first with step 4 and come back)
```bash
mongosh
use admin
db.createUser({user: "admin", pwd: "A-LONG-ADMIN-PASSWORD", roles: ["root"]})
use nishka_one
db.createUser({user: "nishka_app", pwd: "A-LONG-APP-PASSWORD", roles: [{role: "readWrite", db: "nishka_one"}]})
exit
```
Then switch on password checking: edit `/etc/mongod.conf`, add
```yaml
security:
  authorization: enabled
```
and `sudo systemctl restart mongod`. MongoDB listens only on 127.0.0.1 (nobody outside can reach it).

## 4. Run the setup
```bash
sudo apt-get update && sudo apt-get install -y git
git clone <repo url> /tmp/nishka && cd /tmp/nishka/deploy/godaddy-vps
nano setup_server.sh         # fill in APP_DOMAIN, API_DOMAIN, REPO_URL, BRANCH, ADMIN_EMAIL
bash setup_server.sh         # 1st run: installs everything and creates /opt/nishka/backend/.env, then stops
sudo nano /opt/nishka/backend/.env    # fill it in (see below)
bash setup_server.sh         # 2nd run: builds the app, starts the backend, nginx, https, firewall, backups
```
**`.env`:** copy every secret from the current server (Render → backend service → Environment). `PII_KEY` must be exactly the
same, otherwise encrypted personal data cannot be read. Use the `nishka_app` password from step 3 in `MONGO_URL`.
`SAFETY_MODE=false`, and do not set `HR_DEV_SHOW_CODE`.

## 5. Move the existing data (from the current database)
On the VPS (do it at a quiet time; stop users writing meanwhile):
```bash
mongodump --uri="<CURRENT MONGO_URL>" --db=<CURRENT DB_NAME> --gzip --archive=/tmp/nishka_move.archive.gz
mongorestore --uri="mongodb://nishka_app:<APP-PASSWORD>@127.0.0.1:27017/nishka_one?authSource=nishka_one" \
  --nsFrom="<CURRENT DB_NAME>.*" --nsTo="nishka_one.*" --gzip --archive=/tmp/nishka_move.archive.gz
sudo systemctl restart nishka-backend
```
Uploaded files kept in the database (GridFS `file_store`) move with it. Files kept in the external storage (EMERGENT key) stay there.

## 6. Check
- `https://api.yourdomain.com/api/health` answers, and `https://app.yourdomain.com` opens and signs in.
- The 10-minute check in `NISHKA_CHANGES_README.md` (employee, Department Head, IC, Chairman, Arabic).
- Logs: `sudo journalctl -u nishka-backend -f`   ·   nginx: `sudo tail -f /var/log/nginx/error.log`

## 7. Every day / every release
- **New version:** merge into `main` on GitHub, then on the VPS `sudo bash /opt/nishka/deploy/godaddy-vps/update.sh`
  (takes a backup, pulls, installs, rebuilds the web app, restarts, checks health).
- **Backups:** daily at 02:00 into `/var/backups/nishka` (14 days kept). Also copy them **off the server** once a day or week
  (another server, Google Drive / OneDrive with `rclone`, or download): a backup on the same disk does not help if the server is lost.
  Restore: `mongorestore --uri="<MONGO_URL>" --gzip --archive=/var/backups/nishka/<file> --drop`
- **Security updates:** `sudo apt-get update && sudo apt-get upgrade -y` monthly (or turn on `unattended-upgrades`).
- **https** renews by itself (certbot). Check: `sudo certbot renew --dry-run`.

## Notes
- The backend runs with **one worker** on purpose: reminders, alerts and budget checks run inside it; two workers would send them twice.
- The phone app (if published) must be built with `EXPO_PUBLIC_BACKEND_URL=https://api.yourdomain.com`.
- Server too slow / memory full during `npm ci` or the web build: add swap (`sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`).
