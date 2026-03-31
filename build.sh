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

cd ..

# 2. Copy all icon font files to a reliable /fonts/ directory in web-build
# This avoids dependency on node_modules git tracking
echo "--- Setting up icon fonts for production ---"
FONTS_DIR="backend/web-build/fonts"
mkdir -p "$FONTS_DIR"

# Copy all icon font TTF files from the web-build assets
FONT_SRC="backend/web-build/assets/node_modules/@expo/vector-icons/build/vendor/react-native-vector-icons/Fonts"
if [ -d "$FONT_SRC" ]; then
  # Copy all font files with their original hash names
  for ttf_file in "$FONT_SRC"/*.ttf; do
    if [ -f "$ttf_file" ]; then
      # Get base name (e.g., Ionicons.hash.ttf)
      basename=$(basename "$ttf_file")
      # Also create a clean name version (e.g., Ionicons.ttf)
      clean_name=$(echo "$basename" | sed 's/\.[a-f0-9]\{32\}//')
      cp "$ttf_file" "$FONTS_DIR/$basename"
      cp "$ttf_file" "$FONTS_DIR/$clean_name"
    fi
  done
  echo "--- Copied $(ls -1 "$FONTS_DIR"/*.ttf 2>/dev/null | wc -l) font files to $FONTS_DIR ---"
else
  echo "--- WARN: Font source directory not found, checking for pre-existing fonts ---"
fi

# 3. Inject comprehensive @font-face CSS and font preloading into index.html
echo "--- Injecting font preloading into index.html ---"
INDEX_HTML="backend/web-build/index.html"
if [ -f "$INDEX_HTML" ]; then
  # Build comprehensive font-face CSS
  FONT_CSS='<style id="icon-fonts">'
  
  # Core fonts used by the app
  FONT_FAMILIES=("Ionicons" "MaterialCommunityIcons" "MaterialIcons" "FontAwesome" "Feather" "AntDesign" "Entypo")
  
  for font in "${FONT_FAMILIES[@]}"; do
    # Find the hashed filename
    HASHED_FILE=$(ls "$FONTS_DIR/${font}."*.ttf 2>/dev/null | grep -v "${font}.ttf$" | head -1)
    CLEAN_FILE="$FONTS_DIR/${font}.ttf"
    
    if [ -f "$CLEAN_FILE" ]; then
      FONT_CSS="${FONT_CSS}@font-face{font-family:'${font}';src:url('/fonts/${font}.ttf') format('truetype');font-weight:normal;font-style:normal;font-display:swap;}"
      echo "  Added @font-face for ${font}"
    fi
  done
  
  FONT_CSS="${FONT_CSS}</style>"
  
  # Build preload links for critical fonts
  PRELOAD_LINKS=""
  for font in "Ionicons" "MaterialCommunityIcons"; do
    if [ -f "$FONTS_DIR/${font}.ttf" ]; then
      PRELOAD_LINKS="${PRELOAD_LINKS}<link rel=\"preload\" href=\"/fonts/${font}.ttf\" as=\"font\" type=\"font/ttf\" crossorigin>"
    fi
  done
  
  # Remove any existing font injection (to avoid duplicates)
  sed -i '/<style id="icon-fonts">/,/<\/style>/d' "$INDEX_HTML"
  sed -i '/<link rel="preload".*fonts.*\.ttf/d' "$INDEX_HTML"
  sed -i '/<script id="font-preloader">/,/<\/script>/d' "$INDEX_HTML"
  # Also remove old-style font injection
  sed -i '/<!-- Preload critical icon fonts/,/<\/style>/d' "$INDEX_HTML"
  
  # Inject CSS font-face after <title> tag
  sed -i "s|</title>|</title>${PRELOAD_LINKS}${FONT_CSS}|" "$INDEX_HTML"
  
  # Inject JavaScript font preloader before </head>
  # This uses the FontFace API to load fonts before the Expo bundle runs
  FONT_JS='<script id="font-preloader">(function(){var f=["Ionicons","MaterialCommunityIcons","MaterialIcons","FontAwesome","Feather","AntDesign","Entypo"];f.forEach(function(n){try{var ff=new FontFace(n,"url(/fonts/"+n+".ttf)");ff.load().then(function(l){document.fonts.add(l)}).catch(function(){})}catch(e){}})})();</script>'
  sed -i "s|</head>|${FONT_JS}</head>|" "$INDEX_HTML"
  
  echo "--- Font preloading injected successfully ---"
else
  echo "--- WARN: index.html not found ---"
fi

# 4. Install backend dependencies
echo "--- Installing backend dependencies ---"
cd backend
pip install -r requirements.txt

echo "=== Build complete ==="
