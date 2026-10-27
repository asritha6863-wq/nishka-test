#!/usr/bin/env bash
# pt.438 — ONE build for the whole backend: Python packages + the procurement web screens (procurement_web → dist).
# Render → backend service → Settings → Build Command:   bash build.sh        (Root Directory = backend)
#                                                   or:   cd backend && bash build.sh   (Root Directory = repo root)
# Node, npm and yarn are preinstalled in Render's Python runtime. Nothing is committed from dist/; this script produces it.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

echo "▶ python packages"
pip install -r requirements.txt

echo "▶ procurement web screens (Vite)"
cd procurement_web
if command -v yarn >/dev/null 2>&1; then
  yarn install --frozen-lockfile --non-interactive 2>/dev/null || yarn install --non-interactive
  yarn build
else
  npm ci 2>/dev/null || npm install
  npm run build
fi
cd "$HERE"
test -f procurement_web/dist/index.html && echo "✔ procurement_web/dist built $(python3 -c 'import json;print(json.load(open("procurement_web/dist/build-stamp.json"))["built_at"])')"
