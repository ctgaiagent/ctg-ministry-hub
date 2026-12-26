#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Remove NiceGUI Completely & Restore Clean Streamlit System
# ==============================================================================
set -e

cd "$(dirname "$0")"

echo ""
echo "=============================================================="
echo " 🧹 CLEANING NICEGUI & RESTORING PURE STREAMLIT SYSTEM"
echo "=============================================================="

echo "🛑 [1/5] Stopping any running NiceGUI process..."
pkill -f "nicegui_app/main.py" 2>/dev/null || true

echo "🗑️  [2/5] Removing nicegui_app/, .nicegui/, and temporary .bak files..."
rm -rf nicegui_app .nicegui 2>/dev/null || true
rm -f *.bak ui_components.py.bak app.py.bak baptismal_app.py.bak 2>/dev/null || true

if [ -d ".git" ]; then
  git rm -rf --ignore-unmatch nicegui_app .nicegui >/dev/null 2>&1 || true
fi

echo "📦 [3/5] Removing nicegui from requirements.txt (if present)..."
if [ -f "requirements.txt" ]; then
  python3 -c '
p = "requirements.txt"
lines = open(p, encoding="utf-8").read().splitlines()
cleaned = [l for l in lines if "nicegui" not in l.lower()]
if len(cleaned) != len(lines):
    open(p, "w", encoding="utf-8").write("\n".join(cleaned) + "\n")
    print("   Removed nicegui entry from requirements.txt")
else:
    print("   requirements.txt is already clean (no nicegui found).")
'
fi

echo "🐍 [4/5] Uninstalling nicegui from active Python virtual environment..."
if [ -x "./venv/bin/pip" ]; then
  ./venv/bin/pip uninstall -y nicegui >/dev/null 2>&1 || true
elif [ -x "./.venv/bin/pip" ]; then
  ./.venv/bin/pip uninstall -y nicegui >/dev/null 2>&1 || true
elif command -v pip >/dev/null 2>&1; then
  pip uninstall -y nicegui >/dev/null 2>&1 || true
fi

echo "🔍 [5/5] Verifying pure Streamlit files..."
python3 -m py_compile app.py baptismal_app.py marriage_app.py ui_components.py visitor_attendance.py data_management.py security_access.py camera_prompts.py

echo ""
echo "=============================================================="
echo " ✅ MALINIS NA! Tinanggal na ang NiceGUI at handa na ang Streamlit."
echo " ▶️  Para i-test locally:  streamlit run app.py"
echo " 🚀 Para i-push sa GitHub: ./push_now.sh "Remove NiceGUI and restore clean Streamlit""
echo "=============================================================="
