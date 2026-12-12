# ⛪ CTG Ministry Hub (2027 Edition — Pure Streamlit)

Official Ministry Operations, Parish Census, Sacramental Certification, and AI-Assisted Reporting Platform for the **Church of the Temple of God (CTG)**.

## Quick Start (Local macOS / VS Code)
```zsh
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Automated Verification Tests
```zsh
python3 -m unittest discover -s tests -v
```

## One-Click Deployment to GitHub & Streamlit Cloud
- **Unzip latest build from `~/Downloads` + Clean + Push:** `./deploy_zip_and_push.sh`
- **Push current VS Code edits immediately:** `./push_now.sh "Your update message"` (or double-click `push_now.command`)

## Modular System Architecture
- `app.py` — Main Streamlit hub, authentication, RBAC, Weekly Report, Outreach, Devotional, and Census workflows
- `ui_components.py` + `layout_fixes.css` + `.streamlit/config.toml` — Unified dark navy & gold responsive theme
- `core/safe_storage.py` — Thread-safe, atomic JSON writes & mtime-cached file readers
- `core/system_health.py` — Master Admin live diagnostics & dependency/database health checks
- `baptismal_app.py` & `baptismal/` — Sacramental Baptismal Registry, BOOK 1–9 archive, AI/OCR encoder, & Google Drive sync
- `marriage_app.py` & `marriage/` — Master Admin Marriage Records & Certification system
- `event_calendar.py` — Church Event Calendar & Live Member Birthdays Directory (all 10 parishes, `.ics` & `.xlsx` export)
- `visitor_attendance.py` — Combined 2027 Visitor & Inactive Attendance summary portal
- `data_management.py` & `security_access.py` — Master Admin Data Management Center & RBAC Governance
- `camera_prompts.py` — Taglish camera & document capture feedback prompts
- `templates/` — Official 2027 A4 PDF, Excel, and PSD certificate renderers
- `tests/` — Automated unit & regression test suite

See `ARCHITECTURE.md` for guidelines on adding new modules cleanly.
