# pyright: reportUnusedVariable=false, reportUnusedImport=false
"""
core/security_shield.py — Centralized Anti-Leak, Anti-Hacker & Input Hardening Shield
=====================================================================================
Protects CTG Ministry Hub against:
1. Secret / Token / File-Path / SQL / PII Leakage in UI error banners and logs.
2. Malicious File Uploads (extension spoofing, oversized payloads, embedded scripts).
3. Path Traversal attacks in uploaded or generated filenames.
4. CSV / Excel Formula Injection (DDE / macro injection via leading =, +, -, @).
5. Stored / Reflected HTML/XSS Injection via strict escaping.
"""

from __future__ import annotations

import html
import os
import re
from typing import Iterable, Tuple

_SECRET_SCRUB_PATTERNS = [
    (re.compile(r"AIza[0-9A-Za-z_\-]{25,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"GOCSPX-[0-9A-Za-z_\-]{15,}"), "[REDACTED_CLIENT_SECRET]"),
    (re.compile(r"1//0[0-9A-Za-z_\-]{18,}"), "[REDACTED_REFRESH_TOKEN]"),
    (re.compile(r"ya29\.[0-9A-Za-z_\-\.]{18,}"), "[REDACTED_ACCESS_TOKEN]"),
    (re.compile(r"Bearer\s+[0-9A-Za-z_\-\.]{16,}", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"pbkdf2_sha256\$[0-9]+\$[0-9A-Za-z+/=]+\$[0-9A-Za-z+/=]+"), "[REDACTED_PW_HASH]"),
    (re.compile(r"(?i)(password|passwd|pwd|api_key|client_secret|refresh_token|access_token|session_secret|private_key)\s*[:=]\s*['\"]?[^'\"\s,;}]+['\"]?"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)(sqlite3\.OperationalError|psycopg2\.[A-Za-z]+Error|OperationalError|IntegrityError):\s*[^\n]+"), "Database protection error (details hidden)"),
    (re.compile(r"/(?:Users|home|mount|tmp|var|etc|opt|srv|private)/[^\s'\",;:)]+"), "[PROTECTED_PATH]"),
    (re.compile(r"[A-Za-z]:\\[^\s'\",;:)]+"), "[PROTECTED_PATH]"),
]

_DANGEROUS_UPLOAD_SIGS = (
    b"<?php",
    b"<script",
    b"javascript:",
    b"<!doctype html",
    b"<html",
    b"#!/bin/",
    b"MZ\x90\x00",
)

_MAGIC_HEADERS = {
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "pdf": (b"%PDF-",),
    "xlsx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "docx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "webp": (b"RIFF",),
}


def sanitize_user_error(err: object, max_len: int = 200) -> str:
    """Scrubs secrets, tokens, internal paths, and SQL traces before displaying errors in UI/logs."""
    raw = str(err or "Hindi matukoy na error.").strip()
    for pat, repl in _SECRET_SCRUB_PATTERNS:
        raw = pat.sub(repl, raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    if len(raw) > max_len:
        raw = raw[: max_len - 3].rstrip() + "..."
    return raw or "Nagkaroon ng error habang pinoproseso ang kahilingan."


def redact_confidential_pii_in_log(text: str) -> str:
    """Masks Philippine phone numbers, emails, and secrets before writing to diagnostic logs."""
    s = sanitize_user_error(text, max_len=600)
    s = re.sub(r"(?:\+?63|0)9\d{2}[-\s]?\d{3}[-\s]?\d{4}", "[REDACTED_PHONE]", s)
    s = re.sub(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", s)
    return s


def escape_html_safe(value: object) -> str:
    """Strictly escapes HTML special characters to block XSS injection."""
    return html.escape(str(value or ""), quote=True)


def sanitize_safe_filename(filename: str, fallback: str = "document") -> str:
    """Prevents directory/path traversal (../, null bytes, control chars) on uploaded/saved filenames."""
    raw = str(filename or "").replace("\x00", "").strip()
    base = os.path.basename(raw.replace("\\", "/"))
    base = re.sub(r"[^A-Za-z0-9._\-() ]+", "_", base)
    base = re.sub(r"\.{2,}", ".", base).strip(" .")
    if not base or base in (".", ".."):
        return fallback
    return base[:160]


def sanitize_excel_formula_cell(value: object) -> object:
    """
    Neutralizes CSV/Excel Formula Injection (DDE/macro payloads starting with =, +, -, @, tab, CR)
    while preserving legitimate numeric values and standard phone numbers.
    """
    if not isinstance(value, str):
        return value
    s = value
    if not s:
        return s
    stripped = s.lstrip(" ")
    if not stripped:
        return s
    first = stripped[0]
    if first in ("=", "@", "\t", "\r"):
        return "'" + s
    if first in ("+", "-"):
        if re.match(r"^[+-]\d[\d\s\-\.,%()]*$", stripped):
            return s
        return "'" + s
    return s


def validate_uploaded_file_security(
    file_bytes: bytes,
    filename: str,
    allowed_exts: Iterable[str],
    max_mb: float = 25.0,
) -> Tuple[bool, str]:
    """
    Validates an uploaded file against:
    - Empty payload & maximum size limit (anti-DoS / memory exhaustion)
    - Allowed file extension whitelist
    - True binary magic-byte header verification (anti-extension spoofing)
    - Embedded script / PHP / executable payload detection
    """
    if not file_bytes:
        return False, "Walang laman ang in-upload na file."
    max_bytes = int(max(1.0, float(max_mb)) * 1024 * 1024)
    if len(file_bytes) > max_bytes:
        return False, f"Masyadong malaki ang file (max {int(max_mb)} MB lang ang pinapayagan para iwas lag at abuse)."

    safe_name = sanitize_safe_filename(filename)
    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    allowed_norm = {str(e).lower().lstrip(".") for e in allowed_exts}
    if not ext or ext not in allowed_norm:
        return False, f"Hindi pinapayagan ang file type na '.{ext or 'unknown'}'. Pinapayagan lang: {', '.join(sorted(allowed_norm))}."

    head = file_bytes[:4096]
    head_low = head.lower()

    expected_magics = _MAGIC_HEADERS.get(ext)
    if expected_magics:
        if not any(file_bytes.startswith(sig) for sig in expected_magics):
            return False, f"Hindi tugma ang laman ng file sa extension na '.{ext}'. Na-block ito para sa seguridad ng system."

    if ext not in ("xlsx", "docx", "zip"):
        for bad_sig in _DANGEROUS_UPLOAD_SIGS:
            if bad_sig in head_low or file_bytes.startswith(bad_sig):
                return False, "May nakitang kahina-hinalang script/code sa loob ng file. Na-block ang upload para sa seguridad."

    return True, "OK"
