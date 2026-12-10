#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Minsanang Unzip (from ~/Downloads) + Replace + Git Push
# ==============================================================================
set -e

cd "$(dirname "$0")"

ZIP_FILE="$1"
if [ -z "$ZIP_FILE" ]; then
  ZIP_FILE=$(ls -t "$HOME/Downloads"/ctg_ministry_hub_*.zip 2>/dev/null | head -n 1 || true)
fi

if [ -z "$ZIP_FILE" ] || [ ! -f "$ZIP_FILE" ]; then
  echo "❌ Walang nakitang ctg_ministry_hub_*.zip sa ~/Downloads."
  echo "   Gamitin: ./deploy_zip_and_push.sh /path/to/ctg_ministry_hub_FINAL_2027_fix25.zip"
  exit 1
fi

echo "📦 Extracting: $ZIP_FILE"
unzip -o -q "$ZIP_FILE" -d . -x "__MACOSX/*" "*.DS_Store" ".env" ".streamlit/secrets.toml" "secrets.toml"
chmod +x push_now.sh push_now.command deploy_zip_and_push.sh 2>/dev/null || true

ZIP_BASE=$(basename "$ZIP_FILE" .zip)
./push_now.sh "Deploy $ZIP_BASE ($(date '+%Y-%m-%d %H:%M'))"
