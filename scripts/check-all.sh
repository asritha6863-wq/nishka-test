#!/usr/bin/env bash
# pt.358 — one command, every undefined-identifier guard rail:
#   • Expo app      — tsc TS2304 (frontend/scripts/check-undef.sh)
#   • Vite portal   — eslint no-undef + react/jsx-no-undef (erp-procurement-frontend/eslint.config.js)
#   • Backend       — pyflakes undefined names (F821)
# Exit 1 on the first failing guard. Run: bash scripts/check-all.sh   (or `yarn check:all` from frontend/)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FAIL=0

step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

step "Expo app — undeclared variables (TS2304)"
if ! bash "$ROOT/frontend/scripts/check-undef.sh"; then FAIL=1; fi

step "Vite procurement portal — eslint no-undef / jsx-no-undef"
if (cd "$ROOT/erp-procurement-frontend" && yarn -s lint:undef); then
  echo "[check-all] OK — portal SPA has no undefined identifiers."
else
  echo "[check-all] BLOCKED — fix the undefined identifiers above (missing import?)."; FAIL=1
fi

step "Backend — pyflakes undefined names (F821)"
PYFLAKES="${PYFLAKES:-/root/.venv/bin/pyflakes}"
[ -x "$PYFLAKES" ] || PYFLAKES="pyflakes"
OUT=$(cd "$ROOT/backend" && "$PYFLAKES" server.py routes helpers 2>/dev/null | grep -E "undefined name '" || true)
if [ -z "$OUT" ]; then
  echo "[check-all] OK — backend has no undefined names."
else
  echo "[check-all] BLOCKED — undefined names in the backend:"; echo "$OUT"; FAIL=1
fi

echo
if [ "$FAIL" -eq 0 ]; then echo "[check-all] ALL GUARDS PASSED"; else echo "[check-all] FAILED — see above"; fi
exit $FAIL
