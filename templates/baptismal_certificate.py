"""
templates/baptismal_certificate.py — Official 2027 CTG Baptismal Certificate Generator
Replaces all legacy templates with the 2 Official 2027 Church of the Temple of God Templates
linked directly to Google Drive:
  1. TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT:
     Official Sacramental Baptismal Registry as of 2027 (A4 Portrait)
     Google Drive: https://drive.google.com/file/d/1J6bOXHVj1RU67y-3IqdIZX-Q8NHNha9W/view?usp=drivesdk
  2. TEMPLATE_2027_CERTIFICATION_LANDSCAPE:
     Certification of Baptismal as of 2027 (A4 Landscape — Bishop Certification)
     Google Drive: https://drive.google.com/file/d/1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV/view?usp=drive_link
"""

from __future__ import annotations

import base64
import io
import os
import re
import textwrap
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from baptismal.config import HISTORICAL_27_COLUMNS as BAPTISMAL_27_FIELDS_ORDER

NAVY_HEX = "#143056"
GOLD_HEX = "#BC9438"
EMERALD_HEX = "#0D472A"
BRONZE_HEX = "#8B6508"
PARCHMENT_BG_HEX = "#FDFCF8"
SLATE_HEX = "#334155"

OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES: Dict[str, str] = {
    "TEMPLATE_2027_CERTIFICATION_LANDSCAPE": "Certification of Baptismal as of 2027 (Official Certificate Issuance — A4 Landscape)",
    "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT": "Official Sacramental Baptismal Registry as of 2027 (A4 Portrait Registry)",
}

OFFICIAL_2027_TEMPLATE_DRIVE_LINKS: Dict[str, str] = {
    "TEMPLATE_2027_CERTIFICATION_LANDSCAPE": "https://drive.google.com/file/d/1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV/view?usp=drive_link",
    "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT": "https://drive.google.com/file/d/1J6bOXHVj1RU67y-3IqdIZX-Q8NHNha9W/view?usp=drivesdk",
}

OFFICIAL_2027_TEMPLATE_DRIVE_IDS: Dict[str, str] = {
    "TEMPLATE_2027_CERTIFICATION_LANDSCAPE": "1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV",
    "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT": "1J6bOXHVj1RU67y-3IqdIZX-Q8NHNha9W",
}

OFFICIAL_CERTIFIED_ISSUED_BY = "Certified Issued by GAA"

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BG_PORTRAIT_PATH = os.path.join(_BASE_DIR, "templates", "assets", "baptismal_2027_registry_portrait_bg.png")
_BG_LANDSCAPE_PATH = os.path.join(_BASE_DIR, "templates", "assets", "baptismal_2027_certification_landscape_bg.png")


_BUNDLED_FONTS_DIR = os.path.join(_BASE_DIR, "templates", "fonts")
_CWD_FONTS_DIR = os.path.join(os.getcwd(), "templates", "fonts")


