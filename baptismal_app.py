# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
baptismal_app.py — CTG BAPTISMAL RECORDS & Certification System
===============================================================
Clean, Role-Based Workflow:
1. 9 Parish Leader Admins (Lipay Norte, Malanas, Poblacion, Duplas, Santiago, Caba, Manila,
   Andabuen, Apayao — Hong Kong Excluded):
   - No extra Baptismal login gate: opens directly to their assigned Parish Leader Admin
     Baptismal Dashboard from their main app session.
   - Strictly 3 tabs only:
     1) Direct New Baptism Registration (staged for Master Admin confirmation & Google Drive encoding)
     2) Historical Record & Certified Certificate Requests (request old copy from Master Admin)
     3) Approved Copies Mula kay Master Admin (Print / Download released certificates)
   - Zero access to Master Admin Archive, BOOK 1–9, or other parishes.
2. Master Admin (`CTG BAPTISMAL RECORDS`):
   - Dedicated `CTG BAPTISMAL RECORDS` Master Admin login gate (`ctg.Baptismal.admin`, verified
     strictly against PBKDF2-HMAC-SHA256 hash — plaintext password is never stored in code).
   - 7 clean horizontal tabs (no UI log dumps) covering Overview, Quick Record ID Search + Side-by-Side
     BOOK 1–9 Image Viewer + 1-Click Print/Share, BOOK 1–9 Visual Archive, Confirm Leaders' Uploads
     (Encode to Google Drive), Requests & Release, Direct New Baptism, and Certificates Archive.
"""

import base64
from datetime import datetime, timezone
import inspect
import json
import os
import re
import time as _time_mod
from typing import Any, Dict, List, Optional
import streamlit as st
import streamlit.components.v1 as components

from baptismal.audit_logs import AuditLogger
from baptismal.authentication import AuthService, verify_password_pbkdf2
from baptismal.authorization import AuthorizationService
from baptismal.backup_manager import BackupManager
from baptismal.certificates import CertificateService
from baptismal.ai_encoder import build_new_baptized_excel_bytes, extract_baptism_fields_with_ai
from templates.image_enhancer import enhance_uploaded_image_for_drive, is_image_upload
from templates.baptismal_certificate import (
    OFFICIAL_2027_TEMPLATE_DRIVE_LINKS,
    OFFICIAL_BAPTISMAL_CERTIFICATE_TEMPLATES,
    build_official_baptismal_certificate_excel_template_bytes,
    render_baptismal_certificate_html_preview,
    render_baptismal_certificate_image_bytes,
    render_baptismal_certificate_pdf,
    render_blank_baptismal_template_pdf,
)
from baptismal.config import (
    BOOK9_EPSON_SCAN_MAP,
    CANONICAL_REQUEST_STATUSES,
    DEFAULT_BAPTISMAL_ROOT_FOLDER_ID,
    DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID,
    DEFAULT_NINE_PARISH_ADMIN_USERNAMES,
    DEFAULT_PARISH_LEADER_INTERNAL_PW_HASH,
    EDITABLE_REGISTRATION_STATUSES,
    HISTORICAL_27_COLUMNS,
    HISTORICAL_BOOKS,
    MASTER_ADMIN_BAPTISMAL_PW_HASH,
    MASTER_ADMIN_BAPTISMAL_USERNAME,
    OFFICIAL_NINE_PARISHES,
    SUPPORTED_NEW_YEARS,
    THEME_GOLD,
    THEME_NAVY,
    THEME_NAVY_DARK,
    THEME_WHITE,
    VERIFIED_RECORD_DRIVE_IMAGE_MAP,
    is_excluded_parish,
    normalize_official_nine_parish,
)
from baptismal.database import DatabaseManager
from baptismal.google_drive import GoogleDriveManager
from baptismal.historical_records import HistoricalRecordsService, resolve_quick_record_id
from baptismal.image_archive import ImageArchiveService, render_image_preview_bytes
from baptismal.image_matching import ImageMatchingService, extract_page_hint_from_filename
from baptismal.migrations import run_migrations
from baptismal.registration import RegistrationService
from baptismal.security_crypto import (
    enforce_data_leak_protection_on_workspace,
    redact_sensitive_text,
)
from baptismal.temporary_access import TemporaryAccessService
from baptismal.validation import escape_html_text, validate_uploaded_file

_BAP_SERVICES_VERSION = "2026-12-10-v12-fix30-clean"


@st.cache_resource
def _get_baptismal_services(_version: str = _BAP_SERVICES_VERSION) -> Dict[str, Any]:
    db = DatabaseManager()
    run_migrations(db)
    audit = AuditLogger(db)
    auth = AuthService(db, audit=audit)
    auth.ensure_initial_master_admin_from_env()
    authz = AuthorizationService(db, audit=audit)
    backup = BackupManager(db, audit=audit)
    drive = GoogleDriveManager()
    hist = HistoricalRecordsService(db, authz=authz)
    img_arc = ImageArchiveService(db, authz=authz)
    img_match = ImageMatchingService(db, authz=authz, audit=audit)
    reg = RegistrationService(db, authz=authz, audit=audit, drive=drive, backup=backup)
    certs = CertificateService(db, authz=authz, audit=audit, drive=drive)
    temp_acc = TemporaryAccessService(db, authz=authz, audit=audit)
    enforce_data_leak_protection_on_workspace(".")
    # One-time clean reset of test New Baptism uploads & staged files for fix28 (keeps Historical BOOK 1-9 & accounts 100% intact)
    try:
        _reset_flag = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".ctg_bap_fix30_test_cleared")
        if not os.path.exists(_reset_flag):
            for _tbl_clr in (
                "new_baptism_registrations",
                "staged_registration_files",
                "certificate_requests",
                "generated_certificates",
                "drive_file_mappings",
                "workbook_update_logs",
                "temporary_access_grants",
                "generated_marriage_certificates",
                "baptismal_audit_logs",
            ):
                try:
                    db.execute(f"DELETE FROM {_tbl_clr}")
                except Exception:
                    pass
            try:
                db.execute("DELETE FROM marriage_records WHERE source_type = 'NEW_REGISTRATION'")
            except Exception:
                pass
            with open(_reset_flag, "w", encoding="utf-8") as _rf:
                _rf.write("cleared_fix30")
    except Exception:
        pass
    return {
        "db": db,
        "audit": audit,
        "auth": auth,
        "authz": authz,
        "backup": backup,
        "drive": drive,
        "hist": hist,
        "img_arc": img_arc,
        "img_match": img_match,
        "reg": reg,
        "certs": certs,
        "temp_acc": temp_acc,
        "_provisioned_cache": {},
    }


_PROVISIONED_USERS_MEMO: Dict[str, Dict[str, Any]] = {}


def _resolve_or_provision_hub_synced_user(auth_svc: AuthService, is_master: bool, parish_name: str = "") -> Dict[str, Any]:
    """Ensures the 1 Master Admin (`ctg.Baptismal.admin` with hidden PBKDF2-SHA256 hash) and 9 Official
    Parish Leader Admin accounts exist in the database, memoized in memory for 0-overhead reruns."""
    now_iso = datetime.now(timezone.utc).isoformat()
    cache_key = "MASTER" if is_master else f"PARISH::{parish_name.strip().upper()}"
    if cache_key in _PROVISIONED_USERS_MEMO:
        cached = dict(_PROVISIONED_USERS_MEMO[cache_key])
        try:
            _chk = auth_svc.db.fetch_one(
                "SELECT account_id FROM baptismal_accounts WHERE account_id = %s AND is_active = 1",
                (cached.get("account_id", ""),),
            )
            if _chk:
                cached["authenticated_at"] = now_iso
                return cached
        except Exception:
            pass
        _PROVISIONED_USERS_MEMO.pop(cache_key, None)

    try:
        master_row = auth_svc.db.fetch_one(
            "SELECT * FROM baptismal_accounts WHERE role = 'Master Admin' AND is_active = 1 LIMIT 1"
        )
    except Exception:
        run_migrations(auth_svc.db)
        master_row = auth_svc.db.fetch_one(
            "SELECT * FROM baptismal_accounts WHERE role = 'Master Admin' AND is_active = 1 LIMIT 1"
        )
    if not master_row:
        m_id = auth_svc.create_account(
            username=MASTER_ADMIN_BAPTISMAL_USERNAME,
            full_name="CTG Baptismal Master Admin",
            role="Master Admin",
            assigned_parish="ALL_NINE_PARISHES",
            password_hash=MASTER_ADMIN_BAPTISMAL_PW_HASH,
        )
        master_row = auth_svc.db.fetch_one("SELECT * FROM baptismal_accounts WHERE account_id = %s", (m_id,))
    else:
        if master_row.get("username") != MASTER_ADMIN_BAPTISMAL_USERNAME or master_row.get("password_hash") != MASTER_ADMIN_BAPTISMAL_PW_HASH:
            auth_svc.db.execute(
                "UPDATE baptismal_accounts SET username = %s, password_hash = %s, failed_attempts = 0, locked_until = NULL, updated_at = %s WHERE account_id = %s",
                (MASTER_ADMIN_BAPTISMAL_USERNAME, MASTER_ADMIN_BAPTISMAL_PW_HASH, now_iso, master_row["account_id"]),
            )
            master_row = auth_svc.db.fetch_one("SELECT * FROM baptismal_accounts WHERE account_id = %s", (master_row["account_id"],))

    for parish in OFFICIAL_NINE_PARISHES:
        uname = str(DEFAULT_NINE_PARISH_ADMIN_USERNAMES[parish]).strip().lower()
        existing = auth_svc.db.fetch_one(
            "SELECT account_id FROM baptismal_accounts WHERE role = 'Parish Leader Admin' AND assigned_parish = %s",
            (parish,),
        )
        if not existing:
            auth_svc.create_account(
                username=uname,
                full_name=f"{parish} Baptismal Leader Admin",
                role="Parish Leader Admin",
                assigned_parish=parish,
                password_hash=DEFAULT_PARISH_LEADER_INTERNAL_PW_HASH,
            )

    _PROVISIONED_USERS_MEMO["MASTER"] = {
        "account_id": master_row["account_id"],
        "username": master_row["username"],
        "full_name": master_row["full_name"],
        "email": master_row.get("email", ""),
        "role": "Master Admin",
        "assigned_parish": "ALL_NINE_PARISHES",
        "authenticated_at": now_iso,
        "session_token": "hub_synced_master_admin",
    }
    if is_master:
        return dict(_PROVISIONED_USERS_MEMO["MASTER"])

    norm_p = normalize_official_nine_parish(parish_name)
    p_row = auth_svc.db.fetch_one(
        "SELECT * FROM baptismal_accounts WHERE role = 'Parish Leader Admin' AND assigned_parish = %s AND is_active = 1 LIMIT 1",
        (norm_p,),
    )
    res_p = {
        "account_id": p_row["account_id"],
        "username": p_row["username"],
        "full_name": p_row["full_name"],
        "email": p_row.get("email", ""),
        "role": "Parish Leader Admin",
        "assigned_parish": norm_p,
        "authenticated_at": now_iso,
        "session_token": f"hub_synced_{p_row['username']}",
    }
    _PROVISIONED_USERS_MEMO[cache_key] = res_p
    _PROVISIONED_USERS_MEMO[f"PARISH::{norm_p.upper()}"] = res_p
    return dict(res_p)


def _safe_bap_slug(raw_val: Any, fallback: str = "CERT") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(raw_val or "").strip()).strip("._-")
    return cleaned[:64] if cleaned else fallback


def _render_printable_certificate_or_image_modal(
    pdf_bytes: bytes = b"",
    image_bytes: bytes = b"",
    title: str = "CTG Baptismal Print",
    button_only: bool = False,
    orientation: str = "portrait",
) -> None:
    """Renders a 1-click A4 browser Print button (Portrait or Landscape) that prints cleanly in Chrome/Safari/Edge."""
    safe_t = escape_html_text(title)
    is_land = str(orientation or "").strip().lower() == "landscape"
    page_sz_css = "A4 landscape" if is_land else "A4 portrait"
    pw_mm, ph_mm = ("297mm", "210mm") if is_land else ("210mm", "297mm")
    if image_bytes:
        b64_img = base64.b64encode(image_bytes).decode("ascii")
        print_html_doc = (
            "<!DOCTYPE html><html><head><title>"
            + safe_t
            + "</title><style>"
            f"@page{{size:{page_sz_css};margin:0;}}"
            "html,body{margin:0;padding:0;background:#fff;}"
            f"img{{width:{pw_mm};max-width:100%;height:auto;display:block;margin:0 auto;}}"
            f"@media print{{html,body{{width:{pw_mm};height:{ph_mm};overflow:hidden;}}img{{width:{pw_mm};height:{ph_mm};object-fit:contain;}}}}"
            "</style></head><body>"
            "<img src='data:image/jpeg;base64,"
            + b64_img
            + "' onload='setTimeout(function(){window.focus();window.print();},250);'/>"
            "</body></html>"
        )
        b64_doc = base64.b64encode(print_html_doc.encode("utf-8")).decode("ascii")
        btn_label = f"🖨️ Print Baptismal Certificate Now — A4 ({safe_t})" if pdf_bytes or button_only else f"🖨️ Print Scanned Book Page Now ({safe_t})"
        components.html(
            f"""
            <div style="margin:4px 0 8px 0;">
                <button onclick="const w=window.open('','_blank');if(w){{w.document.open();w.document.write(atob('{b64_doc}'));w.document.close();}}else{{alert('Please allow pop-ups in your browser to print the certificate.');}}"
                        style="width:100%;background:#1D4ED8;color:#FFFFFF;border:1px solid #3B82F6;padding:10px 18px;border-radius:8px;font-size:14px;font-weight:700;cursor:pointer;">
                    {btn_label}
                </button>
            </div>
            """,
            height=58,
        )
        if pdf_bytes and not button_only:
            b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
            components.html(
                f'<iframe src="data:application/pdf;base64,{b64_pdf}" width="100%" height="560" style="border:1px solid #334155;border-radius:8px;"></iframe>',
                height=575,
            )
    elif pdf_bytes:
        b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
        components.html(
            f"""
            <div style="margin-bottom:8px;">
                <button onclick="const w=window.open('','_blank');if(w){{w.document.write('<iframe src=\'data:application/pdf;base64,{b64_pdf}\' style=\'width:100%;height:100vh;border:none;\'></iframe>');setTimeout(()=>w.print(),700);}}"
                        style="width:100%;background:#1D4ED8;color:#FFFFFF;border:1px solid #3B82F6;padding:10px 18px;border-radius:8px;font-size:14px;font-weight:700;cursor:pointer;">
                    🖨️ Print Official Certificate Now ({safe_t})
                </button>
            </div>
            <iframe src="data:application/pdf;base64,{b64_pdf}" width="100%" height="580" style="border:1px solid #334155;border-radius:8px;"></iframe>
            """,
            height=645,
        )


def _render_drive_file_embed_fallback(drive_file_id: str, filename: str, book_folder: str) -> None:
    """Renders a live Google Drive image preview iframe + direct open link (Master Admin Exclusive)."""
    if not drive_file_id:
        return
    if st.session_state.get("user_role") != "Master Admin" or st.session_state.get("login_role", "Master Admin") != "Master Admin":
        st.info("🔒 Ang direktang Google Drive preview ay para lamang sa Master Admin. Mangyaring mag-request ng certified printable copy sa Master Admin.")
        return
    preview_url = f"https://drive.google.com/file/d/{drive_file_id}/preview"
    view_url = f"https://drive.google.com/file/d/{drive_file_id}/view"
    st.markdown(
        f"🖼️ **{escape_html_text(book_folder)} / `{escape_html_text(filename)}`** — "
        f"[🔗 Buksan at I-print sa Google Drive]({view_url})"
    )
    components.html(
        f'<iframe src="{preview_url}" width="100%" height="520" style="border:1.5px solid #3B82F6;border-radius:10px;background:#0F2C59;" allow="autoplay"></iframe>',
        height=535,
    )


def _find_candidate_drive_images_for_record(record: Dict[str, Any], drive_mgr: GoogleDriveManager) -> List[Dict[str, Any]]:
    """Searches pre-verified mappings, BOOK 9 Epson scans, and the record's Book folder in Google Drive
    for scanned images matching the child's name, record ID, or page number."""
    rec_id = str(record.get("Record ID") or "").strip().upper()
    book_num = str(record.get("Book Number") or "1").strip()
    page_num = str(record.get("Page Number") or "").strip()
    child_name = str(record.get("Name of the Child") or "").strip().lower()
    name_tokens = [t for t in re.split(r"[^a-z0-9]+", child_name) if len(t) >= 3]

    candidates: List[Dict[str, Any]] = []
    seen_ids = set()

    if rec_id in VERIFIED_RECORD_DRIVE_IMAGE_MAP:
        vm = VERIFIED_RECORD_DRIVE_IMAGE_MAP[rec_id]
        drv_id = vm["drive_id"]
        seen_ids.add(drv_id)
        candidates.append({
            "id": drv_id,
            "name": vm["filename"],
            "raw_name": vm["filename"],
            "book_folder": vm["book_folder"],
            "fn_page_hint": vm["page_number"],
            "match_score": 25,
            "page_mismatch": bool(page_num and vm["page_number"] and page_num != vm["page_number"]),
        })

    for b9_fn, b9_meta in BOOK9_EPSON_SCAN_MAP.items():
        b9_rec_id = b9_meta.get("record_id", "")
        b9_pg = b9_meta.get("page_number", "")
        b9_child = b9_meta.get("child_name", "").lower()
        b9_score = 0
        if rec_id and rec_id == b9_rec_id:
            b9_score += 20
        if page_num and page_num == b9_pg:
            b9_score += 15
        if name_tokens and all(tok in b9_child for tok in name_tokens):
            b9_score += 12
        if b9_score >= 12:
            drv_id = b9_meta["drive_id"]
            if drv_id not in seen_ids:
                seen_ids.add(drv_id)
                candidates.append({
                    "id": drv_id,
                    "name": f"{b9_fn} — {b9_meta['child_name']}",
                    "raw_name": b9_fn,
                    "book_folder": "BOOK 9",
                    "fn_page_hint": b9_pg,
                    "match_score": b9_score,
                    "page_mismatch": bool(page_num and b9_pg and page_num != b9_pg),
                })

    book_folders = drive_mgr.discover_book_folders_in_drive()
    primary_bk = f"BOOK {book_num}" if f"BOOK {book_num}" in book_folders else "BOOK 1"
    fid = book_folders.get(primary_bk, "")

    files_to_check: List[Any] = []
    cache_k = f"_drv_book_files_{primary_bk}"
    if cache_k in st.session_state and st.session_state[cache_k]:
        files_to_check.extend([(primary_bk, f) for f in st.session_state[cache_k]])
    elif fid:
        rec_search_cache_k = f"_drv_rec_search_{rec_id}"
        if rec_search_cache_k in st.session_state:
            files_to_check.extend([(primary_bk, f) for f in st.session_state.get(rec_search_cache_k, [])])

    for bk_other in sorted(book_folders.keys()):
        if bk_other != primary_bk and st.session_state.get(f"_drv_book_files_{bk_other}"):
            files_to_check.extend([(bk_other, f) for f in st.session_state[f"_drv_book_files_{bk_other}"]])

    for bk_name, f_it in files_to_check:
        f_id = str(f_it.get("id") or "")
        if not f_id or f_id in seen_ids:
            continue
        fn = str(f_it.get("name") or "")
        fn_low = fn.lower()
        fn_page = extract_page_hint_from_filename(fn)
        b9_info = BOOK9_EPSON_SCAN_MAP.get(fn)
        b9_child_low = b9_info["child_name"].lower() if b9_info else ""
        score = 0
        if name_tokens and (all(tok in fn_low for tok in name_tokens) or (b9_child_low and all(tok in b9_child_low for tok in name_tokens))):
            score += 10
        elif name_tokens and (any(tok in fn_low for tok in name_tokens) or (b9_child_low and any(tok in b9_child_low for tok in name_tokens))):
            score += 4
        if page_num and fn_page:
            if fn_page == page_num:
                score += 8
            elif page_num.isdigit() and fn_page.isdigit() and abs(int(page_num) - int(fn_page)) <= 2:
                score += 5
        if score >= 4:
            seen_ids.add(f_id)
            disp_name = f"{fn} — {b9_info['child_name']}" if b9_info else fn
            candidates.append({
                **f_it,
                "name": disp_name,
                "raw_name": fn,
                "book_folder": bk_name,
                "fn_page_hint": fn_page,
                "match_score": score,
                "page_mismatch": bool(page_num and fn_page and page_num != fn_page),
            })

    candidates.sort(key=lambda x: x["match_score"], reverse=True)
    return candidates


