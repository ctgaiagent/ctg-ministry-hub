# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
templates/marriage_certificate.py — Official CTG 3-Template Certificate of Marriage Engine (A4 Portrait & Landscape)
====================================================================================================================
- Supports 3 Official A4 Portrait Sacramental Marriage Certificate Templates (matching the 3 .psd files):
  1. TEMPLATE_1_CLASSIC_GOLD_NAVY: 1. Classic Gold & Royal Navy Cathedral Edition (A4 Portrait Default)
  2. TEMPLATE_2_EMERALD_SANCTUARY: 2. CTG Emerald Sanctuary & Gold Heritage Edition (A4 Portrait)
  3. TEMPLATE_3_ROYAL_PARCHMENT: 3. Royal Parchment & Bronze Archival Edition (A4 Portrait)
- Embeds Official CTG Church Logo (`ctg_logo.png` / `logo.png`) and Officiating Minister / Parish Priest Signature.
"""

import importlib
import io
import os
from typing import Any, Dict, Tuple

NAVY_HEX = "#0F2C59"
GOLD_HEX = "#D4AF37"
EMERALD_HEX = "#0D472A"
BRONZE_HEX = "#66420E"
PARCHMENT_BG_HEX = "#FFFCF0"
SLATE_HEX = "#334155"

OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES: Dict[str, str] = {
    "TEMPLATE_1_CLASSIC_GOLD_NAVY": "1. Classic Gold & Royal Navy Cathedral Edition (A4 Portrait Default)",
    "TEMPLATE_2_EMERALD_SANCTUARY": "2. CTG Emerald Sanctuary & Gold Heritage Edition (A4 Portrait)",
    "TEMPLATE_3_ROYAL_PARCHMENT": "3. Royal Parchment & Bronze Archival Edition (A4 Portrait)",
}




def clean_signature_image_bytes(raw_bytes: bytes) -> bytes:
    """Converts an uploaded signature photo (JPG/PNG) into a crisp transparent-background PNG
    so white paper background disappears cleanly on the A4 Portrait certificate."""
    if not raw_bytes:
        return b""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        datas = im.getdata()
        new_data = []
        for r, g, b, a in datas:
            if r > 225 and g > 225 and b > 225:
                new_data.append((255, 255, 255, 0))
            else:
                new_data.append((r, g, b, a))
        im.putdata(new_data)
        bbox = im.getbbox()
        if bbox:
            im = im.crop(bbox)
        out = io.BytesIO()
        im.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return raw_bytes

def normalize_marriage_template_key(raw_key: str) -> str:
    k = str(raw_key or "").strip()
    if k in OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES:
        return k
    kl = k.lower()
    if "emerald" in kl or "green" in kl or kl.startswith("2"):
        return "TEMPLATE_2_EMERALD_SANCTUARY"
    if "parchment" in kl or "bronze" in kl or "archival" in kl or kl.startswith("3"):
        return "TEMPLATE_3_ROYAL_PARCHMENT"
    return "TEMPLATE_1_CLASSIC_GOLD_NAVY"


def _resolve_marriage_palette(template_key: str) -> Tuple[str, str, str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    t_key = normalize_marriage_template_key(template_key)
    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        return EMERALD_HEX, GOLD_HEX, "#FFFFFF", (13, 71, 42), (212, 175, 55), (255, 255, 255)
    if t_key == "TEMPLATE_3_ROYAL_PARCHMENT":
        return BRONZE_HEX, "#B08018", PARCHMENT_BG_HEX, (102, 66, 14), (176, 128, 24), (255, 252, 240)
    return NAVY_HEX, GOLD_HEX, "#FFFFFF", (15, 44, 89), (212, 175, 55), (255, 255, 255)


def _find_default_logo_path(explicit_path: str = "") -> str:
    if explicit_path and os.path.exists(explicit_path):
        return explicit_path
    mod_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for cand in (
        "logo.png",
        "logo.jpg",
        os.path.join(mod_root, "ctg_logo.png"),
        os.path.join(mod_root, "logo.png"),
    ):
        if os.path.exists(cand):
            return cand
    return ""


def _render_marriage_via_pillow_pdf(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    is_land: bool,
    custom_heading: str,
    custom_wording: str,
    blank_marker: str,
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
) -> bytes:
    """Fallback A4 PDF generator using Pillow (PIL) when ReportLab is unavailable."""
    from PIL import Image, ImageDraw

    t_key = normalize_marriage_template_key(template_key)
    _, _, _, pri_rgb, acc_rgb, bg_rgb = _resolve_marriage_palette(t_key)
    slate_rgb = (51, 65, 85)

    w, h = (1754, 1240) if is_land else (1240, 1754)
    im = Image.new("RGB", (w, h), bg_rgb)
    dr = ImageDraw.Draw(im)

    dr.rectangle([45, 45, w - 45, h - 45], outline=pri_rgb, width=6)
    dr.rectangle([62, 62, w - 62, h - 62], outline=acc_rgb, width=3)

    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        dr.rectangle([65, 65, w - 65, 165], fill=pri_rgb)
        dr.text((w // 2 - 190, 95), "CHURCH OF THE TEMPLE OF GOD", fill=(255, 255, 255))
        parish_val = str(record.get("Parish") or "").strip() or blank_marker
        dr.text((w // 2 - 140, 130), f"Parish: {parish_val}", fill=acc_rgb)
    else:
        dr.text((w // 2 - 190, 95), "CHURCH OF THE TEMPLE OF GOD", fill=pri_rgb)
        parish_val = str(record.get("Parish") or "").strip() or blank_marker
        dr.text((w // 2 - 140, 130), f"Parish: {parish_val}", fill=slate_rgb)

    dr.text((w // 2 - 180, 175), custom_heading.upper(), fill=acc_rgb)
    dr.text((110, 220), custom_wording[:120], fill=slate_rgb)

    def _val(key: str) -> str:
        v = str(record.get(key) or "").strip()
        return v if v else blank_marker

    fields = [
        ("Husband (Groom):", _val("Husband Name")),
        ("Husband Age / Status:", f"{_val('Husband Age / Birthdate')} / {_val('Husband Single / Widowed')}"),
        ("Husband Residence:", _val("Husband Residence")),
        ("Husband Parents:", f"Father: {_val('Husband Father')} | Mother: {_val('Husband Mother')}"),
        ("Wife (Bride):", _val("Wife Name")),
        ("Wife Age / Status:", f"{_val('Wife Age / Birthdate')} / {_val('Wife Single / Widowed')}"),
        ("Wife Residence:", _val("Wife Residence")),
        ("Wife Parents:", f"Father: {_val('Wife Father')} | Mother: {_val('Wife Mother')}"),
        ("Date of Marriage:", _val("Date of Marriage")),
        ("Place of Marriage:", _val("Place of Marriage")),
        ("Marriage License No.:", f"{_val('Marriage License No.')} ({_val('License Issued At / Date')})"),
        ("Officiating Minister:", _val("Officiating Priest / Minister")),
        ("Witnesses / Sponsors:", _val("Witnesses / Sponsors")),
        ("MC / Book / Page:", f"MC: {_val('MC Number')} | Book: {_val('Book Number')} | Page: {_val('Page Number')}"),
        ("Certificate No.:", f"{certificate_id} (Issued: {issuance_date})"),
    ]

    y = 275
    step = 48 if is_land else 68
    for lbl, val in fields:
        dr.text((115, y), f"{lbl}  {val}", fill=pri_rgb)
        y += step

    dr.text((220, h - 155), "T. T. Abaquita", fill=pri_rgb)
    dr.line([(120, h - 130), (450, h - 130)], fill=pri_rgb, width=2)
    dr.text((160, h - 115), "Officiating Minister / Parish Priest", fill=pri_rgb)
    dr.text((w - 340, h - 155), "CTG Registrar", fill=pri_rgb)
    dr.line([(w - 450, h - 130), (w - 120, h - 130)], fill=pri_rgb, width=2)
    dr.text((w - 400, h - 115), "Master Admin / Church Registrar", fill=pri_rgb)

    buf = io.BytesIO()
    im.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()


def render_marriage_certificate_pdf(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    orientation: str = "Portrait",
    logo_path: str = "",
    custom_heading: str = "CERTIFICATE OF MARRIAGE",
    custom_wording: str = (
        "This is to certify that the following contracting parties were solemnly united in the "
        "Holy Bonds of Matrimony according to the rites of the Church of the Temple of God "
        "and in due form of law, as recorded in the Marriage Register of this Church:"
    ),
    blank_marker: str = "________________________",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> bytes:
    """
    Renders a printable official CTG Certificate of Marriage PDF in A4 Portrait (default) or Landscape
    using one of the 3 official templates with Church Logo and Officiating Minister Signature.
    """
    is_land = str(orientation or "Portrait").strip().lower() == "landscape"
    t_key = normalize_marriage_template_key(template_key)
    pri_hex, acc_hex, bg_hex, _, _, _ = _resolve_marriage_palette(t_key)
    resolved_logo = _find_default_logo_path(logo_path)

    try:
        rl_colors = importlib.import_module("reportlab.lib.colors")
        rl_pagesizes = importlib.import_module("reportlab.lib.pagesizes")
        rl_canvas = importlib.import_module("reportlab.pdfgen.canvas")
    except Exception:
        return _render_marriage_via_pillow_pdf(
            record=record,
            certificate_id=certificate_id,
            issuance_date=issuance_date,
            is_land=is_land,
            custom_heading=custom_heading,
            custom_wording=custom_wording,
            blank_marker=blank_marker,
            template_key=t_key,
        )

    A4 = rl_pagesizes.A4
    landscape = rl_pagesizes.landscape
    HexColor = rl_colors.HexColor

    page_size = landscape(A4) if is_land else A4
    width, height = page_size

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=page_size)
    c.setTitle(f"CTG Marriage Certificate - {certificate_id} ({t_key})")

    pri_col = HexColor(pri_hex)
    acc_col = HexColor(acc_hex)
    bg_col = HexColor(bg_hex)
    slate = HexColor(SLATE_HEX)

    c.setFillColor(bg_col)
    c.rect(0, 0, width, height, stroke=0, fill=1)

    c.setStrokeColor(pri_col)
    c.setLineWidth(3.2)
    c.rect(24, 24, width - 48, height - 48, stroke=1, fill=0)

    c.setStrokeColor(acc_col)
    c.setLineWidth(1.5)
    c.rect(31, 31, width - 62, height - 62, stroke=1, fill=0)

    c.setFillColor(acc_col)
    for cx, cy in [(31, 31), (width - 31, 31), (31, height - 31), (width - 31, height - 31)]:
        c.circle(cx, cy, 4.5, stroke=0, fill=1)

    top_y = height - 62
    parish_label = str(record.get("Parish") or "").strip() or "Central / Parish Registry"

    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        c.setFillColor(pri_col)
        c.rect(36, height - 102, width - 72, 64, stroke=0, fill=1)
        if resolved_logo and os.path.exists(resolved_logo):
            try:
                c.drawImage(resolved_logo, 48, height - 96, width=52, height=52, preserveAspectRatio=True, mask="auto")
            except Exception:
                pass
        c.setFillColor(HexColor("#FFFFFF"))
        c.setFont("Times-Bold", 18 if not is_land else 16)
        c.drawCentredString(width / 2.0, height - 64, "CHURCH OF THE TEMPLE OF GOD")
        c.setFillColor(acc_col)
        c.setFont("Times-Bold", 11)
        c.drawCentredString(width / 2.0, height - 82, f"SACRAMENTAL MARRIAGE REGISTRY — {parish_label.upper()}")
        top_y = height - 76
    else:
        if resolved_logo and os.path.exists(resolved_logo):
            try:
                c.drawImage(resolved_logo, 48, top_y - 30, width=52, height=52, preserveAspectRatio=True, mask="auto")
            except Exception:
                pass
        else:
            c.setStrokeColor(acc_col)
            c.setLineWidth(1.5)
            c.circle(74, top_y - 4, 21, stroke=1, fill=0)
            c.setFillColor(pri_col)
            c.setFont("Times-Bold", 9)
            c.drawCentredString(74, top_y - 7, "CTG")

        c.setFillColor(pri_col)
        c.setFont("Times-Bold", 19 if not is_land else 17)
        c.drawCentredString(width / 2.0, top_y, "CHURCH OF THE TEMPLE OF GOD")

        c.setFont("Times-Roman", 11)
        c.setFillColor(slate)
        c.drawCentredString(width / 2.0, top_y - 16, f"Sacramental Marriage Registry — {parish_label}")

        c.setStrokeColor(acc_col)
        c.setLineWidth(1.2)
        c.line(70, top_y - 26, width - 70, top_y - 26)

    c.setFillColor(acc_col if t_key != "TEMPLATE_3_ROYAL_PARCHMENT" else pri_col)
    c.setFont("Times-Bold", 21 if not is_land else 18)
    c.drawCentredString(width / 2.0, top_y - 50, custom_heading.upper())

    c.setFillColor(slate)
    c.setFont("Times-Italic", 10.5 if not is_land else 9.8)
    words = custom_wording.split()
    lines = []
    cur = []
    max_chars = 95 if is_land else 76
    for w_tok in words:
        if sum(len(x) + 1 for x in cur) + len(w_tok) > max_chars:
            lines.append(" ".join(cur))
            cur = [w_tok]
        else:
            cur.append(w_tok)
    if cur:
        lines.append(" ".join(cur))

    wy = top_y - 72
    for ln in lines[:3]:
        c.drawCentredString(width / 2.0, wy, ln)
        wy -= 13

    def _val(key: str) -> str:
        raw = str(record.get(key) or "").strip()
        return raw if raw else blank_marker

    banner_y = wy - 18
    c.setStrokeColor(acc_col)
    c.setFillColor(HexColor("#F8FAFC" if t_key != "TEMPLATE_3_ROYAL_PARCHMENT" else "#F9F2DA"))
    c.roundRect(58, banner_y - 24, width - 116, 32, 6, stroke=1, fill=1)
    c.setFillColor(pri_col)
    c.setFont("Times-Bold", 13.5 if not is_land else 12.5)
    couple_str = f"{_val('Husband Name')}   &   {_val('Wife Name')}"
    c.drawCentredString(width / 2.0, banner_y - 13, couple_str[:85])

    fields_start_y = banner_y - 46
    row_gap = 20 if is_land else 27
    left_label_x = 60
    left_val_x = 210

    field_rows = [
        ("Husband (Groom):", f"{_val('Husband Name')}  (Age/Birth: {_val('Husband Age / Birthdate')} | Status: {_val('Husband Single / Widowed')})"),
        ("Husband Residence & Nationality:", f"{_val('Husband Residence')}  ({_val('Husband Nationality')})"),
        ("Husband's Parents:", f"Father: {_val('Husband Father')}   |   Mother: {_val('Husband Mother')}"),
        ("Wife (Bride):", f"{_val('Wife Name')}  (Age/Birth: {_val('Wife Age / Birthdate')} | Status: {_val('Wife Single / Widowed')})"),
        ("Wife Residence & Nationality:", f"{_val('Wife Residence')}  ({_val('Wife Nationality')})"),
        ("Wife's Parents:", f"Father: {_val('Wife Father')}   |   Mother: {_val('Wife Mother')}"),
        ("Date of Marriage:", _val("Date of Marriage")),
        ("Place of Marriage:", f"{_val('Place of Marriage')} ({_val('Parish')})"),
        ("Marriage License No.:", f"{_val('Marriage License No.')}   |   Issued: {_val('License Issued At / Date')}"),
        ("Officiating Priest / Minister:", f"{_val('Officiating Priest / Minister')} ({_val('Priest Position / Religion')})"),
        ("Witnesses / Sponsors:", _val("Witnesses / Sponsors")),
    ]

    cy = fields_start_y
    for label, value in field_rows:
        c.setFillColor(pri_col)
        c.setFont("Times-Bold", 10.2 if not is_land else 9.5)
        c.drawString(left_label_x, cy, label)

        c.setFillColor(HexColor("#111827"))
        c.setFont("Times-Roman", 10.5 if not is_land else 9.8)
        c.drawString(left_val_x, cy, value[:88])

        c.setStrokeColor(HexColor("#CBD5E1"))
        c.setLineWidth(0.5)
        c.line(left_val_x, cy - 3, width - 60, cy - 3)
        cy -= row_gap

    reg_y = cy - 6
    c.setFillColor(pri_col)
    c.setFont("Times-Bold", 9.8)
    c.drawString(left_label_x, reg_y, f"MC No.: {_val('MC Number')}")
    c.drawString(left_label_x + 135, reg_y, f"Book No.: {_val('Book Number')}")
    c.drawString(left_label_x + 265, reg_y, f"Page No.: {_val('Page Number')}")
    c.drawString(left_label_x + 380, reg_y, f"Record ID: {_val('Record ID')}")

    meta_y = reg_y - 18
    c.setFont("Times-Italic", 9.3)
    c.setFillColor(slate)
    c.drawString(left_label_x, meta_y, f"Certificate No.: {certificate_id}")
    c.drawString(left_label_x + 265, meta_y, f"Date Issued: {issuance_date}")

    sig_y = 74
    priest_str = str(record.get("Officiating Priest / Minister") or "Msgr. Servant Troadio T. Abaquita").strip()
    _mar_sig_img_ok = False
    if signature_image_bytes:
        try:
            _rl_utils = importlib.import_module("reportlab.lib.utils")
            _clean_msb = clean_signature_image_bytes(signature_image_bytes)
            c.drawImage(
                _rl_utils.ImageReader(io.BytesIO(_clean_msb)),
                100,
                sig_y + 19,
                width=120,
                height=38,
                preserveAspectRatio=True,
                mask="auto",
            )
            _mar_sig_img_ok = True
        except Exception:
            _mar_sig_img_ok = False
    c.setFillColor(pri_col)
    c.setFont("Times-BoldItalic", 12.0)
    if not _mar_sig_img_ok:
        _msig_txt = str(signature_text or "").strip() or "T. T. Abaquita"
        c.drawCentredString(160, sig_y + 24, _msig_txt[:32])
    c.setStrokeColor(pri_col)
    c.setLineWidth(1.0)
    c.line(65, sig_y + 18, 255, sig_y + 18)
    c.setFillColor(pri_col)
    c.setFont("Times-Bold", 9.8)
    c.drawCentredString(160, sig_y + 4, "Officiating Minister / Parish Priest")
    c.setFont("Times-Roman", 8.8)
    c.drawCentredString(160, sig_y - 8, priest_str[:38])

    seal_cx = width / 2.0
    seal_cy = sig_y + 14
    c.setStrokeColor(acc_col)
    c.setLineWidth(1.5)
    c.circle(seal_cx, seal_cy, 24, stroke=1, fill=0)
    c.circle(seal_cx, seal_cy, 20, stroke=1, fill=0)
    c.setFillColor(acc_col)
    c.setFont("Times-Bold", 7.2)
    c.drawCentredString(seal_cx, seal_cy + 3, "OFFICIAL")
    c.drawCentredString(seal_cx, seal_cy - 6, "CHURCH SEAL")

    right_sig_x1 = width - 255
    right_sig_x2 = width - 65
    right_center = (right_sig_x1 + right_sig_x2) / 2.0
    c.setFillColor(pri_col)
    c.setFont("Times-BoldItalic", 12.0)
    c.drawCentredString(right_center, sig_y + 24, "CTG Registrar")
    c.setStrokeColor(pri_col)
    c.setLineWidth(1.0)
    c.line(right_sig_x1, sig_y + 18, right_sig_x2, sig_y + 18)
    c.setFillColor(pri_col)
    c.setFont("Times-Bold", 9.8)
    c.drawCentredString(right_center, sig_y + 4, "Master Admin / Church Registrar")
    c.setFont("Times-Roman", 8.8)
    c.drawCentredString(right_center, sig_y - 8, "Authorized Signatory")

    c.showPage()
    c.save()
    return buf.getvalue()


def render_marriage_certificate_html_preview(
    record: Dict[str, Any],
    certificate_id: str = "CTG-MAR-PREVIEW",
    issuance_date: str = "",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    orientation: str = "Portrait",
    custom_heading: str = "CERTIFICATE OF MARRIAGE",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> str:
    """Renders an instant A4 Portrait HTML preview of the selected Marriage Certificate template with optional signature."""
    import base64 as _b64
    import html as _hm

    t_key = normalize_marriage_template_key(template_key)
    pri_hex, acc_hex, bg_hex, _, _, _ = _resolve_marriage_palette(t_key)
    tpl_label = OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES.get(t_key, t_key)

    def _e(k: str, fallback: str = "______________________") -> str:
        v = str(record.get(k) or "").strip()
        return _hm.escape(v) if v else fallback

    sig_html = (
        f"<img src='data:image/png;base64,{_b64.b64encode(clean_signature_image_bytes(signature_image_bytes)).decode('ascii')}' style='max-height:46px;max-width:150px;object-fit:contain;margin-bottom:2px;'/>"
        if signature_image_bytes
        else f"<div style='font-family:Georgia,serif;font-style:italic;font-weight:700;font-size:1.05rem;color:{pri_hex};margin-bottom:2px;'>{_hm.escape(signature_text or 'T. T. Abaquita')}</div>"
    )
    banner_style = (
        f"background:{pri_hex};color:#FFFFFF;padding:12px 16px;border-radius:6px;margin-bottom:10px;"
        if t_key == "TEMPLATE_2_EMERALD_SANCTUARY"
        else f"padding:6px 12px;margin-bottom:8px;color:{pri_hex};"
    )
    items = [
        ("Husband (Groom)", _e("Husband Name")),
        ("Wife (Bride)", _e("Wife Name")),
        ("Husband Parents", f"{_e('Husband Father')} & {_e('Husband Mother')}"),
        ("Wife Parents", f"{_e('Wife Father')} & {_e('Wife Mother')}"),
        ("Date of Marriage", _e("Date of Marriage")),
        ("Place of Marriage", _e("Place of Marriage")),
        ("Marriage License No.", _e("Marriage License No.")),
        ("Officiating Priest", _e("Officiating Priest / Minister")),
        ("Witnesses / Sponsors", _e("Witnesses / Sponsors")),
        ("MC / Book / Page", f"{_e('MC Number', 'AUTO')} | Book {_e('Book Number', '1')} / Page {_e('Page Number', '—')}"),
    ]
    rows_html = "".join(
        f"<tr><td style='padding:5px 8px;font-weight:700;color:{pri_hex};border-bottom:1px dotted #CBD5E1;width:30%;font-size:0.84rem;'>{_hm.escape(l)}:</td>"
        f"<td style='padding:5px 8px;color:#0F172A;border-bottom:1px dotted #CBD5E1;font-weight:600;font-size:0.86rem;'>{v}</td></tr>"
        for l, v in items
    )
    _is_land_mpv = str(orientation or "Portrait").strip().lower() == "landscape"
    _a4_mdim_css = (
        "max-width:1050px;min-height:742px;aspect-ratio:297/210;"
        if _is_land_mpv
        else "max-width:794px;min-height:1123px;aspect-ratio:210/297;"
    )
    return f"""
    <div style="background:#0F172A;padding:18px 12px;border-radius:12px;margin:10px 0;">
    <div style="{_a4_mdim_css}width:100%;margin:0 auto;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;background:{bg_hex};border:4px double {pri_hex};outline:2px solid {acc_hex};outline-offset:-10px;border-radius:4px;padding:34px 38px;color:#0F172A;font-family:'Times New Roman',Georgia,serif;box-shadow:0 10px 30px rgba(0,0,0,0.45);">
        <div style="display:flex;justify-content:space-between;font-family:Arial,sans-serif;font-size:0.72rem;color:#475569;margin-bottom:6px;">
            <span>🎨 <b>Active Template:</b> {_hm.escape(tpl_label)}</span>
            <span>📐 <b>Layout:</b> A4 {_hm.escape(orientation.upper())}</span>
        </div>
        <div style="text-align:center;{banner_style}">
            <div style="font-size:1.25rem;font-weight:800;letter-spacing:0.06em;">CHURCH OF THE TEMPLE OF GOD</div>
            <div style="font-size:0.88rem;font-weight:700;color:{acc_hex if t_key == 'TEMPLATE_2_EMERALD_SANCTUARY' else '#334155'};">Parish: {_e('Parish', '9 Official Philippine Parishes')}</div>
        </div>
        <div style="text-align:center;margin:8px 0 10px 0;">
            <div style="font-size:1.45rem;font-weight:800;color:{acc_hex if t_key != 'TEMPLATE_3_ROYAL_PARCHMENT' else pri_hex};border-bottom:2px solid {acc_hex};display:inline-block;">{_hm.escape(custom_heading.upper())}</div>
            <div style="font-size:1.15rem;font-weight:800;color:{pri_hex};margin-top:8px;">{_e('Husband Name', '[Groom]')} &amp; {_e('Wife Name', '[Bride]')}</div>
        </div>
        <table style="width:100%;border-collapse:collapse;"><tbody>{rows_html}</tbody></table>
        <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:20px;padding-top:10px;">
            <div style="text-align:center;width:38%;">{sig_html}<div style="font-weight:700;font-size:0.84rem;">{_e('Officiating Priest / Minister', '')}</div><div style="border-top:1.5px solid {pri_hex};padding-top:3px;font-weight:700;font-size:0.78rem;color:{pri_hex};">Officiating Minister / Parish Priest</div></div>
            <div style="text-align:center;width:20%;"><div style="border:2px solid {acc_hex};border-radius:50%;width:60px;height:60px;margin:0 auto;display:flex;flex-direction:column;justify-content:center;align-items:center;color:{acc_hex};font-weight:800;font-size:0.60rem;"><span>OFFICIAL</span><span>CTG SEAL</span></div></div>
            <div style="text-align:center;width:38%;"><div style="font-family:Georgia,serif;font-style:italic;font-weight:700;font-size:1.0rem;color:{pri_hex};">CTG Registrar</div><div style="border-top:1.5px solid {pri_hex};padding-top:3px;font-weight:700;font-size:0.78rem;color:{pri_hex};">Master Admin / Church Registrar</div></div>
        </div>
    </div>
    </div>
    """
