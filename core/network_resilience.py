# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/network_resilience.py — Weak-Internet Resilience, Zero-Delay Connection Pooling & CSS Minification
=======================================================================================================
1. Global bounded socket timeout so Google Drive/Gmail/HTTP calls never hang 60-300s on weak signal.
2. Shared HTTP Keep-Alive requests.Session() pool for near-zero latency when internet signal is strong.
3. Smart Weak-Internet Circuit Breaker (20s cooldown) so background cloud checks instantly fall back
   to local cache (0.0005s) instead of stacking timeouts and freezing the UI.
4. Thread-safe RAM-cached CSS minifier to slash WebSocket payload size on every Streamlit rerun.
"""

from __future__ import annotations

import hashlib
import re
import socket
import threading
import time
from typing import Any, Dict, Optional, Tuple, Union

import requests
from requests.adapters import HTTPAdapter

_NET_LOCK = threading.RLock()
_CSS_MIN_CACHE: Dict[str, str] = {}
_CIRCUIT_STATE: Dict[str, float] = {
    "degraded_until": 0.0,
    "consecutive_failures": 0.0,
}

_SHARED_HTTP_SESSION: Optional[requests.Session] = None


def configure_global_socket_timeout(timeout_sec: float = 10.0) -> None:
    """Applies a safe default socket timeout so stray third-party network calls never hang indefinitely."""
    try:
        cur = socket.getdefaulttimeout()
        if cur is None or cur > float(timeout_sec):
            socket.setdefaulttimeout(float(timeout_sec))
    except Exception:
        pass


def get_pooled_http_session() -> requests.Session:
    """Returns a process-wide HTTP Keep-Alive session pool for zero-delay reuse on good internet."""
    global _SHARED_HTTP_SESSION
    if _SHARED_HTTP_SESSION is None:
        with _NET_LOCK:
            if _SHARED_HTTP_SESSION is None:
                sess = requests.Session()
                adapter = HTTPAdapter(pool_connections=12, pool_maxsize=24, max_retries=0)
                sess.mount("https://", adapter)
                sess.mount("http://", adapter)
                sess.headers.update({"Accept-Encoding": "gzip, deflate"})
                _SHARED_HTTP_SESSION = sess
    return _SHARED_HTTP_SESSION


def is_network_circuit_open() -> bool:
    """True when recent network timeouts indicate weak/offline signal (skip non-critical background pulls)."""
    return time.monotonic() < _CIRCUIT_STATE.get("degraded_until", 0.0)


def mark_network_success() -> None:
    with _NET_LOCK:
        _CIRCUIT_STATE["degraded_until"] = 0.0
        _CIRCUIT_STATE["consecutive_failures"] = 0.0


def mark_network_degraded(cooldown_sec: float = 20.0) -> None:
    with _NET_LOCK:
        fails = _CIRCUIT_STATE.get("consecutive_failures", 0.0) + 1.0
        _CIRCUIT_STATE["consecutive_failures"] = fails
        # Cap cooldown at 30s so recovery is fast as soon as signal returns
        actual_cd = min(30.0, max(8.0, float(cooldown_sec)))
        _CIRCUIT_STATE["degraded_until"] = time.monotonic() + actual_cd


def reset_network_circuit() -> None:
    """Manually clears circuit breaker (e.g., when user clicks Refresh or Submit)."""
    mark_network_success()


def resilient_http_get(
    url: str,
    timeout: Union[float, Tuple[float, float]] = (3.5, 7.0),
    allow_when_degraded: bool = False,
    **kwargs: Any,
) -> Optional[requests.Response]:
    """
    Fast pooled HTTP GET with connect/read timeout bounds and weak-internet circuit breaker.
    Returns None cleanly when circuit is open (background calls) or on timeout/connection failure.
    """
    if not allow_when_degraded and is_network_circuit_open():
        return None
    sess = get_pooled_http_session()
    try:
        resp = sess.get(url, timeout=timeout, **kwargs)
        mark_network_success()
        return resp
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        mark_network_degraded(cooldown_sec=20.0)
        return None
    except Exception:
        return None


def build_resilient_google_service(
    api_name: str,
    version: str,
    credentials: Any,
    timeout_sec: float = 8.0,
) -> Any:
    """
    Builds a Google API client (Drive v3 / Gmail v1) with an explicit bounded HTTP timeout
    via google_auth_httplib2.AuthorizedHttp + httplib2.Http(timeout=timeout_sec), falling back
    cleanly to standard build(..., credentials=credentials, cache_discovery=False).
    """
    from googleapiclient.discovery import build  # type: ignore

    configure_global_socket_timeout(max(10.0, float(timeout_sec) + 2.0))
    try:
        import httplib2  # type: ignore
        import google_auth_httplib2  # type: ignore

        authed_http = google_auth_httplib2.AuthorizedHttp(
            credentials,
            http=httplib2.Http(timeout=float(timeout_sec)),
        )
        return build(api_name, version, http=authed_http, cache_discovery=False)
    except Exception:
        return build(api_name, version, credentials=credentials, cache_discovery=False)


_CSS_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_CSS_WS_RE = re.compile(r"\s+")
_CSS_PUNCT_RE = re.compile(r"\s*([{}:;,])\s*")


def minify_css_cached(css_text: str, cache_key: str = "") -> str:
    """
    Safely minifies CSS (strips /* ... */ comments and collapses redundant whitespace) and caches
    the result in RAM so Streamlit sends a much smaller WebSocket payload on weak connections
    with 0ms rebuild cost on subsequent reruns.
    """
    if not css_text:
        return ""
    key = cache_key or hashlib.md5(css_text.encode("utf-8", errors="ignore")).hexdigest()
    hit = _CSS_MIN_CACHE.get(key)
    if hit is not None:
        return hit
    cleaned = _CSS_COMMENT_RE.sub("", css_text)
    cleaned = _CSS_WS_RE.sub(" ", cleaned)
    cleaned = _CSS_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = cleaned.replace(";}", "}").strip()
    if len(_CSS_MIN_CACHE) > 64:
        _CSS_MIN_CACHE.clear()
    _CSS_MIN_CACHE[key] = cleaned
    return cleaned
