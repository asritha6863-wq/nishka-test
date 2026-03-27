#!/bin/bash
set -e

echo "=== Building Nishka One (Frontend + Backend) ==="

# 1. Build Expo web frontend
echo "--- Installing frontend dependencies ---"
cd frontend
npm install

echo "--- Building Expo web app ---"
EXPO_PUBLIC_BACKEND_URL="" npx expo export --platform web --output-dir ../backend/web-build

# 2. Install backend dependencies
echo "--- Installing backend dependencies ---"
cd ../backend
pip install -r requirements.txt

echo "=== Build complete ==="