def _load_serif(size: int, bold: bool = False, italic: bool = False) -> ImageFont.FreeTypeFont:
    if bold and italic:
        candidates = [
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-BoldItalic.ttf"),
            os.path.join(_CWD_FONTS_DIR, "LiberationSerif-BoldItalic.ttf"),
            "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        ]
    elif bold:
        candidates = [
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-Bold.ttf"),
            os.path.join(_CWD_FONTS_DIR, "LiberationSerif-Bold.ttf"),
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ]
    elif italic:
        candidates = [
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-Italic.ttf"),
            os.path.join(_CWD_FONTS_DIR, "LiberationSerif-Italic.ttf"),
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        ]
    else:
        candidates = [
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-Regular.ttf"),
            os.path.join(_CWD_FONTS_DIR, "LiberationSerif-Regular.ttf"),
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _load_sans(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-Bold.ttf"),
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            os.path.join(_BUNDLED_FONTS_DIR, "LiberationSerif-Regular.ttf"),
        ]
    )
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def clean_signature_image_bytes(raw_bytes: bytes) -> bytes:
    """Removes white/light paper background from an uploaded signature photo so it blends cleanly onto certificates."""
    if not raw_bytes:
        return b""
    try:
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        px = im.getdata()
        new_px = []
        for r, g, b, a in px:
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum > 228:
                new_px.append((r, g, b, 0))
            elif lum > 185:
                alpha = int(max(0, min(255, (228 - lum) / 43.0 * a)))
                new_px.append((r, g, b, alpha))
            else:
                new_px.append((r, g, b, a))
        im.putdata(new_px)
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
    ku = k.upper()
    if "LANDSCAPE" in ku or "CERTIFICATION" in ku:
        return "TEMPLATE_2027_CERTIFICATION_LANDSCAPE"
    return "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT"


def _resolve_template_palette(template_key: str) -> Tuple[str, str, str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    t_key = normalize_template_key(template_key)
    if t_key == "TEMPLATE_2027_CERTIFICATION_LANDSCAPE":
        return ("#6A878F", "#D4AF37", "#6A878F", (106, 135, 143), (212, 175, 55), (106, 135, 143))
    return (NAVY_HEX, GOLD_HEX, PARCHMENT_BG_HEX, (20, 48, 86), (188, 148, 56), (253, 252, 248))


def _first_non_empty(rec: Dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = str(rec.get(k) or "").strip()
        if v and v not in ("—", "-", "None", "nan", "N/A"):
            return v
    return ""


def _parse_date_parts(date_str: str) -> Tuple[str, str, str]:
    """Extracts (day_ordinal, month_name, two_digit_year) from a date string for 'In Witness whereof'."""
    s = str(date_str or "").strip()
    if not s:
        now = datetime.now()
        d = now.day
        suf = "th" if 11 <= d <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d % 10, "th")
        return (f"{d}{suf}", now.strftime("%B"), now.strftime("%y"))

    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d %Y"):
        try:
            dt = datetime.strptime(s, fmt)
            d = dt.day
            suf = "th" if 11 <= d <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d % 10, "th")
            return (f"{d}{suf}", dt.strftime("%B"), dt.strftime("%y"))
        except Exception:
            pass

    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4})", s)
    if m:
        d = int(m.group(2))
        suf = "th" if 11 <= d <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d % 10, "th")
        return (f"{d}{suf}", m.group(1), m.group(3)[-2:])
    return ("", s, "")


def _format_issue_date_upper(issuance_date: str) -> str:
    s = str(issuance_date or "").strip()
    if not s:
        return datetime.now().strftime("%B %d, %Y").upper()
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%B %d, %Y").upper()
        except Exception:
            pass
    return s.upper()


