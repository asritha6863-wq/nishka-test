#!/usr/bin/env bash
# pt.438/439 — ONE build for the whole backend: Python packages + (only when needed) the procurement web screens.
# The compiled screens (procurement_web/dist) SHIP IN GIT, so Render's default Build Command (`pip install -r requirements.txt`)
# is enough; this script is the optional superset — Render → backend service → Settings → Build Command:
#     bash build.sh                 (Root Directory = backend)
#     cd backend && bash build.sh   (Root Directory = repo root)
# It recompiles the screens only if dist/ is missing or older than the source (Node/yarn are preinstalled in Render's Python runtime).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

echo "▶ python packages"
pip install -r requirements.txt

echo "▶ procurement web screens"
STATE="$(python3 -c 'import sys; sys.path.insert(0, "."); from helpers.build_info import proc_portal_build as p; i = p(); print("missing" if not i["has_dist"] else "stale" if i["stale"] else "fresh")' 2>/dev/null || echo unknown)"
if [ "$STATE" = "fresh" ]; then
  echo "✔ procurement_web/dist is fresh (built $(python3 -c 'import json;print(json.load(open("procurement_web/dist/build-stamp.json"))["built_at"])')) — nothing to compile"
else
  echo "… dist is $STATE → compiling (Vite)"
  cd procurement_web
  if command -v yarn >/dev/null 2>&1; then
    yarn install --frozen-lockfile --non-interactive 2>/dev/null || yarn install --non-interactive --ignore-engines
    yarn build
  else
    npm ci 2>/dev/null || npm install
    npm run build
  fi
  cd "$HERE"
  test -f procurement_web/dist/index.html && echo "✔ procurement_web/dist built $(python3 -c 'import json;print(json.load(open("procurement_web/dist/build-stamp.json"))["built_at"])')"
fi