def _render_parish_leader_admin_dashboard(
    account_id: str,
    current_user: Dict[str, Any],
    svc: Dict[str, Any],
) -> None:
    """Renders the strictly isolated Parish Leader Admin Dashboard for 1 of the 9 Official Parishes (Hong Kong Excluded).
    No extra login required for Parish Leaders — opens directly to their 3 allowed tabs:
    1. Direct New Baptism Registration (ipasa sa Master Admin para i-confirm at i-encode sa Google Drive).
    2. Historical Record & Certified Certificate Requests (humingi ng dating copy sa Master Admin).
    3. Approved Copies Mula kay Master Admin (Print / Download released certificates).
    """
    authz_svc: AuthorizationService = svc["authz"]
    hist_svc: HistoricalRecordsService = svc["hist"]
    reg_svc: RegistrationService = svc["reg"]
    cert_svc: CertificateService = svc["certs"]
    temp_svc: TemporaryAccessService = svc["temp_acc"]

    assigned_parish = authz_svc.get_authenticated_parish(account_id)

    st.markdown(
        f"<div class='ctg-bap-banner'>"
        f"<h2>⛪ {escape_html_text(assigned_parish)} — Parish Leader Admin Baptismal Dashboard</h2>"
        f"<p>1. Magpasa ng Bagong Nabinyagan sa Master Admin • 2. Mag-Request ng Dating Copy / Certified Certificate sa Master Admin • 3. I-print ang Approved Copy</p>"
        f"</div>",
        unsafe_allow_html=True,
    )

    p_stats = reg_svc.get_parish_dashboard_statistics(account_id)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("My Submitted New Baptisms", p_stats["my_new_registrations"])
    k2.metric("Pending Master Admin Confirm", p_stats["pending_verification"])
    k3.metric("Confirmed & Encoded sa Drive", p_stats["approved_registrations"])
    k4.metric("Pending Copy Requests", p_stats["pending_certificate_requests"])
    k5.metric("Approved Copies (Ready to Print)", p_stats["approved_certificates"])

    _p_side_sel = str(st.session_state.get("bap_contextual_nav") or "Dashboard").strip()
    _p_tab_map = {
        "Dashboard": 0,
        "New Baptism Registration": 0,
        "Certificate Requests": 1,
        "Released Certificates": 2,
    }
    _p_t_idx = _p_tab_map.get(_p_side_sel, 0)
    if st.session_state.get("_bap_force_tab_jump"):
        st.session_state["_bap_force_tab_jump"] = False
        components.html(
            f"""
            <script>
            setTimeout(function() {{
                const tabs = window.parent.document.querySelectorAll('button[data-baseweb="tab"]');
                if (tabs && tabs.length > {_p_t_idx}) {{
                    tabs[{_p_t_idx}].click();
                }}
            }}, 120);
            </script>
            """,
            height=0,
        )

    ptab_new_bap, ptab_req_copy, ptab_approved_print = st.tabs([
        "✍️ 1. Direct New Baptism Registration (Ipasa sa Master Admin)",
        "📨 2. Historical Record & Certified Certificate Requests (Humingi ng Dating Copy sa Master Admin)",
        "🖨️ 3. Approved Copies Mula kay Master Admin (Print / Download)",
    ])

    with ptab_new_bap:
        st.subheader(f"✍️ Direct New Baptism Registration — {assigned_parish}")
        st.info(
            f"📌 **Para sa {assigned_parish} Leader Admin (Submission Only):** Punan ang bagong nabinyagan at i-upload ang Baptismal Image/File. "
            "Ipapasa ito sa **Master Admin Approval Queue** — tanging ang **Master Admin** ang mag-a-approve, magpapasok ng larawan (`BOOK 9`), at mag-e-encode sa opisyal na **2026 / 2027 Master Registry**."
        )
        avail_tpl_map_p = cert_svc.get_available_templates()
        tpl_keys_p = list(avail_tpl_map_p.keys())
        sel_p_new_tpl = "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT"
        sel_p_new_orient = "portrait"
        pt_c1, pt_c2 = st.columns([2.2, 1.2])
        with pt_c1:
            st.caption("📜 **Official Baptismal Certificate Template:** Official Sacramental Baptismal Registry as of 2027 (A4 Portrait)")
        with pt_c2:
            blank_new_pdf_p = render_blank_baptismal_template_pdf()
            st.download_button(
                "📥 Download Official New Template (PDF)",
                data=blank_new_pdf_p,
                file_name="CTG_Official_Baptismal_Template_2027.pdf",
                mime="application/pdf",
                use_container_width=True,
                key="dl_p_blank_new_bap_tpl_pdf",
            )

        if st.session_state.get("_p_clear_form_notice"):
            st.success(st.session_state.pop("_p_clear_form_notice"))
        _p_up_rev = int(st.session_state.get("_p_reg_up_rev", 0) or 0)
        _render_ai_new_baptism_auto_encoder("p_reg", default_parish=assigned_parish)
        if st.button("🧹 Clear Form / Bagong I-e-encode (Burahin Lahat ng Naka-type)", use_container_width=True, key="btn_p_clear_bap_form_top"):
            _queue_clear_baptism_encoding_form("p_reg")
        with st.form("parish_new_baptism_form"):
            payload = _render_pdf_order_baptism_encoding_fields("p_reg", locked_parish=assigned_parish)
            up_imgs = st.file_uploader(
                "📸 I-upload ang Baptismal Image(s) o File(s) (Ipapasa sa Master Admin para I-review at I-approve — JPG, PNG, WEBP, PDF):",
                type=["jpg", "jpeg", "png", "webp", "pdf"],
                accept_multiple_files=True,
                key=f"p_reg_up_imgs_{_p_up_rev}",
            )
            if up_imgs:
                st.caption("✨ *Auto-Image Fixer Aktibo: Awtomatikong inaayos ang rotation, linaw, at sukat bago ipasa sa Master Admin.*")
            _pfs1, _pfs2 = st.columns(2)
            with _pfs1:
                _p_form_sig_up = st.file_uploader(
                    "✍️ Signature Image para sa Template (Optional — PNG/JPG):",
                    type=["png", "jpg", "jpeg"],
                    key=f"p_form_sig_img_up_{_p_up_rev}",
                )
            with _pfs2:
                _p_form_sig_txt = st.text_input(
                    "✍️ O I-type ang Signature Name (Calligraphic):",
                    value="",
                    placeholder="Hal. Msgr. Bella B. Benabice",
                    key="p_form_sig_txt_in",
                )
            _p_auto_attach_tpl = st.checkbox(
                "📜 Auto-Generate at Isama ang Populated Official 2027 Baptismal Certificate Template (.pdf) sa Submission (Minsanan)",
                value=True,
                key="p_auto_attach_tpl_chk",
            )
            f_btn_c1, f_btn_c2 = st.columns([1.6, 1.2])
            with f_btn_c1:
                sub_new_bap_btn = st.form_submit_button("📤 Ipasa ang Bagong Nabinyagan + Template sa Master Admin (Minsanan)", type="primary", use_container_width=True)
            with f_btn_c2:
                prev_new_bap_btn = st.form_submit_button("👁️ I-preview Muna sa Napiling Baptismal Certificate Template", use_container_width=True)

            if prev_new_bap_btn:
                payload = _autofill_baptism_payload_from_uploaded_files(payload, up_imgs, locked_parish=assigned_parish)
                st.session_state["_p_new_bap_live_preview_payload"] = dict(payload)
            if sub_new_bap_btn:
                with st.spinner("Inihahanda ang Baptismal Certificate Template at ipinapasa sa Master Admin..."):
                    payload = _autofill_baptism_payload_from_uploaded_files(payload, up_imgs, locked_parish=assigned_parish)
                    img_list = []
                    for uf in (up_imgs or []):
                        _eb, _en, _em, _ = enhance_uploaded_image_for_drive(
                            uf.getvalue(), uf.name, uf.type or "image/jpeg", document_mode=True
                        )
                        img_list.append({"bytes": _eb, "filename": _en, "mime_type": _em})
                    if _p_auto_attach_tpl and str(payload.get("Name of the Child") or "").strip():
                        try:
                            _p_sig_b_sub = _p_form_sig_up.getvalue() if _p_form_sig_up is not None else b""
                            _p_sig_t_sub = str(_p_form_sig_txt or payload.get("Officiating Priest") or payload.get("Cura Parocco") or "").strip()
                            _child_slug_p = _safe_bap_slug(payload.get("Name of the Child"), "New_Baptism")
                            _auto_tpl_pdf_p = render_baptismal_certificate_pdf(
                                record=payload,
                                certificate_id=f"SUBMITTED-{_child_slug_p}",
                                issuance_date=datetime.now().strftime("%Y-%m-%d"),
                                orientation=sel_p_new_orient,
                                template_key=sel_p_new_tpl,
                                signature_image_bytes=_p_sig_b_sub,
                                signature_text=_p_sig_t_sub,
                            )
                            if isinstance(_auto_tpl_pdf_p, (bytes, bytearray)) and len(_auto_tpl_pdf_p) > 0:
                                img_list.append({
                                    "bytes": bytes(_auto_tpl_pdf_p),
                                    "filename": f"Official_2027_Baptismal_Template_{_child_slug_p}.pdf",
                                    "mime_type": "application/pdf",
                                })
                        except Exception:
                            pass
                    try:
                        res = reg_svc.register_new_baptism(
                            account_id,
                            payload,
                            uploaded_images=img_list,
                            sync_to_drive_excel=False,
                            upload_images_immediately_to_drive=False,
                        )
                        st.session_state["_p_new_bap_live_preview_payload"] = {**payload, "Record ID": res["record_id"]}
                        st.session_state["_p_last_submit_notice"] = (
                            f"✅ Naipasa na sa **Master Admin Approval Queue** ang iyong Baptismal record, image(s), at populated Official 2027 Template! "
                            f"Record ID: `{res['record_id']}` • Parish: `{res['parish']}` • "
                            f"Status: **Pending Master Admin Approval** "
                            f"*(Kapag na-approve ng Master Admin, saka papasok ang larawan sa BOOK 9 at mae-encode ang record sa opisyal na 2026/2027 Master Registry).* "
                        )
                        st.rerun()
                    except Exception as ex:
                        st.error(redact_sensitive_text(ex))
        if st.session_state.get("_p_last_submit_notice"):
            st.success(st.session_state.pop("_p_last_submit_notice"))

        if isinstance(st.session_state.get("_p_new_bap_live_preview_payload"), dict) and st.session_state.get("_p_new_bap_live_preview_payload"):
            try:
                prev_rec_p = dict(st.session_state.get("_p_new_bap_live_preview_payload") or {})
                prev_rid_p = str(prev_rec_p.get("Record ID") or "NEW-BAPTISM-PREVIEW")
                safe_p_rid = _safe_bap_slug(prev_rid_p, "NEW_BAPTISM_PREVIEW")
                today_str_p = datetime.now().strftime("%Y-%m-%d")
                with st.expander(f"📜 Live Baptismal Certificate Preview sa Napiling Template ({prev_rec_p.get('Name of the Child') or prev_rid_p})", expanded=True):
                    _psig_c1, _psig_c2 = st.columns(2)
                    with _psig_c1:
                        _p_sig_up = st.file_uploader("✍️ Mag-upload ng Signature Image (PNG/JPG — Auto-ilagay sa A4 Certificate):", type=["png", "jpg", "jpeg"], key=f"p_bap_sig_img_up_{_p_up_rev}")
                    with _psig_c2:
                        _p_sig_txt = st.text_input("✍️ O I-type ang Signature Name (Calligraphic):", value=str(prev_rec_p.get("Cura Parocco") or "T. T. Abaquita"), key="p_bap_sig_txt_in")
                    _p_sig_bytes = _p_sig_up.getvalue() if _p_sig_up is not None else b""
                    st.markdown(
                        render_baptismal_certificate_html_preview(
                            record=prev_rec_p,
                            certificate_id=f"PREVIEW-{safe_p_rid}",
                            issuance_date=today_str_p,
                            template_key=sel_p_new_tpl,
                            orientation=sel_p_new_orient,
                            signature_image_bytes=_p_sig_bytes,
                            signature_text=_p_sig_txt,
                        ),
                        unsafe_allow_html=True,
                    )
                    pv_pdf_b = render_baptismal_certificate_pdf(
                        record=prev_rec_p,
                        certificate_id=f"PREVIEW-{safe_p_rid}",
                        issuance_date=today_str_p,
                        orientation=sel_p_new_orient,
                        template_key=sel_p_new_tpl,
                        signature_image_bytes=_p_sig_bytes,
                        signature_text=_p_sig_txt,
                    )
                    pv_img_b = render_baptismal_certificate_image_bytes(
                        record=prev_rec_p,
                        certificate_id=f"PREVIEW-{safe_p_rid}",
                        issuance_date=today_str_p,
                        orientation=sel_p_new_orient,
                        template_key=sel_p_new_tpl,
                        signature_image_bytes=_p_sig_bytes,
                        signature_text=_p_sig_txt,
                    )
                    if isinstance(pv_img_b, (bytes, bytearray)) and len(pv_img_b) > 0:
                        _render_printable_certificate_or_image_modal(
                            pdf_bytes=bytes(pv_pdf_b) if isinstance(pv_pdf_b, (bytes, bytearray)) else b"",
                            image_bytes=bytes(pv_img_b),
                            title=str(prev_rec_p.get("Name of the Child") or safe_p_rid),
                            button_only=True,
                        )
                    p_act1, p_act2 = st.columns(2)
                    with p_act1:
                        if isinstance(pv_pdf_b, (bytes, bytearray)) and len(pv_pdf_b) > 0:
                            st.download_button(
                                "⬇️ Download Populated Certificate (PDF)",
                                data=bytes(pv_pdf_b),
                                file_name=f"Baptismal_Certificate_{safe_p_rid}.pdf",
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True,
                                key=f"dl_p_prev_new_bap_pdf_{safe_p_rid}",
                            )
                    with p_act2:
                        if st.button(
                            "🧹 Clear & Mag-encode ng Susunod na Nabinyagan",
                            use_container_width=True,
                            key=f"btn_p_prev_clear_next_{safe_p_rid}",
                        ):
                            _queue_clear_baptism_encoding_form("p_reg")
            except Exception as _p_prev_ex:
                st.error(f"⚠️ Certificate preview error: {redact_sensitive_text(_p_prev_ex)}")

        st.divider()
        st.markdown(f"#### 📂 Mga Naipasa Kong Bagong Nabinyagan sa Master Admin ({assigned_parish})")
        st.caption("ℹ️ Ang mga rekord na **Pending Verification / Awaiting Confirmation** ay hindi pa kasama sa opisyal na Master Baptismal Records hangga't hindi pa naa-approve at nae-encode sa Google Drive ng Master Admin.")
        subs = reg_svc.list_submissions_for_actor(account_id)
        if not subs:
            st.info("Wala pang naipapasang new baptism submission mula sa iyong parokya.")
        else:
            st.dataframe(subs, use_container_width=True, hide_index=True)
            with st.expander("🎨 Pumili ng Template at Tingnan ang Baptismal Certificate ng Na-encode na Bagong Nabinyagan", expanded=True):
                sub_opts_p = [f"{s['record_id']} — {s.get('child_name', '')} ({s.get('date_of_baptism', '')})" for s in subs]
                picked_sub_lbl_p = st.selectbox("Piliin ang Na-encode na Bagong Nabinyagan:", sub_opts_p, key="p_sub_cert_preview_sel")
                picked_sub_id_p = picked_sub_lbl_p.split(" — ")[0].strip()
                picked_sub_row_p = next((s for s in subs if s["record_id"] == picked_sub_id_p), subs[0])
                picked_payload_p = json.loads(picked_sub_row_p["payload_json"])
                picked_payload_p["Record ID"] = picked_sub_id_p
                st.markdown(
                    render_baptismal_certificate_html_preview(
                        record=picked_payload_p,
                        certificate_id=f"CERT-{picked_sub_id_p}",
                        issuance_date=datetime.now().strftime("%Y-%m-%d"),
                        template_key=sel_p_new_tpl,
                        orientation=sel_p_new_orient,
                    ),
                    unsafe_allow_html=True,
                )
                sp_pdf = render_baptismal_certificate_pdf(
                    record=picked_payload_p,
                    certificate_id=f"CERT-{picked_sub_id_p}",
                    issuance_date=datetime.now().strftime("%Y-%m-%d"),
                    orientation=sel_p_new_orient,
                    template_key=sel_p_new_tpl,
                )
                st.download_button(
                    f"⬇️ Download Certificate PDF ({picked_sub_id_p})",
                    data=sp_pdf,
                    file_name=f"Certificate_{picked_sub_id_p}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"dl_sub_p_pdf_{picked_sub_id_p}",
                )
            editable_subs = [s for s in subs if s.get("verification_status") in EDITABLE_REGISTRATION_STATUSES]
            if editable_subs:
                with st.expander("✏️ I-edit ang Submission Habang Pending Verification Pa sa Master Admin"):
                    sel_edit_id = st.selectbox("Piliin ang Pending Record ID:", [s["record_id"] for s in editable_subs])
                    target_sub = next(s for s in editable_subs if s["record_id"] == sel_edit_id)
                    cur_payload = json.loads(target_sub["payload_json"])
                    with st.form("edit_pending_submission_form"):
                        upd_payload: Dict[str, str] = {}
                        cols_e = st.columns(3)
                        for idx, col_name in enumerate(HISTORICAL_27_COLUMNS):
                            with cols_e[idx % 3]:
                                if col_name == "Parish":
                                    st.text_input("Parish (Locked):", value=assigned_parish, disabled=True)
                                    upd_payload["Parish"] = assigned_parish
                                elif col_name == "Year of Baptism":
                                    cur_y = cur_payload.get("Year of Baptism", SUPPORTED_NEW_YEARS[0])
                                    y_idx = SUPPORTED_NEW_YEARS.index(cur_y) if cur_y in SUPPORTED_NEW_YEARS else 0
                                    upd_payload[col_name] = st.selectbox(col_name, SUPPORTED_NEW_YEARS, index=y_idx)
                                else:
                                    upd_payload[col_name] = st.text_input(
                                        col_name, value=str(cur_payload.get(col_name, "")), key=f"ed_f_{col_name}"
                                    )
                        if st.form_submit_button("💾 I-save ang Pagbabago sa Pending Submission", type="primary"):
                            try:
                                reg_svc.update_own_submission(account_id, sel_edit_id, upd_payload)
                                st.success(f"Updated pending submission `{sel_edit_id}`.")
                                st.rerun()
                            except Exception as ex:
                                st.error(redact_sensitive_text(ex))

    with ptab_req_copy:
        st.subheader(f"📨 Historical Record & Certified Certificate Requests — Humingi ng Dating Copy sa Master Admin ({assigned_parish})")
        st.info(
            "📌 Gamitin ang form sa ibaba upang humingi o mag-request ng dating copy / official certified baptismal certificate mula sa Master Admin."
        )
        with st.form("unified_parish_leader_request_copy_form"):
            req_kind = st.radio(
                "Uri ng Hinihinging Copy Mula kay Master Admin:",
                [
                    "CERTIFIED_CERTIFICATE — Official Certified Baptismal Certificate Copy (Dating Copy para Ma-Print)",
                    "HISTORICAL_RECORD — Historical Baptismal Record Verification & Copy",
                ],
                horizontal=True,
            )
            c_h1, c_h2 = st.columns(2)
            with c_h1:
                child_nm = st.text_input("Name of Baptized Person (Required):")
                father_nm = st.text_input("Father's Name (if known):")
                mother_nm = st.text_input("Mother's Name (if known):")
                approx_bap = st.text_input("Approximate Baptism Date / Year:")
            with c_h2:
                approx_dob = st.text_input("Approximate Birth Date:")
                st.text_input("Requesting Parish Leader Admin (Locked):", value=assigned_parish, disabled=True)
                bk_hint = st.text_input("Book Number (if known):")
                pg_hint = st.text_input("Page Number / Record ID (if known):")
            reason_txt = st.text_area("Reason / Purpose for Requesting Copy from Master Admin (Required):")
            sup_doc = st.file_uploader("Supporting Document / ID (Optional — JPG, PNG, PDF):", type=["jpg", "jpeg", "png", "pdf"])
            if st.form_submit_button("📨 Ipadala ang Request ng Dating Copy / Certificate sa Master Admin", type="primary"):
                sup_fn = ""
                if sup_doc is not None:
                    ok_f, msg_f, safe_fn = validate_uploaded_file(sup_doc.read(), sup_doc.name)
                    if not ok_f:
                        st.error(msg_f)
                        st.stop()
                    sup_fn = safe_fn
                selected_req_type = "CERTIFIED_CERTIFICATE" if req_kind.startswith("CERTIFIED_CERTIFICATE") else "HISTORICAL_RECORD"
                try:
                    rid = temp_svc.submit_request(
                        requester_account_id=account_id,
                        requester_username=current_user["username"],
                        requested_person_name=child_nm,
                        purpose=reason_txt,
                        request_type=selected_req_type,
                        father_name=father_nm,
                        mother_name=mother_nm,
                        approx_baptism_date=approx_bap,
                        approx_birth_date=approx_dob,
                        parish=assigned_parish,
                        book_hint=bk_hint,
                        page_hint=pg_hint,
                        supporting_doc_filename=sup_fn,
                    )
                    st.success(f"✅ Naipadala na sa Master Admin ang iyong request! Request ID: `{rid}`")
                    st.rerun()
                except Exception as ex:
                    st.error(redact_sensitive_text(ex))

        st.divider()
        st.markdown(f"#### 📋 My Historical Record & Certified Certificate Requests ({assigned_parish})")
        my_reqs = temp_svc.list_requests(actor_account_id=account_id)
        if my_reqs:
            st.dataframe(my_reqs, use_container_width=True, hide_index=True)
        else:
            st.info("Wala pang naipadalang request sa Master Admin.")

    with ptab_approved_print:
        st.subheader(f"🖨️ Approved Copies & Certificates Mula kay Master Admin (Print / Download) — {assigned_parish}")
        st.caption("Dito lalabas ang lahat ng dating copy at official baptismal certificates na in-approve o ibinigay ng Master Admin sa iyong parokya.")
        rel_certs = cert_svc.list_certificates(actor_account_id=account_id)
        if not rel_certs:
            st.info("Wala pang opisyal na certificate o dating copy na na-release ng Master Admin sa iyong parokya.")
        else:
            st.dataframe(rel_certs, use_container_width=True, hide_index=True)
            sel_cid = st.selectbox(
                "Piliin ang Approved Certificate Copy para I-print o I-download:",
                [c["certificate_id"] for c in rel_certs],
                format_func=lambda cid: next(
                    (
                        f"{c['certificate_id']} — {c.get('child_name') or c.get('record_id')} | Released: {c.get('release_date') or c.get('issuance_date')} ({c.get('certified_issued_by') or 'Certified Issued by GAA'})"
                        for c in rel_certs
                        if c["certificate_id"] == cid
                    ),
                    cid,
                ),
                key="p_appr_sel_cid",
            )
            if sel_cid:
                try:
                    cert_row_ap = next((c for c in rel_certs if c["certificate_id"] == sel_cid), rel_certs[0])
                    raw_lo_ap = str(cert_row_ap.get("layout_orientation") or "landscape::TEMPLATE_2027_CERTIFICATION_LANDSCAPE")
                    if "::" in raw_lo_ap:
                        sel_ap_orient, sel_ap_tpl = raw_lo_ap.split("::", 1)
                    else:
                        sel_ap_orient, sel_ap_tpl = "landscape", "TEMPLATE_2027_CERTIFICATION_LANDSCAPE"
                    rec_ap = hist_svc.get_record_by_id(cert_row_ap["record_id"]) or {}
                    st.caption(
                        f"🆔 **Certificate ID:** `{sel_cid}` • "
                        f"🏅 **{cert_row_ap.get('certified_issued_by') or 'Certified Issued by GAA'}** • "
                        f"📅 **Date Requested:** `{cert_row_ap.get('request_date') or '—'}` • "
                        f"📅 **Date Released:** `{cert_row_ap.get('release_date') or cert_row_ap.get('issuance_date') or '—'}`"
                    )
                    if rec_ap:
                        st.markdown(
                            render_baptismal_certificate_html_preview(
                                record=rec_ap,
                                certificate_id=sel_cid,
                                issuance_date=str(cert_row_ap.get("issuance_date") or ""),
                                template_key=sel_ap_tpl,
                                orientation=sel_ap_orient,
                            ),
                            unsafe_allow_html=True,
                        )
                    pdf_bytes = cert_svc.download_released_certificate(
                        account_id,
                        sel_cid,
                        template_key_override=sel_ap_tpl,
                        orientation_override=sel_ap_orient,
                    )
                    img_bytes_ap = (
                        render_baptismal_certificate_image_bytes(
                            record=rec_ap,
                            certificate_id=sel_cid,
                            issuance_date=str(cert_row_ap.get("issuance_date") or ""),
                            orientation=sel_ap_orient,
                            template_key=sel_ap_tpl,
                        )
                        if rec_ap
                        else b""
                    )
                    _render_printable_certificate_or_image_modal(
                        pdf_bytes=pdf_bytes,
                        image_bytes=img_bytes_ap,
                        title=sel_cid,
                        button_only=True,
                        orientation=sel_ap_orient,
                    )
                    dl_ap1, dl_ap2 = st.columns(2)
                    with dl_ap1:
                        st.download_button(
                            f"⬇️ Download Official Certified Baptismal Certificate ({sel_cid}.pdf)",
                            data=pdf_bytes,
                            file_name=f"{sel_cid}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True,
                            key=f"dl_p_appr_pdf_{_safe_bap_slug(sel_cid)}",
                        )
                    with dl_ap2:
                        st.caption("🔒 Excel (.xlsx) certificate file ay para lamang sa Master Admin.")
                except Exception as ex:
                    st.error(redact_sensitive_text(ex))

        my_grants = temp_svc.list_active_grants(account_id=account_id)
        if my_grants:
            st.divider()
            st.markdown("#### 📄 Mga Historical Record Details na Ibinigay ng Master Admin sa Iyong Parokya")
            for g in my_grants:
                rec_id = g["record_id"]
                if authz_svc.has_temporary_record_permission(account_id, rec_id, "view_record"):
                    rec_data = hist_svc.get_record_by_id(rec_id, actor_account_id=account_id)
                    if rec_data:
                        st.success(f"Released Record `{rec_id}` — **{rec_data.get('Name of the Child', '')}** (Expires: {g['expires_at']})")
                        st.json(rec_data)




