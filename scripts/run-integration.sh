#!/usr/bin/env bash
#
# run-integration.sh — run the Nishka One LIVE integration tests.
#
# Normal `python -m pytest` only runs the fast, deterministic logic/source
# tests (data-dependent ones are skipped by tests/conftest.py). This script
# flips RUN_LIVE_DATA=1 so the *live* tests also run — they call the running
# backend on http://localhost:8001 and compare against whatever database the
# backend is connected to.
#
# ─────────────────────────────────────────────────────────────────────────────
#  USAGE
#     ./scripts/run-integration.sh                 # run ALL live tests
#     ./scripts/run-integration.sh tests/test_x.py # run one file
#     ./scripts/run-integration.sh -k velocity     # filter by keyword
#     ./scripts/run-integration.sh -y              # skip the confirmation prompt
#
#  POINT AT A STAGING DB (recommended — keeps production safe):
#     Most live tests call the running backend over HTTP, so they use whatever
#     DB the BACKEND was started with — NOT this script's env. To run against
#     staging, point the backend at it first, then run this script:
#       1) set MONGO_URL / DB_NAME in backend/.env to your staging Mongo
#       2) sudo supervisorctl restart backend
#       3) ./scripts/run-integration.sh
#     (The MONGO_URL/DB_NAME shown below are read from backend/.env for the
#      safety banner; the few tests that open Mongo directly also honour them.)
#
# ⚠️  SAFETY: with no override this runs against the SAME database the backend
#     uses (currently `nishka_production`). Some live tests CREATE / DELETE
#     records (tasks, forms, …) — i.e. they can mutate production data. Prefer
#     a staging MONGO_URL/DB_NAME, or only run read-only subsets.
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# Resolve repo paths from this script's location (works from anywhere).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/../backend" && pwd)"

# Figure out which DB the run will target (override > backend/.env).
ENV_FILE="${BACKEND_DIR}/.env"
TARGET_DB="${DB_NAME:-$(grep -E '^DB_NAME=' "${ENV_FILE}" 2>/dev/null | cut -d= -f2- || echo '?')}"
TARGET_MONGO="${MONGO_URL:-$(grep -E '^MONGO_URL=' "${ENV_FILE}" 2>/dev/null | cut -d= -f2- || echo '?')}"

# Separate our own flags (-y/--yes) from pytest args.
ASSUME_YES="${CONFIRM:-0}"
PYTEST_ARGS=()
for arg in "$@"; do
  case "${arg}" in
    -y|--yes) ASSUME_YES=1 ;;
    *) PYTEST_ARGS+=("${arg}") ;;
  esac
done

# Mask any user:password@ in the Mongo URL before showing it.
SAFE_MONGO="$(echo "${TARGET_MONGO%%\?*}" | sed -E 's#://[^/@]*@#://***:***@#')"

echo "──────────────────────────────────────────────────────────"
echo " Nishka One — LIVE integration tests (RUN_LIVE_DATA=1)"
echo "──────────────────────────────────────────────────────────"
echo " Backend dir : ${BACKEND_DIR}"
echo " Target DB   : ${TARGET_DB}"
echo " Mongo URL   : ${SAFE_MONGO}"
echo " Pytest args : ${PYTEST_ARGS[*]:-<all tests>}"
echo "──────────────────────────────────────────────────────────"

# Loud warning + confirmation when the target looks like production.
if [[ "${TARGET_DB}" == *prod* && "${ASSUME_YES}" != "1" ]]; then
  echo "⚠️  WARNING: '${TARGET_DB}' looks like PRODUCTION."
  echo "    Live tests may CREATE/DELETE real records. Prefer a staging DB:"
  echo "      MONGO_URL=... DB_NAME=nishka_staging ./scripts/run-integration.sh"
  echo ""
  read -r -p "    Type 'yes' to run against ${TARGET_DB} anyway: " reply
  if [[ "${reply}" != "yes" ]]; then
    echo "Aborted."
    exit 1
  fi
fi

# Make sure the backend is reachable before we start (most live tests hit it).
if ! curl -fsS -m 10 "http://localhost:8001/api/health" >/dev/null 2>&1; then
  echo "❌ Backend is not responding on http://localhost:8001 (start it first:"
  echo "   sudo supervisorctl restart backend)."
  exit 1
fi

cd "${BACKEND_DIR}"
echo "▶ Running live integration suite..."
RUN_LIVE_DATA=1 exec python -m pytest -p no:cacheprovider "${PYTEST_ARGS[@]}"
