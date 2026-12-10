"""
baptismal/ai_encoder.py — AI & Smart Auto-Encoder for Newly Baptized Members
Supports:
  1. Gemini Vision / Text AI extraction (automatically resolves GEMINI_API_KEY / GEMINI_API_KEY_2
     from Streamlit Secrets, session_state.custom_secrets, main app.py helpers, or environment,
     and dynamically discovers active Flash models such as gemini-2.5-flash / gemini-3.8-flash).
  2. Multi-format support: JPG, JPEG, PNG, WEBP, and PDF pages (rendered via PyMuPDF/pypdfium2).
  3. Deterministic offline regex/label smart parser + local OCR (RapidOCR/PyTesseract)
     fallback so image/form reading ALWAYS works even offline or when API quota is exceeded.
  4. Automatic generation of `NEW_BAPTIZED_RECORDS_2027.xlsx` for newly baptized members.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from baptismal.config import HISTORICAL_27_COLUMNS as BAPTISMAL_COLUMNS, get_config_value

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


def _resolve_all_gemini_keys(explicit_key: str = "") -> List[str]:
    """Collects all valid Gemini API keys from explicit arg, main app.py, st.session_state, st.secrets, and env."""
    keys: List[str] = []

    def _add(k: Any) -> None:
        ks = str(k or "").strip()
        if ks and ks not in keys and not ks.startswith("REPLACE_"):
            keys.append(ks)

    _add(explicit_key)
    for mod_name in ("__main__", "app"):
        mod = sys.modules.get(mod_name)
        if mod and hasattr(mod, "get_valid_gemini_keys"):
            try:
                for k_item in (mod.get_valid_gemini_keys() or []):
                    _add(k_item)
            except Exception:
                pass

    try:
        import streamlit as st  # type: ignore
        from streamlit.runtime.scriptrunner import get_script_run_ctx  # type: ignore
        if get_script_run_ctx(suppress_warning=True) is not None:
            _add(st.session_state.get("gemini_api_key"))
            _add(st.session_state.get("GEMINI_API_KEY"))
            cs = st.session_state.get("custom_secrets")
            if isinstance(cs, dict):
                _add(cs.get("GEMINI_API_KEY"))
                _add(cs.get("GEMINI_API_KEY_2"))
            for sk in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GOOGLE_API_KEY"):
                try:
                    if sk in st.secrets:
                        _add(st.secrets[sk])
                except Exception:
                    pass
    except Exception:
        pass

    for cfg_k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GOOGLE_API_KEY"):
        _add(get_config_value(cfg_k))
    return keys


def _normalize_extracted_fields(raw_dict: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k in EXTRACTION_KEYS:
        v = str(raw_dict.get(k) or "").strip()
        if not v or v in ("—", "-", "N/A", "None", "null"):
            continue
        if k == "Filiation":
            vu = v.upper()
            if vu.startswith("M"):
                v = "Male"
            elif vu.startswith("F"):
                v = "Female"
        out[k] = v
    if out and not out.get("Nationality"):
        out["Nationality"] = "Filipino"
    return out


def _parse_text_offline(raw_text: str) -> Dict[str, str]:
    """Deterministic label-based parser for pasted baptismal notes, OCR text, and Official 2027 Registry forms."""
    out: Dict[str, str] = {}
    if not raw_text or not str(raw_text).strip():
        return out

    lines = [ln.strip() for ln in str(raw_text).replace("\r\n", "\n").split("\n") if ln.strip()]
    label_map = [
        (r"^(?:name\s+of\s+(?:the\s+)?child|child(?:'s)?\s*name|pangalan(?:\s+ng\s+bata)?|baptized\s*name|full\s*name)\s*[:\-]\s*(.+)$", "Name of Child"),
        (r"^(?:date\s+of\s+baptism|baptism\s*date|petsa\s+ng\s+binyag)\s*[:\-]\s*(.+)$", "Date of Baptism"),
        (r"^(?:date\s+of\s+birth|birth\s*date|birthday|petsa\s+ng\s+kapanganakan|dob)\s*[:\-]\s*(.+)$", "Date of Birth"),
        (r"^(?:place\s+of\s+birth|birth\s*place|lugar\s+ng\s+kapanganakan)\s*[:\-]\s*(.+)$", "Place of Birth"),
        (r"^(?:filiation(?:\s*\(sex\))?|gender|sex|kasarian)\s*[:\-]\s*(.+)$", "Filiation"),
        (r"^(?:nationality|citizenship)\s*[:\-]\s*(.+)$", "Nationality"),
        (r"^(?:name\s+of\s+(?:the\s+)?father|father(?:'s)?\s*name|ama|tatay)\s*[:\-]\s*(.+)$", "Name of Father"),
        (r"^(?:name\s+of\s+(?:the\s+)?mother|mother(?:'s)?\s*name|ina|nanay)\s*[:\-]\s*(.+)$", "Name of Mother"),
        (r"^(?:paternal\s+grandparents?)\s*[:\-]\s*(.+)$", "Paternal Grandparents"),
        (r"^(?:maternal\s+grandparents?)\s*[:\-]\s*(.+)$", "Maternal Grandparents"),
        (r"^(?:sponsors?|ninong|ninang|godparents?)\s*[:\-]\s*(.+)$", "Sponsors"),
        (r"^(?:civil\s+status)\s*[:\-]\s*(.+)$", "Civil Status"),
        (r"^(?:sponsors?\s*residence|sponsors?\s*address|residences)\s*[:\-]\s*(.+)$", "Sponsors Residence"),
        (r"^(?:residence|address|tirahan)\s*[:\-]\s*(.+)$", "Residence"),
        (r"^(?:officiating\s+priest|priest|minister|nagbinyag|officiant|cura\s+parocco)\s*[:\-]\s*(.+)$", "Officiating Priest"),
        (r"^(?:parish|parokya)\s*[:\-]\s*(.+)$", "Parish"),
        (r"^(?:book\s*(?:no\.?|number)?)\s*[:\-]\s*(.+)$", "Book Number"),
        (r"^(?:page\s*(?:no\.?|number)?)\s*[:\-]\s*(.+)$", "Page Number"),
    ]

    seen_residence = False
    for ln in lines:
        m_fn = re.search(
            r"Filiation(?:\s*\(Sex\))?\s*[:\-]\s*([A-Za-z]+).*?Nationality\s*[:\-]\s*([A-Za-z]+)",
            ln,
            flags=re.IGNORECASE,
        )
        if m_fn:
            out["Filiation"] = m_fn.group(1).strip()
            out["Nationality"] = m_fn.group(2).strip()
            continue

        matched = False
        for pat, field in label_map:
            m = re.match(pat, ln, flags=re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if not val:
                    matched = True
                    break
                if field == "Residence" and seen_residence and "Sponsors Residence" not in out:
                    out["Sponsors Residence"] = val
                else:
                    if field == "Residence":
                        seen_residence = True
                    out[field] = val
                matched = True
                break
        if not matched and "Sponsors" in out and "Civil Status" not in out and ":" not in ln:
            if not any(h in ln.upper() for h in ("IN WITNESS WHEREOF", "BOOK NO", "PAGE NO", "OFFICIATING PRIEST")):
                out["Sponsors"] = (out["Sponsors"].rstrip(", ") + ", " + ln).strip(", ")

    return _normalize_extracted_fields(out)


def _run_local_ocr_fallback_on_image(image_bytes: bytes) -> str:
    """Runs offline RapidOCR / PyTesseract on an image when Gemini API is unavailable."""
    if not image_bytes:
        return ""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception:
        return ""

    try:
        import importlib
        import numpy as np  # type: ignore
        rapid_mod = importlib.import_module("rapidocr_onnxruntime")
        engine = rapid_mod.RapidOCR()
        res, _ = engine(np.array(im))
        if res:
            sorted_boxes = sorted(res, key=lambda x: (round(float(x[0][0][1]) / 18.0), float(x[0][0][0])))
            lines_out: List[str] = []
            cur_y: Optional[float] = None
            cur_row: List[str] = []
            for box, txt, _ in sorted_boxes:
                ts = str(txt or "").strip()
                if not ts:
                    continue
                y0 = float(min(pt[1] for pt in box))
                if cur_y is None or abs(y0 - cur_y) <= 18.0:
                    cur_row.append(ts)
                    if cur_y is None:
                        cur_y = y0
                else:
                    lines_out.append(" ".join(cur_row))
                    cur_row = [ts]
                    cur_y = y0
            if cur_row:
                lines_out.append(" ".join(cur_row))
            return "\n".join(lines_out)
    except Exception:
        pass

    try:
        import importlib
        pytess = importlib.import_module("pytesseract")
        return str(pytess.image_to_string(im) or "")
    except Exception:
        return ""


def _convert_pdf_bytes_to_image_bytes_list(pdf_bytes: bytes) -> List[bytes]:
    """Converts PDF pages into JPEG bytes for Gemini Vision / OCR."""
    if not pdf_bytes:
        return []
    for mod_name in ("__main__", "app"):
        mod = sys.modules.get(mod_name)
        if mod and hasattr(mod, "pdf_to_images"):
            try:
                pils = mod.pdf_to_images(pdf_bytes, dpi=220) or []
                out_list: List[bytes] = []
                for p_im in pils[:4]:
                    b = io.BytesIO()
                    p_im.save(b, format="JPEG", quality=90)
                    out_list.append(b.getvalue())
                if out_list:
                    return out_list
            except Exception:
                pass
    try:
        import importlib
        pdfium = importlib.import_module("pypdfium2")
        doc = pdfium.PdfDocument(pdf_bytes)
        out_p: List[bytes] = []
        for idx in range(min(4, len(doc))):
            page = doc[idx]
            pil_im = page.render(scale=2.5).to_pil().convert("RGB")
            b = io.BytesIO()
            pil_im.save(b, format="JPEG", quality=90)
            out_p.append(b.getvalue())
        return out_p
    except Exception:
        return []


def extract_baptism_fields_with_ai(
    raw_text: str = "",
    image_bytes: Optional[bytes] = None,
    image_mime: str = "image/jpeg",
    api_key: str = "",
) -> Dict[str, Any]:
    """Extracts structured CTG Baptismal fields from pasted text and/or uploaded image/PDF using Gemini Vision AI,
    with automatic offline parser + local OCR fallback."""
    offline_parsed = _parse_text_offline(raw_text)
    keys_to_try = _resolve_all_gemini_keys(api_key)

    vision_images: List[tuple[bytes, str]] = []
    if image_bytes:
        if str(image_mime or "").lower() == "application/pdf" or bytes(image_bytes[:5]) == b"%PDF-":
            for pb in _convert_pdf_bytes_to_image_bytes_list(image_bytes):
                vision_images.append((pb, "image/jpeg"))
        else:
            vision_images.append((image_bytes, image_mime or "image/jpeg"))

    prompt = (
        "You are an official Church of the Temple of God (CTG) Sacramental Registry encoder. "
        "Carefully read ALL handwritten or printed fields in the provided Baptismal Certificate / Form image and/or text. "
        "Note that on the Official 2027 Baptismal Certificate there are TWO residence lines: the first 'Residence :' is the parents' residence ('Residence'), "
        "and the second 'Residence :' right below 'Civil Status :' is the sponsors' residence ('Sponsors Residence'). "
        "Also read the Parish name at the bottom right above 'PARISH' (e.g., 'Lipay Norte' -> 'Lipay Norte Parish'). "
        "Return ONLY a valid JSON object with these exact keys (use empty string \"\" if a field is blank):\n"
        + json.dumps(EXTRACTION_KEYS)
        + "\nReturn pure JSON only without markdown fences."
    )

    last_err = ""
    if keys_to_try and (vision_images or (raw_text and str(raw_text).strip())):
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            hub_mod = sys.modules.get("__main__") or sys.modules.get("app")
            for k_curr in keys_to_try:
                try:
                    client = genai.Client(api_key=k_curr)
                    if hub_mod and hasattr(hub_mod, "discover_active_gemini_flash_models"):
                        models_to_try = hub_mod.discover_active_gemini_flash_models(client, cache_key=k_curr[-10:])
                    else:
                        models_to_try = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]

                    contents: List[Any] = [prompt]
                    if raw_text and str(raw_text).strip():
                        contents.append(f"SOURCE TEXT:\n{raw_text.strip()}")
                    for img_b, img_m in vision_images:
                        contents.append(types.Part.from_bytes(data=img_b, mime_type=img_m))

                    for m_name in models_to_try[:4]:
                        try:
                            resp = client.models.generate_content(
                                model=m_name,
                                contents=contents,
                                config=types.GenerateContentConfig(
                                    response_mime_type="application/json",
                                    temperature=0.1,
                                ),
                            )
                            cand_text = str(getattr(resp, "text", "") or "").strip()
                            cand_text = re.sub(r"^```(?:json)?\s*", "", cand_text, flags=re.IGNORECASE)
                            cand_text = re.sub(r"\s*```$", "", cand_text)
                            if "{" in cand_text and "}" in cand_text:
                                cand_text = cand_text[cand_text.find("{"):cand_text.rfind("}") + 1]
                            parsed = json.loads(cand_text)
                            if isinstance(parsed, dict):
                                merged = dict(offline_parsed)
                                norm_ai = _normalize_extracted_fields(parsed)
                                merged.update(norm_ai)
                                if merged:
                                    return {
                                        "fields": merged,
                                        "engine": f"Gemini Vision AI ({m_name})",
                                        "ok": True,
                                    }
                        except Exception as m_ex:
                            last_err = str(m_ex)[:140]
                            continue
                except Exception as k_ex:
                    last_err = str(k_ex)[:140]
                    continue
        except Exception as sdk_ex:
            last_err = str(sdk_ex)[:140]

    if vision_images:
        ocr_texts: List[str] = []
        for img_b, _ in vision_images:
            t_ocr = _run_local_ocr_fallback_on_image(img_b)
            if t_ocr:
                ocr_texts.append(t_ocr)
        if ocr_texts:
            ocr_parsed = _parse_text_offline("\n".join(ocr_texts))
            merged_ocr = dict(offline_parsed)
            merged_ocr.update(ocr_parsed)
            if merged_ocr:
                return {
                    "fields": merged_ocr,
                    "engine": "Local Offline OCR + Smart Parser",
                    "ok": True,
                }

    return {
        "fields": offline_parsed,
        "engine": "Smart Offline Text Parser" if offline_parsed else f"No fields detected ({last_err or 'Check API key or image clarity'})",
        "ok": bool(offline_parsed),
        "error": last_err,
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

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    bcell = ws.cell(row=1, column=1, value=f"CHURCH OF THE TEMPLE OF GOD — NEWLY BAPTIZED MEMBERS REGISTRY ({year_label})")
    bcell.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    bcell.fill = navy_fill
    bcell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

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
