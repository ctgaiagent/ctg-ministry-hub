# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
baptismal/registration.py — Stage-Then-Confirm Parish Baptism Registration & Drive Sync
=======================================================================================
Workflow:
1. When a Parish Leader Admin submits a new baptism + uploads baptismal images/files:
   - The record and uploaded files are staged in the database (`Pending Verification`,
     `workbook_update_status = 'AWAITING_ADMIN_CONFIRMATION'`).
   - It does NOT write to the Google Drive Master Excel or Drive folder yet!
2. When the Master Admin reviews the submission and clicks Confirm (`confirm_and_sync_submission_to_drive`):
   - The submission is marked `Approved`.
   - Staged images/files are uploaded to private Google Drive (`NEW BAPTISM IMAGES/<year>`).
   - The 27-column record is encoded/appended into `NEW BAPTISMS - <year>` inside
     `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx` on Google Drive!
"""

import base64
from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Dict, List, Optional, Tuple

from .audit_logs import AuditLogger
from .authorization import AuthorizationError, AuthorizationService
from .backup_manager import BackupManager
import re
from .config import (
    BOOK9_EPSON_SCAN_MAP,
    BOOK9_SCAN_BASE_PAGE_OFFSET,
    BOOK9_SCAN_FILENAME_PREFIX,
    BOOK9_SCAN_LAST_EXISTING_SEQ,
    DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
    EDITABLE_REGISTRATION_STATUSES,
    HISTORICAL_27_COLUMNS,
    KNOWN_BAPTISMAL_SUBFOLDER_IDS,
    REGISTRATION_VERIFICATION_STATUSES,
    is_excluded_parish,
    normalize_official_nine_parish,
)
from .database import DatabaseManager
from .excel_manager import (
    DEFAULT_READY_BAPTISM_YEARS,
    append_new_baptism_to_workbook_bytes,
    ensure_yearly_baptism_sheets_in_workbook_bytes,
    format_philippine_encoded_timestamp,
    get_yearly_worksheet_name,
)
from .google_drive import GoogleDriveManager
from .security_crypto import decrypt_sensitive_token_to_bytes, encrypt_sensitive_bytes_to_token
from .validation import validate_uploaded_file


def generate_stable_record_id(baptism_year: str) -> str:
    yr = str(baptism_year or datetime.now(timezone.utc).year).strip()
    return f"BAP-{yr}-{secrets.token_hex(4).upper()}"


def compute_registration_fingerprint(data: Dict[str, Any]) -> str:
    parts = [
        str(data.get("Name of the Child", "")).strip().lower(),
        str(data.get("Date of Baptism", "")).strip().lower(),
        str(data.get("Date of Birth", "")).strip().lower(),
        str(data.get("Name of the Father", "")).strip().lower(),
        str(data.get("Name of the Mother", "")).strip().lower(),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

_BOOK9_SEQ_REGEX = re.compile(rf"^{re.escape(BOOK9_SCAN_FILENAME_PREFIX)}(\d+)", flags=re.IGNORECASE)
_IMAGE_EXT_SET = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


def _is_image_filename_or_mime(filename: str, mime_type: str = "") -> bool:
    fn = str(filename or "").strip().lower()
    mt = str(mime_type or "").strip().lower()
    if mt.startswith("image/"):
        return True
    return any(fn.endswith(ext) for ext in _IMAGE_EXT_SET)


def _extract_book9_seq_num(filename: str) -> int:
    m = _BOOK9_SEQ_REGEX.match(str(filename or "").strip())
    if m:
        try:
            return int(m.group(1))
        except Exception:
            return 0
    return 0


def get_next_book9_scan_sequence_start(
    db: Optional[DatabaseManager] = None,
    drive: Optional[GoogleDriveManager] = None,
    target_folder_id: str = "",
) -> int:
    """Computes the next available sequence number continuing after BC_120261123_174501_0019.JPG (starts at 20+).
    Checks BOOK9_EPSON_SCAN_MAP, local SQLite/Postgres tables, and live Google Drive BOOK 9 folder so filenames never collide."""
    max_seq = int(BOOK9_SCAN_LAST_EXISTING_SEQ)
    for k_fn in BOOK9_EPSON_SCAN_MAP.keys():
        max_seq = max(max_seq, _extract_book9_seq_num(k_fn))

    if db is not None:
        for sql_q, col_n in (
            ("SELECT original_filename FROM drive_file_mappings", "original_filename"),
            ("SELECT filename FROM staged_registration_files", "filename"),
            ("SELECT image_filename FROM historical_image_associations", "image_filename"),
        ):
            try:
                for row in (db.fetch_all(sql_q) or []):
                    max_seq = max(max_seq, _extract_book9_seq_num(str(row.get(col_n) or "")))
            except Exception:
                pass

    if drive is not None:
        fid = str(
            target_folder_id
            or drive.config.get("upload_folder_id")
            or drive.config.get("book9_folder_id")
            or DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID
        ).strip()
        if fid:
            try:
                if hasattr(drive, "search_files_in_folder"):
                    drv_files = drive.search_files_in_folder(fid, [BOOK9_SCAN_FILENAME_PREFIX], page_size=200) or []
                else:
                    drv_files = drive.list_files_in_folder(fid, page_size=1000) or []
                for df_item in drv_files:
                    max_seq = max(max_seq, _extract_book9_seq_num(str(df_item.get("name") or "")))
            except Exception:
                pass

    return max_seq + 1


def format_book9_scan_filename(seq_num: int, extension: str = ".JPG") -> str:
    ext = str(extension or ".JPG").strip()
    if not ext.startswith("."):
        ext = "." + ext
    return f"{BOOK9_SCAN_FILENAME_PREFIX}{int(seq_num):04d}{ext.upper()}"



class RegistrationService:
    """Coordinates staged Parish Leader Admin submissions and Master Admin confirmation & Google Drive encoding."""

    REQUIRED_FIELDS = [
        "Parish",
        "Name of the Child",
        "Date of Baptism",
        "Year of Baptism",
    ]

    def __init__(
        self,
        db: DatabaseManager,
        authz: AuthorizationService,
        audit: Optional[AuditLogger] = None,
        drive: Optional[GoogleDriveManager] = None,
        backup: Optional[BackupManager] = None,
    ):
        self.db = db
        self.authz = authz
        self.audit = audit or AuditLogger(db)
        self.drive = drive
        self.backup = backup or BackupManager(db, audit=self.audit)

    def _resolve_authoritative_parish(self, actor_account_id: str, requested_parish: str = "") -> str:
        acc = self.authz.get_live_account(actor_account_id)
        if not acc:
            raise AuthorizationError("Access denied: unauthenticated or inactive account.")

        if acc["role"] == "Parish Leader Admin":
            return self.authz.get_authenticated_parish(actor_account_id)

        if acc["role"] == "Master Admin":
            raw_p = str(requested_parish or "").strip()
            if is_excluded_parish(raw_p):
                raise ValueError("Hong Kong Parish is excluded from the CTG Baptismal System.")
            if not raw_p:
                raise ValueError("Parish is required.")
            try:
                return normalize_official_nine_parish(raw_p)
            except ValueError:
                return raw_p

        raise AuthorizationError("Access denied: account is not authorized to register baptisms.")

    def validate_registration_payload(self, data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        missing = [f for f in self.REQUIRED_FIELDS if not str(data.get(f, "")).strip()]
        yr = str(data.get("Year of Baptism", "")).strip()
        if yr and (not yr.isdigit() or len(yr) != 4):
            missing.append("Year of Baptism (must be 4 digits, e.g. 2026)")
        if is_excluded_parish(data.get("Parish", "")):
            missing.append("Parish (Hong Kong Parish is excluded)")
        return len(missing) == 0, missing

    def _resolve_book9_upload_folder_id(self) -> str:
        if self.drive is not None:
            cfg_fid = str(self.drive.config.get("upload_folder_id") or self.drive.config.get("book9_folder_id") or "").strip()
            if cfg_fid:
                return cfg_fid
        return DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID

    def _assign_book9_sequential_filenames(self, validated_imgs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Renames newly uploaded baptismal images sequentially continuing after BC_120261123_174501_0019.JPG
        (e.g., BC_120261123_174501_0020.JPG, BC_120261123_174501_0021.JPG, ...)."""
        if not validated_imgs:
            return []
        has_any_image_needing_name = any(
            _is_image_filename_or_mime(v.get("filename", ""), v.get("mime_type", ""))
            and not _BOOK9_SEQ_REGEX.match(str(v.get("filename") or ""))
            for v in validated_imgs
        )
        next_seq = (
            get_next_book9_scan_sequence_start(
                db=self.db,
                drive=self.drive,
                target_folder_id=self._resolve_book9_upload_folder_id(),
            )
            if has_any_image_needing_name
            else 0
        )
        out_list: List[Dict[str, Any]] = []
        for v_img in validated_imgs:
            item = dict(v_img)
            fn_cur = str(item.get("filename") or "").strip()
            mt_cur = str(item.get("mime_type") or "").strip()
            if _is_image_filename_or_mime(fn_cur, mt_cur) and not _BOOK9_SEQ_REGEX.match(fn_cur):
                ext_part = ".JPG"
                if fn_cur.lower().endswith(".png"):
                    ext_part = ".JPG"
                    item["mime_type"] = "image/jpeg"
                    try:
                        import io as _io_conv
                        from PIL import Image as _PIL_Image
                        with _PIL_Image.open(_io_conv.BytesIO(item["bytes"])) as _im_c:
                            _rgb = _im_c.convert("RGB")
                            _jb = _io_conv.BytesIO()
                            _rgb.save(_jb, format="JPEG", quality=92, optimize=True)
                            item["bytes"] = _jb.getvalue()
                    except Exception:
                        ext_part = ".PNG"
                        item["mime_type"] = "image/png"
                item["original_upload_name"] = fn_cur
                item["filename"] = format_book9_scan_filename(next_seq, ext_part)
                item["book9_seq"] = next_seq
                next_seq += 1
            out_list.append(item)
        return out_list

    def _upload_validated_images_to_book9_drive(
        self,
        actor_account_id: str,
        record_id: str,
        bap_year: str,
        clean_payload: Dict[str, str],
        validated_imgs: List[Dict[str, Any]],
    ) -> Tuple[List[str], List[str]]:
        """Uploads validated baptismal images directly to Google Drive `CTG BAPTISMAL RECORDS > BOOK 9`
        using sequential `BC_120261123_174501_XXXX.JPG` filenames and links them to the record."""
        uploaded_drive_ids: List[str] = []
        uploaded_filenames: List[str] = []
        if self.drive is None or not validated_imgs:
            return uploaded_drive_ids, uploaded_filenames

        now_iso = datetime.now(timezone.utc).isoformat()
        img_folder_id = self._resolve_book9_upload_folder_id()
        if not img_folder_id:
            folder_tree = self.drive.ensure_baptismal_folder_tree()
            img_folder_id = folder_tree.get("BOOK 9") or folder_tree.get("NEW BAPTISM IMAGES", "")

        for v_img in validated_imgs:
            created_f = self.drive.upload_private_file(
                v_img["bytes"],
                v_img["filename"],
                v_img["mime_type"],
                img_folder_id,
            )
            d_fid = str(created_f["id"])
            uploaded_drive_ids.append(d_fid)
            uploaded_filenames.append(str(v_img["filename"]))
            self.db.execute(
                """
                INSERT INTO drive_file_mappings (
                    mapping_id, record_id, category, original_filename,
                    drive_file_id, drive_folder_id, year_folder, mime_type,
                    file_size_bytes, upload_status, uploaded_by, created_at
                ) VALUES (%s, %s, 'NEW_BAPTISM_IMAGE', %s, %s, %s, %s, %s, %s, 'UPLOADED', %s, %s)
                """,
                (
                    f"drv_{secrets.token_hex(6)}",
                    record_id,
                    v_img["filename"],
                    d_fid,
                    img_folder_id,
                    "BOOK 9",
                    v_img["mime_type"],
                    len(v_img["bytes"]),
                    actor_account_id,
                    now_iso,
                ),
            )
            # Also register confirmed BOOK 9 association so it appears immediately in BOOK 1-9 Archive & Search
            if _is_image_filename_or_mime(v_img["filename"], v_img.get("mime_type", "")):
                seq_n = _extract_book9_seq_num(v_img["filename"])
                pg_hint = str(BOOK9_SCAN_BASE_PAGE_OFFSET + seq_n) if seq_n > 0 else str(clean_payload.get("Page Number") or "")
                try:
                    self.db.execute(
                        """
                        INSERT OR IGNORE INTO historical_image_associations (
                            association_id, record_id, book_folder, image_filename, drive_file_id,
                            extracted_page_hint, record_page_number, match_status, confirmed_by,
                            confirmed_at, notes, created_at
                        ) VALUES (%s, %s, 'BOOK 9', %s, %s, %s, %s, 'CONFIRMED', %s, %s, %s, %s)
                        """,
                        (
                            f"img_assoc_{secrets.token_hex(6)}",
                            record_id,
                            v_img["filename"],
                            d_fid,
                            pg_hint,
                            str(clean_payload.get("Page Number") or pg_hint),
                            actor_account_id,
                            now_iso,
                            "Auto-uploaded directly to Google Drive BOOK 9 with sequential BC_120261123_174501_XXXX naming",
                            now_iso,
                        ),
                    )
                except Exception:
                    pass
            self.audit.log_event(
                actor_account_id,
                "IMAGE_UPLOADED",
                "SUCCESS",
                related_record_id=record_id,
                metadata={"drive_file_id": d_fid, "folder": "BOOK 9", "filename": v_img["filename"], "year": bap_year},
            )
        return uploaded_drive_ids, uploaded_filenames

    def _push_images_and_encode_to_drive(
        self,
        actor_account_id: str,
        record_id: str,
        bap_year: str,
        ws_name: str,
        clean_payload: Dict[str, str],
        validated_imgs: List[Dict[str, Any]],
    ) -> Tuple[List[str], str]:
        """Uploads images/files to Google Drive `CTG BAPTISMAL RECORDS > BOOK 9` using sequential `BC_120261123_174501_XXXX.JPG`
        naming and encodes the 27-col row into `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`."""
        uploaded_drive_ids: List[str] = []
        workbook_status = "LOCAL_ONLY"
        if self.drive is None:
            return uploaded_drive_ids, workbook_status

        now_iso = datetime.now(timezone.utc).isoformat()
        encoded_ts_ph = format_philippine_encoded_timestamp()
        uploaded_filenames: List[str] = []
        approver_label = "Master Admin"
        try:
            _acc_r = self.db.fetch_one("SELECT full_name, username FROM baptismal_accounts WHERE account_id = %s", (actor_account_id,))
            if _acc_r:
                approver_label = str(_acc_r.get("full_name") or _acc_r.get("username") or "Master Admin").strip()
        except Exception:
            pass

        try:
            folder_tree = self.drive.ensure_baptismal_folder_tree()
            if validated_imgs:
                named_imgs = self._assign_book9_sequential_filenames(validated_imgs)
                uploaded_drive_ids, uploaded_filenames = self._upload_validated_images_to_book9_drive(
                    actor_account_id, record_id, bap_year, clean_payload, named_imgs
                )

            wb_file_id = str(self.drive.config.get("workbook_file_id") or "").strip()
            if wb_file_id:
                meta = self.drive.verify_workbook_write_access(wb_file_id)
                before_rev = str(meta.get("headRevisionId") or "")
                wb_bytes = self.drive.download_file_bytes(wb_file_id)
                self.backup.save_local_workbook_backup(wb_bytes, label=f"before_{record_id}", actor_id=actor_account_id)
                bk_folder_id = folder_tree.get("BACKUPS", "")
                bk_drive_id = ""
                if bk_folder_id:
                    bk_res = self.drive.upload_private_file(
                        wb_bytes,
                        f"BACKUP_before_{record_id}.xlsx",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        bk_folder_id,
                    )
                    bk_drive_id = str(bk_res.get("id", ""))

                book9_img_names = [fn for fn in uploaded_filenames if _is_image_filename_or_mime(fn)]
                updated_wb_bytes, used_ws = append_new_baptism_to_workbook_bytes(
                    wb_bytes,
                    clean_payload,
                    record_id,
                    bap_year,
                    encoded_datetime_str=encoded_ts_ph,
                    approved_by=approver_label,
                    drive_image_filename=", ".join(book9_img_names),
                    approval_status="Approved",
                    ensure_years=DEFAULT_READY_BAPTISM_YEARS,
                )
                upd_res = self.drive.update_existing_file_bytes(
                    wb_file_id,
                    updated_wb_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    expected_revision_id=before_rev,
                )
                after_rev = str(upd_res.get("headRevisionId") or "")
                workbook_status = "SYNCED"
                self.db.execute(
                    """
                    INSERT INTO workbook_update_logs (
                        update_id, record_id, worksheet_name, drive_file_id,
                        before_revision_id, after_revision_id, backup_drive_file_id,
                        status, error_message, actor_account_id, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'SUCCESS', '', %s, %s)
                    """,
                    (
                        f"wb_upd_{secrets.token_hex(6)}",
                        record_id,
                        used_ws,
                        wb_file_id,
                        before_rev,
                        after_rev,
                        bk_drive_id,
                        actor_account_id,
                        now_iso,
                    ),
                )
                self.audit.log_event(
                    actor_account_id,
                    "WORKBOOK_UPDATE_SUCCESS",
                    "SUCCESS",
                    related_record_id=record_id,
                    metadata={"worksheet": used_ws, "drive_file_id": wb_file_id},
                )
        except Exception as sync_ex:
            workbook_status = "SYNC_FAILED"
            self.db.execute(
                """
                INSERT INTO workbook_update_logs (
                    update_id, record_id, worksheet_name, drive_file_id,
                    before_revision_id, after_revision_id, backup_drive_file_id,
                    status, error_message, actor_account_id, created_at
                ) VALUES (%s, %s, %s, '', '', '', '', 'FAILED', %s, %s, %s)
                """,
                (
                    f"wb_upd_{secrets.token_hex(6)}",
                    record_id,
                    ws_name,
                    str(sync_ex)[:300],
                    actor_account_id,
                    now_iso,
                ),
            )
            self.audit.log_event(
                actor_account_id,
                "WORKBOOK_UPDATE_FAILED",
                "FAILURE",
                related_record_id=record_id,
                metadata={"error": str(sync_ex)[:180]},
            )
        return uploaded_drive_ids, workbook_status

    def register_new_baptism(
        self,
        actor_account_id: str,
        payload: Dict[str, Any],
        uploaded_images: Optional[List[Dict[str, Any]]] = None,
        sync_to_drive_excel: bool = True,
        upload_images_immediately_to_drive: bool = False,
    ) -> Dict[str, Any]:
        authoritative_parish = self._resolve_authoritative_parish(actor_account_id, str(payload.get("Parish", "")))
        clean_payload = {col: str(payload.get(col, "")).strip() for col in HISTORICAL_27_COLUMNS}
        clean_payload["Parish"] = authoritative_parish

        ok_val, missing = self.validate_registration_payload(clean_payload)
        if not ok_val:
            raise ValueError(f"Missing or invalid required fields: {', '.join(missing)}")

        bap_year = clean_payload["Year of Baptism"]
        ws_name = get_yearly_worksheet_name(bap_year)
        fingerprint = compute_registration_fingerprint(clean_payload)

        dup = self.db.fetch_one(
            "SELECT record_id FROM new_baptism_registrations WHERE dedup_fingerprint = %s",
            (fingerprint,),
        )
        if dup:
            raise ValueError(
                f"Duplicate registration prevented: matching record already exists ({dup['record_id']})."
            )

        validated_imgs: List[Dict[str, Any]] = []
        for img_item in uploaded_images or []:
            ok_img, msg_img, safe_fn = validate_uploaded_file(
                img_item.get("bytes", b""),
                img_item.get("filename", ""),
                img_item.get("mime_type", "image/jpeg"),
            )
            if not ok_img:
                raise ValueError(f"Image validation failed for '{img_item.get('filename', '')}': {msg_img}")
            validated_imgs.append({
                "bytes": img_item["bytes"],
                "filename": safe_fn,
                "mime_type": img_item.get("mime_type") or "image/jpeg",
            })

        is_master = self.authz.is_master_admin(actor_account_id)
        # Strict Role Policy:
        # - Parish Leader Admin: stages images & record locally ONLY for Master Admin review (ZERO Google Drive access/uploads).
        #   Sequential BOOK 9 filenames (BC_120261123_174501_0020+) are assigned ONLY when Master Admin approves!
        # - Master Admin: assigns sequential BOOK 9 filenames immediately and encodes directly to Google Drive.
        if is_master:
            validated_imgs = self._assign_book9_sequential_filenames(validated_imgs)
        assigned_image_filenames = [v["filename"] for v in validated_imgs] if is_master else []

        ver_status = "Approved" if is_master else "Pending Verification"
        record_id = generate_stable_record_id(bap_year)
        now_iso = datetime.now(timezone.utc).isoformat()

        # Parish Leaders NEVER upload directly to Google Drive; files wait in staged_registration_files until Master Admin approves.
        immediate_drive_ids: List[str] = []
        pushed_by_filename: Dict[str, str] = {}

        # Store staged files in DB so Master Admin can preview & confirm (tracks whether already pushed directly to Google Drive BOOK 9)
        for v_img in validated_imgs:
            pushed_fid = pushed_by_filename.get(v_img["filename"], "")
            self.db.execute(
                """
                INSERT INTO staged_registration_files (
                    staged_id, record_id, filename, mime_type, file_b64,
                    file_size_bytes, uploaded_by, is_pushed_to_drive, drive_file_id, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    f"stg_{secrets.token_hex(6)}",
                    record_id,
                    v_img["filename"],
                    v_img["mime_type"],
                    encrypt_sensitive_bytes_to_token(v_img["bytes"]),
                    len(v_img["bytes"]),
                    actor_account_id,
                    1 if pushed_fid else 0,
                    pushed_fid or None,
                    now_iso,
                ),
            )

        initial_up_status = (
            "UPLOADED_TO_BOOK9_DRIVE"
            if immediate_drive_ids
            else ("STAGED_FOR_ADMIN_CONFIRMATION" if (validated_imgs and not is_master) else ("PENDING" if validated_imgs else "NONE"))
        )
        initial_wb_status = "AWAITING_ADMIN_CONFIRMATION" if not is_master else ("PENDING" if sync_to_drive_excel else "LOCAL_ONLY")

        self.db.execute(
            """
            INSERT INTO new_baptism_registrations (
                record_id, baptism_year, worksheet_name, registration_status,
                verification_status, verified_by, verified_at, verification_notes,
                upload_status, workbook_update_status, parish, child_name,
                date_of_baptism, father_name, mother_name, book_number,
                page_number, dedup_fingerprint, payload_json, created_by,
                created_at, updated_at
            ) VALUES (
                %s, %s, %s, 'REGISTERED', %s, %s, %s, '', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """,
            (
                record_id,
                bap_year,
                ws_name,
                ver_status,
                actor_account_id if is_master else None,
                now_iso if is_master else None,
                initial_up_status,
                initial_wb_status,
                clean_payload["Parish"],
                clean_payload["Name of the Child"],
                clean_payload["Date of Baptism"],
                clean_payload["Name of the Father"],
                clean_payload["Name of the Mother"],
                clean_payload["Book Number"],
                clean_payload["Page Number"],
                fingerprint,
                json.dumps(clean_payload, ensure_ascii=False),
                actor_account_id,
                now_iso,
                now_iso,
            ),
        )
        self.audit.log_event(
            actor_account_id,
            "RECORD_REGISTERED",
            "SUCCESS",
            related_record_id=record_id,
            metadata={"parish": clean_payload["Parish"], "worksheet": ws_name, "verification_status": ver_status},
        )

        # ONLY encode immediately to Google Drive if submitted by Master Admin!
        # Parish Leader Admin submissions wait for Master Admin confirmation.
        uploaded_drive_ids: List[str] = []
        workbook_status = initial_wb_status
        if is_master and not sync_to_drive_excel and upload_images_immediately_to_drive and self.drive is not None and validated_imgs:
            try:
                uploaded_drive_ids, _ = self._upload_validated_images_to_book9_drive(
                    actor_account_id, record_id, bap_year, clean_payload, validated_imgs
                )
                if uploaded_drive_ids:
                    self.db.execute(
                        "UPDATE new_baptism_registrations SET upload_status = 'UPLOADED_TO_BOOK9_DRIVE', updated_at = %s WHERE record_id = %s",
                        (datetime.now(timezone.utc).isoformat(), record_id),
                    )
            except Exception:
                pass
        if is_master and sync_to_drive_excel:
            # Note: new_baptism_registrations is queried directly by HistoricalRecordsService.search_records() and get_record_by_id().
            uploaded_drive_ids, workbook_status = self._push_images_and_encode_to_drive(
                actor_account_id, record_id, bap_year, ws_name, clean_payload, validated_imgs
            )
            if workbook_status != "SYNCED":
                ver_status = "Pending Verification"
            self.db.execute(
                """
                UPDATE new_baptism_registrations
                SET verification_status = %s, upload_status = %s, workbook_update_status = %s, updated_at = %s
                WHERE record_id = %s
                """,
                (
                    ver_status,
                    "UPLOADED" if uploaded_drive_ids else ("NONE" if not validated_imgs else "PENDING"),
                    workbook_status,
                    datetime.now(timezone.utc).isoformat(),
                    record_id,
                ),
            )

        all_uploaded_ids = list(immediate_drive_ids) + [x for x in uploaded_drive_ids if x not in immediate_drive_ids]
        return {
            "record_id": record_id,
            "parish": clean_payload["Parish"],
            "verification_status": ver_status,
            "worksheet_name": ws_name,
            "uploaded_drive_file_ids": all_uploaded_ids,
            "assigned_image_filenames": assigned_image_filenames,
            "workbook_update_status": workbook_status,
        }

    def get_staged_files_for_record(self, record_id: str) -> List[Dict[str, Any]]:
        rows = self.db.fetch_all(
            "SELECT * FROM staged_registration_files WHERE record_id = %s ORDER BY created_at ASC",
            (record_id,),
        )
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["bytes"] = decrypt_sensitive_token_to_bytes(str(r.get("file_b64", "")))
            except Exception:
                item["bytes"] = b""
            out.append(item)
        return out

    def confirm_and_sync_submission_to_drive(
        self,
        admin_account_id: str,
        record_id: str,
        notes: str = "",
        sync_to_drive: bool = True,
    ) -> Dict[str, Any]:
        """Master-Admin-only confirmation: approves a Parish Leader Admin submission,
        uploads all staged images/files to Google Drive, and encodes the 27-col record into
        `NEW BAPTISMS - YYYY` inside `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx` on Google Drive."""
        self.authz.require_master_admin(admin_account_id, action="confirm_and_sync_submission_to_drive")
        row = self.db.fetch_one("SELECT * FROM new_baptism_registrations WHERE record_id = %s", (record_id,))
        if not row:
            raise ValueError(f"Submission '{record_id}' not found.")

        clean_payload = json.loads(row["payload_json"])
        bap_year = str(row["baptism_year"])
        ws_name = str(row["worksheet_name"])
        staged_files = [
            {"bytes": sf["bytes"], "filename": sf["filename"], "mime_type": sf["mime_type"], "staged_id": sf["staged_id"]}
            for sf in self.get_staged_files_for_record(record_id)
            if not int(sf.get("is_pushed_to_drive", 0)) and sf.get("bytes")
        ]

        uploaded_ids: List[str] = []
        wb_status = "APPROVED_LOCAL"
        if sync_to_drive and self.drive is not None:
            uploaded_ids, wb_status = self._push_images_and_encode_to_drive(
                admin_account_id, record_id, bap_year, ws_name, clean_payload, staged_files
            )
            if uploaded_ids:
                self.db.execute(
                    "UPDATE staged_registration_files SET is_pushed_to_drive = 1, file_b64 = '' WHERE record_id = %s",
                    (record_id,),
                )

        now_iso = datetime.now(timezone.utc).isoformat()
        up_st = "UPLOADED" if uploaded_ids else ("NONE" if not staged_files else row.get("upload_status", "STAGED"))
        # Strict rule: When live Google Drive encoding is required (sync_to_drive=True),
        # NEVER mark as Approved until the record is actually encoded ('SYNCED') in Google Drive!
        drive_encoding_required_and_failed = bool(sync_to_drive and wb_status != "SYNCED")
        final_ver_status = "Pending Verification" if drive_encoding_required_and_failed else "Approved"
        final_notes = (
            notes.strip()
            or (
                "Google Drive encoding failed — nananatiling Pending Verification hangga't hindi pa nae-encode sa Google Drive."
                if drive_encoding_required_and_failed
                else "Confirmed and encoded to Google Drive by Master Admin."
            )
        )
        self.db.execute(
            """
            UPDATE new_baptism_registrations
            SET verification_status = %s, verified_by = %s, verified_at = %s,
                verification_notes = %s, upload_status = %s, workbook_update_status = %s,
                updated_at = %s
            WHERE record_id = %s
            """,
            (
                final_ver_status,
                admin_account_id if final_ver_status == "Approved" else None,
                now_iso if final_ver_status == "Approved" else None,
                final_notes,
                up_st,
                wb_status,
                now_iso,
                record_id,
            ),
        )
        self.audit.log_event(
            admin_account_id,
            "SUBMISSION_CONFIRMED_AND_ENCODED_TO_DRIVE" if final_ver_status == "Approved" else "SUBMISSION_DRIVE_ENCODE_FAILED",
            "SUCCESS" if final_ver_status == "Approved" else "FAILURE",
            related_record_id=record_id,
            metadata={"parish": row["parish"], "workbook_status": wb_status, "uploaded_files": len(uploaded_ids)},
        )
        mapped_rows = self.db.fetch_all(
            "SELECT original_filename FROM drive_file_mappings WHERE record_id = %s ORDER BY created_at ASC",
            (record_id,),
        )
        pushed_fns = [str(mr.get("original_filename") or "") for mr in (mapped_rows or []) if str(mr.get("original_filename") or "").strip()]
        return {
            "record_id": record_id,
            "parish": row["parish"],
            "verification_status": final_ver_status,
            "uploaded_drive_file_ids": uploaded_ids,
            "assigned_image_filenames": pushed_fns,
            "encoded_at_ph": format_philippine_encoded_timestamp(),
            "workbook_update_status": wb_status,
        }

    def prepare_2026_2027_workbook_headers_on_drive(
        self,
        admin_account_id: str,
        years: Tuple[str, ...] = DEFAULT_READY_BAPTISM_YEARS,
    ) -> Dict[str, Any]:
        """Master-Admin-only utility: ensures `NEW BAPTISMS - 2026` and `NEW BAPTISMS - 2027` worksheets
        with complete formatted headers (including `Date & Time Encoded`, `Approved By`, `BOOK 9 Image Filename`,
        and `Approval Status`) exist in Google Drive `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx` without touching `Sheet1`."""
        self.authz.require_master_admin(admin_account_id, action="prepare_2026_2027_workbook_headers_on_drive")
        if self.drive is None:
            raise RuntimeError("Google Drive manager is not configured.")
        wb_file_id = str(self.drive.config.get("workbook_file_id") or "").strip()
        if not wb_file_id:
            raise RuntimeError("BAPTISMAL_WORKBOOK_FILE_ID is not configured.")
        folder_tree = self.drive.ensure_baptismal_folder_tree()
        meta = self.drive.verify_workbook_write_access(wb_file_id)
        before_rev = str(meta.get("headRevisionId") or "")
        wb_bytes = self.drive.download_file_bytes(wb_file_id)
        self.backup.save_local_workbook_backup(wb_bytes, label="before_headers_2026_2027", actor_id=admin_account_id)
        bk_folder_id = folder_tree.get("BACKUPS", "")
        if bk_folder_id:
            try:
                self.drive.upload_private_file(
                    wb_bytes,
                    f"BACKUP_before_headers_2026_2027_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    bk_folder_id,
                )
            except Exception:
                pass
        updated_bytes, ensured_sheets = ensure_yearly_baptism_sheets_in_workbook_bytes(wb_bytes, years=years)
        upd_res = self.drive.update_existing_file_bytes(
            wb_file_id,
            updated_bytes,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            expected_revision_id=before_rev,
        )
        self.audit.log_event(
            admin_account_id,
            "WORKBOOK_HEADERS_2026_2027_PREPARED",
            "SUCCESS",
            metadata={"sheets": ensured_sheets, "after_rev": str(upd_res.get("headRevisionId") or "")},
        )
        return {
            "status": "SYNCED",
            "ensured_sheets": ensured_sheets,
            "after_revision_id": str(upd_res.get("headRevisionId") or ""),
            "updated_at_ph": format_philippine_encoded_timestamp(),
        }

    def update_own_submission(
        self,
        actor_account_id: str,
        record_id: str,
        updated_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        row = self.db.fetch_one("SELECT * FROM new_baptism_registrations WHERE record_id = %s", (record_id,))
        if not row:
            raise ValueError(f"Submission '{record_id}' not found.")

        is_master = self.authz.is_master_admin(actor_account_id)
        if not is_master:
            actor_parish = self.authz.get_authenticated_parish(actor_account_id)
            if row["created_by"] != actor_account_id or row["parish"] != actor_parish:
                self.audit.log_event(
                    actor_account_id,
                    "ACCESS_DENIED",
                    "FAILURE",
                    related_record_id=record_id,
                    metadata={"reason": "edit_not_owner_or_wrong_parish"},
                )
                raise AuthorizationError("Access denied: you can only edit submissions belonging to your own parish account.")
            if str(row.get("verification_status", "")) not in EDITABLE_REGISTRATION_STATUSES:
                raise AuthorizationError(
                    f"Submission '{record_id}' can no longer be edited because its status is '{row.get('verification_status')}'."
                )

        authoritative_parish = row["parish"] if not is_master else self._resolve_authoritative_parish(actor_account_id, updated_payload.get("Parish", row["parish"]))
        clean_payload = {col: str(updated_payload.get(col, "")).strip() for col in HISTORICAL_27_COLUMNS}
        clean_payload["Parish"] = authoritative_parish

        ok_val, missing = self.validate_registration_payload(clean_payload)
        if not ok_val:
            raise ValueError(f"Missing or invalid required fields: {', '.join(missing)}")

        new_fp = compute_registration_fingerprint(clean_payload)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            """
            UPDATE new_baptism_registrations
            SET child_name = %s, date_of_baptism = %s, father_name = %s, mother_name = %s,
                book_number = %s, page_number = %s, dedup_fingerprint = %s,
                payload_json = %s, updated_at = %s
            WHERE record_id = %s
            """,
            (
                clean_payload["Name of the Child"],
                clean_payload["Date of Baptism"],
                clean_payload["Name of the Father"],
                clean_payload["Name of the Mother"],
                clean_payload["Book Number"],
                clean_payload["Page Number"],
                new_fp,
                json.dumps(clean_payload, ensure_ascii=False),
                now_iso,
                record_id,
            ),
        )
        self.audit.log_event(actor_account_id, "RECORD_UPDATED", "SUCCESS", related_record_id=record_id)
        return {"record_id": record_id, "parish": authoritative_parish, "updated_at": now_iso}

    def verify_registration(
        self,
        admin_account_id: str,
        record_id: str,
        new_status: str,
        notes: str = "",
    ) -> None:
        self.authz.require_master_admin(admin_account_id, action="verify_registration")
        if new_status not in REGISTRATION_VERIFICATION_STATUSES:
            raise ValueError(f"Invalid verification status '{new_status}'. Allowed: {REGISTRATION_VERIFICATION_STATUSES}")
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            """
            UPDATE new_baptism_registrations
            SET verification_status = %s, verified_by = %s, verified_at = %s,
                verification_notes = %s, updated_at = %s
            WHERE record_id = %s
            """,
            (new_status, admin_account_id, now_iso, notes.strip(), now_iso, record_id),
        )
        self.audit.log_event(
            admin_account_id,
            "REGISTRATION_VERIFIED",
            "SUCCESS",
            related_record_id=record_id,
            metadata={"verification_status": new_status},
        )

    def list_submissions_for_actor(self, actor_account_id: str, parish_filter: str = "") -> List[Dict[str, Any]]:
        if self.authz.is_master_admin(actor_account_id):
            if parish_filter and parish_filter != "ALL":
                norm_p = normalize_official_nine_parish(parish_filter)
                return self.db.fetch_all(
                    "SELECT * FROM new_baptism_registrations WHERE parish = %s ORDER BY created_at DESC",
                    (norm_p,),
                )
            return self.db.fetch_all(
                "SELECT * FROM new_baptism_registrations WHERE LOWER(parish) NOT LIKE '%hong kong%' AND LOWER(parish) NOT LIKE '%hongkong%' ORDER BY created_at DESC"
            )

        actor_parish = self.authz.get_authenticated_parish(actor_account_id)
        return self.db.fetch_all(
            "SELECT * FROM new_baptism_registrations WHERE parish = %s ORDER BY created_at DESC",
            (actor_parish,),
        )

    def list_uploaded_images_for_actor(self, actor_account_id: str) -> List[Dict[str, Any]]:
        if self.authz.is_master_admin(actor_account_id):
            return self.db.fetch_all(
                """
                SELECT m.*, r.parish, r.child_name
                FROM drive_file_mappings m
                LEFT JOIN new_baptism_registrations r ON m.record_id = r.record_id
                WHERE m.category = 'NEW_BAPTISM_IMAGE'
                ORDER BY m.created_at DESC
                """
            )
        actor_parish = self.authz.get_authenticated_parish(actor_account_id)
        return self.db.fetch_all(
            """
            SELECT m.*, r.parish, r.child_name
            FROM drive_file_mappings m
            INNER JOIN new_baptism_registrations r ON m.record_id = r.record_id
            WHERE m.category = 'NEW_BAPTISM_IMAGE' AND r.parish = %s
            ORDER BY m.created_at DESC
            """,
            (actor_parish,),
        )

    def get_parish_dashboard_statistics(self, actor_account_id: str) -> Dict[str, Any]:
        actor_parish = self.authz.get_authenticated_parish(actor_account_id)
        tot_my_regs = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM new_baptism_registrations WHERE parish = %s",
            (actor_parish,),
        ) or {}).get("c", 0))
        pend_ver = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM new_baptism_registrations WHERE parish = %s AND verification_status IN ('Pending Verification', 'Additional Information Required', 'PENDING_VERIFICATION')",
            (actor_parish,),
        ) or {}).get("c", 0))
        appr_regs = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM new_baptism_registrations WHERE parish = %s AND verification_status IN ('Approved', 'APPROVED')",
            (actor_parish,),
        ) or {}).get("c", 0))
        rej_regs = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM new_baptism_registrations WHERE parish = %s AND verification_status IN ('Rejected', 'REJECTED')",
            (actor_parish,),
        ) or {}).get("c", 0))
        pend_cert_reqs = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM certificate_requests WHERE assigned_parish = %s AND UPPER(status) IN ('PENDING', 'UNDER REVIEW', 'ADDITIONAL INFORMATION REQUIRED')",
            (actor_parish,),
        ) or {}).get("c", 0))
        appr_certs = int((self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM generated_certificates WHERE (assigned_parish = %s OR authorized_account_id = %s) AND is_released_to_requester = 1",
            (actor_parish, actor_account_id),
        ) or {}).get("c", 0))

        return {
            "assigned_parish": actor_parish,
            "my_new_registrations": tot_my_regs,
            "pending_verification": pend_ver,
            "approved_registrations": appr_regs,
            "rejected_registrations": rej_regs,
            "pending_certificate_requests": pend_cert_reqs,
            "approved_certificates": appr_certs,
        }