def _render_pdf_order_baptism_encoding_fields(prefix_key: str, locked_parish: Optional[str] = None) -> Dict[str, str]:
    """Renders Baptismal Encoding fields in the EXACT clean top-to-bottom order of the
    Official Sacramental Baptismal Registry as of 2027 PDF Template Example, while
    keeping all 27 HISTORICAL_27_COLUMNS synced for Google Drive Excel & PDF rendering."""
    st.markdown(
        "<div style='background:rgba(212,175,55,0.10);border-left:3px solid #D4AF37;padding:8px 12px;"
        "border-radius:6px;margin-bottom:10px;font-size:0.9rem;'>"
        "<b>📜 Official 2027 Baptismal Certificate Encoding Order</b> — "
        "Nakaayos katulad ng PDF Template Example para malinis, mabilis i-encode, at eksaktong fit sa certificate.</div>",
        unsafe_allow_html=True,
    )
    payload: Dict[str, str] = {c: "" for c in HISTORICAL_27_COLUMNS}

    # Row 1: Parish + Date of Baptism
    r1_c1, r1_c2 = st.columns(2)
    with r1_c1:
        if locked_parish:
            st.text_input("Parish (Locked Server-Side):", value=locked_parish, disabled=True)
            parish_val = locked_parish
        else:
            parish_val = st.selectbox("Parish (9 Official Parishes):", OFFICIAL_NINE_PARISHES, key=f"{prefix_key}_Parish")
        payload["Parish"] = parish_val
    with r1_c2:
        date_bap = st.text_input(
            "Date of Baptism",
            placeholder="Hal. August 14, 2027",
            key=f"{prefix_key}_Date of Baptism",
        )
        payload["Date of Baptism"] = date_bap

    # Row 2: Name of Child (Full-width, prominent just like PDF)
    name_child = st.text_input(
        "Name of Child",
        placeholder="Hal. Chloe Benabice Fernandez",
        key=f"{prefix_key}_Name of the Child",
    )
    payload["Name of the Child"] = name_child

    # Row 3: Date of Birth + Place of Birth
    r3_c1, r3_c2 = st.columns(2)
    with r3_c1:
        payload["Date of Birth"] = st.text_input(
            "Date of Birth",
            placeholder="Hal. April 6, 2022",
            key=f"{prefix_key}_Date of Birth",
        )
    with r3_c2:
        payload["Place of Birth"] = st.text_input(
            "Place of Birth",
            placeholder="Hal. Bacnotan District Hospital — Bacnotan, La Union",
            key=f"{prefix_key}_Place of Birth",
        )

    # Row 4: Filiation + Nationality (exact PDF side-by-side pair)
    r4_c1, r4_c2 = st.columns(2)
    with r4_c1:
        _fil_key = f"{prefix_key}_Filiation/Sex"
        _cur_fil = str(st.session_state.get(_fil_key) or "").strip()
        _fil_opts = ["", "Male", "Female"]
        if _cur_fil and _cur_fil not in _fil_opts:
            _fil_opts.append(_cur_fil)
        fil_val = st.selectbox(
            "Filiation (Sex)",
            _fil_opts,
            index=_fil_opts.index(_cur_fil) if _cur_fil in _fil_opts else 0,
            key=_fil_key,
        )
        payload["Filiation/Sex"] = fil_val
    with r4_c2:
        _nat_key = f"{prefix_key}_Nationality"
        if _nat_key not in st.session_state:
            st.session_state[_nat_key] = "Filipino"
        payload["Nationality"] = st.text_input(
            "Nationality",
            placeholder="Filipino",
            key=_nat_key,
        )

    # Row 5: Name of Father + Name of Mother
    r5_c1, r5_c2 = st.columns(2)
    with r5_c1:
        payload["Name of the Father"] = st.text_input(
            "Name of Father",
            placeholder="Hal. Carmelo P. Fernandez",
            key=f"{prefix_key}_Name of the Father",
        )
    with r5_c2:
        payload["Name of the Mother"] = st.text_input(
            "Name of Mother",
            placeholder="Hal. Annajoy P. Benabice",
            key=f"{prefix_key}_Name of the Mother",
        )

    # Row 6: Residence (Parents' Residence — full-width)
    res_parents = st.text_input(
        "Residence (Parents' Address)",
        placeholder="Hal. Poblacion, San Gabriel, La Union",
        key=f"{prefix_key}_Residence",
    )
    payload["Address"] = res_parents
    payload["Father's Residence"] = res_parents
    payload["Mother's Residence"] = res_parents
    payload["Residence"] = res_parents

    # Row 7: Paternal Grandparents + Maternal Grandparents
    r7_c1, r7_c2 = st.columns(2)
    with r7_c1:
        payload["Paternal Grandparents"] = st.text_input(
            "Paternal Grandparents",
            placeholder="Pangalan ng Lolo at Lola sa Tatay",
            key=f"{prefix_key}_Paternal Grandparents",
        )
    with r7_c2:
        payload["Maternal Grandparents"] = st.text_input(
            "Maternal Grandparents",
            placeholder="Hal. Josephine P. Benabice & Rolando Benabice",
            key=f"{prefix_key}_Maternal Grandparents",
        )

    # Row 8: Sponsors (Multi-line text area matching the 3-line PDF Sponsors section)
    payload["Sponsors"] = st.text_area(
        "Sponsors (Ninong / Ninang)",
        height=88,
        placeholder="Hal. Alejandre Benabice, Salvester Visaya, Aser Soriano, Fernando Sacdalan...",
        key=f"{prefix_key}_Sponsors",
    )

    # Row 9: Civil Status + Residence (Sponsors)
    r9_c1, r9_c2 = st.columns(2)
    with r9_c1:
        payload["Civil Status"] = st.text_input(
            "Civil Status (Sponsors)",
            placeholder="Hal. Single & Married",
            key=f"{prefix_key}_Civil Status",
        )
    with r9_c2:
        sp_res_val = st.text_input(
            "Residence (Sponsors)",
            placeholder="Hal. Lipay Norte, San Gabriel; Poblacion, San Gabriel, La Union",
            key=f"{prefix_key}_Residences",
        )
        payload["Residences"] = sp_res_val
        payload["Sponsors Residence"] = sp_res_val

    # Row 10: Officiating Priest + Book No. + Page No.
    r10_c1, r10_c2, r10_c3 = st.columns([2.0, 1.0, 1.0])
    with r10_c1:
        priest_val = st.text_input(
            "Officiating Priest",
            placeholder="Hal. Msgr. Bella B. Benabice",
            key=f"{prefix_key}_Officiating Priest",
        )
        payload["Officiating Priest"] = priest_val
    with r10_c2:
        payload["Book Number"] = st.text_input(
            "Book No.",
            placeholder="Hal. 9",
            key=f"{prefix_key}_Book Number",
        )
    with r10_c3:
        payload["Page Number"] = st.text_input(
            "Page No.",
            placeholder="Hal. 101",
            key=f"{prefix_key}_Page Number",
        )

    # Optional Archival / Excel extra fields (kept neat inside expander)
    with st.expander("📂 Optional Extra Archive Fields (Province, Place of Baptism, Year, Cura Parocco)", expanded=False):
        ex1, ex2, ex3 = st.columns(3)
        with ex1:
            payload["Province"] = st.text_input("Province", key=f"{prefix_key}_Province")
            payload["Vecindad"] = st.text_input("Vecindad", key=f"{prefix_key}_Vecindad")
        with ex2:
            payload["Place of Baptism"] = st.text_input("Place of Baptism", value=parish_val, key=f"{prefix_key}_Place of Baptism")
            payload["Cura Parocco"] = st.text_input("Cura Parocco", placeholder="Auto-copy mula sa Officiating Priest kung blank", key=f"{prefix_key}_Cura Parocco")
        with ex3:
            _yr_default_idx = SUPPORTED_NEW_YEARS.index("2027") if "2027" in SUPPORTED_NEW_YEARS else 0
            payload["Year of Baptism"] = st.selectbox("Year of Baptism", SUPPORTED_NEW_YEARS, index=_yr_default_idx, key=f"{prefix_key}_Year of Baptism")
            payload["Day of Baptism"] = st.text_input("Day of Baptism (Optional)", key=f"{prefix_key}_Day of Baptism")
            payload["Month of Baptism"] = st.text_input("Month of Baptism (Optional)", key=f"{prefix_key}_Month of Baptism")

    # Auto-derive Day/Month/Year from Date of Baptism & Cura Parocco from Officiating Priest if blank
    if not str(payload.get("Cura Parocco") or "").strip() and priest_val:
        payload["Cura Parocco"] = priest_val
    if date_bap and (not payload.get("Day of Baptism") or not payload.get("Month of Baptism")):
        _dm = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4})", str(date_bap))
        if _dm:
            if not payload.get("Month of Baptism"):
                payload["Month of Baptism"] = _dm.group(1)
            if not payload.get("Day of Baptism"):
                payload["Day of Baptism"] = _dm.group(2)
            if _dm.group(3) in SUPPORTED_NEW_YEARS:
                payload["Year of Baptism"] = _dm.group(3)

    return payload


_AI_BAP_COL_MAP = {
    "Name of Child": "Name of the Child",
    "Name of Father": "Name of the Father",
    "Name of Mother": "Name of the Mother",
    "Date of Baptism": "Date of Baptism",
    "Date of Birth": "Date of Birth",
    "Place of Birth": "Place of Birth",
    "Filiation": "Filiation/Sex",
    "Nationality": "Nationality",
    "Residence": "Residence",
    "Paternal Grandparents": "Paternal Grandparents",
    "Maternal Grandparents": "Maternal Grandparents",
    "Sponsors": "Sponsors",
    "Civil Status": "Civil Status",
    "Sponsors Residence": "Residences",
    "Officiating Priest": "Officiating Priest",
    "Book Number": "Book Number",
    "Page Number": "Page Number",
}


def _autofill_baptism_payload_from_uploaded_files(
    payload: Dict[str, str],
    uploaded_files: Any,
    locked_parish: Optional[str] = None,
) -> Dict[str, str]:
    """If required fields (Name of the Child / Date of Baptism) are blank when user uploads Baptismal images/PDFs,
    automatically reads the uploaded image(s)/PDF(s) via extract_baptism_fields_with_ai and populates blank fields."""
    merged = dict(payload or {})
    if not uploaded_files:
        return merged
    need_extract = (
        not str(merged.get("Name of the Child") or "").strip()
        or not str(merged.get("Date of Baptism") or "").strip()
    )
    if not need_extract:
        return merged

    for uf in uploaded_files:
        try:
            raw_b = uf.getvalue() if hasattr(uf, "getvalue") else uf.get("bytes", b"")
            fn = getattr(uf, "name", "") or uf.get("filename", "form.jpg")
            mt = getattr(uf, "type", "") or uf.get("mime_type", "image/jpeg")
            if not raw_b:
                continue
            if str(mt).lower() != "application/pdf" and not str(fn).lower().endswith(".pdf"):
                img_b, _, img_m, _ = enhance_uploaded_image_for_drive(raw_b, fn, mt or "image/jpeg", document_mode=True)
            else:
                img_b, img_m = raw_b, "application/pdf"
            res_ai = extract_baptism_fields_with_ai(raw_text="", image_bytes=img_b, image_mime=img_m)
            fields = res_ai.get("fields") or {}
            for src_k, val in fields.items():
                v_str = str(val or "").strip()
                if not v_str:
                    continue
                if src_k == "Parish":
                    if not locked_parish:
                        try:
                            merged["Parish"] = normalize_official_nine_parish(v_str)
                        except Exception:
                            pass
                    continue
                dst_col = _AI_BAP_COL_MAP.get(src_k, src_k)
                if dst_col in merged and not str(merged.get(dst_col) or "").strip():
                    merged[dst_col] = v_str
            if str(merged.get("Name of the Child") or "").strip() and str(merged.get("Date of Baptism") or "").strip():
                break
        except Exception:
            continue

    if not str(merged.get("Cura Parocco") or "").strip() and str(merged.get("Officiating Priest") or "").strip():
        merged["Cura Parocco"] = str(merged["Officiating Priest"]).strip()
    res_p = str(merged.get("Residence") or "").strip()
    if res_p:
        for addr_k in ("Address", "Father's Residence", "Mother's Residence"):
            if not str(merged.get(addr_k) or "").strip():
                merged[addr_k] = res_p
    sp_r = str(merged.get("Residences") or "").strip()
    if sp_r and not str(merged.get("Sponsors Residence") or "").strip():
        merged["Sponsors Residence"] = sp_r
    return merged


