#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Minsanang 1-Click Auto-Check, Commit & Push to GitHub
# ==============================================================================
set -e

cd "$(dirname "$0")"

echo ""
echo "=============================================================="
echo " 🚀 CTG MINISTRY HUB — MINSANANG PUSH SA GITHUB"
echo "=============================================================="

if [ ! -d ".git" ]; then
  echo "❌ Error: Hindi git repository ang folder na ito ($(pwd))."
  echo "   Ilagay ang files sa loob ng iyong GitHub repo folder at patakbuhin muli."
  exit 1
fi

BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "main")
COMMIT_MSG="${1:-CTG Ministry Hub 2027 FINAL fix51 — Direct Auto-Encode, Auto Attendance, Next Week & Mobile Icons $(date '+%Y-%m-%d %H:%M')}"

echo "🔍 [1/5] Checking Python syntax..."
python3 -m py_compile app.py baptismal_app.py marriage_app.py ui_components.py visitor_attendance.py data_management.py security_access.py baptismal/ai_encoder.py baptismal/google_drive.py baptismal/historical_records.py baptismal/registration.py templates/baptismal_certificate.py event_calendar.py parish_crm_inbox_helpers.py camera_prompts.py core/safe_storage.py core/system_health.py
echo "✅ Syntax check passed!"

echo "🛡️  [2/5] Protecting secret files from being pushed..."
for sec in ".env" ".streamlit/secrets.toml" "secrets.toml"; do
  if git ls-files --error-unmatch "$sec" >/dev/null 2>&1; then
    git rm --cached -q "$sec" || true
  fi
done

echo "📦 [3/5] Staging & committing changes..."
git add -A
if git diff --cached --quiet; then
  echo "ℹ️  Walang bagong pagbabago para i-commit. Diretso na sa sync/push..."
else
  git commit -m "$COMMIT_MSG"
fi

echo "🔄 [4/5] Syncing with remote origin/$BRANCH..."
git pull --rebase --autostash origin "$BRANCH" || true

echo "☁️  [5/5] Pushing to GitHub (origin/$BRANCH)..."
git push -u origin "$BRANCH"

echo ""
echo "=============================================================="
echo " ✅ TAPOS NA! Matagumpay na na-push sa GitHub ($BRANCH)!"
echo " ☁️  Awtomatikong mag-a-update ang Streamlit Cloud sa ilang segundo."
echo "=============================================================="

echo ""
read -r "ans?Pindutin ang ENTER para isara ang window..."
