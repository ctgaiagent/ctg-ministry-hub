# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/memory_guard.py — Anti-"Oh no." Memory Guard & Crash-Proof Recovery Utilities
==================================================================================
Prevents the two primary causes of Streamlit Community Cloud "Oh no." crashes:
1. Linux OOM kills when process RSS crosses Streamlit Cloud's 1 GB RAM limit
   (monitors /proc/self/statm with zero dependencies, trims large byte memos, and runs gc.collect()).
2. Unhandled exceptions escaping page routes (safely distinguishes real errors from
   Streamlit's internal RerunException / StopException control-flow signals).
"""

from __future__ import annotations

import gc
import os
import time
from typing import Any, Dict, Iterable, Optional

_LAST_TRIM_TS: float = 0.0


def get_process_rss_mb() -> float:
    """Returns current process Resident Set Size (RAM) in MB on Linux (/proc/self/statm), else 0.0."""
    try:
        if os.path.exists("/proc/self/statm"):
            with open("/proc/self/statm", "r", encoding="utf-8") as fh:
                parts = fh.read().split()
            if len(parts) >= 2:
                rss_pages = int(parts[1])
                page_size = os.sysconf("SC_PAGE_SIZE")
                return round((rss_pages * page_size) / (1024.0 * 1024.0), 1)
    except Exception:
        pass
    return 0.0


def is_streamlit_control_flow_exception(exc: BaseException) -> bool:
    """
    Returns True if `exc` is Streamlit's internal RerunException or StopException.
    MUST ALWAYS be re-raised so st.rerun() and st.stop() continue working normally!
    """
    cls = type(exc)
    name = getattr(cls, "__name__", "")
    mod = getattr(cls, "__module__", "") or ""
    if name in ("RerunException", "StopException", "ScriptControlException"):
        return True
    if "streamlit.runtime.scriptrunner" in mod and ("Rerun" in name or "Stop" in name):
        return True
    return False


def release_workbook_memory(wb: Any) -> None:
    """Explicitly closes an openpyxl Workbook and triggers garbage collection to prevent RAM spikes."""
    try:
        if wb is not None and hasattr(wb, "close"):
            wb.close()
    except Exception:
        pass
    try:
        gc.collect()
    except Exception:
        pass


def trim_heavy_memory_caches_if_needed(
    heavy_byte_dicts: Iterable[Dict[Any, Any]],
    rss_threshold_mb: float = 480.0,
    min_interval_sec: float = 15.0,
) -> bool:
    """
    Proactively clears large disposable byte caches (ZIP backups, Excel merge bytes, consolidation bytes)
    and runs gc.collect() before Streamlit Community Cloud hits its 1 GB OOM kill limit.
    Never touches the Master Census DataFrame or Google Drive files.
    """
    global _LAST_TRIM_TS
    now = time.monotonic()
    if (now - _LAST_TRIM_TS) < float(min_interval_sec):
        return False
    rss_mb = get_process_rss_mb()
    if rss_mb > 0.0 and rss_mb < float(rss_threshold_mb):
        return False
    _LAST_TRIM_TS = now
    if rss_mb >= float(rss_threshold_mb):
        for d in heavy_byte_dicts:
            if isinstance(d, dict):
                try:
                    d.clear()
                except Exception:
                    pass
        try:
            gc.collect()
        except Exception:
            pass
        return True
    return False
