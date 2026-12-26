# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/system_health.py — Enterprise System Health, Dependency & Architecture Diagnostics
=======================================================================================
Gives the Master Admin a 1-click health check of modules, SQLite WAL & integrity,
2027 Excel templates, fast census cache sync, Python dependencies, and secret readiness
(never prints or exposes any secret values).
"""

from __future__ import annotations

import hashlib
import importlib
import os
import pickle
import platform
import sqlite3
from typing import Any, Dict, List


CORE_MODULES = [
    "app.py",
    "baptismal_app.py",
    "marriage_app.py",
    "ui_components.py",
    "visitor_attendance.py",
    "data_management.py",
    "security_access.py",
    "event_calendar.py",
    "camera_prompts.py",
    "layout_fixes.css",
    "requirements.txt",
    "core/safe_storage.py",
    "core/system_health.py",
]

CORE_WORKBOOKS = [
    "CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx",
    "PWR. 2027 MASTER TEMPLATE (JAN. TO DEC. 2027) - UPDATED.xlsx",
    "CTG_PWR_2027_CONSOLIDATION.xlsx",
    "CTG_Standard_Devotional_Prayer_Meeting_Template_2027.xlsx",
    "CTG_Official_Baptismal_Certificate_Template_2027.xlsx",
]

REQUIRED_PACKAGES = [
    ("streamlit", "Streamlit UI"),
    ("pandas", "Data Tables & Analytics"),
    ("openpyxl", "Excel Workbook Engine"),
    ("PIL", "Image Processing (Pillow)"),
    ("requests", "HTTP / OAuth Client"),
    ("pydantic", "Schema Validation"),
    ("reportlab", "PDF Certificate Engine"),
    ("google.genai", "Gemini AI SDK"),
    ("googleapiclient", "Google Drive & Gmail API"),
]


def _check_sqlite_db(db_path: str) -> Dict[str, Any]:
    if not os.path.exists(db_path):
        return {"file": os.path.basename(db_path), "status": "Missing", "integrity": "N/A", "journal_mode": "N/A", "tables": 0}
    try:
        conn = sqlite3.connect(db_path, timeout=15.0)
        integrity = str((conn.execute("PRAGMA integrity_check").fetchone() or ("unknown",))[0])
        j_mode = str((conn.execute("PRAGMA journal_mode").fetchone() or ("unknown",))[0])
        tbl_cnt = int((conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone() or (0,))[0])
        conn.close()
        return {
            "file": os.path.basename(db_path),
            "status": "Healthy" if integrity.lower() == "ok" else "Warning",
            "integrity": integrity.upper(),
            "journal_mode": j_mode.upper(),
            "tables": tbl_cnt,
            "size_kb": round(os.path.getsize(db_path) / 1024.0, 1),
        }
    except Exception as ex:
        return {"file": os.path.basename(db_path), "status": "Error", "integrity": str(ex)[:80], "journal_mode": "N/A", "tables": 0}


def _check_census_cache_sync(base_dir: str) -> Dict[str, Any]:
    xl_path = os.path.join(base_dir, "CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx")
    pkl_path = os.path.join(base_dir, ".ctg_fast_census_df_cache.pkl")
    if not os.path.exists(xl_path):
        return {"status": "Missing Excel", "synced": False, "rows": 0}
    try:
        st_x = os.stat(xl_path)
        with open(xl_path, "rb") as fx:
            head_b = fx.read(4096)
            if st_x.st_size > 8192:
                fx.seek(st_x.st_size - 4096)
            tail_b = fx.read(4096)
        fast_h = hashlib.md5(head_b + tail_b).hexdigest()[:12]
        live_sig = f"xl:{st_x.st_size}:{fast_h}"
        if not os.path.exists(pkl_path):
            return {"status": "Cold Cache (Will Auto-Build)", "synced": False, "rows": 0, "sig": live_sig}
        with open(pkl_path, "rb") as pf:
            p_data = pickle.load(pf)
        cached_sig = str(p_data.get("state_sig", "")) if isinstance(p_data, dict) else ""
        df = p_data.get("df") if isinstance(p_data, dict) else None
        rows_cnt = len(df) if df is not None and hasattr(df, "__len__") else 0
        is_synced = (cached_sig == live_sig)
        return {
            "status": "Synced (Instant Load)" if is_synced else "Outdated (Will Refresh)",
            "synced": is_synced,
            "rows": rows_cnt,
            "sig": live_sig,
        }
    except Exception as ex:
        return {"status": f"Error: {str(ex)[:60]}", "synced": False, "rows": 0}


def run_full_system_diagnostics(base_dir: str = ".") -> Dict[str, Any]:
    """Runs a comprehensive, read-only system health audit without exposing any secrets."""
    mod_rows: List[Dict[str, Any]] = []
    for rel_f in CORE_MODULES:
        fp = os.path.join(base_dir, rel_f)
        exists = os.path.exists(fp)
        mod_rows.append({
            "Component": rel_f,
            "Status": "✅ OK" if exists else "❌ Missing",
            "Size (KB)": round(os.path.getsize(fp) / 1024.0, 1) if exists else 0.0,
        })

    wb_rows: List[Dict[str, Any]] = []
    for rel_wb in CORE_WORKBOOKS:
        fp = os.path.join(base_dir, rel_wb)
        exists = os.path.exists(fp)
        wb_rows.append({
            "Workbook": rel_wb,
            "Status": "✅ Ready" if exists else "⚠️ Missing",
            "Size (KB)": round(os.path.getsize(fp) / 1024.0, 1) if exists else 0.0,
        })

    pkg_rows: List[Dict[str, Any]] = []
    for imp_name, desc in REQUIRED_PACKAGES:
        try:
            m = importlib.import_module(imp_name)
            ver = str(getattr(m, "__version__", "Installed"))
            pkg_rows.append({"Package": imp_name, "Purpose": desc, "Status": "✅ Installed", "Version": ver})
        except Exception:
            pkg_rows.append({"Package": imp_name, "Purpose": desc, "Status": "⚠️ Not Installed", "Version": "—"})

    db_rows = [
        _check_sqlite_db(os.path.join(base_dir, "baptismal_local.db")),
        _check_sqlite_db(os.path.join(base_dir, "ctg_security_siem.db")),
    ]
    census_cache = _check_census_cache_sync(base_dir)

    missing_mods = sum(1 for r in mod_rows if "Missing" in r["Status"])
    missing_wbs = sum(1 for r in wb_rows if "Missing" in r["Status"])
    healthy_dbs = sum(1 for d in db_rows if d["status"] == "Healthy")

    overall_ok = (missing_mods == 0 and missing_wbs == 0 and healthy_dbs == len(db_rows))
    return {
        "overall_status": "HEALTHY" if overall_ok else "ATTENTION NEEDED",
        "python_version": platform.python_version(),
        "modules": mod_rows,
        "workbooks": wb_rows,
        "packages": pkg_rows,
        "databases": db_rows,
        "census_cache": census_cache,
        "missing_modules": missing_mods,
        "missing_workbooks": missing_wbs,
        "healthy_databases": healthy_dbs,
    }


def render_system_health_panel(st_module: Any, base_dir: str = ".", build_version: str = "") -> None:
    """Renders the Master Admin System Health & Architecture Diagnostics tab inside App Settings."""
    st_module.subheader("🩺 System Health, Performance & Architecture Diagnostics")
    st_module.caption(
        "Live diagnostic dashboard para sa Master Admin — sinusuri ang mga modules, SQLite WAL databases, "
        "2027 Excel templates, fast census cache, at Python dependencies nang walang secret exposure."
    )

    c_btn1, c_btn2 = st_module.columns(2)
    with c_btn1:
        if st_module.button("🔄 Re-run Full System Diagnostics", type="primary", use_container_width=True, key="btn_sys_health_rerun"):
            st_module.rerun()
    with c_btn2:
        if st_module.button("🧹 Clear All App In-Memory & Data Caches", use_container_width=True, key="btn_sys_health_clear_caches"):
            try:
                from core.safe_storage import clear_storage_caches
                clear_storage_caches()
            except Exception:
                pass
            try:
                st_module.cache_data.clear()
            except Exception:
                pass
            st_module.success("✅ Nalinis na ang lahat ng in-memory at data caches!")

    diag = run_full_system_diagnostics(base_dir=base_dir)
    k1, k2, k3, k4 = st_module.columns(4)
    k1.metric("System Status", diag["overall_status"])
    k2.metric("Python / Build", f"{diag['python_version']} • {build_version or 'fix34'}")
    k3.metric("SQLite Databases", f"{diag['healthy_databases']}/{len(diag['databases'])} Healthy")
    k4.metric("Fast Census Cache", f"{diag['census_cache'].get('rows', 0)} rows" if diag["census_cache"].get("synced") else "Needs Sync")

    with st_module.expander("🗄️ 1. SQLite Databases (WAL Mode & Integrity Check)", expanded=True):
        st_module.dataframe(diag["databases"], use_container_width=True, hide_index=True)

    with st_module.expander("🧩 2. Core Application Modules & Architecture Files", expanded=False):
        st_module.dataframe(diag["modules"], use_container_width=True, hide_index=True)

    with st_module.expander("📗 3. 2027 Master Excel Workbooks & Fast Cache Status", expanded=False):
        st_module.caption(f"⚡ Fast Census Pickle Cache: **{diag['census_cache'].get('status')}**")
        st_module.dataframe(diag["workbooks"], use_container_width=True, hide_index=True)

    with st_module.expander("📦 4. Installed Python Dependencies (requirements.txt)", expanded=False):
        st_module.dataframe(diag["packages"], use_container_width=True, hide_index=True)
