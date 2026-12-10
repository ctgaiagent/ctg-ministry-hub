#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Minsanang Clean + Unzip (from ~/Downloads) + Replace + Push
# ==============================================================================
set -e

cd "$(dirname "$0")"

ZIP_FILE="$1"
if [ -z "$ZIP_FILE" ]; then
  ZIP_FILE=$(ls -t "$HOME/Downloads"/ctg_ministry_hub_*.zip 2>/dev/null | head -n 1 || true)
fi

if [ -z "$ZIP_FILE" ] || [ ! -f "$ZIP_FILE" ]; then
  echo "❌ Walang nakitang ctg_ministry_hub_*.zip sa ~/Downloads."
  echo "   Gamitin: ./deploy_zip_and_push.sh /path/to/ctg_ministry_hub_FINAL_2027_fix30.zip"
  exit 1
fi

echo "🧹 Cleaning leftover local test/temp upload caches..."
rm -rf pending_drive_uploads uploaded_pwr_files baptismal_backups downloads generated_certificates generated_marriage_certificates 2>/dev/null || true
rm -f ctg_ministry_internal_chat.json .ctg_bap_fix*_test_cleared .ctg_ops_fix*_test_cleared 2>/dev/null || true

echo "📦 Extracting: $ZIP_FILE"
unzip -o -q "$ZIP_FILE" -d . -x "__MACOSX/*" "*.DS_Store" ".env" ".streamlit/secrets.toml" "secrets.toml"
chmod +x push_now.sh push_now.command deploy_zip_and_push.sh 2>/dev/null || true

ZIP_BASE=$(basename "$ZIP_FILE" .zip)
./push_now.sh "Deploy $ZIP_BASE ($(date '+%Y-%m-%d %H:%M'))"
