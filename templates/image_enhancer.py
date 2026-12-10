"""
templates/image_enhancer.py — Automatic Image Fixer & Optimizer for Google Drive Uploads
=======================================================================================
Fixes rotated phone photos (EXIF transpose), converts WEBP/RGBA/CMYK safely to RGB,
enhances contrast/sharpness/brightness for readable scans & documents, and optimizes
resolution & file size before uploading to Google Drive.
"""

from __future__ import annotations

import io
import os
from typing import Any, Dict, Tuple

from PIL import Image, ImageEnhance, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def is_image_upload(filename: str, mime_type: str = "") -> bool:
    ext = os.path.splitext(str(filename or "").strip().lower())[1]
    mt = str(mime_type or "").strip().lower()
    return ext in IMAGE_EXTENSIONS or mt.startswith("image/")


def enhance_uploaded_image_for_drive(
    raw_bytes: bytes,
    filename: str,
    mime_type: str = "",
    document_mode: bool = True,
    max_side: int = 2200,
) -> Tuple[bytes, str, str, Dict[str, Any]]:
    """
    Auto-fixes orientation, color mode, readability, and resolution of an uploaded image
    for clean archiving in Google Drive.
    Returns: (processed_bytes, output_filename, output_mime_type, metadata)
    """
    fname = str(filename or "uploaded_image.jpg").strip() or "uploaded_image.jpg"
    mtype = str(mime_type or "application/octet-stream").strip() or "application/octet-stream"

    if not raw_bytes or not is_image_upload(fname, mtype):
        return raw_bytes, fname, mtype, {"enhanced": False, "reason": "non-image"}

    try:
        im = Image.open(io.BytesIO(raw_bytes))
        orig_size = im.size

        # 1. Fix phone camera rotation (EXIF orientation tag)
        im = ImageOps.exif_transpose(im)

        # 2. Convert RGBA / Palette / LA / CMYK onto clean white RGB canvas
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")

        # 3. Resize oversized camera photos cleanly while preserving crisp text
        w, h = im.size
        if max(w, h) > max_side:
            ratio = float(max_side) / float(max(w, h))
            im = im.resize(
                (max(1, int(w * ratio)), max(1, int(h * ratio))),
                Image.Resampling.LANCZOS,
            )

        # 4. Enhance legibility for document/certificate scans or keep natural for portraits
        if document_mode:
            im = ImageOps.autocontrast(im, cutoff=0.4)
            im = ImageEnhance.Brightness(im).enhance(1.03)
            im = ImageEnhance.Contrast(im).enhance(1.12)
            im = ImageEnhance.Sharpness(im).enhance(1.22)
        else:
            im = ImageEnhance.Contrast(im).enhance(1.05)
            im = ImageEnhance.Sharpness(im).enhance(1.08)

        # 5. Export as clean, universal JPEG (or PNG if already small PNG)
        stem, ext = os.path.splitext(fname)
        ext_l = ext.lower()
        out_buf = io.BytesIO()
        if ext_l == ".png" and max(im.size) <= 1800:
            im.save(out_buf, format="PNG", optimize=True)
            out_bytes = out_buf.getvalue()
            out_name = f"{stem}.png"
            out_mime = "image/png"
        else:
            im.save(out_buf, format="JPEG", quality=90, optimize=True)
            out_bytes = out_buf.getvalue()
            out_name = f"{stem}.jpg"
            out_mime = "image/jpeg"

        return out_bytes, out_name, out_mime, {
            "enhanced": True,
            "orig_size": orig_size,
            "new_size": im.size,
            "orig_bytes": len(raw_bytes),
            "new_bytes": len(out_bytes),
        }
    except Exception as ex:
        return raw_bytes, fname, mtype, {"enhanced": False, "reason": str(ex)}