def _render_2027_certificate_pil_image(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    template_key: str = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
    parish_priest_override: str = "",
    signature_image_bytes: Optional[bytes] = None,
    signature_text: str = "",
) -> Image.Image:
    """Renders the exact 2027 Official Baptismal Certificate onto the user's cleaned 2027 template PNG."""
    t_key = normalize_template_key(template_key)
    rec = dict(record or {})

    child_name = _first_non_empty(rec, "Name of the Child", "Name of Child", "Full Name", "Child Name")
    date_bap = _first_non_empty(rec, "Date of Baptism", "Baptism Date")
    date_birth = _first_non_empty(rec, "Date of Birth", "Birth Date", "Birthday")
    place_birth = _first_non_empty(rec, "Place of Birth", "Birth Place")
    filiation = _first_non_empty(rec, "Filiation", "Filiation/Sex", "Gender", "Sex")
    nationality = _first_non_empty(rec, "Nationality", "Citizenship") or ("Filipino" if (child_name or date_bap) else "")
    father = _first_non_empty(rec, "Name of the Father", "Name of Father", "Father")
    mother = _first_non_empty(rec, "Name of the Mother", "Name of Mother", "Mother")
    residence = _first_non_empty(rec, "Residence", "Address", "Father's Residence", "Mother's Residence", "Parents Residence")
    pat_gp = _first_non_empty(rec, "Paternal Grandparents")
    mat_gp = _first_non_empty(rec, "Maternal Grandparents")
    sponsors = _first_non_empty(rec, "Sponsors", "Godparents", "Ninong/Ninang")
    civil_status = _first_non_empty(rec, "Civil Status", "Sponsors Civil Status")
    sp_res = _first_non_empty(rec, "Sponsors Residence", "Residences", "Residence of Sponsors", "Sponsors Address")
    priest = str(parish_priest_override or "").strip() or _first_non_empty(rec, "Officiating Priest", "Minister", "Priest")
    parish = _first_non_empty(rec, "Parish", "Place of Baptism")
    book_no = _first_non_empty(rec, "Book Number", "Book No.", "Book")
    page_no = _first_non_empty(rec, "Page Number", "Page No.", "Page")

    if t_key == "TEMPLATE_2027_CERTIFICATION_LANDSCAPE":
        # Template 2: Certification of Baptismal as of 2027 (A4 Landscape 2339 x 1654)
        # Matches Certification of baptismal as of 2027 Example Template.pdf (Arial/Sans 71px centered white text)
        if os.path.exists(_BG_LANDSCAPE_PATH):
            im = Image.open(_BG_LANDSCAPE_PATH).convert("RGBA")
        else:
            im = Image.new("RGBA", (2339, 1654), (106, 135, 143, 255))
        W, H = im.size
        dr = ImageDraw.Draw(im)

        f_body = _load_sans(70, bold=False)
        name_upper = child_name.upper() if child_name else " "
        name_sz = 70
        f_name = _load_sans(name_sz, bold=False)
        while name_sz > 42 and dr.textlength(name_upper, font=f_name) > (W - 360):
            name_sz -= 2
            f_name = _load_sans(name_sz, bold=False)

        # Format baptism date cleanly like Example ("November 13, 1974")
        disp_bap_date = str(date_bap or "").strip()
        if disp_bap_date:
            for _dfmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y"):
                try:
                    _dt_b = datetime.strptime(disp_bap_date, _dfmt)
                    disp_bap_date = f"{_dt_b.strftime('%B')} {_dt_b.day}, {_dt_b.year}"
                    break
                except Exception:
                    pass

        # Format Place / Parish cleanly like Example ("Caba, La Union")
        _PARISH_LOCATION_MAP = {
            "CABA": "Caba, La Union",
            "LIPAY NORTE": "Lipay Norte, San Gabriel, La Union",
            "POBLACION": "Poblacion, San Gabriel, La Union",
            "MALANAS": "Malanas, Balaoan, La Union",
            "DUPLAS": "Duplas, Sudipen, La Union",
            "SANTIAGO": "Santiago, Bauang, La Union",
            "MANILA": "Manila, Philippines",
            "ANDABUEN": "Andabuen, Benito Soliven, Isabela",
            "APAYAO": "Conner, Apayao",
            "HONGKONG": "Hong Kong",
        }
        raw_place = _first_non_empty(rec, "Place of Baptism", "Parish")
        place_line = ""
        if raw_place:
            rp_up = re.sub(r"\s+PARISH\s*$", "", raw_place.strip(), flags=re.IGNORECASE).strip().upper()
            if "," in raw_place:
                place_line = raw_place.strip()
            elif rp_up in _PARISH_LOCATION_MAP:
                place_line = _PARISH_LOCATION_MAP[rp_up]
            else:
                matched_loc = next((loc for k_loc, loc in _PARISH_LOCATION_MAP.items() if k_loc in rp_up), "")
                place_line = matched_loc or f"{raw_place.strip().title()}, La Union"
        else:
            place_line = "Caba, La Union"

        place_sz = 70
        f_place = _load_sans(place_sz, bold=False)
        while place_sz > 44 and dr.textlength(place_line, font=f_place) > (W - 360):
            place_sz -= 2
            f_place = _load_sans(place_sz, bold=False)

        # Exact Y-centers measured from Certification of baptismal as of 2027 Example Template.pdf
        lines_white = [
            ("This Certifies that", 460, f_body),
            (name_upper, 558, f_name),
            ("was baptised", 656, f_body),
            ("on", 755, f_body),
            (disp_bap_date or " ", 853, f_body),
            ("at", 952, f_body),
            ("Church of the Temple of God", 1048, f_body),
            (place_line, 1144, f_place),
        ]
        cx_text = W // 2 + 12  # Matches exact center alignment of the Example PDF
        for txt, cy, fnt in lines_white:
            dr.text((cx_text, cy), txt, fill=(255, 255, 255, 255), font=fnt, anchor="mm")

        # Dynamic Date Issued right under Bishop/SH/Presiding Elder (measured y=1390)
        f_date_iss = _load_serif(25, bold=False)
        dr.text((W // 2 + 8, 1390), _format_issue_date_upper(issuance_date), fill=(18, 18, 18, 255), font=f_date_iss, anchor="mm")

        # Subtle official Certificate ID (COB-YYYYMMDD-0001) & Certified Issued by GAA in bottom corners
        f_meta = _load_serif(22, bold=True)
        cert_id_clean = str(certificate_id or "").strip()
        if cert_id_clean:
            dr.text((135, H - 72), f"Certificate ID: {cert_id_clean}", fill=(24, 34, 46, 255), font=f_meta, anchor="lm")
        dr.text((W - 135, H - 72), OFFICIAL_CERTIFIED_ISSUED_BY, fill=(24, 34, 46, 255), font=f_meta, anchor="rm")
        return im.convert("RGB")

    # Template 1: Official Sacramental Baptismal Registry as of 2027 (A4 Portrait 1654 x 2339)
    if os.path.exists(_BG_PORTRAIT_PATH):
        im = Image.open(_BG_PORTRAIT_PATH).convert("RGBA")
    else:
        im = Image.new("RGBA", (1654, 2339), (253, 252, 248, 255))
    W, H = im.size
    dr = ImageDraw.Draw(im)

    navy = (20, 48, 86, 255)
    dark = (18, 22, 32, 255)

    # 1. Centered Child Full Name sitting cleanly right above the gold divider line (measured line y = 579)
    f_banner = _load_serif(60 if len(child_name) <= 28 else 46, bold=True)
    if child_name:
        dr.text((W // 2, 569), child_name.upper(), fill=navy, font=f_banner, anchor="ms")

    # 2. Official Registry Fields — baseline-snapped (anchor="ls") 7px above each measured template rule line
    #    so text ALWAYS sits cleanly right on the line regardless of font size or text length!
    x_val = 545

    def _draw_on_line(x: int, line_y: int, txt: str, max_chars: int = 44, med_chars: int = 34, max_x: int = 1500, lift_px: int = 7):
        if not txt:
            return
        max_w = max(120, max_x - x)
        base_sz = 42 if len(txt) <= med_chars else (36 if len(txt) <= max_chars else 32)
        fnt = _load_serif(base_sz, bold=False)
        cur_sz = base_sz
        while cur_sz > 20 and dr.textlength(txt, font=fnt) > max_w:
            cur_sz -= 2
            fnt = _load_serif(cur_sz, bold=False)
        dr.text((x, line_y - lift_px), txt, fill=dark, font=fnt, anchor="ls")

    _draw_on_line(x_val, 693, date_bap.upper())
    _draw_on_line(x_val, 767, child_name.upper())
    _draw_on_line(x_val, 841, date_birth.upper())
    _draw_on_line(x_val, 915, place_birth.upper(), max_chars=46, med_chars=36)
    _draw_on_line(x_val, 990, filiation.upper(), max_chars=18, med_chars=13, max_x=845)
    _draw_on_line(1180, 990, nationality.upper(), max_chars=16, med_chars=12)
    _draw_on_line(x_val, 1063, father.upper())
    _draw_on_line(x_val, 1137, mother.upper())
    _draw_on_line(x_val, 1212, residence.upper(), max_chars=46, med_chars=36)
    _draw_on_line(672, 1286, pat_gp.upper(), max_chars=42, med_chars=32)
    _draw_on_line(672, 1360, mat_gp.upper(), max_chars=42, med_chars=32)

    # Multi-line Sponsors: pixel-measured word wrap + auto-fit font across all 4 measured template lines
    # Line 1 starts right after 'Sponsors :' (x=385..1505 -> 1120px); Lines 2-4 span full line width (x=152..1505 -> 1353px)
    if sponsors:
        raw_s = re.sub(r"\s+", " ", sponsors.replace("\r", " ").replace("\n", ", ")).strip(" ,").upper()
        y_sp_rule_lines = [1444, 1502, 1560, 1618]
        sp_x_starts = [385, 152, 152, 152]
        sp_max_x = 1505
        sp_line_widths = [sp_max_x - sx for sx in sp_x_starts]

        def _wrap_words_to_pixel_lines(text_val: str, fnt_obj: Any, widths: List[int]) -> Tuple[List[str], bool]:
            words = text_val.split()
            lines_out: List[str] = []
            w_idx = 0
            for max_w in widths:
                if w_idx >= len(words):
                    break
                cur_ln = ""
                while w_idx < len(words):
                    cand = f"{cur_ln} {words[w_idx]}".strip() if cur_ln else words[w_idx]
                    if dr.textlength(cand, font=fnt_obj) <= max_w:
                        cur_ln = cand
                        w_idx += 1
                    else:
                        if not cur_ln:
                            # Single very long token: force it onto this line so loop always advances
                            cur_ln = words[w_idx]
                            w_idx += 1
                        break
                if cur_ln:
                    lines_out.append(cur_ln)
            all_fit = (w_idx >= len(words))
            if not all_fit and lines_out:
                # Attach remaining words to last line only if caller exhausted min font size
                lines_out[-1] = f"{lines_out[-1]} {' '.join(words[w_idx:])}".strip()
            return lines_out, all_fit

        chosen_fnt = _load_serif(38, bold=False)
        chosen_lines: List[str] = []
        for try_sz in range(38, 15, -1):
            cand_fnt = _load_serif(try_sz, bold=False)
            cand_lines, fits_all = _wrap_words_to_pixel_lines(raw_s, cand_fnt, sp_line_widths)
            chosen_fnt = cand_fnt
            chosen_lines = cand_lines
            if fits_all:
                break

        # Final horizontal safety guard in case an extreme list still slightly exceeds last line width at min font
        for idx_s, s_ln in enumerate(chosen_lines[:4]):
            sx = sp_x_starts[idx_s]
            max_w_s = sp_line_widths[idx_s]
            line_fnt = chosen_fnt
            cur_sz_s = getattr(line_fnt, "size", 24)
            while cur_sz_s > 14 and dr.textlength(s_ln, font=line_fnt) > max_w_s:
                cur_sz_s -= 1
                line_fnt = _load_serif(cur_sz_s, bold=False)
            dr.text((sx, y_sp_rule_lines[idx_s] - 6), s_ln, fill=dark, font=line_fnt, anchor="ls")

    _draw_on_line(x_val, 1699, civil_status.upper())
    _draw_on_line(x_val, 1774, sp_res.upper(), max_chars=48, med_chars=36)
    _draw_on_line(x_val, 1849, priest.upper())

    # 3. "In Witness whereof..." blanks baseline-snapped right onto the witness line (measured y = 1981)
    day_ord, mon_nm, yr2 = _parse_date_parts(date_bap) if date_bap else ("", "", "")
    f_wit = _load_serif(31, italic=True)
    wit_baseline = 1976
    if day_ord:
        dr.text((665, wit_baseline), day_ord, fill=dark, font=f_wit, anchor="ms")
    if mon_nm:
        dr.text((995, wit_baseline), mon_nm, fill=dark, font=f_wit, anchor="ms")
    if yr2:
        dr.text((1250, wit_baseline), yr2, fill=dark, font=f_wit, anchor="ms")

    # 4. Book No. & Page No. (bottom left — baseline-snapped right onto lines y = 2113 & 2158)
    f_bp = _load_serif(32, bold=True)
    if book_no:
        dr.text((405, 2107), str(book_no), fill=navy, font=f_bp, anchor="ms")
    if page_no:
        dr.text((405, 2152), str(page_no), fill=navy, font=f_bp, anchor="ms")

    # 5. Officiating Priest & Parish (bottom right — baseline-snapped right onto lines y = 2102 & 2180)
    rcx = 1260
    sig_drawn = False
    if signature_image_bytes:
        try:
            sig_clean = clean_signature_image_bytes(signature_image_bytes)
            sig_im = Image.open(io.BytesIO(sig_clean)).convert("RGBA")
            max_sw, max_sh = 280, 92
            ratio = min(max_sw / max(1, sig_im.width), max_sh / max(1, sig_im.height))
            sig_im = sig_im.resize((max(1, int(sig_im.width * ratio)), max(1, int(sig_im.height * ratio))), Image.Resampling.LANCZOS)
            im.alpha_composite(sig_im, (rcx - sig_im.width // 2, 2002))
            sig_drawn = True
        except Exception:
            sig_drawn = False
    if not sig_drawn and str(signature_text or "").strip():
        sig_txt_clean = str(signature_text).strip()[:40]
        dr.text((rcx, 2054), sig_txt_clean, fill=navy, font=_load_serif(36, bold=True, italic=True), anchor="ms")
    if priest:
        dr.text((rcx, 2096), priest, fill=dark, font=_load_serif(34, bold=False), anchor="ms")
    if parish:
        parish_clean = re.sub(r"\s+parish\s*$", "", str(parish).strip(), flags=re.IGNORECASE).strip()
        dr.text((1205, 2174), parish_clean or str(parish).strip(), fill=dark, font=_load_serif(32, bold=False), anchor="ms")

    return im.convert("RGB")



_BLANK_BAP_PDF_CACHE: Optional[bytes] = None
_BLANK_BAP_XLSX_CACHE: Dict[str, bytes] = {}


def render_blank_baptismal_template_pdf() -> bytes:
    """Returns a 100% blank, print-ready A4 PDF of the Official 2027 Baptismal Certificate Template (cached in memory)."""
    global _BLANK_BAP_PDF_CACHE
    if _BLANK_BAP_PDF_CACHE is not None:
        return _BLANK_BAP_PDF_CACHE
    if os.path.exists(_BG_PORTRAIT_PATH):
        im = Image.open(_BG_PORTRAIT_PATH).convert("RGB")
    else:
        im = Image.new("RGB", (1654, 2339), (253, 252, 248))
    buf = io.BytesIO()
    im.save(buf, format="PDF", resolution=200.0)
    _BLANK_BAP_PDF_CACHE = buf.getvalue()
    return _BLANK_BAP_PDF_CACHE


def render_baptismal_certificate_pdf(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    orientation: str = "PORTRAIT",
    layout_orientation: str = "",
    template_key: str = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
    parish_priest_override: str = "",
    signature_image_bytes: Optional[bytes] = None,
    **_extra_kwargs: Any,
) -> bytes:
    layout_orientation = layout_orientation or orientation or "PORTRAIT"
    """Generates a print-ready A4 PDF of the Official 2027 Baptismal Certificate (Portrait or Landscape)."""
    t_key = normalize_template_key(template_key)
    if str(layout_orientation or "").upper() == "LANDSCAPE" and not str(template_key or "").strip():
        t_key = "TEMPLATE_2027_CERTIFICATION_LANDSCAPE"

    img = _render_2027_certificate_pil_image(
        record=record,
        certificate_id=certificate_id,
        issuance_date=issuance_date,
        template_key=t_key,
        parish_priest_override=parish_priest_override,
        signature_image_bytes=signature_image_bytes,
        signature_text=str(_extra_kwargs.get("signature_text") or ""),
    )
    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=200.0)
    return buf.getvalue()




def render_baptismal_certificate_image_bytes(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    orientation: str = "portrait",
    template_key: str = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
    parish_priest_override: str = "",
    signature_image_bytes: Optional[bytes] = None,
    signature_text: str = "",
    jpeg_quality: int = 94,
) -> bytes:
    """Renders the populated 2027 Baptismal Certificate as high-res print-ready A4 JPEG bytes."""
    _ = orientation
    pil_im = _render_2027_certificate_pil_image(
        record=record,
        certificate_id=certificate_id,
        issuance_date=issuance_date,
        template_key=template_key,
        parish_priest_override=parish_priest_override,
        signature_image_bytes=signature_image_bytes,
        signature_text=signature_text,
    )
    buf = io.BytesIO()
    pil_im.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    return buf.getvalue()


def render_baptismal_certificate_html_preview(
    record: Dict[str, Any],
    certificate_id: str,
    issuance_date: str,
    orientation: str = "PORTRAIT",
    layout_orientation: str = "",
    template_key: str = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
    parish_priest_override: str = "",
    signature_image_bytes: Optional[bytes] = None,
    **_extra_kwargs: Any,
) -> str:
    layout_orientation = layout_orientation or orientation or "PORTRAIT"
    """Renders an exact live visual preview of the filled Official 2027 Baptismal Certificate with Google Drive link."""
    t_key = normalize_template_key(template_key)
    img = _render_2027_certificate_pil_image(
        record=record,
        certificate_id=certificate_id,
        issuance_date=issuance_date,
        template_key=t_key,
        parish_priest_override=parish_priest_override,
        signature_image_bytes=signature_image_bytes,
        signature_text=str(_extra_kwargs.get("signature_text") or ""),
    )
    # Resize cleanly for fast crisp browser rendering
    is_land = t_key == "TEMPLATE_2027_CERTIFICATION_LANDSCAPE"
    target_w = 1040 if is_land else 820
    target_h = int(target_w * img.height / img.width)
    prev_im = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    b_io = io.BytesIO()
    prev_im.save(b_io, format="JPEG", quality=88, optimize=True)
    b64 = base64.b64encode(b_io.getvalue()).decode("ascii")

    tpl_label = OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES.get(t_key, t_key)
    child_name_display = _first_non_empty(record, "Name of the Child", "NAME OF CHILD", "Name of Child", "Full Name", "full_name", "Child Name")
    alt_text = f"{tpl_label} — {child_name_display}" if child_name_display else tpl_label
    drive_url = OFFICIAL_2027_TEMPLATE_DRIVE_LINKS.get(t_key, "")
    max_w_css = "980px" if is_land else "760px"

    return f"""
    <div style="width:100%;display:flex;flex-direction:column;align-items:center;padding:8px 0;">
        <div style="width:100%;max-width:{max_w_css};display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-family:Inter,Arial,sans-serif;font-size:0.84rem;color:#cbd5e1;">
            <span>📄 <b>{tpl_label}</b></span>
            <a href="{drive_url}" target="_blank" style="color:#facc15;text-decoration:none;font-weight:600;">☁️ Buksan ang Template sa Google Drive ↗</a>
        </div>
        <div style="width:100%;max-width:{max_w_css};background:#ffffff;border-radius:10px;overflow:hidden;box-shadow:0 12px 32px rgba(0,0,0,0.45);border:2px solid #d4af37;">
            <img src="data:image/jpeg;base64,{b64}" style="width:100%;height:auto;display:block;" alt="{alt_text}" />
        </div>
    </div>
    """


def build_official_baptismal_certificate_excel_template_bytes(
    record: Optional[Dict[str, Any]] = None,
    certificate_id: str = "CTG-CERT-TEMPLATE-2027",
    issuance_date: str = "",
    template_key: str = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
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

    rec = {k: v for k, v in (record.items() if isinstance(record, dict) else []) if not str(k).startswith("_")}
    is_blank_template = not any(str(rec.get(k) or "").strip() for k in ("Name of the Child", "Date of Baptism", "Name of the Father"))
    _blank_cache_key = f"{normalize_template_key(template_key)}|{certificate_id}|{issuance_date}"
    if is_blank_template and _blank_cache_key in _BLANK_BAP_XLSX_CACHE:
        return _BLANK_BAP_XLSX_CACHE[_blank_cache_key]

    def _cell_val(field_name: str) -> str:
        raw_v = rec.get(field_name)
        if isinstance(raw_v, (dict, list, bytes, bytearray)):
            return ""
        v = str(raw_v or "").strip()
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
    res_bytes = out.getvalue()
    if is_blank_template:
        _BLANK_BAP_XLSX_CACHE[_blank_cache_key] = res_bytes
    return res_bytes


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
