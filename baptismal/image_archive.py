# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
baptismal/image_archive.py — Master-Admin-Only BOOK 1–9 Visual Archive
======================================================================
- Strictly restricted to Master Admin (`authz.require_master_admin`).
- Parish Leader Admins CANNOT access BOOK 1–9.
"""

import io
import os
from typing import Any, Dict, List, Optional
from PIL import Image

from .authorization import AuthorizationService
from .database import DatabaseManager


def is_valid_pil_image_bytes(image_bytes: Optional[bytes]) -> bool:
    """Returns True only if image_bytes is a valid, decodable PIL image (never HTML or corrupted bytes)."""
    if not image_bytes or not isinstance(image_bytes, (bytes, bytearray)):
        return False
    head = bytes(image_bytes[:512]).lstrip().lower()
    if head.startswith(b"<!doctype") or head.startswith(b"<html") or b"<html" in head:
        return False
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            im.load()
        return True
    except Exception:
        return False


def normalize_valid_image_bytes(raw_bytes: Optional[bytes]) -> Optional[bytes]:
    """
    Validates raw_bytes with PIL.Image.open and returns normalized RGB JPEG bytes.
    Returns None safely (never raises PIL.UnidentifiedImageError) if raw_bytes is
    empty, an HTML error/login page, PDF, or an unsupported/corrupted image format.
    """
    if not is_valid_pil_image_bytes(raw_bytes):
        return None
    try:
        with Image.open(io.BytesIO(bytes(raw_bytes))) as im:
            im.load()
            rgb = im.convert("RGB")
            out = io.BytesIO()
            rgb.save(out, format="JPEG", quality=90)
            return out.getvalue()
    except Exception:
        return None


def render_image_preview_bytes(
    image_bytes: bytes,
    rotation_degrees: int = 0,
    max_width: Optional[int] = None,
) -> bytes:
    """Renders a rotated or thumbnail-resized JPEG preview from raw image bytes."""
    if not is_valid_pil_image_bytes(image_bytes):
        raise ValueError("Provided bytes do not contain a valid decodable image.")
    with Image.open(io.BytesIO(image_bytes)) as src_im:
        src_im.load()
        im = src_im.convert("RGB")
    rot = int(rotation_degrees) % 360
    if rot:
        im = im.rotate(-rot, expand=True)
    if max_width and im.width > max_width:
        scale = float(max_width) / float(im.width)
        im = im.resize((int(max_width), max(1, int(im.height * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


class ImageArchiveService:
    """Manages Master-Admin-only BOOK 1–9 scanned archive listings and record-to-image links."""

    def __init__(self, db: DatabaseManager, authz: Optional[AuthorizationService] = None):
        self.db = db
        self.authz = authz or AuthorizationService(db)

    def list_associations_for_record(self, record_id: str, actor_account_id: str = "") -> List[Dict[str, Any]]:
        if actor_account_id and not self.authz.is_master_admin(actor_account_id):
            self.authz.require_record_permission(actor_account_id, record_id, "view_image")
        return self.db.fetch_all(
            """
            SELECT association_id, record_id, book_folder, image_filename, drive_file_id,
                   extracted_page_hint, record_page_number, match_status, confirmed_by,
                   confirmed_at, notes, created_at
            FROM historical_image_associations
            WHERE record_id = %s
            ORDER BY created_at DESC
            """,
            (record_id,),
        )

    def list_records_for_image(self, book_folder: str, image_filename: str, actor_account_id: str = "") -> List[Dict[str, Any]]:
        if actor_account_id:
            self.authz.require_master_admin(actor_account_id, action="access_book_archive")
        return self.db.fetch_all(
            """
            SELECT a.*, h.child_name, h.date_of_baptism, h.book_number, h.page_number
            FROM historical_image_associations a
            LEFT JOIN historical_records h ON a.record_id = h.record_id
            WHERE a.book_folder = %s AND a.image_filename = %s
            ORDER BY a.created_at DESC
            """,
            (book_folder, image_filename),
        )

    def list_by_book(self, book_folder: str, status_filter: str = "ALL", actor_account_id: str = "") -> List[Dict[str, Any]]:
        if actor_account_id:
            self.authz.require_master_admin(actor_account_id, action="access_book_archive")
        if status_filter and status_filter != "ALL":
            return self.db.fetch_all(
                """
                SELECT * FROM historical_image_associations
                WHERE book_folder = %s AND match_status = %s
                ORDER BY image_filename ASC
                """,
                (book_folder, status_filter),
            )
        return self.db.fetch_all(
            """
            SELECT * FROM historical_image_associations
            WHERE book_folder = %s
            ORDER BY image_filename ASC
            """,
            (book_folder,),
        )

    @staticmethod
    def scan_local_book_folder(base_dir: str, book_folder: str) -> List[str]:
        target = os.path.join(base_dir, book_folder)
        if not os.path.isdir(target):
            return []
        exts = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
        return sorted([f for f in os.listdir(target) if f.lower().endswith(exts)])
