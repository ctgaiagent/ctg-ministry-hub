#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Minsanang Clean (incl. NiceGUI) + Unzip + Replace + Push
# ==============================================================================
set -e
setopt null_glob 2>/dev/null || true

cd "$(dirname "$0")"

ZIP_FILE="$1"
if [ -z "$ZIP_FILE" ]; then
  ZIP_FILE=$(ls -t "$HOME/Downloads"/ctg_ministry_hub_*.zip 2>/dev/null | head -n 1 || true)
fi

if [ -z "$ZIP_FILE" ] || [ ! -f "$ZIP_FILE" ]; then
  echo "❌ Walang nakitang ctg_ministry_hub_*.zip sa ~/Downloads."
  echo "   Gamitin: ./deploy_zip_and_push.sh /path/to/ctg_ministry_hub_FINAL_2027_fix57_transferred_ofw_indoc.zip"
  exit 1
fi

echo "🛑 Stopping any running NiceGUI process & removing nicegui_app / .nicegui..."
pkill -f "nicegui_app/main.py" 2>/dev/null || true
rm -rf nicegui_app .nicegui 2>/dev/null || true
rm -f *.bak ui_components.py.bak app.py.bak baptismal_app.py.bak 2>/dev/null || true
if [ -d ".git" ]; then
  git rm -rf --ignore-unmatch nicegui_app .nicegui >/dev/null 2>&1 || true
fi
if [ -f "requirements.txt" ]; then
  python3 -c '
p = "requirements.txt"
lines = open(p, encoding="utf-8").read().splitlines()
cleaned = [l for l in lines if "nicegui" not in l.lower()]
if len(cleaned) != len(lines):
    open(p, "w", encoding="utf-8").write("\n".join(cleaned) + "\n")
'
fi
if [ -x "./venv/bin/pip" ]; then
  ./venv/bin/pip uninstall -y nicegui >/dev/null 2>&1 || true
elif [ -x "./.venv/bin/pip" ]; then
  ./.venv/bin/pip uninstall -y nicegui >/dev/null 2>&1 || true
fi

echo "🧹 Cleaning leftover local test/temp upload caches..."
rm -rf pending_drive_uploads uploaded_pwr_files baptismal_backups downloads generated_certificates generated_marriage_certificates 2>/dev/null || true
rm -f ctg_ministry_internal_chat.json .ctg_bap_fix*_test_cleared .ctg_ops_fix*_test_cleared 2>/dev/null || true

echo "📦 Extracting: $ZIP_FILE"
unzip -o -q "$ZIP_FILE" -d . -x "__MACOSX/*" "*.DS_Store" ".env" ".streamlit/secrets.toml" "secrets.toml"
chmod +x push_now.sh push_now.command deploy_zip_and_push.sh cleanup_nicegui_and_restore_streamlit.sh 2>/dev/null || true

ZIP_BASE=$(basename "$ZIP_FILE" .zip)
./push_now.sh "Deploy $ZIP_BASE — clean Streamlit only (NiceGUI removed)"
