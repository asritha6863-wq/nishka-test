#!/bin/bash
set -e

echo "=== Building Nishka One (Frontend + Backend) ==="

# 1. Try to build Expo web frontend (if it fails, use committed web-build)
echo "--- Installing frontend dependencies ---"
cd frontend
npm install || echo "WARN: Frontend npm install had issues, continuing..."

echo "--- Building Expo web app ---"
if EXPO_PUBLIC_BACKEND_URL="" npx expo export --platform web --output-dir ../backend/web-build 2>&1; then
  echo "--- Expo web build succeeded ---"
else
  echo "--- WARN: Expo web build failed, using pre-committed web-build ---"
fi

# 2. Install backend dependencies
echo "--- Installing backend dependencies ---"
cd ../backend
pip install -r requirements.txt

echo "=== Build complete ==="
