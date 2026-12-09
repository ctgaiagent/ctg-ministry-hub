"""
baptismal/ai_encoder.py — AI & Smart Auto-Encoder for Newly Baptized Members
Supports:
  1. Gemini Vision / Text AI extraction (when GEMINI_API_KEY is configured) from pasted text
     or uploaded photo/scan of a handwritten/printed baptismal sheet.
  2. Deterministic offline regex/label smart parser fallback so encoding ALWAYS works even offline.
  3. Automatic generation of `NEW_BAPTIZED_RECORDS_2027.xlsx` for newly baptized members
     and auto-upload/sync to Google Drive (`CTG BAPTISMAL RECORDS`).
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from baptismal.config import HISTORICAL_27_COLUMNS as BAPTISMAL_COLUMNS

EXTRACTION_KEYS: List[str] = [
    "Name of Child",
    "Date of Baptism",
    "Date of Birth",
    "Place of Birth",
    "Filiation",
    "Nationality",
    "Name of Father",
    "Name of Mother",
    "Residence",
    "Paternal Grandparents",
    "Maternal Grandparents",
    "Sponsors",
    "Civil Status",
    "Sponsors Residence",
    "Officiating Priest",
    "Parish",
    "Book Number",
    "Page Number",
]


def _parse_text_offline(raw_text: str) -> Dict[str, str]:
    """Deterministic label-based parser for pasted baptismal notes/forms."""
    out: Dict[str, str] = {}
    if not raw_text or not str(raw_text).strip():
        return out

    lines = [ln.strip() for ln in str(raw_text).replace("\r\n", "\n").split("\n") if ln.strip()]
    label_map = [
        (r"^(?:name\s+of\s+child|child(?:'s)?\s*name|pangalan(?:\s+ng\s+bata)?|baptized\s*name|full\s*name)\s*[:\-]\s*(.+)$", "Name of Child"),
        (r"^(?:date\s+of\s+baptism|baptism\s*date|petsa\s+ng\s+binyag)\s*[:\-]\s*(.+)$", "Date of Baptism"),
        (r"^(?:date\s+of\s+birth|birth\s*date|birthday|petsa\s+ng\s+kapanganakan|dob)\s*[:\-]\s*(.+)$", "Date of Birth"),
        (r"^(?:place\s+of\s+birth|birth\s*place|lugar\s+ng\s+kapanganakan)\s*[:\-]\s*(.+)$", "Place of Birth"),
        (r"^(?:filiation|gender|sex|kasarian)\s*[:\-]\s*(.+)$", "Filiation"),
        (r"^(?:nationality|citizenship)\s*[:\-]\s*(.+)$", "Nationality"),
        (r"^(?:name\s+of\s+father|father(?:'s)?\s*name|ama|tatay)\s*[:\-]\s*(.+)$", "Name of Father"),
        (r"^(?:name\s+of\s+mother|mother(?:'s)?\s*name|ina|nanay)\s*[:\-]\s*(.+)$", "Name of Mother"),
        (r"^(?:paternal\s+grandparents?)\s*[:\-]\s*(.+)$", "Paternal Grandparents"),
        (r"^(?:maternal\s+grandparents?)\s*[:\-]\s*(.+)$", "Maternal Grandparents"),
        (r"^(?:sponsors?|ninong|ninang|godparents?)\s*[:\-]\s*(.+)$", "Sponsors"),
        (r"^(?:civil\s+status)\s*[:\-]\s*(.+)$", "Civil Status"),
        (r"^(?:sponsors?\s*residence|sponsors?\s*address)\s*[:\-]\s*(.+)$", "Sponsors Residence"),
        (r"^(?:residence|address|tirahan)\s*[:\-]\s*(.+)$", "Residence"),
        (r"^(?:officiating\s+priest|priest|minister|nagbinyag|officiant)\s*[:\-]\s*(.+)$", "Officiating Priest"),
        (r"^(?:parish|parokya)\s*[:\-]\s*(.+)$", "Parish"),
        (r"^(?:book\s*(?:no\.?|number)?)\s*[:\-]\s*(.+)$", "Book Number"),
        (r"^(?:page\s*(?:no\.?|number)?)\s*[:\-]\s*(.+)$", "Page Number"),
    ]

    seen_residence = False
    for ln in lines:
        matched = False
        for pat, field in label_map:
            m = re.match(pat, ln, flags=re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if field == "Residence" and seen_residence and "Sponsors Residence" not in out:
                    out["Sponsors Residence"] = val
                else:
                    if field == "Residence":
                        seen_residence = True
                    out[field] = val
                matched = True
                break
        if not matched and "Sponsors" in out and "Civil Status" not in out and ":" not in ln:
            # Append continuation lines for multi-line sponsors
            out["Sponsors"] = (out["Sponsors"].rstrip(", ") + ", " + ln).strip(", ")

    # Default nationality if missing
    if out and not out.get("Nationality"):
        out["Nationality"] = "Filipino"
    return out


def extract_baptism_fields_with_ai(
    raw_text: str = "",
    image_bytes: Optional[bytes] = None,
    image_mime: str = "image/jpeg",
    api_key: str = "",
) -> Dict[str, Any]:
    """Extracts structured CTG Baptismal fields from pasted text and/or uploaded photo using Gemini AI,
    with automatic offline parser fallback."""
    offline_parsed = _parse_text_offline(raw_text)
    key = str(api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()

    if not key:
        return {
            "fields": offline_parsed,
            "engine": "Smart Offline Parser (No Gemini API Key configured)",
            "ok": bool(offline_parsed),
        }

    prompt = (
        "You are an official Church of the Temple of God (CTG) Sacramental Registry encoder. "
        "Extract the Baptismal Certificate fields from the provided text and/or image and return ONLY a valid JSON object "
        "with these exact keys (use empty string \"\" if a field is not present):\n"
        + json.dumps(EXTRACTION_KEYS)
        + "\nDo not include markdown fences or commentary. Return pure JSON only."
    )

    try:
        import urllib.request

        parts: List[Dict[str, Any]] = [{"text": prompt}]
        if raw_text and str(raw_text).strip():
            parts.append({"text": f"SOURCE TEXT:\n{raw_text.strip()}"})
        if image_bytes:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": image_mime or "image/jpeg",
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                }
            )

        payload = json.dumps({"contents": [{"parts": parts}]}).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        cand_text = (
            body.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
        )
        # Strip optional ```json ... ``` fences
        cand_text = re.sub(r"^```(?:json)?\s*", "", cand_text, flags=re.IGNORECASE)
        cand_text = re.sub(r"\s*```$", "", cand_text)
        parsed = json.loads(cand_text)
        if isinstance(parsed, dict):
            merged = dict(offline_parsed)
            for k in EXTRACTION_KEYS:
                v = str(parsed.get(k) or "").strip()
                if v:
                    merged[k] = v
            return {"fields": merged, "engine": "Gemini AI Auto-Encoder", "ok": bool(merged)}
    except Exception:
        pass

    return {
        "fields": offline_parsed,
        "engine": "Smart Offline Parser (Fallback)",
        "ok": bool(offline_parsed),
    }


def build_new_baptized_excel_bytes(records: List[Dict[str, Any]], year_label: str = "2027") -> bytes:
    """Builds a clean, formatted `NEW_BAPTIZED_RECORDS_<year>.xlsx` workbook for newly baptized members."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"NEW BAPTIZED {year_label}"

    headers = list(BAPTISMAL_COLUMNS) + ["Certificate Drive Link", "Encoded Timestamp"]

    navy_fill = PatternFill("solid", fgColor="143056")
    gold_fill = PatternFill("solid", fgColor="F5E8C7")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Banner Row
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    bcell = ws.cell(row=1, column=1, value=f"CHURCH OF THE TEMPLE OF GOD — NEWLY BAPTIZED MEMBERS REGISTRY ({year_label})")
    bcell.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    bcell.fill = navy_fill
    bcell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # Header Row
    for ci, h in enumerate(headers, start=1):
        c = ws.cell(row=2, column=ci, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color="143056")
        c.fill = gold_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[2].height = 24

    for idx, rec in enumerate(records, start=1):
        rnum = idx + 2
        row_vals = [str(rec.get(col, "") or "") for col in BAPTISMAL_COLUMNS]
        row_vals.append(str(rec.get("certificate_drive_url") or rec.get("Certificate Drive Link") or ""))
        row_vals.append(str(rec.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")))
        for ci, v in enumerate(row_vals, start=1):
            cell = ws.cell(row=rnum, column=ci, value=v)
            cell.font = Font(name="Calibri", size=10)
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if idx % 2 == 0:
                cell.fill = zebra_fill

    ws.freeze_panes = "A3"
    for col_idx in range(1, len(headers) + 1):
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 22 if col_idx <= 16 else 18

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