def _render_ai_new_baptism_auto_encoder(prefix_key: str, default_parish: str = "") -> None:
    """Renders the AI / Smart Auto-Encoder box above New Baptism forms to auto-fill all fields from text, photo, or PDF."""
    with st.expander("🤖 AI / Smart Auto-Encoder para sa Bagong Nabinyagan (Paste Text o Mag-upload ng Photo/Form)", expanded=False):
        st.caption(
            "I-paste ang detalye mula sa messenger/notes O mag-upload ng picture/PDF ng sulat-kamay o printed Baptismal Form. "
            "Awtomatikong ie-extract at ipapasok ng AI ang lahat ng fields sa form sa ibaba!"
        )
        ac1, ac2 = st.columns([1.4, 1.0])
        with ac1:
            raw_txt = st.text_area(
                "📝 I-paste ang detalye ng bagong nabinyagan:",
                height=115,
                placeholder="Name of Child: Juan Dela Cruz\nDate of Baptism: January 10, 2027\nDate of Birth: October 5, 2026\nPlace of Birth: Caba, La Union\nFiliation: Male\nName of Father: Pedro Dela Cruz\nName of Mother: Maria Santos\nResidence: Poblacion Norte, Caba, La Union\nSponsors: Jose Reyes, Ana Cruz\nOfficiating Priest: Msgr. Bella B. Benabice",
                key=f"{prefix_key}_ai_raw_txt",
            )
        with ac2:
            up_photo = st.file_uploader(
                "📷 O mag-upload ng photo/scan/PDF ng Baptism Form:",
                type=["jpg", "jpeg", "png", "webp", "pdf"],
                key=f"{prefix_key}_ai_photo_{int(st.session_state.get(f'_{prefix_key}_up_rev', 0) or 0)}",
            )
            try:
                from camera_prompts import get_prompt as _get_cam_prompt
                st.caption(f"💡 {_get_cam_prompt('doc_ready')}")
            except Exception:
                pass
        if st.button("✨ Auto-Fill Form gamit ang AI", type="primary", use_container_width=True, key=f"{prefix_key}_ai_run_btn"):
            if up_photo is not None:
                raw_up_b = up_photo.getvalue()
                up_mt = up_photo.type or "image/jpeg"
                if str(up_mt).lower() != "application/pdf" and not up_photo.name.lower().endswith(".pdf"):
                    img_b, _, img_m, _ = enhance_uploaded_image_for_drive(raw_up_b, up_photo.name, up_mt, document_mode=True)
                else:
                    img_b, img_m = raw_up_b, "application/pdf"
            else:
                img_b, img_m = None, "image/jpeg"
            with st.spinner("🤖 Binabasa at ine-encode ng AI ang detalye ng bagong nabinyagan..."):
                res_ai = extract_baptism_fields_with_ai(raw_text=raw_txt, image_bytes=img_b, image_mime=img_m)
            fields = res_ai.get("fields") or {}
            if not fields:
                err_hint = str(res_ai.get("error") or "").strip()
                st.warning(
                    "Walang na-detect na fields. Siguraduhing malinaw ang larawan o may label tulad ng `Name of Child:`."
                    + (f" ({err_hint})" if err_hint else "")
                )
            else:
                filled_count = 0
                for src_k, val in fields.items():
                    v_str = str(val or "").strip()
                    if not v_str:
                        continue
                    if src_k == "Parish" and not default_parish:
                        try:
                            st.session_state[f"{prefix_key}_Parish"] = normalize_official_nine_parish(v_str)
                            filled_count += 1
                        except Exception:
                            pass
                        continue
                    dst_col = _AI_BAP_COL_MAP.get(src_k, src_k)
                    st.session_state[f"{prefix_key}_{dst_col}"] = v_str
                    filled_count += 1
                st.success(f"✅ Na-auto-fill ang {filled_count} fields gamit ang **{res_ai.get('engine')}**! I-review sa ibaba at i-save.")
                st.rerun()



def _queue_clear_baptism_encoding_form(prefix_key: str) -> None:
    """Schedules a safe pre-widget reset of all Baptismal encoding fields, uploads, signatures, and live preview."""
    st.session_state["_bap_pending_clear_prefix"] = str(prefix_key or "").strip()
    st.rerun()


def _apply_pending_clear_baptism_encoding_form() -> None:
    """Applies any queued Clear Form action BEFORE widgets are instantiated (zero StreamlitAPIException)."""
    pending_pfx = str(st.session_state.pop("_bap_pending_clear_prefix", "") or "").strip()
    if not pending_pfx:
        return
    # Clear all text/select fields belonging to this encoding form prefix
    for k_st in list(st.session_state.keys()):
        if str(k_st).startswith(f"{pending_pfx}_"):
            st.session_state.pop(k_st, None)
    # Bump uploader revision so st.file_uploader widgets reset completely to empty
    rev_k = f"_{pending_pfx}_up_rev"
    st.session_state[rev_k] = int(st.session_state.get(rev_k, 0) or 0) + 1
    if pending_pfx == "p_reg":
        st.session_state.pop("_p_new_bap_live_preview_payload", None)
        st.session_state.pop("_p_last_submit_notice", None)
        for sk in ("p_form_sig_txt_in", "p_bap_sig_txt_in"):
            st.session_state.pop(sk, None)
        st.session_state["_p_clear_form_notice"] = "✅ Na-clear na ang lahat ng na-encode! Handa na para sa susunod na bagong nabinyagan."
    else:
        st.session_state.pop("_m_new_bap_preview_payload", None)
        for sk in ("m_form_sig_txt_in", "m_bap_sig_txt_in"):
            st.session_state.pop(sk, None)
        st.session_state["_m_clear_form_notice"] = "✅ Na-clear na ang lahat ng na-encode! Handa na para sa susunod na bagong nabinyagan."


