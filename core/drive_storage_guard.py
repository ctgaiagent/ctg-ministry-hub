# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/drive_storage_guard.py — Google Drive-First Lightweight Storage & Ephemeral Disk Pruner
============================================================================================
Keeps heavy archival storage on Google Drive so the Streamlit Cloud container and local disk
stay fast, lean, and never bloat:
- Automatically trims rolling encrypted local backups to 1 latest safety file after Drive sync.
- Prunes old per-week temporary `PWR_*.xlsx` working copies (keeps at most 2 recent copies).
- Cleans stale temporary files from `uploaded_pwr_files/`, `generated_certificates/`,
  `generated_marriage_certificates/`, and `downloads/` once synced to Google Drive.
- NEVER deletes core databases, templates, `.env`, or `secrets.toml`.
"""

from __future__ import annotations

import glob
import os
import time
from typing import Dict, List

_PROTECTED_CORE_BASENAMES = {
    "CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx",
    ".ctg_fast_census_df_cache.pkl",
    "CTG_PWR_2027_CONSOLIDATION.xlsx",
    "PWR. 2027 MASTER TEMPLATE (JAN. TO DEC. 2027) - UPDATED.xlsx",
    "CTG_Official_Baptismal_Certificate_Template_2027.xlsx",
    "CTG_Standard_Devotional_Prayer_Meeting_Template_2027.xlsx",
    "baptismal_local.db",
    "ctg_security_siem.db",
    "ctg_weekly_monitoring_records.json",
    "ctg_app_cloud_config.json",
    "ctg_live_notifications.json",
    "secrets.toml",
    ".env",
}


def _prune_pattern_keep_latest(pattern: str, keep_latest: int = 1) -> int:
    removed = 0
    try:
        matches = [p for p in glob.glob(pattern) if os.path.isfile(p)]
        matches = [p for p in matches if os.path.basename(p) not in _PROTECTED_CORE_BASENAMES]
        matches.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for old_p in matches[max(0, int(keep_latest)):]:
            try:
                os.remove(old_p)
                removed += 1
            except Exception:
                pass
    except Exception:
        pass
    return removed


def prune_local_ephemeral_storage(
    base_dir: str = ".",
    keep_backups: int = 1,
    keep_weekly_cache: int = 2,
    keep_generated: int = 3,
    stale_upload_age_sec: float = 600.0,
) -> Dict[str, int]:
    """
    Reclaims local container disk space by trimming disposable local copies whose authoritative
    versions already live on Google Drive. Safe to call after Drive sync or on startup.
    """
    stats = {
        "backups_removed": 0,
        "weekly_cache_removed": 0,
        "generated_removed": 0,
        "temp_uploads_removed": 0,
    }
    stats["backups_removed"] += _prune_pattern_keep_latest(
        os.path.join(base_dir, "ctg_secure_backups", "*.ctgenc"), keep_latest=keep_backups
    )
    stats["backups_removed"] += _prune_pattern_keep_latest(
        os.path.join(base_dir, "baptismal_backups", "*.enc.xlsx"), keep_latest=keep_backups
    )
    stats["weekly_cache_removed"] += _prune_pattern_keep_latest(
        os.path.join(base_dir, "PWR_*.xlsx"), keep_latest=keep_weekly_cache
    )
    for gen_dir in ("generated_certificates", "generated_marriage_certificates", "downloads"):
        stats["generated_removed"] += _prune_pattern_keep_latest(
            os.path.join(base_dir, gen_dir, "*"), keep_latest=keep_generated
        )

    up_dir = os.path.join(base_dir, "uploaded_pwr_files")
    if os.path.isdir(up_dir):
        now_ts = time.time()
        try:
            for fn in os.listdir(up_dir):
                fp = os.path.join(up_dir, fn)
                if not os.path.isfile(fp):
                    continue
                if (now_ts - os.path.getmtime(fp)) >= float(stale_upload_age_sec):
                    try:
                        os.remove(fp)
                        stats["temp_uploads_removed"] += 1
                    except Exception:
                        pass
        except Exception:
            pass
    return stats


def get_local_ephemeral_storage_mb(base_dir: str = ".") -> float:
    """Returns total MB currently used by local ephemeral backup/temp/cache files."""
    total_b = 0
    patterns: List[str] = [
        os.path.join(base_dir, "ctg_secure_backups", "*"),
        os.path.join(base_dir, "baptismal_backups", "*"),
        os.path.join(base_dir, "PWR_*.xlsx"),
        os.path.join(base_dir, "uploaded_pwr_files", "*"),
        os.path.join(base_dir, "generated_certificates", "*"),
        os.path.join(base_dir, "generated_marriage_certificates", "*"),
    ]
    for pat in patterns:
        for p in glob.glob(pat):
            if os.path.isfile(p) and os.path.basename(p) not in _PROTECTED_CORE_BASENAMES:
                try:
                    total_b += os.path.getsize(p)
                except Exception:
                    pass
    return round(total_b / (1024.0 * 1024.0), 2)
