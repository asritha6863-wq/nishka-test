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
  
  # Inject @font-face declarations for icon fonts into index.html
  echo "--- Injecting font preloading into index.html ---"
  IONICONS_PATH=$(find ../backend/web-build/assets -name "Ionicons*.ttf" 2>/dev/null | head -1 | sed 's|.*/web-build||')
  MCI_PATH=$(find ../backend/web-build/assets -name "MaterialCommunityIcons*.ttf" 2>/dev/null | head -1 | sed 's|.*/web-build||')
  
  if [ -n "$IONICONS_PATH" ]; then
    FONT_CSS="<style>@font-face{font-family:'Ionicons';src:url('${IONICONS_PATH}') format('truetype');font-weight:normal;font-style:normal;}"
    if [ -n "$MCI_PATH" ]; then
      FONT_CSS="${FONT_CSS}@font-face{font-family:'MaterialCommunityIcons';src:url('${MCI_PATH}') format('truetype');font-weight:normal;font-style:normal;}"
    fi
    FONT_CSS="${FONT_CSS}</style>"
    sed -i "s|<title>Nishka One</title>|<title>Nishka One</title>${FONT_CSS}|" ../backend/web-build/index.html
    echo "--- Font preloading injected ---"
  fi
else
  echo "--- WARN: Expo web build failed, using pre-committed web-build ---"
fi

# 2. Install backend dependencies
echo "--- Installing backend dependencies ---"
cd ../backend
pip install -r requirements.txt

echo "=== Build complete ==="
