#!/bin/zsh
# ==============================================================================
# CTG Ministry Hub — Secured 1-Click Pre-Push Audit, Secret Scan & Push to GitHub
# ==============================================================================
set -e
setopt null_glob 2>/dev/null || true

cd "$(dirname "$0")"

echo ""
echo "=============================================================="
echo " 🛡️  CTG MINISTRY HUB — SECURED PUSH SA GITHUB (FIX59 — UNIFIED DIRECT AUTO-ENCODE, AUTO 2027 EXCEL & CLEAN MOBILE VIEW)"
echo "=============================================================="

if [ ! -d ".git" ]; then
  echo "❌ Error: Hindi git repository ang folder na ito ($(pwd))."
  echo "   Ilagay ang files sa loob ng iyong GitHub repo folder at patakbuhin muli."
  exit 1
fi

BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "main")
COMMIT_MSG="${1:-CTG Ministry Hub 2027 FINAL fix59_direct_encode_mobile $(date '+%Y-%m-%d %H:%M')}"

echo "🔍 [1/6] Checking Python syntax..."
python3 -m py_compile app.py baptismal_app.py marriage_app.py ui_components.py visitor_attendance.py data_management.py security_access.py baptismal/ai_encoder.py baptismal/google_drive.py baptismal/historical_records.py baptismal/registration.py templates/baptismal_certificate.py event_calendar.py parish_crm_inbox_helpers.py camera_prompts.py core/safe_storage.py core/system_health.py core/security_shield.py core/network_resilience.py core/memory_guard.py core/drive_storage_guard.py core/low_ram_excel.py
echo "✅ Syntax check passed!"

echo "🛡️  [2/6] Protecting secret & confidential local files from GitHub..."
for sec in ".env" ".streamlit/secrets.toml" "secrets.toml" "ctg_saved_config.json" "ctg_security_audit_log.json"; do
  if git ls-files --error-unmatch "$sec" >/dev/null 2>&1; then
    git rm --cached -q "$sec" || true
  fi
done

echo "🔎 [3/6] Scanning code for accidental API key / OAuth token leaks..."
python3 - <<'PYSCAN'
import os, re, sys
pats = [
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_\-]{25,}")),
    ("OAuth Client Secret", re.compile(r"GOCSPX-[0-9A-Za-z_\-]{15,}")),
    ("OAuth Refresh Token", re.compile(r"1//0[0-9A-Za-z_\-]{18,}")),
]
leaks = []
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in (".git", "venv", ".venv", "__pycache__", "2027_blank_folders_build", "baptismal_backups", "tests")]
    for fn in files:
        if not fn.endswith((".py", ".toml", ".json", ".sh", ".md", ".css")):
            continue
        if fn in ("secrets_baptismal_template.toml", "secrets.toml") or fn.startswith(".env"):
            continue
        fp = os.path.join(root, fn)
        try:
            txt = open(fp, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for lbl, pat in pats:
            if pat.search(txt):
                leaks.append(f"{lbl} sa {fp}")
if leaks:
    print("❌ NA-BLOCK ANG PUSH! May nakitang posibleng secret leak:")
    for lk in leaks:
        print("   -", lk)
    sys.exit(1)
print("✅ Secret leak scan passed — 0 leaked credentials!")
PYSCAN

echo "📦 [4/6] Staging & committing changes..."
git add -A
if git diff --cached --quiet; then
  echo "ℹ️  Walang bagong pagbabago para i-commit. Diretso na sa sync/push..."
else
  git commit -m "$COMMIT_MSG"
fi

echo "🔄 [5/6] Syncing with remote origin/$BRANCH..."
git pull --rebase --autostash origin "$BRANCH" || true

echo "☁️  [6/6] Pushing to GitHub (origin/$BRANCH)..."
git push -u origin "$BRANCH"

echo ""
echo "=============================================================="
echo " ✅ TAPOS NA! Matagumpay at ligtas na na-push sa GitHub ($BRANCH)!"
echo " ☁️  Awtomatikong mag-a-update ang Streamlit Cloud sa ilang segundo."
echo "=============================================================="

echo ""
read -r "ans?Pindutin ang ENTER para isara ang window..."
