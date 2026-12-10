# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
templates/psd_certificate_builder.py — In-App Multi-Layer A4 Portrait Adobe Photoshop (.psd) Generator
======================================================================================================
Generates genuine 5-layer A4 Portrait (1240 x 1754 px @ 150 DPI) Adobe Photoshop (.psd) files for:
- Baptismal Certificate Templates 1, 2, and 3
- Marriage Certificate Templates 1, 2, and 3
Each .psd contains 5 separate RGBA layers:
  1. 1_Background_Texture_Text_Free
  2. 2_Ornamental_A4_Portrait_Frame_and_Borders
  3. 3_Official_CTG_Church_Logo
  4. 4_Certificate_Typography_and_Sacramental_Fields
  5. 5_Official_Signature_and_Gold_Church_Seal
"""

import io
import math
import os
import struct
from typing import List, Tuple
from PIL import Image, ImageDraw, ImageFont


def _load_logo_rgba() -> Image.Image:
    mod_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for cand in ("logo.png", "logo.jpg", os.path.join(mod_root, "logo.png"), os.path.join(mod_root, "logo.jpg")):
        if os.path.exists(cand):
            try:
                return Image.open(cand).convert("RGBA")
            except Exception:
                pass
    im = Image.new("RGBA", (320, 320), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse([8, 8, 312, 312], fill=(15, 44, 89, 255), outline=(212, 175, 55, 255), width=8)
    return im


def _packbits_encode_row(row_bytes: bytes) -> bytes:
    out = bytearray()
    n = len(row_bytes)
    i = 0
    while i < n:
        run_len = 1
        while i + run_len < n and run_len < 128 and row_bytes[i + run_len] == row_bytes[i]:
            run_len += 1
        if run_len >= 3:
            out.append((257 - run_len) & 0xFF)
            out.append(row_bytes[i])
            i += run_len
        else:
            lit_start = i
            lit_len = 0
            while i < n and lit_len < 128:
                r = 1
                while i + r < n and r < 128 and row_bytes[i + r] == row_bytes[i]:
                    r += 1
                if r >= 3:
                    break
                i += 1
                lit_len += 1
            out.append(lit_len - 1)
            out.extend(row_bytes[lit_start : lit_start + lit_len])
    return bytes(out)


def _encode_channel_rle(channel_img: Image.Image) -> bytes:
    w, h = channel_img.size
    raw = channel_img.tobytes()
    rows = []
    byte_counts = bytearray()
    # Pre-built fast PackBits encoding for uniform solid rows (covers >90% of transparent/solid certificate rows)
    def _encode_uniform(val_byte: int, length: int) -> bytes:
        out_u = bytearray()
        rem = length
        while rem > 0:
            chunk = 128 if rem >= 128 else rem
            out_u.append((257 - chunk) & 0xFF)
            out_u.append(val_byte)
            rem -= chunk
        return bytes(out_u)

    uniform_cache = {}
    for y in range(h):
        row = raw[y * w : (y + 1) * w]
        b0 = row[0]
        if row == bytes([b0]) * w:
            enc = uniform_cache.get(b0)
            if enc is None:
                enc = _encode_uniform(b0, w)
                uniform_cache[b0] = enc
        else:
            enc = _packbits_encode_row(row)
        rows.append(enc)
        byte_counts.extend(struct.pack(">H", len(enc)))
    return struct.pack(">H", 1) + bytes(byte_counts) + b"".join(rows)


def build_multilayer_psd_bytes(
    canvas_size: Tuple[int, int],
    layers: List[Tuple[str, Image.Image]],
    dpi: int = 150,
) -> bytes:
    width, height = canvas_size
    header = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, 3, height, width, 8, 3)
    color_mode_data = struct.pack(">I", 0)

    res_fixed = int(dpi * 65536)
    res_data = struct.pack(">IHH IHH", res_fixed, 1, 2, res_fixed, 1, 2)
    res_block = b"8BIM" + struct.pack(">H", 0x03ED) + b"\x00\x00" + struct.pack(">I", len(res_data)) + res_data
    if len(res_block) % 2 == 1:
        res_block += b"\x00"
    image_resources = struct.pack(">I", len(res_block)) + res_block

    layer_records_buf = bytearray()
    channel_image_data_buf = bytearray()

    for layer_name, layer_rgba in layers:
        im_rgba = layer_rgba.convert("RGBA")
        if im_rgba.size != (width, height):
            im_rgba = im_rgba.resize((width, height), Image.Resampling.LANCZOS)
        r_ch, g_ch, b_ch, a_ch = im_rgba.split()

        enc_a = _encode_channel_rle(a_ch)
        enc_r = _encode_channel_rle(r_ch)
        enc_g = _encode_channel_rle(g_ch)
        enc_b = _encode_channel_rle(b_ch)

        rec = bytearray()
        rec.extend(struct.pack(">iiii", 0, 0, height, width))
        rec.extend(struct.pack(">H", 4))
        rec.extend(struct.pack(">hI", -1, len(enc_a)))
        rec.extend(struct.pack(">hI", 0, len(enc_r)))
        rec.extend(struct.pack(">hI", 1, len(enc_g)))
        rec.extend(struct.pack(">hI", 2, len(enc_b)))
        rec.extend(b"8BIMnorm")
        rec.extend(struct.pack(">BBBB", 255, 0, 0, 0))

        extra = bytearray()
        extra.extend(struct.pack(">I", 0))
        extra.extend(struct.pack(">I", 0))
        ascii_name = layer_name.encode("ascii", errors="replace")[:255]
        pascal_len = len(ascii_name)
        pad_len = (4 - ((1 + pascal_len) % 4)) % 4
        extra.extend(struct.pack(">B", pascal_len) + ascii_name + (b"\x00" * pad_len))

        utf16_name = layer_name.encode("utf-16-be")
        luni_payload = struct.pack(">I", len(layer_name)) + utf16_name + b"\x00\x00"
        if len(luni_payload) % 4 != 0:
            luni_payload += b"\x00" * (4 - (len(luni_payload) % 4))
        extra.extend(b"8BIMluni" + struct.pack(">I", len(luni_payload)) + luni_payload)

        rec.extend(struct.pack(">I", len(extra)) + extra)
        layer_records_buf.extend(rec)

        channel_image_data_buf.extend(enc_a)
        channel_image_data_buf.extend(enc_r)
        channel_image_data_buf.extend(enc_g)
        channel_image_data_buf.extend(enc_b)

    layer_info_payload = bytearray()
    layer_info_payload.extend(struct.pack(">h", len(layers)))
    layer_info_payload.extend(layer_records_buf)
    layer_info_payload.extend(channel_image_data_buf)
    if len(layer_info_payload) % 2 == 1:
        layer_info_payload.append(0)

    layer_info_section = struct.pack(">I", len(layer_info_payload)) + layer_info_payload
    global_layer_mask_info = struct.pack(">I", 0)
    layer_and_mask_payload = layer_info_section + global_layer_mask_info
    layer_and_mask_section = struct.pack(">I", len(layer_and_mask_payload)) + layer_and_mask_payload

    composite = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    for _, l_img in layers:
        l_rgba = l_img.convert("RGBA")
        if l_rgba.size != (width, height):
            l_rgba = l_rgba.resize((width, height), Image.Resampling.LANCZOS)
        composite = Image.alpha_composite(composite, l_rgba)

    comp_rgb = composite.convert("RGB")
    cr, cg, cb = comp_rgb.split()
    image_data_section = struct.pack(">H", 0) + cr.tobytes() + cg.tobytes() + cb.tobytes()
    return header + color_mode_data + image_resources + layer_and_mask_section + image_data_section


from functools import lru_cache as _lru_cache


@_lru_cache(maxsize=8)
def generate_a4_portrait_certificate_psd_bytes(cert_type: str = "BAPTISMAL", design_num: int = 1) -> bytes:
    """Returns a 5-layer A4 Portrait .psd file as bytes for Baptismal or Marriage Certificate (Design 1, 2, or 3)."""
    w, h = 1240, 1754
    logo_im = _load_logo_rgba()
    if design_num == 2:
        pri_rgb, acc_rgb, bg_rgb = (13, 71, 42), (202, 158, 42), (251, 254, 252)
    elif design_num == 3:
        pri_rgb, acc_rgb, bg_rgb = (102, 66, 14), (176, 128, 24), (255, 252, 240)
    else:
        pri_rgb, acc_rgb, bg_rgb = (15, 44, 89), (197, 155, 39), (252, 253, 255)

    l1 = Image.new("RGBA", (w, h), bg_rgb + (255,))
    l2 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr2 = ImageDraw.Draw(l2)
    dr2.rectangle([42, 42, w - 42, h - 42], outline=pri_rgb + (255,), width=8)
    dr2.rectangle([56, 56, w - 56, h - 56], outline=acc_rgb + (255,), width=3)
    if design_num == 2:
        dr2.rectangle([74, 74, w - 74, 295], fill=pri_rgb + (255,), outline=acc_rgb + (255,), width=3)

    l3 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    logo_res = logo_im.resize((156, 156), Image.Resampling.LANCZOS)
    if design_num == 2:
        l3.alpha_composite(logo_res, (104, 98))
        l3.alpha_composite(logo_res, (w - 260, 98))
    else:
        l3.alpha_composite(logo_res, ((w - 156) // 2, 120))

    l4 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr4 = ImageDraw.Draw(l4)
    heading = "CERTIFICATE OF BAPTISM" if cert_type.upper().startswith("BAP") else "CERTIFICATE OF MARRIAGE"
    dr4.text((w // 2 - 180, 310), "CHURCH OF THE TEMPLE OF GOD", fill=pri_rgb + (255,))
    dr4.text((w // 2 - 150, 360), heading, fill=acc_rgb + (255,))

    l5 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr5 = ImageDraw.Draw(l5)
    sig_y = h - 195
    dr5.text((240, sig_y - 45), "T. T. Abaquita", fill=pri_rgb + (255,))
    dr5.line([(110, sig_y), (470, sig_y)], fill=pri_rgb + (255,), width=3)
    dr5.text((170, sig_y + 12), "Msgr. Servant Troadio T. Abaquita", fill=pri_rgb + (255,))
    dr5.ellipse([w // 2 - 55, sig_y - 60, w // 2 + 55, sig_y + 50], outline=acc_rgb + (255,), width=3)
    dr5.line([(w - 470, sig_y), (w - 110, sig_y)], fill=pri_rgb + (255,), width=3)
    dr5.text((w - 390, sig_y + 12), "CTG Master Admin / Registrar", fill=pri_rgb + (255,))

    layers = [
        ("1_Background_Texture_Text_Free", l1),
        ("2_Ornamental_A4_Portrait_Frame_and_Borders", l2),
        ("3_Official_CTG_Church_Logo", l3),
        ("4_Certificate_Typography_and_Sacramental_Fields", l4),
        ("5_Official_Signature_and_Gold_Church_Seal", l5),
    ]
    return build_multilayer_psd_bytes((w, h), layers, dpi=150)
