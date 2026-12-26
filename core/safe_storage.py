# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/safe_storage.py — Crash-Safe Atomic JSON/File I/O & In-Memory Mtime Cache
==============================================================================
Prevents partial/corrupted JSON files during concurrent parish submissions or
container restarts, and eliminates redundant disk reads on every Streamlit rerun.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from typing import Any, Dict, Tuple

_STORAGE_LOCK = threading.RLock()
_JSON_MEMO: Dict[str, Tuple[Tuple[int, int], Any]] = {}
_TEXT_MEMO: Dict[str, Tuple[Tuple[int, int], str]] = {}


def _file_sig(path: str) -> Tuple[int, int]:
    st = os.stat(path)
    return (int(st.st_mtime_ns), int(st.st_size))


def cached_read_text(path: str, default: str = "") -> str:
    """Reads a UTF-8 text file with automatic (mtime_ns, size) in-memory caching."""
    if not path or not os.path.exists(path):
        return default
    try:
        sig = _file_sig(path)
        with _STORAGE_LOCK:
            hit = _TEXT_MEMO.get(path)
            if hit is not None and hit[0] == sig:
                return hit[1]
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
        with _STORAGE_LOCK:
            _TEXT_MEMO[path] = (sig, content)
        return content
    except Exception:
        return default


def cached_read_json(path: str, default: Any = None) -> Any:
    """Reads a JSON file safely with automatic (mtime_ns, size) in-memory caching."""
    fallback = {} if default is None else copy.deepcopy(default)
    if not path or not os.path.exists(path):
        return fallback
    try:
        sig = _file_sig(path)
        with _STORAGE_LOCK:
            hit = _JSON_MEMO.get(path)
            if hit is not None and hit[0] == sig:
                return copy.deepcopy(hit[1])
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        with _STORAGE_LOCK:
            _JSON_MEMO[path] = (sig, data)
        return copy.deepcopy(data)
    except Exception:
        return fallback


def atomic_write_json(path: str, data: Any, indent: int = 2) -> bool:
    """Atomically writes JSON via a same-directory temp file + os.replace() under an RLock."""
    if not path:
        return False
    abs_path = os.path.abspath(path)
    parent_dir = os.path.dirname(abs_path) or "."
    os.makedirs(parent_dir, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=indent)
    with _STORAGE_LOCK:
        tmp_path = ""
        try:
            fd, tmp_path = tempfile.mkstemp(prefix=".ctg_tmp_", suffix=".json", dir=parent_dir)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, abs_path)
            sig = _file_sig(abs_path)
            _JSON_MEMO[path] = (sig, copy.deepcopy(data))
            _JSON_MEMO[abs_path] = (sig, copy.deepcopy(data))
            return True
        except Exception:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            return False


def clear_storage_caches() -> None:
    """Clears in-memory text and JSON read caches."""
    with _STORAGE_LOCK:
        _JSON_MEMO.clear()
        _TEXT_MEMO.clear()


def atomic_write_bytes(path: str, payload: bytes) -> bool:
    """Atomically writes raw bytes via same-directory temp file + os.replace() under _STORAGE_LOCK."""
    if not path:
        return False
    abs_path = os.path.abspath(path)
    parent_dir = os.path.dirname(abs_path) or "."
    os.makedirs(parent_dir, exist_ok=True)
    with _STORAGE_LOCK:
        tmp_path = ""
        try:
            fd, tmp_path = tempfile.mkstemp(prefix=".ctg_bin_", suffix=".tmp", dir=parent_dir)
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, abs_path)
            return True
        except Exception:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            return False