def render_baptismal_portal(embedded_in_hub: bool = False) -> None:
    """Renders the complete Baptismal Records & Certification System."""
    _apply_pending_clear_baptism_encoding_form()
    if not st.session_state.get("_bap_fix30_preview_cleared"):
        st.session_state.pop("_m_new_bap_preview_payload", None)
        st.session_state.pop("_p_new_bap_live_preview_payload", None)
        st.session_state.pop("_active_printable_cert", None)
        st.session_state["_bap_fix30_preview_cleared"] = True
    st.markdown(
        f"""
        <style>
        .ctg-bap-banner {{
            background-color: #10213D;
            border: 1px solid #34445E;
            border-left: 4px solid #D4A640;
            border-radius: 10px;
            padding: 12px 16px;
            color: #F8FAFC;
            margin-bottom: 14px;
        }}
        .ctg-bap-banner h2 {{
            margin: 0;
            color: {THEME_WHITE};
            font-size: 1.15rem; font-weight: 800;
        }}
        .ctg-bap-banner p {{
            margin: 4px 0 0 0;
            color: #E2E8F0;
            font-size: 0.84rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    svc = _get_baptismal_services(_version=_BAP_SERVICES_VERSION)
    auth_svc: AuthService = svc["auth"]
    authz_svc: AuthorizationService = svc["authz"]
    audit_svc: AuditLogger = svc["audit"]
    hist_svc: HistoricalRecordsService = svc["hist"]
    img_arc_svc: ImageArchiveService = svc["img_arc"]
    img_match_svc: ImageMatchingService = svc["img_match"]
    reg_svc: RegistrationService = svc["reg"]
    cert_svc: CertificateService = svc["certs"]
    temp_svc: TemporaryAccessService = svc["temp_acc"]
    drive_mgr: GoogleDriveManager = svc["drive"]

    # Ensure 1 Master Admin (`ctg.Baptismal.admin`) + 9 Parish Leader Admin accounts exist in DB
    _resolve_or_provision_hub_synced_user(auth_svc, is_master=True)

    hub_is_authenticated = bool(embedded_in_hub and st.session_state.get("authenticated", False))
    hub_true_login_role = str(st.session_state.get("login_role") or "")
    hub_active_view_role = str(st.session_state.get("user_role") or hub_true_login_role or "")
    hub_active_parish = str(st.session_state.get("assigned_parish") or st.session_state.get("login_parish") or "").strip()

    is_hub_view_master = (not hub_is_authenticated) or (hub_active_view_role in ("Master Admin", "Super Admin"))
    is_hub_true_master = hub_true_login_role in ("Master Admin", "Super Admin")

    # =========================================================================
    # 1. 9 PARISH LEADER ADMINS -> NO EXTRA LOGIN GATE (DIRECT TO PARISH DASHBOARD)
    # =========================================================================
    if hub_is_authenticated and not is_hub_view_master:
        if is_excluded_parish(hub_active_parish):
            st.markdown(
                "<div class='ctg-bap-banner'>"
                "<h2>⛪ CTG BAPTISMAL RECORDS</h2>"
                "<p>Official 9 Philippine Parishes Only (Hong Kong Excluded)</p>"
                "</div>",
                unsafe_allow_html=True,
            )
            st.error(
                "⛔ **Hong Kong Parish is Excluded:** Ang Baptismal System ay para lamang sa **9 Official Philippine Parishes** "
                f"({', '.join(OFFICIAL_NINE_PARISHES)})."
            )
            if is_hub_true_master:
                if st.button("👑 Bumalik sa Master Admin View", type="primary"):
                    st.session_state["user_role"] = "Master Admin"
                    st.session_state["assigned_parish"] = "Lahat ng Parokya"
                    st.rerun()
            return

        try:
            norm_hub_p = normalize_official_nine_parish(hub_active_parish)
        except Exception:
            norm_hub_p = OFFICIAL_NINE_PARISHES[0]

        parish_user_obj = _resolve_or_provision_hub_synced_user(auth_svc, is_master=False, parish_name=norm_hub_p)
        if is_hub_true_master:
            adm_c1, adm_c2 = st.columns([3.0, 1.2])
            with adm_c1:
                st.info(f"👁️ **Master Admin Preview:** Tinitingnan mo ang **Parish Leader Admin Dashboard** ng **`{norm_hub_p}`**.")
            with adm_c2:
                if st.button("👑 Bumalik sa Master Admin View", type="primary", use_container_width=True):
                    st.session_state["user_role"] = "Master Admin"
                    st.session_state["assigned_parish"] = "Lahat ng Parokya"
                    st.rerun()

        _render_parish_leader_admin_dashboard(str(parish_user_obj["account_id"]), parish_user_obj, svc)
        return

    # =========================================================================
    # 2. MASTER ADMIN ONLY -> DEDICATED "CTG BAPTISMAL RECORDS" LOGIN GATE
    # =========================================================================
    now_epoch = _time_mod.time()
    last_bap_act = float(st.session_state.get("_bap_last_activity_ts", now_epoch))
    if st.session_state.get("bap_master_authenticated") and (now_epoch - last_bap_act) > 1800:
        st.session_state.pop("bap_master_authenticated", None)
        st.session_state.pop("bap_auth_user", None)
    st.session_state["_bap_last_activity_ts"] = now_epoch

    valid_sess, current_user = auth_svc.validate_session(st.session_state.get("bap_auth_user"))
    if not st.session_state.get("bap_master_authenticated") or not valid_sess or not current_user or current_user.get("role") != "Master Admin":
        st.session_state.pop("bap_master_authenticated", None)
        st.session_state.pop("bap_auth_user", None)
        st.markdown(
            "<div class='ctg-bap-banner'>"
            "<h2>⛪ CTG BAPTISMAL RECORDS</h2>"
            "<p>Master Admin Archival Vault & Certification Hub</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        with st.form("ctg_baptismal_records_master_login_form"):
            in_u = st.text_input("User Name:")
            in_p = st.text_input("Password:", type="password")
            if st.form_submit_button("Sign In to CTG BAPTISMAL RECORDS", type="primary"):
                u_clean = str(in_u or "").strip().lower()
                if u_clean == MASTER_ADMIN_BAPTISMAL_USERNAME and verify_password_pbkdf2(in_p, MASTER_ADMIN_BAPTISMAL_PW_HASH):
                    _PROVISIONED_USERS_MEMO.pop("MASTER", None)
                    master_obj = _resolve_or_provision_hub_synced_user(auth_svc, is_master=True)
                    st.session_state["bap_auth_user"] = master_obj
                    st.session_state["bap_master_authenticated"] = True
                    st.session_state["_bap_last_activity_ts"] = _time_mod.time()
                    st.rerun()
                else:
                    ok_db, db_user, msg_db = auth_svc.authenticate(u_clean, in_p)
                    if ok_db and db_user and db_user.get("role") == "Master Admin":
                        st.session_state["bap_auth_user"] = db_user
                        st.session_state["bap_master_authenticated"] = True
                        st.session_state["_bap_last_activity_ts"] = _time_mod.time()
                        st.rerun()
                    else:
                        st.error("Invalid Master Admin User Name or Password.")
        return

    account_id = str(current_user["account_id"])

    # =================================================================
    # MASTER ADMIN CENTRAL DASHBOARD (CLEAN HORIZONTAL TABS, NO LOG DUMPS)
    # =================================================================
    st.markdown(
        "<div class='ctg-bap-banner'>"
        "<h2>⛪ CTG BAPTISMAL RECORDS — Master Admin Archive & Certification Hub</h2>"
        "<p>Central Control Over All 9 Official Parishes • BOOK 1–9 Visual Archive • Historical Verification & Official Certificate Issuance (Hong Kong Excluded)</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    # Account details, Google Drive folder, Master Baptismal Excel, dynamic record sync, and Sign Out are organized in '⚙️ Baptismal System Information & Storage' at the bottom.

    preview_options = ["👑 Master Admin Central Hub (All 9 Parishes & BOOK 1–9 Archive)"] + [
        f"⛪ {p} — Parish Leader Admin Dashboard (Leader View)" for p in OFFICIAL_NINE_PARISHES
    ]
    picked_preview = st.selectbox(
        "🔀 Switch Baptismal Dashboard View (Master Admin Hub vs 9 Parish Leader Admin Dashboards):",
        preview_options,
        key="bap_top_role_switcher",
    )
    if not picked_preview.startswith("👑"):
        chosen_p_name = picked_preview.replace("⛪ ", "").split(" — ")[0].strip()
        p_user_obj = _resolve_or_provision_hub_synced_user(auth_svc, is_master=False, parish_name=chosen_p_name)
        _render_parish_leader_admin_dashboard(str(p_user_obj["account_id"]), p_user_obj, svc)
        return

    if not st.session_state.get("_bap_auto_sync_attempted"):
        st.session_state["_bap_auto_sync_attempted"] = True
        cur_stats_check = hist_svc.get_dashboard_statistics(actor_account_id=account_id)
        if cur_stats_check["total_historical"] == 0:
            # Fast local-disk-only check on initial login so login never hangs waiting for network
            hist_svc.auto_sync_from_drive_or_disk(drive_mgr=None, force=False)

    _bap_side_sel = str(st.session_state.get("bap_contextual_nav") or "Dashboard").strip()
    _bap_tab_idx_map = {
        "Dashboard": 0,
        "Historical Records": 1,
        "Global Search": 1,
        "BOOK 1 – 9": 2,
        "Parish Submissions": 3,
        "Certificate Requests": 4,
        "Direct New Baptism": 5,
        "Certificate Generator": 6,
        "Generated Certificates": 6,
        "Temporary Access": 7,
        "User Management": 7,
        "Audit Logs": 7,
        "Security Settings": 7,
        "Administration & Security": 7,
        "Baptismal System Information & Storage": 8,
        "Google Drive Storage": 8,
    }
    _target_bap_tab_idx = _bap_tab_idx_map.get(_bap_side_sel, 0)
    if st.session_state.get("_bap_force_tab_jump"):
        st.session_state["_bap_force_tab_jump"] = False
        components.html(
            f"""
            <script>
            setTimeout(function() {{
                const tabs = window.parent.document.querySelectorAll('button[data-baseweb="tab"]');
                if (tabs && tabs.length > {_target_bap_tab_idx}) {{
                    tabs[{_target_bap_tab_idx}].click();
                }}
            }}, 120);
            </script>
            """,
            height=0,
        )

    (
        tab_dash,
        tab_search_verify,
        tab_books,
        tab_confirm_queue,
        tab_reqs_share,
        tab_new_reg,
        tab_cert_gen,
        tab_admin_suite,
        tab_bap_sys_info,
    ) = st.tabs([
        "📊 1. Dashboard",
        "🔍 2. Historical & Global Search",
        "🖼️ 3. BOOK 1–9 Archive",
        "📥 4. Parish Submissions",
        "📨 5. Certificate Requests",
        "✍️ 6. Direct New Baptism",
        "📜 7. Certificate Generator & Archive",
        "⚙️ 8. Administration & Security",
        "⚙️ 9. Baptismal System Information & Storage",
    ])

    with tab_dash:
        stats = hist_svc.get_dashboard_statistics(actor_account_id=account_id)
        if stats["total_historical"] == 0:
            st.info(
                "📥 **Wala pang naka-load na Historical Records sa local database.** Buksan ang **'⚙️ Baptismal System Information & Storage'** sa itaas upang mag-sync mula sa Google Drive "
                "o i-upload ang `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`."
            )

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Historical Records (9 Parishes)", stats["total_historical"])
        c2.metric("Approved & Encoded (Drive)", stats["new_registrations"])
        c3.metric("Pending Approval / Queue", stats.get("pending_submissions", 0))
        c4.metric("Generated Certificates", stats["generated_certificates"])
        c5.metric("Pending Copy Requests", stats["pending_requests"])

        c5, c6 = st.columns(2)
        c5.metric("Matched Images", stats["matched_images"])
        c6.metric("Unmatched / Pending Images", stats["unmatched_images"])



        col_b, col_p, col_y = st.columns(3)
        with col_b:
            st.subheader("Records by Book")
            st.dataframe(stats["by_book"], use_container_width=True, hide_index=True)
        with col_p:
            st.subheader("Records by Parish (Hong Kong Excluded)")
            st.dataframe(stats["by_parish"], use_container_width=True, hide_index=True)
        with col_y:
            st.subheader("Records by Baptism Year")
            st.dataframe(stats["by_year"], use_container_width=True, hide_index=True)

    with tab_search_verify:
        st.subheader("🔍 Record Search, Book Verification, Print & Release")

        if "bap_quick_num" not in st.session_state:
            st.session_state["bap_quick_num"] = 1

        # Apply pending filter updates BEFORE any search widgets are instantiated
        # to prevent streamlit.errors.StreamlitWidgetAlreadyInstantiatedError
        if st.session_state.pop("_bap_pending_clear_filters", False):
            for _fk in ("hist_kw", "hist_f_parish", "hist_f_year", "hist_rid_filter"):
                st.session_state[_fk] = ""
            st.session_state["hist_f_book"] = "ALL"
        if "_bap_pending_quick_num" in st.session_state:
            _pqn = int(st.session_state.pop("_bap_pending_quick_num"))
            st.session_state["bap_quick_num"] = _pqn
            st.session_state["bap_quick_num_input"] = _pqn
        if "_bap_pending_rid_filter" in st.session_state:
            st.session_state["hist_rid_filter"] = str(st.session_state.pop("_bap_pending_rid_filter"))

        q_c1, q_c2, q_c3, q_c4, q_c5 = st.columns([1.3, 0.55, 0.55, 1.4, 1.2])
        with q_c1:
            quick_num_val = st.number_input(
                "🔢 Quick ID Number (Huling Number Lang — 1 to 4093 → HIST-00XXX):",
                min_value=1,
                max_value=5000,
                value=int(st.session_state["bap_quick_num"]),
                step=1,
                key="bap_quick_num_input",
            )
            st.session_state["bap_quick_num"] = int(quick_num_val)
        with q_c2:
            st.write("")
            if st.button("⬅️ Prev ID", use_container_width=True):
                _prev_q = max(1, int(st.session_state["bap_quick_num"]) - 1)
                st.session_state["_bap_pending_quick_num"] = _prev_q
                st.session_state["_bap_pending_rid_filter"] = str(_prev_q)
                st.rerun()
        with q_c3:
            st.write("")
            if st.button("➡️ Next ID", use_container_width=True):
                _next_q = min(5000, int(st.session_state["bap_quick_num"]) + 1)
                st.session_state["_bap_pending_quick_num"] = _next_q
                st.session_state["_bap_pending_rid_filter"] = str(_next_q)
                st.rerun()
        with q_c4:
            rid_filter = st.text_input(
                "🆔 Search by Record ID / Last Digits (hal. 743 o HIST-00743):",
                key="hist_rid_filter",
                placeholder="Type last digits e.g. 743",
            )
        with q_c5:
            st.write("")
            if st.button(f"🎯 Buksan Agad ang HIST-{int(quick_num_val):05d}", type="primary", use_container_width=True):
                st.session_state["_bap_pending_rid_filter"] = str(int(quick_num_val))
                st.rerun()

        fc1, fc2, fc3, fc4, fc5 = st.columns([1.6, 1.0, 0.8, 0.8, 0.7])
        kw = fc1.text_input("🔎 Keyword Search (Pangalan, Tatay, Nanay, Ninong/Ninang, Pari, o ID):", key="hist_kw")
        f_parish = fc2.text_input("Parish:", key="hist_f_parish")
        f_book = fc3.selectbox("Book Number (All Books):", ["ALL"] + [str(i) for i in range(1, 10)], key="hist_f_book")
        f_year = fc4.text_input("Year of Baptism:", key="hist_f_year")
        with fc5:
            st.write("")
            if st.button("🧹 Clear Filters", use_container_width=True):
                st.session_state["_bap_pending_clear_filters"] = True
                st.rerun()

        page_num = int(st.number_input("Page (50 records per page):", min_value=1, value=1, step=1))
        book_flt_val = "" if f_book == "ALL" else f_book
        _search_params = inspect.signature(hist_svc.search_records).parameters
        if "record_id_query" in _search_params:
            rows, total_rows = hist_svc.search_records(
                keyword=kw,
                filters={"Parish": f_parish, "Book Number": book_flt_val, "Year of Baptism": f_year},
                page=page_num,
                page_size=50,
                actor_account_id=account_id,
                record_id_query=rid_filter,
            )
        else:
            _fallback_kw = resolve_quick_record_id(rid_filter) if rid_filter.strip() else kw
            rows, total_rows = hist_svc.search_records(
                keyword=_fallback_kw,
                filters={"Parish": f_parish, "Book Number": book_flt_val, "Year of Baptism": f_year},
                page=page_num,
                page_size=50,
                actor_account_id=account_id,
            )
        st.caption(f"Showing {len(rows)} of {total_rows} matching records (Record ID `HIST-00001`..`HIST-04026`).")

        if rows:
            st.dataframe(rows, use_container_width=True, hide_index=True)
            record_options = [
                f"{r['Record ID']} — {r.get('Name of the Child', '')} (Book {r.get('Book Number', '?')}, Page {r.get('Page Number', '?')} • {r.get('Date of Baptism', '')})"
                for r in rows
            ]
            sel_rec_lbl = st.selectbox("📌 Pumili ng Record para sa Buong Detalye, Scanned Book Image, Print at Share:", record_options)
            sel_id = sel_rec_lbl.split(" — ")[0].strip()
            detail = hist_svc.get_record_by_id(sel_id, actor_account_id=account_id)

            if detail:
                st.divider()
                left_rec_col, right_img_col = st.columns([1.15, 1.15])

                with left_rec_col:
                    st.markdown(
                        f"#### 📋 Record Details: `{sel_id}` — **{escape_html_text(detail.get('Name of the Child', ''))}** "
                        f"(Book `{escape_html_text(detail.get('Book Number', ''))}`, Page `{escape_html_text(detail.get('Page Number', ''))}`)"
                    )
                    st.dataframe(
                        [{"Field": k, "Value": str(detail.get(k, ""))} for k in (["Record ID"] + HISTORICAL_27_COLUMNS)],
                        use_container_width=True,
                        hide_index=True,
                        height=440,
                    )

                    avail_tpls_s = cert_svc.get_available_templates()
                    pr_tpl_sel = st.selectbox(
                        "🎨 Pumili ng Baptismal Certificate Template (Para Makita Kung Maayos):",
                        list(avail_tpls_s.keys()),
                        format_func=lambda k: avail_tpls_s.get(k, k),
                        key=f"pr_tpl_{sel_id}",
                    )
                    pr_c1, pr_c2 = st.columns(2)
                    with pr_c1:
                        pr_orient = st.radio("Certificate Layout:", ["portrait", "landscape"], horizontal=True, key=f"pr_or_{sel_id}")
                    with pr_c2:
                        if st.button(f"🖨️ Generate & Print Certificate ({sel_id})", type="primary", use_container_width=True, key=f"btn_gen_pr_{sel_id}"):
                            cert_now = cert_svc.generate_certificate(
                                account_id, sel_id, orientation=pr_orient, upload_to_drive=False, template_key=pr_tpl_sel
                            )
                            st.session_state["_active_printable_cert"] = cert_now
                    with st.expander(f"👁️ Live Preview ng Baptismal Certificate sa Napiling Template ({sel_id})", expanded=False):
                        st.markdown(
                            render_baptismal_certificate_html_preview(
                                record=detail,
                                certificate_id=f"CERT-{sel_id}",
                                issuance_date=datetime.now().strftime("%Y-%m-%d"),
                                template_key=pr_tpl_sel,
                                orientation=pr_orient,
                            ),
                            unsafe_allow_html=True,
                        )

                    if str(current_user.get("role", "")) == "Master Admin":
                        with st.expander(f"🗑️ Master Admin Control — Delete Record ({sel_id})", expanded=False):
                            st.warning(f"⚠️ **Master Admin Only:** Burahin ang record `{sel_id}` ({detail.get('Name of the Child', '')}) kung ito ay test entry o maling rekord.")
                            confirm_del = st.checkbox(
                                f"Kumpirmahin na permanenteng buburahin ang `{sel_id}`",
                                key=f"chk_del_bap_{sel_id}",
                            )
                            if st.button(
                                f"🗑️ Delete Record ({sel_id})",
                                type="secondary",
                                disabled=(not confirm_del),
                                use_container_width=True,
                                key=f"btn_del_bap_{sel_id}",
                            ):
                                ok_d, msg_d = hist_svc.delete_record(sel_id, actor_account_id=account_id)
                                if ok_d:
                                    st.success(f"✅ {msg_d}")
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg_d}")

                    if st.session_state.get("_active_printable_cert") and st.session_state["_active_printable_cert"].get("record_id") == sel_id:
                        ac_cert = st.session_state["_active_printable_cert"]
                        st.download_button(
                            f"⬇️ Download PDF Certificate ({ac_cert['certificate_id']})",
                            data=ac_cert["pdf_bytes"],
                            file_name=f"{ac_cert['certificate_id']}_{sel_id}.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                        )
                        _render_printable_certificate_or_image_modal(pdf_bytes=ac_cert["pdf_bytes"], title=f"{sel_id} - {detail.get('Name of the Child', '')}")

                with right_img_col:
                    rec_bk_num = str(detail.get("Book Number") or "1").strip()
                    rec_pg_num = str(detail.get("Page Number") or "").strip()
                    st.markdown(
                        f"#### 🖼️ Scanned Book Image Verification (Book `{escape_html_text(rec_bk_num)}`, Page `{escape_html_text(rec_pg_num)}`)"
                    )
                    st.caption("Suriin kung tugma ang scanned image mula sa Google Drive BOOK 1–9 sa nakasulat sa record sa kaliwa.")

                    linked_assocs = img_arc_svc.list_associations_for_record(sel_id, actor_account_id=account_id)
                    cand_drive_imgs = _find_candidate_drive_images_for_record(detail, drive_mgr)

                    book_folders_all = drive_mgr.discover_book_folders_in_drive()
                    default_bk_name = f"BOOK {rec_bk_num}" if f"BOOK {rec_bk_num}" in book_folders_all else "BOOK 1"
                    sel_bk_for_rec = st.selectbox(
                        "📂 Book Folder sa Google Drive (Lahat ng BOOK 1–9):",
                        HISTORICAL_BOOKS,
                        index=HISTORICAL_BOOKS.index(default_bk_name) if default_bk_name in HISTORICAL_BOOKS else 0,
                        key=f"rec_bk_sel_{sel_id}",
                    )
                    bk_drive_id = book_folders_all.get(sel_bk_for_rec, "")
                    if bk_drive_id:
                        st.caption(
                            f"📂 [Buksan ang `{sel_bk_for_rec}` Folder sa Google Drive](https://drive.google.com/drive/folders/{bk_drive_id})"
                        )

                    if cand_drive_imgs:
                        st.success(f"✨ Nakahanap ng {len(cand_drive_imgs)} tugmang scanned image(s) sa Google Drive para sa `{detail.get('Name of the Child', '')}` / Page `{rec_pg_num}`:")
                    if bk_drive_id:
                        sc_b1, sc_b2 = st.columns(2)
                        with sc_b1:
                            if st.button(f"🔍 Hanapin ang Image ng {sel_id} sa {sel_bk_for_rec}", key=f"btn_qfind_{sel_id}", use_container_width=True):
                                try:
                                    s_terms = []
                                    if rec_pg_num and rec_pg_num.isdigit():
                                        pi = int(rec_pg_num)
                                        s_terms.extend([f"BC_{pi}.", f"BC_{pi:03d}.", f"BC_{pi:04d}."])
                                    c_toks = [t for t in re.split(r"[^a-zA-Z0-9]+", str(detail.get("Name of the Child") or "")) if len(t) >= 3]
                                    s_terms.extend(c_toks[:2])
                                    st.session_state[f"_drv_rec_search_{sel_id}"] = drive_mgr.search_files_in_folder(bk_drive_id, s_terms, page_size=40)
                                    st.rerun()
                                except Exception:
                                    st.info(f"📂 [Buksan ang {sel_bk_for_rec} sa Google Drive](https://drive.google.com/drive/folders/{bk_drive_id})")
                        with sc_b2:
                            if st.button(f"📂 I-load Lahat ng Pahina sa {sel_bk_for_rec}", key=f"btn_scan_bk_{sel_id}", use_container_width=True):
                                try:
                                    st.session_state[f"_drv_book_files_{sel_bk_for_rec}"] = drive_mgr.list_files_in_folder(bk_drive_id, page_size=1000)
                                    st.rerun()
                                except Exception:
                                    st.info(f"📂 [Buksan ang {sel_bk_for_rec} sa Google Drive](https://drive.google.com/drive/folders/{bk_drive_id})")

                    all_bk_files = cand_drive_imgs + [
                        {**f, "book_folder": sel_bk_for_rec, "fn_page_hint": extract_page_hint_from_filename(f.get("name", "")), "page_mismatch": False}
                        for f in st.session_state.get(f"_drv_book_files_{sel_bk_for_rec}", [])
                        if f.get("id") not in {c.get("id") for c in cand_drive_imgs}
                    ]

                    if all_bk_files:
                        img_choices = [
                            f"[{it.get('book_folder', sel_bk_for_rec)}] {it['name']} (Page Hint: {it.get('fn_page_hint') or '?'}) :: {it['id']}"
                            for it in all_bk_files
                        ]
                        chosen_img_lbl = st.selectbox("Piliin ang Scanned Book Page para Makita at Ikumpara sa Record:", img_choices, key=f"sel_img_cmp_{sel_id}")
                        chosen_drv_id = chosen_img_lbl.split(" :: ")[-1].strip()
                        chosen_obj = next((x for x in all_bk_files if x["id"] == chosen_drv_id), all_bk_files[0])

                        if chosen_obj.get("page_mismatch"):
                            st.warning(
                                f"⚠️ **Page Number Notice:** Ang Record ay nasa **Page `{rec_pg_num}`**, habang ang filename ng image (`{chosen_obj['name']}`) ay **`{chosen_obj.get('fn_page_hint')}`**. "
                                f"Tingnan ang image sa ibaba at pindutin ang **✅ Confirm Tama ang Image sa Record** kung ito ang tamang pahina."
                            )

                        v_c1, v_c2 = st.columns(2)
                        with v_c1:
                            if st.button("👁️ I-load at Tingnan ang Scanned Image", type="primary", use_container_width=True, key=f"ld_im_{sel_id}"):
                                try:
                                    raw_ib = drive_mgr.download_file_bytes(chosen_drv_id)
                                    # Validate that raw_ib is a decodable image before storing in session_state
                                    _ = render_image_preview_bytes(raw_ib, rotation_degrees=0, max_width=400)
                                    st.session_state[f"_loaded_rec_img_{sel_id}"] = (chosen_obj["name"], chosen_drv_id, chosen_obj.get("book_folder", sel_bk_for_rec), raw_ib)
                                    st.session_state.pop(f"_embed_rec_img_{sel_id}", None)
                                except Exception:
                                    st.session_state.pop(f"_loaded_rec_img_{sel_id}", None)
                                    st.session_state[f"_embed_rec_img_{sel_id}"] = (chosen_obj["name"], chosen_drv_id, chosen_obj.get("book_folder", sel_bk_for_rec))
                        with v_c2:
                            if st.button("✅ Confirm Tama ang Image sa Record", use_container_width=True, key=f"cnf_im_{sel_id}"):
                                sug = img_match_svc.suggest_possible_match(
                                    sel_id,
                                    chosen_obj.get("book_folder", sel_bk_for_rec),
                                    chosen_obj["name"],
                                    drive_file_id=chosen_drv_id,
                                )
                                img_match_svc.confirm_image_association(account_id, sug["association_id"], approve=True, admin_notes="Verified side-by-side by Master Admin")
                                st.success(f"✅ Na-confirm na tugma ang `{chosen_obj['name']}` sa `{sel_id}`!")

                        if st.session_state.get(f"_loaded_rec_img_{sel_id}"):
                            im_nm, im_id, im_bk, im_bytes = st.session_state[f"_loaded_rec_img_{sel_id}"]
                            try:
                                rot_v = st.selectbox("Rotate Image:", [0, 90, 180, 270], key=f"rot_s_{sel_id}")
                                zoom_v = st.slider("Zoom Width (px):", min_value=400, max_value=2200, value=1000, step=100, key=f"zm_s_{sel_id}")
                                disp_b = render_image_preview_bytes(im_bytes, rotation_degrees=rot_v, max_width=zoom_v)
                                st.image(disp_b, caption=f"{im_bk} / {im_nm} (Record {sel_id})")
                                st.download_button("⬇️ Download Scanned Book Page", data=disp_b, file_name=im_nm, mime="image/jpeg", use_container_width=True)
                                _render_printable_certificate_or_image_modal(image_bytes=disp_b, title=f"{sel_id} - {im_nm}")
                            except Exception:
                                st.session_state.pop(f"_loaded_rec_img_{sel_id}", None)
                                _render_drive_file_embed_fallback(im_id, im_nm, im_bk)
                        elif st.session_state.get(f"_embed_rec_img_{sel_id}"):
                            em_nm, em_id, em_bk = st.session_state[f"_embed_rec_img_{sel_id}"]
                            _render_drive_file_embed_fallback(em_id, em_nm, em_bk)

                    if linked_assocs:
                        st.caption("🔗 Naka-link na Scanned Images sa Record na Ito:")
                        st.dataframe(linked_assocs, use_container_width=True, hide_index=True)

                # =========================================================
                # 📤 IBIGAY SA PAROKYA / PARISH LEADER ADMIN PARA MA-PRINT DIN NILA
                # =========================================================
                st.divider()
                st.markdown(f"#### 📤 Ibigay ang Record at Printable Certificate (`{sel_id}`) sa Parish Leader Admin para Ma-Print Nila")
                p_admins_all = auth_svc.list_parish_admin_accounts()
                uname_choices = [f"{a['assigned_parish']} — {a['username']}" for a in p_admins_all]
                sh_c1, sh_c2, sh_c3 = st.columns([2.0, 1.0, 1.4])
                with sh_c1:
                    picked_u_lbl = st.selectbox(
                        "Piliin ang Tatanggap na Parish Leader Admin:",
                        uname_choices,
                        key=f"sh_sel_u_{sel_id}",
                    )
                with sh_c2:
                    share_hrs = st.number_input("Valid Hours:", min_value=1.0, max_value=720.0, value=72.0, key=f"sh_hrs_{sel_id}")
                with sh_c3:
                    st.write("")
                    if st.button("📤 Ibigay & I-release para Ma-Print Nila", type="primary", use_container_width=True, key=f"btn_sh_u_{sel_id}"):
                        target_uname = picked_u_lbl.split(" — ")[-1].strip()
                        try:
                            sh_res = cert_svc.share_record_and_certificate_with_username(
                                admin_account_id=account_id,
                                record_id=sel_id,
                                target_username=target_uname,
                                duration_hours=share_hrs,
                            )
                            st.success(
                                f"✅ Naibigay na ang Record `{sel_id}` at Printable Certificate `{sh_res['certificate_id']}` "
                                f"sa **`{picked_u_lbl.split(' — ')[0]}`**! Makikita at mapi-print na nila ito sa `🖨️ 3. Approved Copies Mula kay Master Admin` tab."
                            )
                        except Exception as ex:
                            st.error(redact_sensitive_text(ex))

    with tab_books:
        st.subheader("🖼️ BOOK 1–9 Visual Archive & Google Drive Scanned Pages")
        book_folders = drive_mgr.discover_book_folders_in_drive()
        bk_summary_rows = [
            {
                "Book Folder": bk,
                "Google Drive Folder ID": book_folders.get(bk, ""),
                "Google Drive Link": f"https://drive.google.com/drive/folders/{book_folders.get(bk, '')}" if book_folders.get(bk) else "",
                "Cached Scanned Files": len(st.session_state.get(f"_drv_book_files_{bk}", [])),
            }
            for bk in HISTORICAL_BOOKS
        ]
        st.dataframe(bk_summary_rows, use_container_width=True, hide_index=True)
        if st.button("🔄 I-sync at I-load ang Listahan ng Lahat ng Scanned Images sa BOOK 1 Hanggang BOOK 9 Mula sa Google Drive", type="primary"):
            loaded_counts = {}
            for bk in HISTORICAL_BOOKS:
                fid_b = book_folders.get(bk, "")
                if fid_b:
                    try:
                        imgs_b = drive_mgr.list_files_in_folder(fid_b, page_size=1000)
                        st.session_state[f"_drv_book_files_{bk}"] = imgs_b
                        loaded_counts[bk] = len(imgs_b)
                    except Exception:
                        loaded_counts[bk] = f"Direct Link Ready ({fid_b})"
            st.success(f"✅ Na-load ang BOOK 1–9 mula sa Google Drive: {loaded_counts}")
            st.rerun()
        sel_book = st.selectbox("Select Book Folder:", HISTORICAL_BOOKS)
        b_fid = book_folders.get(sel_book, "")
        if not b_fid:
            st.info(f"Walang nakitang `{sel_book}` folder sa Google Drive.")
        else:
            st.caption(f"📂 Google Drive Folder ID (`{sel_book}`): `{b_fid}` — [Buksan sa Google Drive](https://drive.google.com/drive/folders/{b_fid})")
            if st.button(f"🔍 I-load ang Listahan ng Scanned Images sa {sel_book} Mula sa Google Drive", key=f"btn_list_drv_{sel_book}"):
                try:
                    drv_imgs = drive_mgr.list_files_in_folder(b_fid, page_size=1000)
                    st.session_state[f"_drv_book_files_{sel_book}"] = drv_imgs
                except Exception:
                    st.info(f"📂 [Buksan ang `{sel_book}` Direkta sa Google Drive](https://drive.google.com/drive/folders/{b_fid})")
            cached_drv_imgs = st.session_state.get(f"_drv_book_files_{sel_book}", [])
            if cached_drv_imgs:
                st.dataframe(cached_drv_imgs, use_container_width=True, hide_index=True)
                sel_drv_img = st.selectbox(
                    "Pumili ng Scanned Image mula sa Google Drive para I-preview / I-rotate / I-print:",
                    [f"{it['name']} ({it['id']})" for it in cached_drv_imgs],
                    key=f"sel_drv_img_{sel_book}",
                )
                if sel_drv_img and st.button("👁️ I-download at I-preview ang Scanned Image na Ito", key=f"btn_prev_drv_{sel_book}"):
                    chosen_id = sel_drv_img.rsplit("(", 1)[-1].rstrip(")")
                    chosen_nm = sel_drv_img.rsplit(" (", 1)[0]
                    try:
                        img_b = drive_mgr.download_file_bytes(chosen_id)
                        _ = render_image_preview_bytes(img_b, rotation_degrees=0, max_width=400)
                        st.session_state["_active_drive_preview_img"] = (chosen_nm, chosen_id, img_b)
                    except Exception:
                        st.session_state.pop("_active_drive_preview_img", None)
                        _render_drive_file_embed_fallback(chosen_id, chosen_nm, sel_book)

            if st.session_state.get("_active_drive_preview_img"):
                p_nm, p_id, p_bytes = st.session_state["_active_drive_preview_img"]
                try:
                    rot_d = st.selectbox("Rotate Drive Image (Degrees):", [0, 90, 180, 270], key="rot_drv_preview")
                    zw_d = st.slider("Zoom Width (px):", min_value=400, max_value=2200, value=1100, step=100, key="zoom_drv_preview")
                    rendered_b = render_image_preview_bytes(p_bytes, rotation_degrees=rot_d, max_width=zw_d)
                    st.image(rendered_b, caption=f"{p_nm} (Drive ID: {p_id})")
                    st.download_button("⬇️ Download Scanned Image", data=rendered_b, file_name=p_nm, mime="image/jpeg")
                    _render_printable_certificate_or_image_modal(image_bytes=rendered_b, title=p_nm)
                except Exception:
                    st.session_state.pop("_active_drive_preview_img", None)
                    _render_drive_file_embed_fallback(p_id, p_nm, sel_book)

    with tab_confirm_queue:
        st.subheader("📥 Parish Leaders' New Baptism Queue — Verification & Drive Encoding")
        st.info(
            "📌 **Master Admin Exclusive Google Drive Encoding:** Dito pumupunta ang lahat ng **New Baptized Members at Images/Files** na ipinasa ng **9 Parish Leader Admins** (wala pang pumapasok sa Google Drive habang Pending). "
            "Kapag pinindot mo ang **Approve**, saka pa lamang awtomatikong (1) papasok ang larawan sa **`BOOK 9`** (`BC_120261123_174501_0020.JPG+`) at (2) mae-encode ang record na may **Date & Time Encoded (PHT)** sa **`NEW BAPTISMS - 2026`** o **`NEW BAPTISMS - 2027`** ng `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`!"
        )
        if st.button(
            "📗 I-setup / I-update ang 2026 & 2027 Headers (may Date & Time) sa Google Drive OVERALL BAPTISMAL CERTIFICATE LIST.xlsx",
            use_container_width=True,
            key="btn_prepare_2026_2027_bap_headers_drive",
        ):
            try:
                with st.spinner("Inihahanda ang NEW BAPTISMS - 2026 & NEW BAPTISMS - 2027 headers sa Google Drive..."):
                    prep_res = reg_svc.prepare_2026_2027_workbook_headers_on_drive(account_id)
                st.success(
                    f"✅ Handa na ang mga worksheets **`{', '.join(prep_res.get('ensured_sheets', []))}`** sa Google Drive "
                    f"`OVERALL BAPTISMAL CERTIFICATE LIST.xlsx` (kumpleto ang 27 columns + **Date & Time Encoded**, **Approved By**, **BOOK 9 Image Filename**, **Approval Status**) • `{prep_res.get('updated_at_ph')}`"
                )
            except Exception as ex_prep:
                st.error(f"⚠️ {redact_sensitive_text(ex_prep)}")
        p_filter = st.selectbox("Filter by Parish:", ["ALL"] + OFFICIAL_NINE_PARISHES)
        all_subs = reg_svc.list_submissions_for_actor(account_id, parish_filter=p_filter)
        if not all_subs:
            st.info("Wala pang bagong baptism submissions mula sa 9 Parish Leader Admins.")
        else:
            st.dataframe(all_subs, use_container_width=True, hide_index=True)
            sel_sub_id = st.selectbox("Piliin ang Submission Record ID para I-review at I-confirm:", [s["record_id"] for s in all_subs])
            sel_sub_obj = next(s for s in all_subs if s["record_id"] == sel_sub_id)
            staged_files = reg_svc.get_staged_files_for_record(sel_sub_id)

            sc1, sc2 = st.columns([1.2, 1.0])
            with sc1:
                st.markdown(f"#### 📋 Submitted Details (`{sel_sub_id}` — `{sel_sub_obj['parish']}`)")
                st.json(json.loads(sel_sub_obj["payload_json"]))
            with sc2:
                st.markdown(f"#### 📸 Uploaded Baptismal Images/Files ({len(staged_files)} File(s))")
                for sf in staged_files:
                    st.caption(f"📎 `{sf['filename']}` ({sf['file_size_bytes']} bytes • Pushed to Drive: `{bool(sf['is_pushed_to_drive'])}`)")
                    if sf.get("bytes") and not sf["filename"].lower().endswith(".pdf"):
                        try:
                            st.image(sf["bytes"], caption=sf["filename"], use_container_width=True)
                        except Exception:
                            pass

            ver_notes = st.text_input("Master Admin Confirmation / Review Notes:", key="adm_conf_notes")
            bc1, bc2, bc3 = st.columns(3)
            with bc1:
                if st.button("✅ Approve & I-encode sa Google Drive Master Excel + I-save ang Template & Files", type="primary", use_container_width=True):
                    try:
                        with st.spinner("Ine-encode sa Google Drive Master Excel at ina-approve ang submission..."):
                            c_res = reg_svc.confirm_and_sync_submission_to_drive(account_id, sel_sub_id, notes=ver_notes, sync_to_drive=True)
                            if c_res.get("verification_status") == "Approved" and c_res.get("workbook_update_status") == "SYNCED":
                                try:
                                    cert_svc.generate_certificate(
                                        actor_account_id=account_id,
                                        record_id=sel_sub_id,
                                        orientation="portrait",
                                        upload_to_drive=True,
                                        template_key="TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
                                    )
                                except Exception:
                                    pass
                                try:
                                    _nb_rows_c = svc["db"].fetch_all(
                                        """
                                        SELECT record_id, payload_json, created_at
                                        FROM new_baptism_registrations
                                        WHERE UPPER(COALESCE(verification_status, '')) = 'APPROVED'
                                          AND UPPER(COALESCE(workbook_update_status, '')) = 'SYNCED'
                                        ORDER BY created_at DESC LIMIT 500
                                        """
                                    )
                                    _nb_dicts_c = []
                                    for _nrc in (_nb_rows_c or []):
                                        _p_nbc = json.loads(str(_nrc.get("payload_json") or "{}"))
                                        if isinstance(_p_nbc, dict):
                                            _p_nbc["Record ID"] = str(_nrc.get("record_id") or "")
                                            _p_nbc["created_at"] = str(_nrc.get("created_at") or "")
                                            _nb_dicts_c.append(_p_nbc)
                                    if _nb_dicts_c and drive_mgr is not None and drive_mgr.is_connected():
                                        _rfid_c = str(drive_mgr.config.get("root_folder_id") or "").strip()
                                        if _rfid_c:
                                            drive_mgr.upload_or_replace_file(
                                                _rfid_c,
                                                "NEW_BAPTIZED_RECORDS_2027.xlsx",
                                                build_new_baptized_excel_bytes(_nb_dicts_c, year_label="2027"),
                                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                            )
                                except Exception:
                                    pass
                                _c_fns = [x for x in (c_res.get("assigned_image_filenames") or []) if str(x).upper().startswith("BC_120261123_174501_")]
                                _c_fn_txt = f" • BOOK 9 Image(s): `{', '.join(_c_fns)}`" if _c_fns else ""
                                _c_ts_txt = f" • Encoded: `{c_res.get('encoded_at_ph', '')}`" if c_res.get("encoded_at_ph") else ""
                                st.success(
                                    f"✅ Approved at Na-encode na sa Google Drive (`OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`) ang `{sel_sub_id}`!{_c_fn_txt}{_c_ts_txt} "
                                    f"Kabilang na ito ngayon sa Official Master Records. "
                                    f"(Uploaded Files: `{len(c_res.get('uploaded_drive_file_ids', []))}`)"
                                )
                                st.rerun()
                            else:
                                st.error(
                                    f"⚠️ Hindi pa na-approve at hindi pa naisama sa Official Records ang `{sel_sub_id}` dahil hindi pa ito matagumpay na na-encode sa Google Drive "
                                    f"(Status: `{c_res.get('workbook_update_status')}`). "
                                    f"Pumunta sa **🛠️ App Settings → 🔑 API & Google Drive Credentials → One-Click Google Drive + Gmail Token Generator** upang i-refresh ang Google Drive access at subukan ulit."
                                )
                    except Exception as ex:
                        st.error(redact_sensitive_text(ex))
            with bc2:
                if st.button("📝 Humingi ng Additional Information (Allow Leader to Edit)", use_container_width=True):
                    reg_svc.verify_registration(account_id, sel_sub_id, "Additional Information Required", ver_notes)
                    st.info(f"Marked `{sel_sub_id}` as Additional Information Required.")
                    st.rerun()
            with bc3:
                if st.button("❌ Reject Submission", use_container_width=True):
                    reg_svc.verify_registration(account_id, sel_sub_id, "Rejected", ver_notes)
                    st.warning(f"Rejected `{sel_sub_id}`.")
                    st.rerun()

    with tab_reqs_share:
        st.subheader("📨 Baptismal Certificate Requests & Simple 1-2-3 Release Flow")
        _cert_land_url = OFFICIAL_2027_TEMPLATE_DRIVE_LINKS.get("TEMPLATE_2027_CERTIFICATION_LANDSCAPE", "")
        st.info(
            "📌 **Simple Certificate Issuance Flow:** (1) Piliin ang Request ng Parish Leader → "
            "(2) Awtomatikong ise-search at idi-display ang Baptismal Record + **Automatic Certification of Baptismal 2027 Template** "
            f"([Google Drive Template]({_cert_land_url})) → (3) Piliin ang Parokya na pagpapasahan at i-click ang **Release Certificate** "
            "(auto ID: **`COB-YYYYMMDD-0001`** • **`Certified Issued by GAA`**)."
        )

        if st.session_state.get("_m_last_released_cert_notice"):
            st.success(st.session_state.pop("_m_last_released_cert_notice"))

        reqs = temp_svc.list_requests(actor_account_id=account_id)
        if not reqs:
            st.info("Wala pang baptismal certificate requests mula sa 9 Parish Leader Admins.")
        else:
            st.markdown("#### 1️⃣ Mga Request Mula sa Parish Leaders (I-click / Piliin ang Request)")
            req_display_rows = [
                {
                    "Request ID": r.get("request_id", ""),
                    "Date of Request": str(r.get("created_at") or "")[:19].replace("T", " "),
                    "Requesting Parish": r.get("assigned_parish", ""),
                    "Requested By": r.get("requester_username", ""),
                    "Name of Baptized Person": r.get("requested_person_name", ""),
                    "Approx. Baptism Date": r.get("approx_baptism_date", ""),
                    "Purpose / Details": r.get("purpose", ""),
                    "Status": r.get("status", ""),
                    "Issued Certificate ID": r.get("approved_certificate_id") or "—",
                }
                for r in reqs
            ]
            st.dataframe(req_display_rows, use_container_width=True, hide_index=True)

            sel_req_id = st.selectbox(
                "🎯 Piliin ang Request na Ipo-proseso:",
                [r["request_id"] for r in reqs],
                format_func=lambda rid: next(
                    (
                        f"{r['request_id']} — {r.get('requested_person_name', '')} | {r.get('assigned_parish', '')} | {r.get('status', '')} ({str(r.get('created_at') or '')[:10]})"
                        for r in reqs
                        if r["request_id"] == rid
                    ),
                    rid,
                ),
                key="m_simple_req_sel",
            )
            sel_req_obj = next(r for r in reqs if r["request_id"] == sel_req_id)

            st.markdown(
                f"<div style='background:#132036;border:1px solid #2A3F5F;border-left:4px solid #3B82F6;border-radius:8px;padding:10px 14px;margin-bottom:10px;font-size:0.86rem;'>"
                f"<b>📋 Request Details:</b> <code>{escape_html_text(sel_req_id)}</code> &bull; "
                f"<b>Requested Person:</b> {escape_html_text(sel_req_obj.get('requested_person_name', ''))} &bull; "
                f"<b>From Parish:</b> {escape_html_text(sel_req_obj.get('assigned_parish', ''))} ({escape_html_text(sel_req_obj.get('requester_username', ''))})<br>"
                f"<b>Date of Request:</b> <code>{escape_html_text(str(sel_req_obj.get('created_at') or '')[:19].replace('T', ' '))}</code> &bull; "
                f"<b>Father/Mother:</b> {escape_html_text(sel_req_obj.get('father_name') or '—')} / {escape_html_text(sel_req_obj.get('mother_name') or '—')} &bull; "
                f"<b>Purpose:</b> {escape_html_text(sel_req_obj.get('purpose') or '—')}"
                f"</div>",
                unsafe_allow_html=True,
            )

            # STEP 2: AUTO-SEARCH & DISPLAY MATCHING BAPTISMAL RECORDS
            st.markdown("#### 2️⃣ Auto-Search & Display Baptismal Record")
            sr_c1, sr_c2 = st.columns([2.0, 1.0])
            with sr_c1:
                auto_q_default = str(sel_req_obj.get("requested_person_name") or "").strip()
                req_search_q = st.text_input(
                    "🔎 I-search ang Pangalan o Record ID (Auto-filled mula sa Request):",
                    value=auto_q_default,
                    key=f"m_req_auto_search_{sel_req_id}",
                ).strip()
            with sr_c2:
                manual_rid_in = st.text_input(
                    "🆔 O Direct Record ID (hal. 743 / HIST-00743):",
                    value=str(sel_req_obj.get("target_record_id") or ""),
                    key=f"m_req_manual_rid_{sel_req_id}",
                ).strip()

            matched_recs: List[Dict[str, Any]] = []
            if manual_rid_in:
                m_one = hist_svc.get_record_by_id(resolve_quick_record_id(manual_rid_in))
                if m_one:
                    matched_recs.append(m_one)
            if req_search_q:
                try:
                    sr_res = hist_svc.search_records(name_query=req_search_q, limit=25)
                    for item_r in (sr_res or []):
                        if not any(x.get("Record ID") == item_r.get("Record ID") for x in matched_recs):
                            matched_recs.append(item_r)
                except Exception:
                    pass
                # Fallback by last name / first word if full-name search returns 0
                if not matched_recs and " " in req_search_q:
                    for tok_q in [t for t in req_search_q.split() if len(t) >= 3]:
                        try:
                            for item_r in (hist_svc.search_records(name_query=tok_q, limit=15) or []):
                                if not any(x.get("Record ID") == item_r.get("Record ID") for x in matched_recs):
                                    matched_recs.append(item_r)
                        except Exception:
                            pass
                        if matched_recs:
                            break

            chosen_rec_obj: Optional[Dict[str, Any]] = None
            verified_rec_id = ""
            if matched_recs:
                st.caption(f"✅ Nahanap na Baptismal Record(s): **{len(matched_recs)}**")
                st.dataframe(
                    [
                        {
                            "Record ID": r.get("Record ID", ""),
                            "Name of the Child": r.get("Name of the Child", ""),
                            "Date of Baptism": r.get("Date of Baptism", ""),
                            "Parish": r.get("Parish", ""),
                            "Name of the Father": r.get("Name of the Father", ""),
                            "Name of the Mother": r.get("Name of the Mother", ""),
                            "Book No.": r.get("Book Number", ""),
                            "Page No.": r.get("Page Number", ""),
                        }
                        for r in matched_recs
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                rec_id_opts = [str(r.get("Record ID") or "") for r in matched_recs if r.get("Record ID")]
                verified_rec_id = st.selectbox(
                    "✅ Piliin ang Eksaktong Baptismal Record na I-re-release:",
                    rec_id_opts,
                    format_func=lambda xid: next(
                        (
                            f"{r.get('Record ID')} — {r.get('Name of the Child')} (Baptized: {r.get('Date of Baptism')} • {r.get('Parish')} • Book {r.get('Book Number')} / Page {r.get('Page Number')})"
                            for r in matched_recs
                            if str(r.get("Record ID")) == xid
                        ),
                        xid,
                    ),
                    key=f"m_req_pick_rec_{sel_req_id}",
                )
                chosen_rec_obj = next((r for r in matched_recs if str(r.get("Record ID")) == verified_rec_id), matched_recs[0])
            else:
                st.warning("Walang eksaktong tugma sa auto-search. Subukan ang apelyido o ilagay ang Record ID sa kanan.")

            # STEP 3: AUTOMATIC LANDSCAPE CERTIFICATION PREVIEW + SELECT PARISH & RELEASE
            if chosen_rec_obj and verified_rec_id:
                st.markdown("#### 3️⃣ Automatic Certificate Preview & Release sa Napiling Parokya")
                next_cob_preview_id = cert_svc.generate_next_cob_certificate_id()
                today_ph_iso = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

                st.caption(
                    f"📜 **Automatic Official Issuance Template:** `Certification of Baptismal as of 2027 (A4 Landscape)` • "
                    f"🆔 **Next Certificate ID:** `{next_cob_preview_id}` • 🏅 **`Certified Issued by GAA`**"
                )
                st.markdown(
                    render_baptismal_certificate_html_preview(
                        record=chosen_rec_obj,
                        certificate_id=next_cob_preview_id,
                        issuance_date=today_ph_iso,
                        template_key="TEMPLATE_2027_CERTIFICATION_LANDSCAPE",
                        orientation="landscape",
                    ),
                    unsafe_allow_html=True,
                )

                rel_c1, rel_c2 = st.columns([1.2, 1.8])
                with rel_c1:
                    req_p_def = str(sel_req_obj.get("assigned_parish") or OFFICIAL_NINE_PARISHES[0]).strip()
                    p_def_idx = OFFICIAL_NINE_PARISHES.index(req_p_def) if req_p_def in OFFICIAL_NINE_PARISHES else 0
                    target_release_parish = st.selectbox(
                        "🏛️ Piliin ang Parokya na Pagpapasahan ng Certificate:",
                        OFFICIAL_NINE_PARISHES,
                        index=p_def_idx,
                        key=f"m_req_target_parish_{sel_req_id}",
                    )
                with rel_c2:
                    rev_notes = st.text_input(
                        "📝 Release Notes (Optional):",
                        placeholder="Hal. Verified from Master Registry — Certified Issued by GAA",
                        key=f"m_req_rev_notes_{sel_req_id}",
                    )

                b_rel, b_rj = st.columns([2.2, 1.0])
                with b_rel:
                    if st.button(
                        f"🏅 Release Certificate ({next_cob_preview_id} → {target_release_parish})",
                        type="primary",
                        use_container_width=True,
                        key=f"btn_simple_release_cert_{sel_req_id}",
                    ):
                        try:
                            cert_out = cert_svc.approve_and_release_certificate_for_request(
                                admin_account_id=account_id,
                                request_id=sel_req_id,
                                record_id=verified_rec_id,
                                orientation="landscape",
                                review_notes=rev_notes,
                                upload_to_drive=bool(drive_mgr is not None and drive_mgr.is_connected()),
                                template_key="TEMPLATE_2027_CERTIFICATION_LANDSCAPE",
                                target_parish_override=target_release_parish,
                                certified_issued_by="Certified Issued by GAA",
                            )
                            st.session_state["_m_last_released_cert_notice"] = (
                                f"✅ Na-release na ang Baptismal Certificate **`{cert_out['certificate_id']}`** "
                                f"(`{cert_out.get('certified_issued_by', 'Certified Issued by GAA')}`) "
                                f"para kay **{cert_out.get('child_name', chosen_rec_obj.get('Name of the Child', ''))}** "
                                f"at naipasa na sa **`{target_release_parish}`** (Date Released: `{cert_out.get('release_date', '')}`)!"
                            )
                            st.session_state["_m_last_released_cert_obj"] = {
                                "certificate_id": cert_out["certificate_id"],
                                "record": chosen_rec_obj,
                                "issuance_date": cert_out["issuance_date"],
                                "pdf_bytes": cert_out.get("pdf_bytes", b""),
                            }
                            st.rerun()
                        except Exception as ex:
                            st.error(redact_sensitive_text(ex))
                with b_rj:
                    if st.button("❌ Reject Request", use_container_width=True, key=f"btn_simple_reject_req_{sel_req_id}"):
                        temp_svc.reject_request(account_id, sel_req_id, rev_notes)
                        st.warning(f"Request `{sel_req_id}` rejected.")
                        st.rerun()

        if isinstance(st.session_state.get("_m_last_released_cert_obj"), dict):
            _lrc = st.session_state["_m_last_released_cert_obj"]
            _lrc_cid = str(_lrc.get("certificate_id") or "")
            _lrc_pdf = _lrc.get("pdf_bytes") or b""
            _lrc_rec = _lrc.get("record") or {}
            _lrc_img = (
                render_baptismal_certificate_image_bytes(
                    record=_lrc_rec,
                    certificate_id=_lrc_cid,
                    issuance_date=str(_lrc.get("issuance_date") or ""),
                    orientation="landscape",
                    template_key="TEMPLATE_2027_CERTIFICATION_LANDSCAPE",
                )
                if _lrc_rec
                else b""
            )
            with st.expander(f"🖨️ Print / Download Recently Released Certificate ({_lrc_cid})", expanded=True):
                _render_printable_certificate_or_image_modal(
                    pdf_bytes=bytes(_lrc_pdf),
                    image_bytes=bytes(_lrc_img),
                    title=_lrc_cid,
                    button_only=True,
                    orientation="landscape",
                )
                if _lrc_pdf:
                    st.download_button(
                        f"⬇️ Download Released Certificate PDF ({_lrc_cid}.pdf)",
                        data=bytes(_lrc_pdf),
                        file_name=f"{_safe_bap_slug(_lrc_cid)}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True,
                        key=f"dl_lrc_pdf_{_safe_bap_slug(_lrc_cid)}",
                    )

        st.divider()
        st.markdown("#### 📒 Official Baptismal Certificate Issuance Record Log (`COB-YYYYMMDD-0001` • `Certified Issued by GAA`)")
        iss_parish_flt = st.selectbox(
            "🏛️ Filter Issuance Record by Parish:",
            ["ALL"] + OFFICIAL_NINE_PARISHES,
            key="m_issuance_log_parish_flt",
        )
        iss_rows = cert_svc.list_issuance_records(parish_filter=iss_parish_flt)
        if not iss_rows:
            st.info("Wala pang naitatalang nai-release na Baptismal Certificate.")
        else:
            st.dataframe(iss_rows, use_container_width=True, hide_index=True)
            import pandas as _pd_iss
            iss_csv = _pd_iss.DataFrame(iss_rows).to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "📥 Download Certificate Issuance Record Log (.csv)",
                data=iss_csv,
                file_name=f"CTG_Baptismal_Certificate_Issuance_Log_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True,
                key="dl_m_bap_issuance_log_csv",
            )

    with tab_new_reg:
        st.subheader("✍️ Direct New Baptism Registration (9 Official Parishes)")
        st.info(
            "📌 **Auto-Populated Sacramental Certificate Template:** Pagka-encode ng bagong nabinyagan, awtomatikong mailalagay ang lahat ng 27 info sa napiling **Baptismal Certificate Template** at masa-save sa Google Drive!"
        )
        avail_tpl_map_m = cert_svc.get_available_templates()
        m_nt1, m_nt2, m_nt3 = st.columns([1.8, 1.0, 1.2])
        with m_nt1:
            _m_tpl_keys = list(avail_tpl_map_m.keys())
            _m_port_idx = _m_tpl_keys.index("TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT") if "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT" in _m_tpl_keys else 0
            sel_m_new_tpl = st.selectbox(
                "🎨 Pumili ng Baptismal Certificate Template para sa Bagong Nabinyagan:",
                _m_tpl_keys,
                index=_m_port_idx,
                format_func=lambda k: avail_tpl_map_m.get(k, k),
                key="m_new_bap_tpl_sel",
            )
        with m_nt2:
            sel_m_new_orient = st.radio(
                "📐 Certificate Layout:",
                ["portrait", "landscape"],
                horizontal=True,
                key="m_new_bap_orient_sel",
            )
        with m_nt3:
            st.write("")
            m_blank_tpl_b = build_official_baptismal_certificate_excel_template_bytes(template_key=sel_m_new_tpl)
            st.download_button(
                "📥 Download Official Template (.xlsx)",
                data=m_blank_tpl_b,
                file_name="CTG_Official_Baptismal_Certificate_Template_2027.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_m_new_blank_tpl_xlsx",
            )

        if st.session_state.get("_m_clear_form_notice"):
            st.success(st.session_state.pop("_m_clear_form_notice"))
        _m_up_rev = int(st.session_state.get("_reg_f_up_rev", 0) or 0)
        _render_ai_new_baptism_auto_encoder("reg_f")
        if st.button("🧹 Clear Form / Bagong I-e-encode (Burahin Lahat ng Naka-type)", use_container_width=True, key="btn_m_clear_bap_form_top"):
            _queue_clear_baptism_encoding_form("reg_f")
        with st.form("new_baptism_reg_form"):
            payload = _render_pdf_order_baptism_encoding_fields("reg_f", locked_parish=None)
            up_imgs = st.file_uploader(
                "📸 Upload Baptismal Images (Auto-name kasunod ng BC_120261123_174501_0019 → 0020.JPG+ & Diretso Save sa Google Drive → BOOK 9):",
                type=["jpg", "jpeg", "png", "webp", "pdf"],
                accept_multiple_files=True,
                key=f"reg_f_up_imgs_{_m_up_rev}",
            )
            if up_imgs:
                st.caption("✨ *Auto-Image Fixer Aktibo: Awtomatikong inaayos ang rotation, linaw, at sukat bago i-upload sa Google Drive.*")
            _mfs1, _mfs2 = st.columns(2)
            with _mfs1:
                _m_form_sig_up = st.file_uploader(
                    "✍️ Signature Image para sa Template (Optional — PNG/JPG):",
                    type=["png", "jpg", "jpeg"],
                    key=f"m_form_sig_img_up_{_m_up_rev}",
                )
            with _mfs2:
                _m_form_sig_txt = st.text_input(
                    "✍️ O I-type ang Signature Name (Calligraphic):",
                    value="",
                    placeholder="Hal. Msgr. Bella B. Benabice",
                    key="m_form_sig_txt_in",
                )
            ck_c1, ck_c2 = st.columns(2)
            with ck_c1:
                sync_drive = st.checkbox("Direktang I-encode sa Google Drive Workbook (`NEW BAPTISMS - YYYY`)", value=True)
            with ck_c2:
                auto_gen_cert_drive = st.checkbox("📜 Auto-Generate at Isama ang Populated Official 2027 Template sa Google Drive (Minsanan)", value=True)
            mb_c1, mb_c2 = st.columns([1.6, 1.2])
            with mb_c1:
                m_reg_submit = st.form_submit_button("📤 Register, Auto-Submit Template & Encode to Google Drive (Minsanan)", type="primary", use_container_width=True)
            with mb_c2:
                m_reg_preview = st.form_submit_button("👁️ Preview Certificate sa Napiling Template Bago I-save", use_container_width=True)

            if m_reg_preview:
                payload = _autofill_baptism_payload_from_uploaded_files(payload, up_imgs, locked_parish=None)
                st.session_state["_m_new_bap_preview_payload"] = dict(payload)
            if m_reg_submit:
                payload = _autofill_baptism_payload_from_uploaded_files(payload, up_imgs, locked_parish=None)
                img_list = []
                for uf in (up_imgs or []):
                    _eb, _en, _em, _ = enhance_uploaded_image_for_drive(
                        uf.getvalue(), uf.name, uf.type or "image/jpeg", document_mode=True
                    )
                    img_list.append({"bytes": _eb, "filename": _en, "mime_type": _em})
                _m_sig_b_sub = _m_form_sig_up.getvalue() if _m_form_sig_up is not None else b""
                _m_sig_t_sub = str(_m_form_sig_txt or payload.get("Officiating Priest") or payload.get("Cura Parocco") or "").strip()
                if auto_gen_cert_drive and str(payload.get("Name of the Child") or "").strip():
                    try:
                        _m_child_slug = _safe_bap_slug(payload.get("Name of the Child"), "New_Baptism")
                        _m_auto_tpl_pdf = render_baptismal_certificate_pdf(
                            record=payload,
                            certificate_id=f"CERT-{_m_child_slug}",
                            issuance_date=datetime.now().strftime("%Y-%m-%d"),
                            orientation=sel_m_new_orient,
                            template_key=sel_m_new_tpl,
                            signature_image_bytes=_m_sig_b_sub,
                            signature_text=_m_sig_t_sub,
                        )
                        if isinstance(_m_auto_tpl_pdf, (bytes, bytearray)) and len(_m_auto_tpl_pdf) > 0:
                            img_list.append({
                                "bytes": bytes(_m_auto_tpl_pdf),
                                "filename": f"Official_2027_Baptismal_Template_{_m_child_slug}.pdf",
                                "mime_type": "application/pdf",
                            })
                    except Exception:
                        pass
                try:
                    res = reg_svc.register_new_baptism(account_id, payload, uploaded_images=img_list, sync_to_drive_excel=sync_drive, upload_images_immediately_to_drive=True)
                    _res_rid = str((res or {}).get("record_id") or "")
                    _res_parish = str((res or {}).get("parish") or payload.get("Parish") or "")
                    _res_ws = str((res or {}).get("worksheet_name") or "")
                    cert_auto_res = None
                    if auto_gen_cert_drive and _res_rid:
                        cert_auto_res = cert_svc.generate_certificate(
                            actor_account_id=account_id,
                            record_id=_res_rid,
                            orientation=sel_m_new_orient,
                            upload_to_drive=sync_drive,
                            template_key=sel_m_new_tpl,
                        )
                    try:
                        _nb_rows = svc["db"].fetch_all(
                            """
                            SELECT record_id, payload_json, created_at
                            FROM new_baptism_registrations
                            WHERE UPPER(COALESCE(verification_status, '')) = 'APPROVED'
                              AND UPPER(COALESCE(workbook_update_status, '')) = 'SYNCED'
                            ORDER BY created_at DESC LIMIT 500
                            """
                        )
                        _nb_dicts = []
                        for _nr in (_nb_rows or []):
                            try:
                                _parsed_nb = json.loads(str(_nr.get("payload_json") or "{}"))
                                if not isinstance(_parsed_nb, dict):
                                    _parsed_nb = {}
                            except Exception:
                                _parsed_nb = {}
                            _parsed_nb["Record ID"] = str(_nr.get("record_id") or "")
                            _parsed_nb["created_at"] = str(_nr.get("created_at") or "")
                            _nb_dicts.append(_parsed_nb)
                        if _nb_dicts:
                            _yr_lbl = str(payload.get("Year of Baptism") or "2027").strip() or "2027"
                            _nb_xlsx = build_new_baptized_excel_bytes(_nb_dicts, year_label=_yr_lbl)
                            if sync_drive and drive_mgr is not None and drive_mgr.is_connected():
                                _root_fid = str(drive_mgr.config.get("root_folder_id") or "").strip()
                                if _root_fid:
                                    drive_mgr.upload_or_replace_file(
                                        _root_fid,
                                        f"NEW_BAPTIZED_RECORDS_{_yr_lbl}.xlsx",
                                        _nb_xlsx,
                                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                    )
                    except Exception:
                        pass
                    _safe_cert_meta = {}
                    if isinstance(cert_auto_res, dict):
                        _safe_cert_meta = {
                            "certificate_id": str(cert_auto_res.get("certificate_id") or ""),
                            "issuance_date": str(cert_auto_res.get("issuance_date") or ""),
                            "excel_bytes": cert_auto_res.get("excel_bytes") if isinstance(cert_auto_res.get("excel_bytes"), (bytes, bytearray)) else b"",
                        }
                    st.session_state["_m_new_bap_preview_payload"] = {
                        **payload,
                        "Record ID": _res_rid,
                        "_generated_cert": _safe_cert_meta,
                    }
                    _cert_id_msg = _safe_cert_meta.get("certificate_id", "")
                    _res_wb_st = str((res or {}).get("workbook_update_status") or "")
                    _res_ver_st = str((res or {}).get("verification_status") or "")
                    _m_img_fns = [x for x in ((res or {}).get("assigned_image_filenames") or []) if str(x).upper().startswith("BC_120261123_174501_")]
                    _m_img_note = f" • Google Drive BOOK 9 Image(s): `{', '.join(_m_img_fns)}`" if _m_img_fns else ""
                    if _res_ver_st == "Approved" and (_res_wb_st == "SYNCED" or not sync_drive):
                        st.success(
                            f"✅ Registered & Encoded! Record ID: `{_res_rid}` • Parish: `{_res_parish}` • Worksheet: `{_res_ws}`{_m_img_note}"
                            + (f" • Certificate ID: `{_cert_id_msg}`" if _cert_id_msg else "")
                        )
                    else:
                        st.warning(
                            f"⚠️ Na-stage ang `{_res_rid}` ngunit hindi pa ito kasama sa Official Records dahil hindi pa na-encode sa Google Drive (`{_res_wb_st}`). "
                            f"I-verify ang Google Drive Token sa App Settings at i-confirm sa Tab 4 (Parish Submissions)."
                        )
                except Exception as ex:
                    st.error(redact_sensitive_text(ex))

        if isinstance(st.session_state.get("_m_new_bap_preview_payload"), dict) and st.session_state.get("_m_new_bap_preview_payload"):
            try:
                m_prev_rec = dict(st.session_state.get("_m_new_bap_preview_payload") or {})
                m_prev_rid = str(m_prev_rec.get("Record ID") or "NEW-BAPTISM-PREVIEW")
                m_gen_c = m_prev_rec.get("_generated_cert")
                if not isinstance(m_gen_c, dict):
                    m_gen_c = {}
                m_cid = str(m_gen_c.get("certificate_id") or f"CERT-{m_prev_rid}")
                m_idate = str(m_gen_c.get("issuance_date") or datetime.now().strftime("%Y-%m-%d"))
                safe_m_cid = _safe_bap_slug(m_cid, "CERT_PREVIEW")
                safe_m_rid = _safe_bap_slug(m_prev_rid, "NEW_BAPTISM")
                st.markdown(f"#### 📜 Live Baptismal Certificate Preview (`{m_prev_rec.get('Name of the Child') or m_prev_rid}`)")
                _msig_c1, _msig_c2 = st.columns(2)
                with _msig_c1:
                    _m_sig_up = st.file_uploader("✍️ Mag-upload ng Signature Image (PNG/JPG — Auto-ilagay sa A4 Certificate):", type=["png", "jpg", "jpeg"], key=f"m_bap_sig_img_up_{_m_up_rev}")
                with _msig_c2:
                    _m_sig_txt = st.text_input("✍️ O I-type ang Signature Name (Calligraphic):", value=str(m_prev_rec.get("Cura Parocco") or "T. T. Abaquita"), key="m_bap_sig_txt_in")
                _m_sig_bytes = _m_sig_up.getvalue() if _m_sig_up is not None else b""
                st.markdown(
                    render_baptismal_certificate_html_preview(
                        record=m_prev_rec,
                        certificate_id=m_cid,
                        issuance_date=m_idate,
                        template_key=sel_m_new_tpl,
                        orientation=sel_m_new_orient,
                        signature_image_bytes=_m_sig_bytes,
                        signature_text=_m_sig_txt,
                    ),
                    unsafe_allow_html=True,
                )
                m_pdf_b = render_baptismal_certificate_pdf(
                    record=m_prev_rec,
                    certificate_id=m_cid,
                    issuance_date=m_idate,
                    orientation=sel_m_new_orient,
                    template_key=sel_m_new_tpl,
                    signature_image_bytes=_m_sig_bytes,
                    signature_text=_m_sig_txt,
                )
                m_xlsx_raw = m_gen_c.get("excel_bytes")
                if not isinstance(m_xlsx_raw, (bytes, bytearray)) or len(m_xlsx_raw) == 0:
                    m_xlsx_raw = build_official_baptismal_certificate_excel_template_bytes(
                        record=m_prev_rec,
                        certificate_id=m_cid,
                        issuance_date=m_idate,
                        template_key=sel_m_new_tpl,
                    )
                m_pdf_bytes = bytes(m_pdf_b) if isinstance(m_pdf_b, (bytes, bytearray)) else b""
                m_xlsx_bytes = bytes(m_xlsx_raw) if isinstance(m_xlsx_raw, (bytes, bytearray)) else b""
                mdl1, mdl2 = st.columns(2)
                with mdl1:
                    if m_pdf_bytes:
                        st.download_button(
                            f"⬇️ Download Official Baptismal Certificate PDF ({safe_m_cid}.pdf)",
                            data=m_pdf_bytes,
                            file_name=f"{safe_m_cid}_{safe_m_rid}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True,
                            key=f"dl_m_new_bap_cert_pdf_{safe_m_cid}",
                        )
                with mdl2:
                    if m_xlsx_bytes:
                        st.download_button(
                            f"⬇️ Download Populated Excel Certificate Template ({safe_m_cid}.xlsx)",
                            data=m_xlsx_bytes,
                            file_name=f"{safe_m_cid}_{safe_m_rid}.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            use_container_width=True,
                            key=f"dl_m_new_bap_cert_xlsx_{safe_m_cid}",
                        )
                m_img_bytes = render_baptismal_certificate_image_bytes(
                    record=m_prev_rec,
                    certificate_id=m_cid,
                    issuance_date=m_idate,
                    orientation=sel_m_new_orient,
                    template_key=sel_m_new_tpl,
                    signature_image_bytes=_m_sig_bytes,
                    signature_text=_m_sig_txt,
                )
                if m_img_bytes or m_pdf_bytes:
                    _render_printable_certificate_or_image_modal(
                        pdf_bytes=m_pdf_bytes,
                        image_bytes=bytes(m_img_bytes) if isinstance(m_img_bytes, (bytes, bytearray)) else b"",
                        title=str(m_prev_rec.get("Name of the Child") or m_cid),
                        button_only=True,
                    )
                if st.button(
                    "🧹 Clear & Mag-encode ng Susunod na Nabinyagan",
                    use_container_width=True,
                    key=f"btn_m_prev_clear_next_{safe_m_cid}",
                ):
                    _queue_clear_baptism_encoding_form("reg_f")
            except Exception as _m_prev_ex:
                st.error(f"⚠️ Certificate preview/download error: {redact_sensitive_text(_m_prev_ex)}")

    with tab_cert_gen:
        st.subheader("📜 Official Baptismal Certificate Generator & Archive")
        _tpl_land_url = OFFICIAL_2027_TEMPLATE_DRIVE_LINKS.get("TEMPLATE_2027_CERTIFICATION_LANDSCAPE", "")
        _tpl_port_url = OFFICIAL_2027_TEMPLATE_DRIVE_LINKS.get("TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT", "")
        st.success(
            "☁️ **Official 2027 Baptismal Templates (Auto-Linked sa Google Drive):**\n"
            f"- 🏅 **Official Issuance Template (A4 Landscape — Auto-Used on Release):** [Certification of Baptismal as of 2027]({_tpl_land_url})\n"
            f"- 📄 **Official Registry Template (A4 Portrait):** [Official Sacramental Baptismal Registry as of 2027]({_tpl_port_url})"
        )

        with st.expander("☁️ 1. Sacramental Certificate Template Manager (Download, I-save sa Google Drive, o Palitan ng Custom Template)", expanded=True):
            st.caption(
                "Lahat ng Baptismal Certificate Templates ay naka-save sa **Google Drive** upang hindi mapuno at hindi bumagal ang system. "
                "Maaari mong i-download ang ready-made template (`CTG_Official_Baptismal_Certificate_Template_2027.xlsx`), i-save ito sa Google Drive, "
                "o mag-upload ng sarili mong template (`.xlsx` na may `{{Name of the Child}}`, `{{Date of Baptism}}`, atbp. o background image `.png`/`.jpg`) para magamit sa buong app!"
            )
            tm_c1, tm_c2, tm_c3 = st.columns([1.3, 1.3, 1.4])
            official_tpl_xlsx_bytes = build_official_baptismal_certificate_excel_template_bytes()
            with tm_c1:
                st.download_button(
                    "📥 Download Official Certificate Template (.xlsx)",
                    data=official_tpl_xlsx_bytes,
                    file_name="CTG_Official_Baptismal_Certificate_Template_2027.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    use_container_width=True,
                    key="dl_master_official_bap_tpl_xlsx",
                )
            with tm_c2:
                if st.button("☁️ I-save ang Official Template Direkta sa Google Drive", use_container_width=True, key="btn_push_official_tpl_drive"):
                    try:
                        up_t_res = cert_svc.upload_template_to_drive(
                            official_tpl_xlsx_bytes,
                            "CTG_Official_Baptismal_Certificate_Template_2027.xlsx",
                        )
                        st.success(f"✅ Na-save sa Google Drive! [Buksan sa Google Drive]({(up_t_res or {}).get('view_url', '')})")
                    except Exception as ex:
                        st.error(redact_sensitive_text(ex))
            with tm_c3:
                custom_tpl_up = st.file_uploader(
                    "📤 Mag-upload / Magpalit ng Custom Template sa Google Drive (.xlsx, .png, .jpg):",
                    type=["xlsx", "png", "jpg", "jpeg"],
                    key="up_custom_bap_tpl_drive",
                )
                if custom_tpl_up is not None and st.button("🚀 I-upload ang Custom Template sa Google Drive", type="primary", use_container_width=True, key="btn_up_custom_tpl_drive"):
                    try:
                        c_res = cert_svc.upload_template_to_drive(
                            custom_tpl_up.read(),
                            custom_tpl_up.name,
                            mime_type=custom_tpl_up.type or "application/octet-stream",
                        )
                        st.success(f"✅ Na-upload na ang `{custom_tpl_up.name}` sa Google Drive at magagamit na sa Template Selector! [Buksan]({(c_res or {}).get('view_url', '')})")
                        st.rerun()
                    except Exception as ex:
                        st.error(redact_sensitive_text(ex))

        st.markdown("#### 🎨 2. Generate, Preview & Print Baptismal Certificate Copy (Pumili ng Record at Template)")
        avail_tpls_cg = cert_svc.get_available_templates()
        cg_c1, cg_c2, cg_c3 = st.columns([1.4, 1.6, 1.0])
        with cg_c1:
            rec_id_in = st.text_input("Enter Record ID o Huling Number (hal. 743 o HIST-00743 o BAP-2026-...):")
        with cg_c2:
            cg_tpl_sel = st.selectbox(
                "🎨 Pumili ng Baptismal Certificate Template (Para Makita Kung Maayos):",
                list(avail_tpls_cg.keys()),
                format_func=lambda k: avail_tpls_cg.get(k, k),
                key="cg_template_selector",
            )
        with cg_c3:
            orient = st.radio("Layout Orientation:", ["landscape", "portrait"], horizontal=True)

        heading_in = st.text_input("Certificate Heading:", value="CERTIFICATE OF BAPTISM")
        wording_in = st.text_area(
            "Certificate Wording:",
            value="This is to certify that the person named below received the Sacrament of Christian Baptism according to the rites of the Church of the Temple of God.",
        )
        cg_opt1, cg_opt2 = st.columns(2)
        with cg_opt1:
            is_reissue = st.checkbox("Mark as Reissued Certificate")
            reissue_why = st.text_input("Reissue Reason (Required if Reissued):") if is_reissue else ""
        with cg_opt2:
            up_cert_drive = st.checkbox("Upload Private PDF & Excel Certificate to Google Drive (`GENERATED CERTIFICATES/<year>/`)", value=True)

        if rec_id_in.strip():
            resolved_preview_id = resolve_quick_record_id(rec_id_in.strip())
            preview_rec_obj = hist_svc.get_record_by_id(resolved_preview_id)
            if preview_rec_obj:
                st.markdown(f"##### 👁️ Live Preview sa Napiling Template: `{resolved_preview_id}` — **{escape_html_text(preview_rec_obj.get('Name of the Child', ''))}**")
                st.markdown(
                    render_baptismal_certificate_html_preview(
                        record=preview_rec_obj,
                        certificate_id=f"PREVIEW-{resolved_preview_id}",
                        issuance_date=datetime.now().strftime("%Y-%m-%d"),
                        template_key=cg_tpl_sel,
                        orientation=orient,
                        custom_heading=heading_in,
                        custom_wording=wording_in,
                    ),
                    unsafe_allow_html=True,
                )

        if st.button("🖨️ Generate, Save to Google Drive & Print Official Certificate (PDF & Excel)", type="primary") and rec_id_in.strip():
            try:
                cert_res = cert_svc.generate_certificate(
                    account_id,
                    resolve_quick_record_id(rec_id_in.strip()),
                    orientation=orient,
                    is_reissue=is_reissue,
                    reissue_reason=reissue_why,
                    custom_heading=heading_in,
                    custom_wording=wording_in,
                    upload_to_drive=up_cert_drive,
                    template_key=cg_tpl_sel,
                )
                _cg_cid = str((cert_res or {}).get("certificate_id") or "CTG-CERT")
                _cg_safe_cid = _safe_bap_slug(_cg_cid, "CTG_CERT")
                _cg_status = str((cert_res or {}).get("issuance_status") or "ORIGINAL")
                _cg_pdf_b = (cert_res or {}).get("pdf_bytes") or b""
                _cg_rid = str((cert_res or {}).get("record_id") or "")
                _cg_idate = str((cert_res or {}).get("issuance_date") or datetime.now().strftime("%Y-%m-%d"))
                _cg_xlsx_b = (cert_res or {}).get("excel_bytes")
                if not isinstance(_cg_xlsx_b, (bytes, bytearray)) or len(_cg_xlsx_b) == 0:
                    _cg_xlsx_b = build_official_baptismal_certificate_excel_template_bytes(
                        record=hist_svc.get_record_by_id(_cg_rid) if _cg_rid else {},
                        certificate_id=_cg_cid,
                        issuance_date=_cg_idate,
                        template_key=cg_tpl_sel,
                    )
                st.success(f"✅ Generated Certificate `{_cg_cid}` ({_cg_status}) using template `{avail_tpls_cg.get(cg_tpl_sel, cg_tpl_sel)}`!")
                g_dl1, g_dl2 = st.columns(2)
                with g_dl1:
                    if isinstance(_cg_pdf_b, (bytes, bytearray)) and len(_cg_pdf_b) > 0:
                        st.download_button(
                            "⬇️ Download Certificate PDF",
                            data=bytes(_cg_pdf_b),
                            file_name=f"{_cg_safe_cid}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True,
                            key=f"dl_cg_bap_cert_pdf_{_cg_safe_cid}",
                        )
                with g_dl2:
                    if isinstance(_cg_xlsx_b, (bytes, bytearray)) and len(_cg_xlsx_b) > 0:
                        st.download_button(
                            "⬇️ Download Populated Excel Certificate (.xlsx)",
                            data=bytes(_cg_xlsx_b),
                            file_name=f"{_cg_safe_cid}.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            use_container_width=True,
                            key=f"dl_cg_bap_cert_xlsx_{_cg_safe_cid}",
                        )
                if isinstance(_cg_pdf_b, (bytes, bytearray)) and len(_cg_pdf_b) > 0:
                    _render_printable_certificate_or_image_modal(pdf_bytes=bytes(_cg_pdf_b), title=_cg_cid)
            except Exception as ex:
                st.error(redact_sensitive_text(ex))

        st.divider()
        st.markdown("#### 🗂️ Generated Certificates Archive")
        certs_list = cert_svc.list_certificates(actor_account_id=account_id)
        st.dataframe(certs_list, use_container_width=True, hide_index=True)

    with tab_admin_suite:
        st.subheader("⚙️ Administration, Temporary Access & Security Audit")
        adm_sub_opts = [
            "⏳ Temporary Access",
            "👥 User Management",
            "☁️ Google Drive Storage",
            "📋 Audit Logs",
            "⚙️ Security Settings",
        ]
        _default_adm_idx = 0
        for _ai, _al in enumerate(adm_sub_opts):
            if _bap_side_sel and _bap_side_sel.lower() in _al.lower():
                _default_adm_idx = _ai
                break
        picked_adm_view = st.radio(
            "Administration Section:",
            adm_sub_opts,
            index=_default_adm_idx,
            horizontal=True,
            key="bap_adm_suite_radio",
        )
        st.divider()
        if "Temporary Access" in picked_adm_view:
            st.markdown("#### ⏳ Temporary Record Access Grants for Parish Leader Admins")
            active_grants = temp_svc.list_active_grants()
            if active_grants:
                st.dataframe(active_grants, use_container_width=True, hide_index=True)
            else:
                st.info("Wala pang aktibong temporary record access grant sa kasalukuyan.")
        elif "User Management" in picked_adm_view:
            st.markdown("#### 👥 Official Baptismal System Accounts (1 Master Admin + 9 Parish Leader Admins — Hong Kong Excluded)")
            all_accs = svc["db"].fetch_all(
                "SELECT account_id, username, full_name, role, assigned_parish, is_active, updated_at FROM baptismal_accounts ORDER BY role ASC, assigned_parish ASC"
            )
            st.dataframe(all_accs, use_container_width=True, hide_index=True)
        elif "Google Drive Storage" in picked_adm_view:
            st.markdown("#### ☁️ Connected Google Drive Storage (`CTG BAPTISMAL RECORDS`)")
            st.markdown(
                f"- **Root Folder (`CTG BAPTISMAL RECORDS`):** [Buksan sa Google Drive](https://drive.google.com/drive/folders/{DEFAULT_BAPTISMAL_ROOT_FOLDER_ID}) (`{DEFAULT_BAPTISMAL_ROOT_FOLDER_ID}`)\n"
                f"- **Master Workbook (`OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`):** [Buksan sa Google Drive](https://drive.google.com/file/d/{DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID}/view) (`{DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID}`)"
            )
            from baptismal.config import KNOWN_BAPTISMAL_SUBFOLDER_IDS
            folder_rows = [
                {"Folder Name": k, "Drive Folder ID": v, "Drive URL": f"https://drive.google.com/drive/folders/{v}"}
                for k, v in KNOWN_BAPTISMAL_SUBFOLDER_IDS.items()
            ]
            st.dataframe(folder_rows, use_container_width=True, hide_index=True)
        elif "Audit Logs" in picked_adm_view:
            st.markdown("#### 📋 Security & Operational Audit Trail")
            events = audit_svc.list_events(limit=150)
            st.dataframe(events, use_container_width=True, hide_index=True)
        else:
            st.markdown("#### ⚙️ Security Settings & Encryption Status")
            st.success(
                "🔒 **Defense-in-Depth Active:**\n"
                "- **Master Admin Authentication:** 120,000-iteration PBKDF2-HMAC-SHA256 (`ctg.Baptismal.admin`)\n"
                "- **At-Rest Database Encryption:** `CTG_ENC_V1` Encrypt-then-MAC (AES-CTR-256 + HMAC-SHA256)\n"
                "- **Google Drive Visibility:** Compatible with `Restricted` private folders & files via authenticated Drive credentials\n"
                "- **Parish Isolation:** 9 Official Philippine Parishes strictly isolated server-side (Hong Kong Parish excluded)"
            )

    with tab_bap_sys_info:
        st.subheader("⚙️ Baptismal System Information & Storage (Master Admin Exclusive)")
        st.caption("Peer navigation panel beside **⚙️ Administration & Security** — Master Admin account info, Historical Google Drive folders, Master Baptismal Excel upload, and synchronization status.")
        with st.expander("⚙️ Baptismal System Information & Storage", expanded=False):
            bap_stats_info = hist_svc.get_dashboard_statistics(actor_account_id=account_id)
            dyn_imported_count = int(bap_stats_info.get("total_historical", 0))
            last_bap_sync_str = st.session_state.get("bap_last_drive_sync_ts", "Active (Local & Google Drive Repository Ready)")

            st.markdown("##### A. Account Information")
            st.markdown(
                f"- **Signed in as:** `ctg.Baptismal.admin` (`{escape_html_text(str(current_user.get('role', 'Master Admin')))}`)"
            )
            st.divider()
            from baptismal.config import get_google_drive_config, save_sacramental_drive_links_config
            cur_bap_drv = get_google_drive_config()
            act_bap_root = cur_bap_drv.get("root_folder_id") or DEFAULT_BAPTISMAL_ROOT_FOLDER_ID
            act_bap_wb = cur_bap_drv.get("workbook_file_id") or DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID
            act_bap_up = cur_bap_drv.get("upload_folder_id") or act_bap_root
            act_bap_cert = cur_bap_drv.get("certificates_folder_id") or act_bap_root

            st.markdown("##### B. Google Drive")
            st.markdown(
                f"- **CTG Baptismal Records Drive Folder:** [https://drive.google.com/drive/folders/{act_bap_root}](https://drive.google.com/drive/folders/{act_bap_root})\n"
                f"- **New Baptism Uploads Folder (`BOOK 9` — `BC_120261123_174501_XXXX.JPG`):** [https://drive.google.com/drive/folders/{act_bap_up}](https://drive.google.com/drive/folders/{act_bap_up})\n"
                f"- **Generated Certificates Folder (Zero App Storage):** [https://drive.google.com/drive/folders/{act_bap_cert}](https://drive.google.com/drive/folders/{act_bap_cert})"
            )
            st.divider()
            st.markdown("##### C. Master Baptismal Excel & Direct Workbook Upload")
            st.markdown(
                f"- **Master Baptismal Excel:** [https://drive.google.com/file/d/{act_bap_wb}/view](https://drive.google.com/file/d/{act_bap_wb}/view)"
            )
            dash_up = st.file_uploader(
                "O i-upload nang direkta ang OVERALL BAPTISMAL CERTIFICATE LIST.xlsx:",
                type=["xlsx"],
                key="dash_quick_xlsx_up",
            )
            if dash_up and st.button("📥 I-load ang Historical Records Ngayon", type="primary", key="bap_info_load_xlsx_btn"):
                cnt = hist_svc.import_sheet1_from_excel_bytes(dash_up.read())
                st.success(f"✅ Na-load ang {cnt} historical records!")
                st.rerun()

            if str(current_user.get("role", "")) == "Master Admin":
                with st.form("bap_drive_storage_links_settings_form"):
                    st.markdown("###### 🔗 Configure Baptismal Google Drive Upload Links (Para Hindi Mapuno ang App Storage)")
                    bc1, bc2 = st.columns(2)
                    with bc1:
                        in_bap_root = st.text_input("📁 Baptismal Root Folder Link / ID:", value=f"https://drive.google.com/drive/folders/{act_bap_root}")
                        in_bap_up = st.text_input("📤 New Baptism Images Upload Folder Link / ID:", value=f"https://drive.google.com/drive/folders/{act_bap_up}")
                    with bc2:
                        in_bap_wb = st.text_input("📗 Master Baptismal Excel Link / ID:", value=f"https://drive.google.com/file/d/{act_bap_wb}/view")
                        in_bap_cert = st.text_input("📜 Generated Baptismal Certificates Folder Link / ID:", value=f"https://drive.google.com/drive/folders/{act_bap_cert}")
                    if st.form_submit_button("💾 Save Baptismal Google Drive Upload Links", type="primary", use_container_width=True):
                        save_sacramental_drive_links_config({
                            "BAPTISMAL_ROOT_FOLDER_ID": in_bap_root,
                            "BAPTISMAL_WORKBOOK_FILE_ID": in_bap_wb,
                            "BAPTISMAL_UPLOAD_FOLDER_ID": in_bap_up,
                            "BAPTISMAL_CERTIFICATES_FOLDER_ID": in_bap_cert,
                        })
                        st.cache_resource.clear()
                        st.success("✅ Na-save na ang Google Drive Upload Links para sa Baptismal Certificates!")
                        st.rerun()
                if st.button("🧹 Linisin ang Local App Storage (Clear Pushed File Blobs & Local Backups)", use_container_width=True, key="bap_clean_local_storage_btn"):
                    clean_res = svc["backup"].cleanup_local_sacramental_storage()
                    st.success(f"✅ Nalinis na ang local storage ({clean_res['pruned_backups']} backups pruned, {clean_res['removed_local_files']} temp files removed)!")
                _chk_clr_bap_test = st.checkbox(
                    "⚠️ Kumpirmahin: Burahin lahat ng New Baptism Test Uploads, Pending Submissions & Requests (Hindi gagalawin ang Historical BOOK 1–9)",
                    value=False,
                    key="chk_confirm_clear_bap_test_uploads",
                )
                _chk_clr_drv_test = st.checkbox(
                    "☁️ Isama rin sa paglilinis ang mga na-upload na test files sa Google Drive (`NEW BAPTISM IMAGES/2027`, `GENERATED CERTIFICATES/2027`, at `NEW_BAPTIZED_RECORDS_2027.xlsx` — Hindi gagalawin ang BOOK 1–9)",
                    value=False,
                    key="chk_confirm_clear_bap_drive_test_uploads",
                )
                if st.button(
                    "🗑️ Burahin Lahat ng Test Baptismal Uploads & Pending Queue (Reset to Clean)",
                    use_container_width=True,
                    disabled=(not _chk_clr_bap_test),
                    key="btn_clear_all_bap_test_uploads",
                ):
                    _trashed_drv_cnt = 0
                    if _chk_clr_drv_test and drive_mgr is not None and drive_mgr.is_connected():
                        try:
                            _drv_rows = svc["db"].fetch_all(
                                "SELECT drive_file_id FROM drive_file_mappings WHERE COALESCE(drive_file_id, '') != ''"
                            )
                            _cert_rows = svc["db"].fetch_all(
                                "SELECT drive_file_id FROM generated_certificates WHERE COALESCE(drive_file_id, '') != ''"
                            )
                            _fids_to_trash = {
                                str(r.get("drive_file_id") or "").strip()
                                for r in ((_drv_rows or []) + (_cert_rows or []))
                                if str(r.get("drive_file_id") or "").strip()
                            }
                            for _tfid in _fids_to_trash:
                                try:
                                    if drive_mgr.trash_file(_tfid):
                                        _trashed_drv_cnt += 1
                                except Exception:
                                    pass
                            _root_f = str(drive_mgr.config.get("root_folder_id") or "").strip()
                            if _root_f:
                                for _rf_item in (drive_mgr.search_files_in_folder(_root_f, ["NEW_BAPTIZED_RECORDS_2027.xlsx"], page_size=5) or []):
                                    if str(_rf_item.get("name") or "") == "NEW_BAPTIZED_RECORDS_2027.xlsx":
                                        try:
                                            if drive_mgr.trash_file(str(_rf_item.get("id") or "")):
                                                _trashed_drv_cnt += 1
                                        except Exception:
                                            pass
                        except Exception:
                            pass
                    for _t_rm in (
                        "new_baptism_registrations",
                        "staged_registration_files",
                        "certificate_requests",
                        "generated_certificates",
                        "drive_file_mappings",
                        "workbook_update_logs",
                        "temporary_access_grants",
                        "generated_marriage_certificates",
                    ):
                        try:
                            svc["db"].execute(f"DELETE FROM {_t_rm}")
                        except Exception:
                            pass
                    try:
                        svc["db"].execute("DELETE FROM marriage_records WHERE source_type = 'NEW_REGISTRATION'")
                    except Exception:
                        pass
                    st.session_state.pop("_m_new_bap_preview_payload", None)
                    st.session_state.pop("_p_new_bap_live_preview_payload", None)
                    st.session_state.pop("_active_printable_cert", None)
                    st.success(
                        "✅ Malinis na! Nabura na lahat ng test Baptismal uploads, pending queue, at generated test certificates"
                        + (f" (+ {_trashed_drv_cnt} test file(s) moved to Google Drive Trash)." if _trashed_drv_cnt else ".")
                    )
                    st.rerun()
            st.divider()
            st.markdown("##### D. Record Synchronization")
            st.markdown(
                f"- **Sync Status:** Connected & Active | **Total Historical Records from Google Drive:** **{dyn_imported_count:,}** imported records | **Last Sync:** `{escape_html_text(str(last_bap_sync_str))}`"
            )
            if st.button(f"🔄 Manual Sync Historical Records from Google Drive ({dyn_imported_count:,} Records)", use_container_width=True, type="primary", key="bap_top_sync_drive_btn"):
                with st.spinner("Binabasa ang OVERALL BAPTISMAL CERTIFICATE LIST.xlsx mula sa Google Drive..."):
                    ok_s, cnt_s, msg_s = hist_svc.auto_sync_from_drive_or_disk(drive_mgr, force=True)
                    if ok_s:
                        st.session_state["bap_last_drive_sync_ts"] = datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")
                        st.success(f"✅ {msg_s}")
                        st.rerun()
                    else:
                        st.warning(redact_sensitive_text(msg_s))
            st.divider()
            st.markdown("##### E. Account Actions")
            if st.button("🔒 Sign Out / Logout (CTG BAPTISMAL RECORDS)", use_container_width=True, key="bap_sign_out_btn"):
                auth_svc.logout(current_user)
                st.session_state.pop("bap_master_authenticated", None)
                st.session_state.pop("bap_auth_user", None)
                st.rerun()


if __name__ == "__main__":
    st.set_page_config(
        page_title="CTG BAPTISMAL RECORDS",
        page_icon="⛪",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    render_baptismal_portal(embedded_in_hub=False)