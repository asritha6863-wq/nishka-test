#!/bin/bash
set -e

echo "=== Building Nishka One (Frontend + Backend) ==="

# 0. Export current database to sync file (so production gets latest data)
echo "--- Exporting database for production sync ---"
cd backend
python3 -c "
import json, os
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime

class Encoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, ObjectId): return str(obj)
        if isinstance(obj, datetime): return obj.isoformat()
        return super().default(obj)

client = MongoClient(os.environ.get('MONGO_URL', 'mongodb://localhost:27017'))
db = client[os.environ.get('DB_NAME', 'test_database')]

collections = [
    'users', 'branches', 'departments', 'forms', 'form_assignments',
    'designations', 'masters', 'module_permissions', 'rbac_permissions',
    'incentive_settings', 'settings', 'sops', 'scheme_incentives',
    'ticket_routing_settings', 'ticket_categories', 'sop_time_windows', 'additional_metrics',
    'sales_targets', 'publishing_templates',
    'ticket_visibility_settings', 'user_rbac_overrides', 'employee_module_overrides',
    'shifts', 'weekly_off_rules', 'holidays', 'leave_accrual_rules',
    'salary_grades', 'payroll_settings'
]

export = {}
for col in collections:
    docs = list(db[col].find({}))
    for d in docs:
        d.pop('_id', None)
    export[col] = docs
    print(f'  {col}: {len(docs)} docs')

with open('production_sync_data.json', 'w') as f:
    json.dump(export, f, cls=Encoder)

total = sum(len(v) for v in export.values())
print(f'Exported {total} documents for production sync')
client.close()
" || echo "WARN: Database export failed, using existing sync data"
cd ..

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
echo "--- Setting up icon fonts for production ---"
FONTS_DIR="backend/web-build/fonts"
mkdir -p "$FONTS_DIR"

FONT_SRC="backend/web-build/assets/node_modules/@expo/vector-icons/build/vendor/react-native-vector-icons/Fonts"
if [ -d "$FONT_SRC" ]; then
  for ttf_file in "$FONT_SRC"/*.ttf; do
    if [ -f "$ttf_file" ]; then
      basename=$(basename "$ttf_file")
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
  FONT_CSS='<style id="icon-fonts">'
  FONT_FAMILIES=("Ionicons" "MaterialCommunityIcons" "MaterialIcons" "FontAwesome" "Feather" "AntDesign" "Entypo")
  
  for font in "${FONT_FAMILIES[@]}"; do
    CLEAN_FILE="$FONTS_DIR/${font}.ttf"
    if [ -f "$CLEAN_FILE" ]; then
      FONT_CSS="${FONT_CSS}@font-face{font-family:'${font}';src:url('/fonts/${font}.ttf') format('truetype');font-weight:normal;font-style:normal;font-display:swap;}"
      echo "  Added @font-face for ${font}"
    fi
  done
  
  FONT_CSS="${FONT_CSS}</style>"
  
  PRELOAD_LINKS=""
  for font in "Ionicons" "MaterialCommunityIcons"; do
    if [ -f "$FONTS_DIR/${font}.ttf" ]; then
      PRELOAD_LINKS="${PRELOAD_LINKS}<link rel=\"preload\" href=\"/fonts/${font}.ttf\" as=\"font\" type=\"font/ttf\" crossorigin>"
    fi
  done
  
  sed -i '/<style id="icon-fonts">/,/<\/style>/d' "$INDEX_HTML"
  sed -i '/<link rel="preload".*fonts.*\.ttf/d' "$INDEX_HTML"
  sed -i '/<script id="font-preloader">/,/<\/script>/d' "$INDEX_HTML"
  sed -i '/<!-- Preload critical icon fonts/,/<\/style>/d' "$INDEX_HTML"
  
  sed -i "s|</title>|</title>${PRELOAD_LINKS}${FONT_CSS}|" "$INDEX_HTML"
  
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
# emergentintegrations lives on a private index; ensure it's installed for the AI assistant ("Ask Nishka")
pip install emergentintegrations --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/ || echo "WARN: emergentintegrations install failed — Ask Nishka AI will be disabled"

echo "=== Build complete ==="
