# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
templates/baptismal_certificate.py — Multi-Template CTG Certificate of Baptism Engine (PDF, Excel & HTML)
=========================================================================================================
- Supports 4 Official Built-In Certificate Templates + Custom Google Drive Uploaded Templates:
  1. TEMPLATE_1_CLASSIC_GOLD_NAVY: Official CTG Classic Gold & Navy Cathedral Template (Default)
  2. TEMPLATE_2_EMERALD_SANCTUARY: CTG Emerald Green & Gold Sanctuary Template (Church Green & Gold)
  3. TEMPLATE_3_ROYAL_PARCHMENT_27: Royal Parchment Heritage Archival Template (Full 27 Sacramental Fields)
  4. TEMPLATE_4_MODERN_FORMAL: Modern Clean White & Gold Formal Certificate Template
  5. CUSTOM_DRIVE_TEMPLATE: Custom Uploaded Google Drive Template (.xlsx / .html / Background Image)
- Generates print-ready A4 Portrait / Landscape PDFs, live HTML previews, and editable Google Drive Excel
  templates (`CTG_Official_Baptismal_Certificate_Template_2027.xlsx`) populated with all encoded info.
"""

import html as _html_mod
import importlib
import io
import os
import re
from typing import Any, Dict, List, Optional, Tuple

NAVY_HEX = "#0F2C59"
GOLD_HEX = "#D4AF37"
EMERALD_HEX = "#0D472A"
BRONZE_HEX = "#8B6508"
PARCHMENT_BG_HEX = "#FFFDF5"
SLATE_HEX = "#334155"

OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES: Dict[str, str] = {
    "TEMPLATE_1_CLASSIC_GOLD_NAVY": "1. Official CTG Classic Gold & Navy Cathedral Template (Default)",
    "TEMPLATE_2_EMERALD_SANCTUARY": "2. CTG Emerald Green & Gold Sanctuary Template (Church Green & Gold)",
    "TEMPLATE_3_ROYAL_PARCHMENT_27": "3. Royal Parchment Heritage Archival Template (Buong 27 Sacramental Fields)",
    "TEMPLATE_4_MODERN_FORMAL": "4. Modern Clean White & Gold Formal Certificate Template",
    "CUSTOM_DRIVE_TEMPLATE": "5. Custom Uploaded Google Drive Template (Mula sa Google Drive Template Folder)",
}

BAPTISMAL_27_FIELDS_ORDER: List[str] = [
    "Parish",
    "Address",
    "Province",
    "Name of the Child",
    "Date of Baptism",
    "Place of Birth",
    "Filiation/Sex",
    "Nationality",
    "Date of Birth",
    "Name of the Father",
    "Father's Residence",
    "Name of the Mother",
    "Mother's Residence",
    "Paternal Grandparents",
    "Maternal Grandparents",
    "Vecindad",
    "Sponsors",
    "Civil Status",
    "Residences",
    "Officiating Priest",
    "Place of Baptism",
    "Day of Baptism",
    "Month of Baptism",
    "Year of Baptism",
    "Book Number",
    "Page Number",
    "Cura Parocco",
]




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

def normalize_template_key(raw_key: str) -> str:
    k = str(raw_key or "").strip()
    if k in OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES:
        return k
    for code, label in OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES.items():
        if k.lower() == label.lower() or code.lower() in k.lower():
            return code
    if "emerald" in k.lower() or "green" in k.lower() or k.startswith("2"):
        return "TEMPLATE_2_EMERALD_SANCTUARY"
    if "parchment" in k.lower() or "27" in k.lower() or k.startswith("3"):
        return "TEMPLATE_3_ROYAL_PARCHMENT_27"
    if "modern" in k.lower() or k.startswith("4"):
        return "TEMPLATE_4_MODERN_FORMAL"
    if "custom" in k.lower() or "drive" in k.lower() or k.startswith("5"):
        return "CUSTOM_DRIVE_TEMPLATE"
    return "TEMPLATE_1_CLASSIC_GOLD_NAVY"


def _resolve_template_palette(template_key: str) -> Tuple[str, str, str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    t_key = normalize_template_key(template_key)
    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        return EMERALD_HEX, GOLD_HEX, "#FFFFFF", (13, 71, 42), (212, 175, 55), (255, 255, 255)
    if t_key == "TEMPLATE_3_ROYAL_PARCHMENT_27":
        return BRONZE_HEX, GOLD_HEX, PARCHMENT_BG_HEX, (110, 75, 12), (184, 134, 11), (255, 253, 244)
    if t_key == "TEMPLATE_4_MODERN_FORMAL":
        return "#1E293B", GOLD_HEX, "#FFFFFF", (30, 41, 59), (212, 175, 55), (255, 255, 255)
    return NAVY_HEX, GOLD_HEX, "#FFFFFF", (15, 44, 89), (212, 175, 55), (255, 255, 255)


def _render_via_pillow_pdf(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    is_land: bool,
    custom_heading: str,
    custom_wording: str,
    blank_marker: str,
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    custom_bg_image_bytes: bytes = b"",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> bytes:
    """Zero-ReportLab fallback that generates a valid A4 PDF (%PDF-) using Pillow (PIL)."""
    from PIL import Image, ImageDraw

    t_key = normalize_template_key(template_key)
    _, _, _, pri_rgb, acc_rgb, bg_rgb = _resolve_template_palette(t_key)
    slate_rgb = (51, 65, 85)

    w, h = (1754, 1240) if is_land else (1240, 1754)
    im = Image.new("RGB", (w, h), bg_rgb)
    if custom_bg_image_bytes:
        try:
            bg_im = Image.open(io.BytesIO(custom_bg_image_bytes)).convert("RGB").resize((w, h))
            im = Image.blend(im, bg_im, alpha=0.18)
        except Exception:
            pass
    dr = ImageDraw.Draw(im)

    dr.rectangle([45, 45, w - 45, h - 45], outline=pri_rgb, width=6)
    dr.rectangle([62, 62, w - 62, h - 62], outline=acc_rgb, width=3)

    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        dr.rectangle([65, 65, w - 65, 165], fill=pri_rgb)
        dr.text((w // 2 - 180, 95), "CHURCH OF THE TEMPLE OF GOD", fill=(255, 255, 255))
        parish_val = str(record.get("Parish") or "").strip() or blank_marker
        dr.text((w // 2 - 140, 130), f"Parish: {parish_val}", fill=acc_rgb)
    else:
        dr.text((w // 2 - 180, 100), "CHURCH OF THE TEMPLE OF GOD", fill=pri_rgb)
        parish_val = str(record.get("Parish") or "").strip() or blank_marker
        dr.text((w // 2 - 140, 135), f"Parish: {parish_val}", fill=slate_rgb)

    dr.text((w // 2 - 170, 185), custom_heading.upper(), fill=acc_rgb)
    dr.text((120, 235), custom_wording[:115], fill=slate_rgb)

    def _val(key: str) -> str:
        v = str(record.get(key) or "").strip()
        return v if v else blank_marker

    if t_key == "TEMPLATE_3_ROYAL_PARCHMENT_27":
        fields = [(col, _val(col)) for col in BAPTISMAL_27_FIELDS_ORDER] + [
            ("Certificate No.:", certificate_id),
            ("Date Issued:", issuance_date),
        ]
        y = 280
        for idx, (lbl, val) in enumerate(fields):
            x_col = 110 if idx < 15 else (w // 2 + 20)
            y_row = y + (idx if idx < 15 else (idx - 15)) * (45 if is_land else 62)
            dr.text((x_col, y_row), f"{lbl}: {val[:38]}", fill=pri_rgb)
    else:
        fields = [
            ("Name of Baptized Person:", _val("Name of the Child")),
            ("Date of Baptism:", _val("Date of Baptism")),
            ("Date of Birth:", _val("Date of Birth")),
            ("Place of Birth:", _val("Place of Birth")),
            ("Place of Baptism:", _val("Place of Baptism")),
            ("Name of Father:", _val("Name of the Father")),
            ("Name of Mother:", _val("Name of the Mother")),
            ("Paternal Grandparents:", _val("Paternal Grandparents")),
            ("Maternal Grandparents:", _val("Maternal Grandparents")),
            ("Sponsors:", _val("Sponsors")),
            ("Officiating Priest:", _val("Officiating Priest")),
            ("Cura Parocco:", _val("Cura Parocco")),
            ("Book & Page No.:", f"Book {_val('Book Number')} / Page {_val('Page Number')}"),
            ("Certificate No. & Issued:", f"{certificate_id} ({issuance_date})"),
        ]
        y = 290
        for lbl, val in fields:
            dr.text((130, y), f"{lbl}  {val}", fill=pri_rgb)
            y += 48 if is_land else 68

    dr.line([(130, h - 140), (460, h - 140)], fill=pri_rgb, width=2)
    dr.text((180, h - 125), "Parish Priest / Cura Parocco", fill=pri_rgb)
    dr.line([(w - 460, h - 140), (w - 130, h - 140)], fill=pri_rgb, width=2)
    dr.text((w - 410, h - 125), "Master Admin / Archivist", fill=pri_rgb)

    buf = io.BytesIO()
    im.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()


def render_baptismal_certificate_pdf(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    orientation: str = "portrait",
    custom_heading: str = "CERTIFICATE OF BAPTISM",
    custom_wording: str = "This is to certify that the person named below received the Sacrament of Christian Baptism according to the rites of the Church of the Temple of God.",
    logo_path: str = "logo.png",
    blank_marker: str = "____________________________",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    custom_bg_image_bytes: bytes = b"",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> bytes:
    """Generates a print-ready A4 PDF Certificate of Baptism in the chosen template style (Portrait or Landscape)."""
    is_land = str(orientation).strip().lower() == "landscape"
    t_key = normalize_template_key(template_key)
    pri_hex, acc_hex, bg_hex, _, _, _ = _resolve_template_palette(t_key)

    try:
        colors = importlib.import_module("reportlab.lib.colors")
        pagesizes = importlib.import_module("reportlab.lib.pagesizes")
        units = importlib.import_module("reportlab.lib.units")
        pdf_canvas = importlib.import_module("reportlab.pdfgen.canvas")
        utils_mod = importlib.import_module("reportlab.lib.utils")
    except Exception:
        return _render_via_pillow_pdf(
            record,
            certificate_id,
            issuance_date,
            is_land,
            custom_heading,
            custom_wording,
            blank_marker,
            template_key=t_key,
            custom_bg_image_bytes=custom_bg_image_bytes,
        )

    A4 = pagesizes.A4
    landscape = pagesizes.landscape
    portrait = pagesizes.portrait
    mm = units.mm

    page_size = landscape(A4) if is_land else portrait(A4)
    width, height = page_size

    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=page_size)
    c.setTitle(f"CTG Certificate of Baptism - {certificate_id} ({t_key})")

    pri_col = colors.HexColor(pri_hex)
    acc_col = colors.HexColor(acc_hex)
    bg_col = colors.HexColor(bg_hex)
    slate = colors.HexColor(SLATE_HEX)

    margin = 13 * mm

    # Background fill for Royal Parchment or custom background image
    if bg_hex.upper() != "#FFFFFF":
        c.setFillColor(bg_col)
        c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=1, stroke=0)

    if custom_bg_image_bytes:
        try:
            img_reader = utils_mod.ImageReader(io.BytesIO(custom_bg_image_bytes))
            c.saveState()
            if hasattr(c, "setFillAlpha"):
                c.setFillAlpha(0.16)
            c.drawImage(
                img_reader,
                margin + 4 * mm,
                margin + 4 * mm,
                width=width - 2 * (margin + 4 * mm),
                height=height - 2 * (margin + 4 * mm),
                preserveAspectRatio=True,
                mask="auto",
            )
            c.restoreState()
        except Exception:
            pass

    # Outer and inner borders
    c.setStrokeColor(pri_col)
    c.setLineWidth(3.2 if t_key != "TEMPLATE_4_MODERN_FORMAL" else 1.8)
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin)

    c.setStrokeColor(acc_col)
    c.setLineWidth(1.4)
    c.rect(
        margin + 3.2 * mm,
        margin + 3.2 * mm,
        width - 2 * (margin + 3.2 * mm),
        height - 2 * (margin + 3.2 * mm),
    )

    top_y = height - margin - 13 * mm
    parish_val = str(record.get("Parish") or "").strip() or blank_marker

    _resolved_logo = logo_path
    if not (_resolved_logo and os.path.exists(_resolved_logo)):
        _mod_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for _cand in ("logo.png", "logo.jpg", os.path.join(_mod_root, "logo.png"), os.path.join(_mod_root, "logo.jpg")):
            if os.path.exists(_cand):
                _resolved_logo = _cand
                break

    if t_key == "TEMPLATE_2_EMERALD_SANCTUARY":
        banner_h = 22 * mm
        c.setFillColor(pri_col)
        c.rect(
            margin + 4.5 * mm,
            height - margin - 4.5 * mm - banner_h,
            width - 2 * (margin + 4.5 * mm),
            banner_h,
            fill=1,
            stroke=0,
        )
        if _resolved_logo and os.path.exists(_resolved_logo):
            try:
                c.drawImage(
                    _resolved_logo,
                    margin + 8 * mm,
                    height - margin - 4.5 * mm - banner_h + 2 * mm,
                    width=18 * mm,
                    height=18 * mm,
                    preserveAspectRatio=True,
                    mask="auto",
                )
            except Exception:
                pass
        c.setFillColor(colors.white)
        c.setFont("Times-Bold", 15)
        c.drawCentredString(width / 2, height - margin - 13 * mm, "CHURCH OF THE TEMPLE OF GOD")
        c.setFillColor(acc_col)
        c.setFont("Times-Bold", 10.5)
        c.drawCentredString(width / 2, height - margin - 20 * mm, f"PARISH: {parish_val.upper()}")
        top_y = height - margin - 18 * mm
    else:
        if _resolved_logo and os.path.exists(_resolved_logo):
            try:
                c.drawImage(
                    _resolved_logo,
                    width / 2 - 10 * mm,
                    top_y - 14 * mm,
                    width=20 * mm,
                    height=20 * mm,
                    preserveAspectRatio=True,
                    mask="auto",
                )
                top_y -= 18 * mm
            except Exception:
                pass
        c.setFillColor(pri_col)
        c.setFont("Times-Bold", 15)
        c.drawCentredString(width / 2, top_y, "CHURCH OF THE TEMPLE OF GOD")
        c.setFont("Times-Roman", 10)
        c.setFillColor(slate)
        c.drawCentredString(width / 2, top_y - 5.5 * mm, f"Parish: {parish_val}")

    c.setFillColor(acc_col if t_key != "TEMPLATE_3_ROYAL_PARCHMENT_27" else pri_col)
    c.setFont("Times-Bold", 23 if is_land else 21)
    c.drawCentredString(width / 2, top_y - 16 * mm, custom_heading.upper())

    c.setStrokeColor(acc_col)
    c.setLineWidth(1.0)
    c.line(width * 0.20, top_y - 19 * mm, width * 0.80, top_y - 19 * mm)

    c.setFillColor(slate)
    c.setFont("Times-Italic", 10)
    c.drawCentredString(width / 2, top_y - 25.5 * mm, custom_wording[:120])

    def _val(key: str) -> str:
        v = str(record.get(key) or "").strip()
        return v if v else blank_marker

    if t_key == "TEMPLATE_3_ROYAL_PARCHMENT_27":
        # Full 27-field Archival Layout in 2 balanced columns
        all_27_items = [(col, _val(col)) for col in BAPTISMAL_27_FIELDS_ORDER] + [
            ("Certificate No.", certificate_id),
            ("Date Issued", issuance_date),
            ("Record ID", str(record.get("Record ID") or "NEW-BAPTISM")),
        ]
        mid = (len(all_27_items) + 1) // 2
        col_left_items = all_27_items[:mid]
        col_right_items = all_27_items[mid:]
        body_top = top_y - 34 * mm
        avail_h = (body_top - (margin + 32 * mm))
        row_step = max(6.2 * mm, avail_h / float(max(len(col_left_items), 1)))
        col1_x = margin + 9 * mm
        col2_x = width / 2 + 3 * mm
        lbl_off = 37 * mm
        for idx, (lbl, val) in enumerate(col_left_items):
            y_pos = body_top - idx * row_step
            c.setFillColor(pri_col)
            c.setFont("Times-Bold", 8.6)
            c.drawString(col1_x, y_pos, f"{lbl}:")
            c.setFillColor(colors.black)
            c.setFont("Times-Roman", 8.8)
            c.drawString(col1_x + lbl_off, y_pos, val[:36])
        for idx, (lbl, val) in enumerate(col_right_items):
            y_pos = body_top - idx * row_step
            c.setFillColor(pri_col)
            c.setFont("Times-Bold", 8.6)
            c.drawString(col2_x, y_pos, f"{lbl}:")
            c.setFillColor(colors.black)
            c.setFont("Times-Roman", 8.8)
            c.drawString(col2_x + lbl_off, y_pos, val[:36])
    else:
        # Highlighted Child Name Banner
        child_nm = _val("Name of the Child")
        c.setFillColor(pri_col)
        c.setFont("Times-Bold", 15 if is_land else 14)
        c.drawCentredString(width / 2, top_y - 34 * mm, child_nm.upper())
        c.setStrokeColor(acc_col)
        c.setLineWidth(0.7)
        c.line(width * 0.25, top_y - 36 * mm, width * 0.75, top_y - 36 * mm)

        fields_left = [
            ("Name of Baptized:", _val("Name of the Child")),
            ("Date of Baptism:", _val("Date of Baptism")),
            ("Date of Birth:", _val("Date of Birth")),
            ("Place of Birth:", _val("Place of Birth")),
            ("Filiation / Sex:", _val("Filiation/Sex")),
            ("Nationality:", _val("Nationality")),
            ("Name of Father:", _val("Name of the Father")),
            ("Name of Mother:", _val("Name of the Mother")),
        ]
        fields_right = [
            ("Paternal Grandparents:", _val("Paternal Grandparents")),
            ("Maternal Grandparents:", _val("Maternal Grandparents")),
            ("Sponsors (Ninong/Ninang):", _val("Sponsors")),
            ("Officiating Priest:", _val("Officiating Priest")),
            ("Place of Baptism:", _val("Place of Baptism")),
            ("Cura Parocco:", _val("Cura Parocco")),
            ("Book & Page Number:", f"Book {_val('Book Number')} / Page {_val('Page Number')}"),
            ("Certificate No. / Issued:", f"{certificate_id} ({issuance_date})"),
        ]

        body_top = top_y - 45 * mm
        if is_land:
            row_step = 8.8 * mm
            col1_x = margin + 11 * mm
            col2_x = width / 2 + 4 * mm
            for idx, (lbl, val) in enumerate(fields_left):
                y_pos = body_top - idx * row_step
                c.setFillColor(pri_col)
                c.setFont("Times-Bold", 9.8)
                c.drawString(col1_x, y_pos, lbl)
                c.setFillColor(colors.black)
                c.setFont("Times-Roman", 10.2)
                c.drawString(col1_x + 42 * mm, y_pos, val[:42])
            for idx, (lbl, val) in enumerate(fields_right):
                y_pos = body_top - idx * row_step
                c.setFillColor(pri_col)
                c.setFont("Times-Bold", 9.8)
                c.drawString(col2_x, y_pos, lbl)
                c.setFillColor(colors.black)
                c.setFont("Times-Roman", 10.2)
                c.drawString(col2_x + 44 * mm, y_pos, val[:42])
        else:
            all_fields = fields_left + fields_right
            avail_h = body_top - (margin + 32 * mm)
            row_step = min(9.5 * mm, max(7.2 * mm, avail_h / float(len(all_fields))))
            col_x = margin + 14 * mm
            for idx, (lbl, val) in enumerate(all_fields):
                y_pos = body_top - idx * row_step
                c.setFillColor(pri_col)
                c.setFont("Times-Bold", 10.0)
                c.drawString(col_x, y_pos, lbl)
                c.setFillColor(colors.black)
                c.setFont("Times-Roman", 10.5)
                c.drawString(col_x + 50 * mm, y_pos, val[:58])

    sig_y = margin + 24 * mm
    c.setStrokeColor(pri_col)
    c.setLineWidth(0.8)
    c.line(margin + 14 * mm, sig_y, margin + 72 * mm, sig_y)
    c.line(width - margin - 72 * mm, sig_y, width - margin - 14 * mm, sig_y)

    cura_val = str(record.get("Cura Parocco") or record.get("Officiating Priest") or "Msgr. Servant Troadio T. Abaquita").strip()
    _sig_drawn_img = False
    if signature_image_bytes:
        try:
            _clean_sb = clean_signature_image_bytes(signature_image_bytes)
            _sig_reader = utils_mod.ImageReader(io.BytesIO(_clean_sb))
            c.drawImage(
                _sig_reader,
                margin + 22 * mm,
                sig_y + 4.5 * mm,
                width=42 * mm,
                height=14 * mm,
                preserveAspectRatio=True,
                mask="auto",
            )
            _sig_drawn_img = True
        except Exception:
            _sig_drawn_img = False
    c.setFillColor(pri_col)
    c.setFont("Times-BoldItalic", 12.5)
    if not _sig_drawn_img:
        _sig_txt_use = str(signature_text or "").strip() or "T. T. Abaquita"
        c.drawCentredString(margin + 43 * mm, sig_y + 7.5 * mm, _sig_txt_use[:32])
    c.drawCentredString(width - margin - 43 * mm, sig_y + 7.5 * mm, "CTG Archivist")
    if cura_val:
        c.setFillColor(colors.black)
        c.setFont("Times-Bold", 9.5)
        c.drawCentredString(margin + 43 * mm, sig_y + 2.0 * mm, cura_val[:38])
    c.drawCentredString(width - margin - 43 * mm, sig_y + 2.0 * mm, "CTG Master Admin / Archivist")

    c.setFillColor(pri_col)
    c.setFont("Times-Bold", 9.2)
    c.drawCentredString(margin + 43 * mm, sig_y - 4.5 * mm, "Parish Priest / Cura Parocco")
    c.drawCentredString(width - margin - 43 * mm, sig_y - 4.5 * mm, "Master Admin / Archivist")

    c.setStrokeColor(acc_col)
    c.setLineWidth(1.2)
    c.circle(width / 2, sig_y - 1 * mm, 12 * mm)
    c.setFillColor(acc_col)
    c.setFont("Times-Bold", 7.5)
    c.drawCentredString(width / 2, sig_y + 0.5 * mm, "OFFICIAL")
    c.drawCentredString(width / 2, sig_y - 3.5 * mm, "CTG SEAL")

    c.showPage()
    c.save()
    return buf.getvalue()


def render_baptismal_certificate_html_preview(
    record: Dict[str, Any],
    certificate_id: str = "CTG-CERT-PREVIEW",
    issuance_date: str = "",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    orientation: str = "portrait",
    custom_heading: str = "CERTIFICATE OF BAPTISM",
    custom_wording: str = "This is to certify that the person named below received the Sacrament of Christian Baptism according to the rites of the Church of the Temple of God.",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> str:
    """Renders an instant, high-clarity HTML preview of the selected Baptismal Certificate template
    so the user can inspect how all encoded fields look before printing or saving to Google Drive."""
    t_key = normalize_template_key(template_key)
    pri_hex, acc_hex, bg_hex, _, _, _ = _resolve_template_palette(t_key)
    tpl_label = OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES.get(t_key, t_key)

    def _e(k: str, fallback: str = "______________________") -> str:
        v = str(record.get(k) or "").strip()
        return _html_mod.escape(v) if v else fallback

    if t_key == "TEMPLATE_3_ROYAL_PARCHMENT_27":
        items = [(col, _e(col)) for col in BAPTISMAL_27_FIELDS_ORDER]
    else:
        items = [
            ("Name of Baptized Person", _e("Name of the Child")),
            ("Date of Baptism", _e("Date of Baptism")),
            ("Date of Birth", _e("Date of Birth")),
            ("Place of Birth", _e("Place of Birth")),
            ("Filiation / Sex", _e("Filiation/Sex")),
            ("Nationality", _e("Nationality")),
            ("Name of the Father", _e("Name of the Father")),
            ("Father's Residence", _e("Father's Residence")),
            ("Name of the Mother", _e("Name of the Mother")),
            ("Mother's Residence", _e("Mother's Residence")),
            ("Paternal Grandparents", _e("Paternal Grandparents")),
            ("Maternal Grandparents", _e("Maternal Grandparents")),
            ("Sponsors (Ninong/Ninang)", _e("Sponsors")),
            ("Officiating Priest", _e("Officiating Priest")),
            ("Place of Baptism", _e("Place of Baptism")),
            ("Cura Parocco", _e("Cura Parocco")),
            ("Book & Page Number", f"Book {_e('Book Number', '?')} / Page {_e('Page Number', '?')}"),
            ("Certificate No. & Date", f"{_html_mod.escape(certificate_id)} ({_html_mod.escape(issuance_date or 'Today')})"),
        ]

    rows_html = []
    for i in range(0, len(items), 2):
        l1, v1 = items[i]
        l2, v2 = items[i + 1] if (i + 1) < len(items) else ("", "")
        rows_html.append(
            f"<tr>"
            f"<td style='padding:5px 8px;font-weight:700;color:{pri_hex};border-bottom:1px dotted #CBD5E1;width:22%;font-size:0.82rem;'>{_html_mod.escape(l1)}:</td>"
            f"<td style='padding:5px 8px;color:#0F172A;border-bottom:1px dotted #CBD5E1;width:28%;font-weight:600;font-size:0.84rem;'>{v1}</td>"
            f"<td style='padding:5px 8px;font-weight:700;color:{pri_hex};border-bottom:1px dotted #CBD5E1;width:22%;font-size:0.82rem;'>{_html_mod.escape(l2) + ':' if l2 else ''}</td>"
            f"<td style='padding:5px 8px;color:#0F172A;border-bottom:1px dotted #CBD5E1;width:28%;font-weight:600;font-size:0.84rem;'>{v2}</td>"
            f"</tr>"
        )

    banner_style = (
        f"background:{pri_hex};color:#FFFFFF;padding:12px 16px;border-radius:6px;margin-bottom:10px;"
        if t_key == "TEMPLATE_2_EMERALD_SANCTUARY"
        else f"padding:6px 12px;margin-bottom:8px;color:{pri_hex};"
    )
    sub_color = acc_hex if t_key == "TEMPLATE_2_EMERALD_SANCTUARY" else "#334155"

    _is_land_pv = str(orientation or "portrait").strip().lower() == "landscape"
    _a4_dim_css = (
        "max-width:1050px;min-height:742px;aspect-ratio:297/210;"
        if _is_land_pv
        else "max-width:794px;min-height:1123px;aspect-ratio:210/297;"
    )
    return f"""
    <div style="background:#0F172A;padding:18px 12px;border-radius:12px;margin:10px 0;">
    <div style="{_a4_dim_css}width:100%;margin:0 auto;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;background:{bg_hex};border:4px double {pri_hex};outline:2px solid {acc_hex};outline-offset:-10px;border-radius:4px;padding:34px 38px;color:#0F172A;font-family:'Times New Roman',Georgia,serif;box-shadow:0 10px 30px rgba(0,0,0,0.45);">
        <div style="display:flex;justify-content:space-between;align-items:center;font-family:Arial,sans-serif;font-size:0.72rem;color:#475569;margin-bottom:6px;">
            <span>🎨 <b>Active Template:</b> {_html_mod.escape(tpl_label)}</span>
            <span>📐 <b>Layout:</b> {_html_mod.escape(orientation.upper())}</span>
        </div>
        <div style="text-align:center;{banner_style}">
            <div style="font-size:1.25rem;font-weight:800;letter-spacing:0.06em;">CHURCH OF THE TEMPLE OF GOD</div>
            <div style="font-size:0.90rem;font-weight:700;color:{sub_color};margin-top:2px;">Parish: {_e('Parish', 'All 9 Official Philippine Parishes')}</div>
        </div>
        <div style="text-align:center;margin:10px 0 12px 0;">
            <div style="font-size:1.55rem;font-weight:800;color:{acc_hex if t_key != 'TEMPLATE_3_ROYAL_PARCHMENT_27' else pri_hex};letter-spacing:0.05em;border-bottom:2px solid {acc_hex};display:inline-block;padding-bottom:3px;">
                {_html_mod.escape(custom_heading.upper())}
            </div>
            <div style="font-style:italic;font-size:0.86rem;color:#334155;margin-top:6px;">
                {_html_mod.escape(custom_wording)}
            </div>
            <div style="font-size:1.22rem;font-weight:800;color:{pri_hex};margin-top:8px;text-decoration:underline;">
                {_e('Name of the Child', '[Pangalan ng Na-Baptize]')}
            </div>
        </div>
        <table style="width:100%;border-collapse:collapse;margin-top:8px;">
            <tbody>
                {''.join(rows_html)}
            </tbody>
        </table>
        <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:22px;padding-top:12px;">
            <div style="text-align:center;width:36%;">
                {(f"<img src='data:image/png;base64,{__import__('base64').b64encode(clean_signature_image_bytes(signature_image_bytes)).decode('ascii')}' style='max-height:46px;max-width:150px;object-fit:contain;margin-bottom:2px;'/>" if signature_image_bytes else f"<div style='font-family:Georgia,serif;font-style:italic;font-weight:700;font-size:1.05rem;color:{pri_hex};margin-bottom:2px;'>{_html_mod.escape(signature_text or 'T. T. Abaquita')}</div>")}
                <div style="font-weight:700;font-size:0.85rem;color:#0F172A;min-height:18px;">{_e('Cura Parocco', '')}</div>
                <div style="border-top:1.5px solid {pri_hex};padding-top:4px;font-weight:700;font-size:0.80rem;color:{pri_hex};">
                    Parish Priest / Cura Parocco
                </div>
            </div>
            <div style="text-align:center;width:22%;">
                <div style="border:2px solid {acc_hex};border-radius:50%;width:64px;height:64px;margin:0 auto;display:flex;flex-direction:column;justify-content:center;align-items:center;color:{acc_hex};font-weight:800;font-size:0.62rem;line-height:1.15;">
                    <span>OFFICIAL</span>
                    <span>CTG SEAL</span>
                </div>
            </div>
            <div style="text-align:center;width:36%;">
                <div style="font-family:Georgia,serif;font-style:italic;font-weight:700;font-size:1.0rem;color:{pri_hex};margin-bottom:2px;">CTG Archivist</div>
                <div style="font-weight:700;font-size:0.85rem;color:#0F172A;min-height:18px;">CTG Baptismal Archivist</div>
                <div style="border-top:1.5px solid {pri_hex};padding-top:4px;font-weight:700;font-size:0.80rem;color:{pri_hex};">
                    Master Admin / Archivist
                </div>
            </div>
        </div>
    </div>
    </div>
    """


def build_official_baptismal_certificate_excel_template_bytes(
    record: Optional[Dict[str, Any]] = None,
    certificate_id: str = "CTG-CERT-TEMPLATE-2027",
    issuance_date: str = "",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
) -> bytes:
    """Builds a ready-to-use, Google-Drive-compatible Excel workbook (`CTG_Official_Baptismal_Certificate_Template_2027.xlsx`)
    with 4 sheets:
      1. 1_CLASSIC_GOLD_NAVY_CERT (Printable Certificate Template — auto-populated if `record` is provided, or with {{Field}} placeholders)
      2. 2_EMERALD_SANCTUARY_CERT (CTG Emerald Green & Gold Sanctuary Certificate Template)
      3. 3_FULL_27_FIELDS_ARCHIVAL (Complete 27-Field Historical & New Baptism Certificate Template)
      4. 4_NEW_BAPTISM_27COL_ROW (Standard 27-Column Row for OVERALL BAPTISMAL CERTIFICATE LIST.xlsx)
    """
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    rec = dict(record or {})
    is_blank_template = not any(str(rec.get(k) or "").strip() for k in ("Name of the Child", "Date of Baptism", "Name of the Father"))

    def _cell_val(field_name: str) -> str:
        v = str(rec.get(field_name) or "").strip()
        if v:
            return v
        return f"{{{{{field_name}}}}}" if is_blank_template else ""

    wb = openpyxl.Workbook()

    thin_gold = Side(style="thin", color="D4AF37")
    double_navy = Side(style="double", color="0F2C59")
    double_emerald = Side(style="double", color="0D472A")
    grid_border = Border(left=thin_gold, right=thin_gold, top=thin_gold, bottom=thin_gold)

    def _populate_cert_sheet(ws, title_theme_hex: str, accent_hex: str, border_side: Side, include_all_27: bool = False):
        ws.views.sheetView[0].showGridLines = True
        ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
        ws.page_setup.paperSize = ws.PAPERSIZE_A4

        ws.column_dimensions["A"].width = 4
        ws.column_dimensions["B"].width = 26
        ws.column_dimensions["C"].width = 30
        ws.column_dimensions["D"].width = 26
        ws.column_dimensions["E"].width = 30
        ws.column_dimensions["F"].width = 4

        ws.merge_cells("B2:E2")
        c_hdr = ws["B2"]
        c_hdr.value = "CHURCH OF THE TEMPLE OF GOD"
        c_hdr.font = Font(name="Times New Roman", size=16, bold=True, color="FFFFFF")
        c_hdr.fill = PatternFill("solid", fgColor=title_theme_hex)
        c_hdr.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 28

        ws.merge_cells("B3:E3")
        c_par = ws["B3"]
        c_par.value = f"PARISH: {_cell_val('Parish')}"
        c_par.font = Font(name="Times New Roman", size=11, bold=True, color=title_theme_hex)
        c_par.fill = PatternFill("solid", fgColor="F8FAFC")
        c_par.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[3].height = 20

        ws.merge_cells("B4:E4")
        c_title = ws["B4"]
        c_title.value = "OFFICIAL CERTIFICATE OF BAPTISM"
        c_title.font = Font(name="Times New Roman", size=18, bold=True, color=accent_hex)
        c_title.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[4].height = 30

        ws.merge_cells("B5:E5")
        c_word = ws["B5"]
        c_word.value = "This is to certify that the person named below received the Sacrament of Christian Baptism according to the rites of the Church of the Temple of God."
        c_word.font = Font(name="Times New Roman", size=10, italic=True, color="334155")
        c_word.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[5].height = 26

        ws.merge_cells("B6:E6")
        c_child = ws["B6"]
        c_child.value = _cell_val("Name of the Child")
        c_child.font = Font(name="Times New Roman", size=15, bold=True, underline="single", color=title_theme_hex)
        c_child.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[6].height = 26

        if include_all_27:
            pairs = [(col, _cell_val(col)) for col in BAPTISMAL_27_FIELDS_ORDER] + [
                ("Certificate No.", certificate_id if not is_blank_template else "{{Certificate No}}"),
                ("Date Issued", issuance_date if not is_blank_template else "{{Date Issued}}"),
                ("Record ID", str(rec.get("Record ID") or ("{{Record ID}}" if is_blank_template else "NEW-BAPTISM"))),
            ]
        else:
            pairs = [
                ("Name of the Child", _cell_val("Name of the Child")),
                ("Date of Baptism", _cell_val("Date of Baptism")),
                ("Date of Birth", _cell_val("Date of Birth")),
                ("Place of Birth", _cell_val("Place of Birth")),
                ("Filiation/Sex", _cell_val("Filiation/Sex")),
                ("Nationality", _cell_val("Nationality")),
                ("Name of the Father", _cell_val("Name of the Father")),
                ("Father's Residence", _cell_val("Father's Residence")),
                ("Name of the Mother", _cell_val("Name of the Mother")),
                ("Mother's Residence", _cell_val("Mother's Residence")),
                ("Paternal Grandparents", _cell_val("Paternal Grandparents")),
                ("Maternal Grandparents", _cell_val("Maternal Grandparents")),
                ("Sponsors", _cell_val("Sponsors")),
                ("Officiating Priest", _cell_val("Officiating Priest")),
                ("Place of Baptism", _cell_val("Place of Baptism")),
                ("Cura Parocco", _cell_val("Cura Parocco")),
                ("Book Number", _cell_val("Book Number")),
                ("Page Number", _cell_val("Page Number")),
                ("Certificate No.", certificate_id if not is_blank_template else "{{Certificate No}}"),
                ("Date Issued", issuance_date if not is_blank_template else "{{Date Issued}}"),
            ]

        r_cur = 8
        for idx in range(0, len(pairs), 2):
            lbl1, val1 = pairs[idx]
            lbl2, val2 = pairs[idx + 1] if (idx + 1) < len(pairs) else ("", "")
            ws.row_dimensions[r_cur].height = 21

            c_l1 = ws.cell(r_cur, 2, f"{lbl1}:")
            c_l1.font = Font(name="Times New Roman", size=10, bold=True, color=title_theme_hex)
            c_l1.fill = PatternFill("solid", fgColor="F8FAFC")
            c_l1.border = grid_border

            c_v1 = ws.cell(r_cur, 3, val1)
            c_v1.font = Font(name="Times New Roman", size=10, bold=False, color="000000")
            c_v1.border = grid_border

            c_l2 = ws.cell(r_cur, 4, f"{lbl2}:" if lbl2 else "")
            c_l2.font = Font(name="Times New Roman", size=10, bold=True, color=title_theme_hex)
            c_l2.fill = PatternFill("solid", fgColor="F8FAFC")
            c_l2.border = grid_border

            c_v2 = ws.cell(r_cur, 5, val2)
            c_v2.font = Font(name="Times New Roman", size=10, bold=False, color="000000")
            c_v2.border = grid_border
            r_cur += 1

        sig_row = r_cur + 2
        ws.cell(sig_row, 2, _cell_val("Cura Parocco")).font = Font(name="Times New Roman", size=10, bold=True)
        ws.cell(sig_row, 5, "CTG Baptismal Archivist").font = Font(name="Times New Roman", size=10, bold=True)
        ws.cell(sig_row + 1, 2, "Parish Priest / Cura Parocco").font = Font(name="Times New Roman", size=10, bold=True, color=title_theme_hex)
        ws.cell(sig_row + 1, 5, "Master Admin / Archivist").font = Font(name="Times New Roman", size=10, bold=True, color=title_theme_hex)

        for rr in range(2, sig_row + 3):
            for cc in range(2, 6):
                cell_b = ws.cell(rr, cc)
                top_s = border_side if rr == 2 else cell_b.border.top
                bot_s = border_side if rr == sig_row + 2 else cell_b.border.bottom
                left_s = border_side if cc == 2 else cell_b.border.left
                right_s = border_side if cc == 5 else cell_b.border.right
                cell_b.border = Border(left=left_s, right=right_s, top=top_s, bottom=bot_s)

    ws1 = wb.active
    ws1.title = "1_CLASSIC_GOLD_NAVY_CERT"
    _populate_cert_sheet(ws1, "0F2C59", "B8860B", double_navy, include_all_27=False)

    ws2 = wb.create_sheet(title="2_EMERALD_SANCTUARY_CERT")
    _populate_cert_sheet(ws2, "0D472A", "B8860B", double_emerald, include_all_27=False)

    ws3 = wb.create_sheet(title="3_FULL_27_FIELDS_ARCHIVAL")
    _populate_cert_sheet(ws3, "5C4008", "8B6508", double_navy, include_all_27=True)

    ws4 = wb.create_sheet(title="4_NEW_BAPTISM_27COL_ROW")
    for c_idx, col_name in enumerate(BAPTISMAL_27_FIELDS_ORDER, 1):
        h_cell = ws4.cell(1, c_idx, col_name)
        h_cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        h_cell.fill = PatternFill("solid", fgColor="0F2C59")
        ws4.column_dimensions[openpyxl.utils.get_column_letter(c_idx)].width = 22
        ws4.cell(2, c_idx, _cell_val(col_name))

    # Reorder active tab based on template_key
    t_norm = normalize_template_key(template_key)
    if t_norm == "TEMPLATE_2_EMERALD_SANCTUARY":
        wb.active = wb.sheetnames.index("2_EMERALD_SANCTUARY_CERT")
    elif t_norm == "TEMPLATE_3_ROYAL_PARCHMENT_27":
        wb.active = wb.sheetnames.index("3_FULL_27_FIELDS_ARCHIVAL")
    else:
        wb.active = 0

    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()


def populate_custom_drive_excel_baptismal_template(
    template_xlsx_bytes: bytes,
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
) -> bytes:
    """Takes any custom Baptismal Certificate Excel template (.xlsx) uploaded by the user to Google Drive
    and automatically replaces all `{{Field Name}}` placeholders (or label-adjacent cells) with the encoded baptismal record."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(template_xlsx_bytes))
    replacements: Dict[str, str] = {
        str(k).strip().lower(): str(record.get(k) or "").strip()
        for k in BAPTISMAL_27_FIELDS_ORDER
    }
    replacements.update({
        "certificate no": certificate_id,
        "certificate no.": certificate_id,
        "certificate_id": certificate_id,
        "date issued": issuance_date,
        "issuance_date": issuance_date,
        "record id": str(record.get("Record ID") or "").strip(),
        "child name": str(record.get("Name of the Child") or "").strip(),
        "father name": str(record.get("Name of the Father") or "").strip(),
        "mother name": str(record.get("Name of the Mother") or "").strip(),
    })

    placeholder_pat = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")

    for ws in wb.worksheets:
        for r in range(1, (ws.max_row or 0) + 1):
            for c in range(1, (ws.max_column or 0) + 1):
                val = ws.cell(r, c).value
                if isinstance(val, str) and "{{" in val and "}}" in val:
                    def _sub_fn(m):
                        key_l = m.group(1).strip().lower()
                        return replacements.get(key_l, "")
                    ws.cell(r, c).value = placeholder_pat.sub(_sub_fn, val)

    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()
