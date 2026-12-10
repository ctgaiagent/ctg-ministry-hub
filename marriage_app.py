# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
marriage_app.py — CTG Marriage Records & Certification System (Master Admin Only)
=================================================================================
- Strictly restricted to Master Admin (Parish Leader Admins are blocked at both UI and server layers).
- Connects to Google Drive folder CTG MARRIAGE CERTIFICATE (1QTvhE_zJ52TBAgdgVlybVH5UODbdAA2A),
  MARRIAGE CERT.xlsx (1cG0_neGpx89MGYK4iGKhoFJ240R_SGRy), and MARRIAGE CERTIFICATE JPEG
  (1TUDlzDi-LCjxmxYorg099cs-uJlyJPzq).
- Shares the Master Admin vault gate (ctg.Baptismal.admin verified against PBKDF2-HMAC-SHA256 hash)
  with CTG BAPTISMAL RECORDS so the Master Admin can switch seamlessly between Baptismal & Marriage.
"""

import base64
import io
import os
import re
import time as _time_mod
from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from baptismal.authentication import verify_password_pbkdf2
from baptismal.image_archive import render_image_preview_bytes
from baptismal.validation import escape_html_text
from baptismal.config import (
    MASTER_ADMIN_BAPTISMAL_DISPLAY_USERNAME,
    MASTER_ADMIN_BAPTISMAL_PW_HASH,
    MASTER_ADMIN_BAPTISMAL_USERNAME,
    OFFICIAL_NINE_PARISHES,
    THEME_GOLD,
    THEME_NAVY,
    THEME_NAVY_DARK,
)
from baptismal_app import (
    _BAP_SERVICES_VERSION,
    _get_baptismal_services,
    _resolve_or_provision_hub_synced_user,
)
from marriage.certificates import (
    generate_and_archive_marriage_certificate,
    list_generated_marriage_certificates,
)
from marriage.config import (
    DEFAULT_MARRIAGE_FOLDER_URL,
    DEFAULT_MARRIAGE_IMAGES_FOLDER_ID,
    DEFAULT_MARRIAGE_IMAGES_FOLDER_URL,
    DEFAULT_MARRIAGE_ROOT_FOLDER_ID,
    DEFAULT_MARRIAGE_WORKBOOK_FILE_ID,
    DEFAULT_MARRIAGE_WORKBOOK_URL,
)
from marriage.records import (
    confirm_marriage_image_link,
    import_marriage_records_from_excel_bytes,
    parse_mc_filename,
    ensure_marriage_tables,
    get_marriage_dashboard_metrics,
    get_marriage_record_by_id,
    inspect_or_sync_large_marriage_workbook,
    register_new_marriage_record,
    resolve_quick_marriage_id,
    search_marriage_records,
    sync_records_from_marriage_jpeg_folder,
)


def _inject_marriage_theme_css() -> None:
    st.markdown(
        """
        <style>
        .mar-hero {
            background-color: #10213D;
            color: #F8FAFC;
            padding: 1.15rem 1.4rem;
            border-radius: 10px;
            border: 1px solid #34445E;
            border-left: 4px solid #D4A640;
            margin-bottom: 1rem;
        }
        .mar-hero h2 {
            color: #F8FAFC !important;
            margin: 0 0 0.25rem 0 !important;
            font-size: 1.12rem !important;
            font-weight: 800 !important;
        }
        .mar-gold-badge {
            display: inline-block;
            background-color: #422006;
            color: #F2D58A;
            border: 1px solid #D4A640;
            font-weight: 800;
            font-size: 0.72rem;
            padding: 0.18rem 0.65rem;
            border-radius: 999px;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .mar-card {
            background-color: #17243A;
            color: #F8FAFC;
            border-radius: 10px;
            padding: 1rem 1.15rem;
            border: 1px solid #34445E;
            border-top: 3px solid #D4A640;
            margin-bottom: 0.85rem;
        }
        .mar-kpi {
            background-color: #142747;
            border: 1px solid #34445E;
            border-top: 3px solid #D4A640;
            border-radius: 10px;
            padding: 0.8rem 1rem;
        }
        .mar-kpi-label {
            font-size: 0.73rem;
            color: #AAB7CA;
            font-weight: 700;
            text-transform: uppercase;
        }
        .mar-kpi-val {
            font-size: 1.28rem;
            color: #F8FAFC;
            font-weight: 800;
            margin-top: 0.15rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_printable_marriage_certificate_or_image_modal(
    pdf_bytes: bytes = b"",
    image_bytes: bytes = b"",
    title: str = "CTG Marriage Certificate Print",
) -> None:
    """Renders an inline PDF/Image viewer with a 1-click browser Print dialog button (matching Baptismal printing)."""
    if pdf_bytes:
        b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
        components.html(
            f"""
            <div style="margin-bottom:8px;">
                <button onclick="const w=window.open('');w.document.write('<iframe src=\'data:application/pdf;base64,{b64_pdf}\' style=\'width:100%;height:100vh;border:none;\'></iframe>');setTimeout(()=>w.print(),700);"
                        style="background:#0F2C59;color:#FFFFFF;border:2px solid #D4AF37;padding:8px 18px;border-radius:8px;font-weight:700;cursor:pointer;width:100%;">
                    🖨️ Print Official Certificate Now ({escape_html_text(title)})
                </button>
            </div>
            <iframe src="data:application/pdf;base64,{b64_pdf}" width="100%" height="580" style="border:1px solid #CBD5E1;border-radius:8px;"></iframe>
            """,
            height=640,
        )
    elif image_bytes:
        b64_img = base64.b64encode(image_bytes).decode("ascii")
        components.html(
            f"""
            <div style="margin-bottom:8px;">
                <button onclick="const w=window.open('');w.document.write('<img src=\'data:image/jpeg;base64,{b64_img}\' style=\'max-width:100%;\'/>');setTimeout(()=>w.print(),400);"
                        style="background:#0F2C59;color:#FFFFFF;border:2px solid #D4AF37;padding:8px 18px;border-radius:8px;font-weight:700;cursor:pointer;width:100%;">
                    🖨️ Print Marriage Certificate File Now ({escape_html_text(title)})
                </button>
            </div>
            """,
            height=55,
        )


def _render_marriage_drive_file_embed_fallback(drive_file_id: str, filename: str, record_id: str = "") -> None:
    """Renders a live Google Drive Marriage Certificate file preview iframe + direct Print/Open button."""
    if not drive_file_id:
        return
    preview_url = f"https://drive.google.com/file/d/{drive_file_id}/preview"
    view_url = f"https://drive.google.com/file/d/{drive_file_id}/view"
    lbl = f"{record_id} — {filename}" if record_id else filename
    st.markdown(
        f"🖼️ **Marriage Certificate File: `{escape_html_text(lbl)}`** — "
        f"[🖨️ Buksan at I-print ang Marriage Certificate File sa Google Drive]({view_url})"
    )
    components.html(
        f'<iframe src="{preview_url}" width="100%" height="540" style="border:2px solid #D4AF37;border-radius:10px;background:#0F2C59;" allow="autoplay"></iframe>',
        height=555,
    )


def _render_inline_pdf_print_component(pdf_bytes: bytes, label: str = "Print Official Marriage Certificate") -> None:
    _render_printable_marriage_certificate_or_image_modal(pdf_bytes=pdf_bytes, title=label)


def _normalize_valid_image_bytes(raw_bytes: Optional[bytes]) -> Optional[bytes]:
    """
    Validates raw_bytes with PIL.Image.open and returns normalized RGB JPEG bytes.
    Returns None safely (never raises PIL.UnidentifiedImageError) if raw_bytes is
    empty, an HTML error/login page, PDF, or an unsupported/corrupted image format.
    """
    if not raw_bytes or not isinstance(raw_bytes, (bytes, bytearray)):
        return None
    head = bytes(raw_bytes[:512]).lstrip().lower()
    if head.startswith(b"<!doctype") or head.startswith(b"<html") or b"<html" in head:
        return None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw_bytes)) as im:
            im.load()
            rgb = im.convert("RGB")
            out = io.BytesIO()
            rgb.save(out, format="JPEG", quality=90)
            return out.getvalue()
    except Exception:
        return None


def _render_inline_image_print_button(img_b64: str, mime: str, title: str) -> None:
    safe_title = re.sub(r"[^a-zA-Z0-9 _.-]", "", title or "Marriage Contract")
    html_code = f"""
    <div style="margin:4px 0;">
      <button onclick="printMarImg()" style="
        background: #0F2C59;
        color: #FFFFFF;
        border: 1.5px solid #D4AF37;
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 700;
        cursor: pointer;
        width: 100%;
        font-size: 13px;">
        🖨️ Print Scanned Marriage Certificate ({safe_title[:28]})
      </button>
    </div>
    <script>
    function printMarImg() {{
      const win = window.open('', '_blank');
      if (!win) return;
      win.document.write(`
        <html>
          <head><title>{safe_title}</title>
          <style>
            @page {{ size: auto; margin: 8mm; }}
            body {{ margin: 0; display: flex; justify-content: center; align-items: center; }}
            img {{ max-width: 100%; max-height: 96vh; object-fit: contain; }}
          </style>
          </head>
          <body>
            <img src="data:{mime};base64,{img_b64}" onload="window.focus(); window.print();" />
          </body>
        </html>
      `);
      win.document.close();
    }}
    </script>
    """
    components.html(html_code, height=48)



def _render_parish_leader_marriage_dashboard(parish_name: str, db: Any, drive_mgr: Any) -> None:
    """Dedicated Marriage Certificate Portal for the 9 Official Philippine Parish Leaders Admin (Hong Kong Excluded),
    mirroring the Baptismal Parish Leader Admin workflow with 3 A4 Portrait Templates + Signature Upload."""
    from baptismal.config import is_excluded_parish, normalize_official_nine_parish
    from templates.marriage_certificate import (
        OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES,
        render_marriage_certificate_html_preview,
        render_marriage_certificate_pdf,
    )

    if is_excluded_parish(parish_name):
        st.error(
            "⛔ **Hong Kong Parish is Excluded:** Ang Marriage Certificate System ay para lamang sa **9 Official Philippine Parishes** "
            f"({', '.join(OFFICIAL_NINE_PARISHES)})."
        )
        return

    try:
        norm_p = normalize_official_nine_parish(parish_name)
    except Exception:
        norm_p = OFFICIAL_NINE_PARISHES[0]

    st.markdown(
        f"""
        <div class="mar-hero">
            <span class="mar-gold-badge">💍 Parish Leader Admin Marriage Portal • {escape_html_text(norm_p)}</span>
            <h2>💍 CTG MARRIAGE CERTIFICATES — {escape_html_text(norm_p)}</h2>
            <p style="margin:0;opacity:0.92;font-size:0.90rem;">
                Mag-encode ng bagong ikinasal, pumili ng A4 Portrait Template, mag-upload ng Signature, at mag-preview/mag-print ng Marriage Certificate para sa <b>{escape_html_text(norm_p)}</b>.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Ensure marriage_certificate_requests table exists for Parish Leader Admin requests (same workflow as Baptismal)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS marriage_certificate_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT UNIQUE NOT NULL,
            parish TEXT NOT NULL,
            husband_name TEXT NOT NULL,
            wife_name TEXT NOT NULL,
            date_of_marriage TEXT DEFAULT '',
            purpose TEXT DEFAULT '',
            requested_by TEXT DEFAULT '',
            status TEXT DEFAULT 'Pending',
            created_at TEXT NOT NULL
        )
        """
    )

    p_tabs = st.tabs([
        "✍️ Submit New Marriage & Live A4 Certificate Preview",
        "📨 Request Official Marriage Certificate",
        "📂 Mga Marriage Records ng Parokya",
    ])

    with p_tabs[0]:
        _mt_keys = list(OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES.keys())
        _mt_lbls = [OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES[k] for k in _mt_keys]
        _pl_t1, _pl_t2 = st.columns([1.8, 1.0])
        with _pl_t1:
            _pl_tpl_lbl = st.selectbox("🎨 Pumili ng A4 Portrait Marriage Certificate Template:", _mt_lbls, index=0, key="pl_mar_tpl_sel")
            _pl_tpl_key = _mt_keys[_mt_lbls.index(_pl_tpl_lbl)]
        with _pl_t2:
            _pl_orient = st.radio("📐 Layout Orientation:", ["Portrait", "Landscape"], index=0, horizontal=True, key="pl_mar_orient_sel")

        _ps1, _ps2 = st.columns(2)
        with _ps1:
            _pl_sig_up = st.file_uploader("✍️ Mag-upload ng Signature Image (PNG/JPG — Auto-ilagay sa A4 Template):", type=["png", "jpg", "jpeg"], key="pl_mar_sig_up")
        with _ps2:
            _pl_sig_txt = st.text_input("✍️ O I-type ang Signature Name (Calligraphic):", value="T. T. Abaquita", key="pl_mar_sig_txt")
        _pl_sig_bytes = _pl_sig_up.getvalue() if _pl_sig_up is not None else b""

        with st.form("pl_new_marriage_form", clear_on_submit=False):
            fc1, fc2 = st.columns(2)
            with fc1:
                st.markdown("##### 🤵 Husband (Groom)")
                ph_name = st.text_input("Husband Full Name *", placeholder="First Middle Last")
                ph_age = st.text_input("Husband Age / Birthdate", placeholder="e.g. 26 yrs old")
                ph_status = st.selectbox("Husband Civil Status", ["Single", "Widowed", "Divorced / Annulled"])
                ph_res = st.text_input("Husband Residence", placeholder="Barangay, Municipality, Province")
                ph_father = st.text_input("Husband's Father")
                ph_mother = st.text_input("Husband's Mother")
            with fc2:
                st.markdown("##### 👰 Wife (Bride)")
                pw_name = st.text_input("Wife Full Name *", placeholder="First Middle Maiden-Last")
                pw_age = st.text_input("Wife Age / Birthdate", placeholder="e.g. 24 yrs old")
                pw_status = st.selectbox("Wife Civil Status", ["Single", "Widowed", "Divorced / Annulled"])
                pw_res = st.text_input("Wife Residence", placeholder="Barangay, Municipality, Province")
                pw_father = st.text_input("Wife's Father")
                pw_mother = st.text_input("Wife's Mother")

            mc1, mc2 = st.columns(2)
            with mc1:
                p_dom = st.text_input("Date of Marriage *", placeholder="e.g. January 02, 2027")
                p_pom = st.text_input("Place of Marriage", value=f"Church of the Temple of God, {norm_p}")
                p_lic = st.text_input("Marriage License No.")
            with mc2:
                p_priest = st.text_input("Officiating Priest / Minister", value="Msgr. Servant Troadio T. Abaquita")
                p_wit = st.text_input("Witnesses / Principal Sponsors")
                p_book = st.text_input("Book / Page Number", value="BOOK 1")

            b_c1, b_c2 = st.columns(2)
            with b_c1:
                btn_pl_prev = st.form_submit_button("👁️ Preview A4 Marriage Certificate", use_container_width=True)
            with b_c2:
                btn_pl_save = st.form_submit_button("💾 Submit Marriage Record & Generate A4 Certificate", type="primary", use_container_width=True)

            _pl_payload = {
                "Husband Name": ph_name,
                "Husband Age / Birthdate": ph_age,
                "Husband Single / Widowed": ph_status,
                "Husband Nationality": "Filipino",
                "Husband Residence": ph_res,
                "Husband Father": ph_father,
                "Husband Mother": ph_mother,
                "Wife Name": pw_name,
                "Wife Age / Birthdate": pw_age,
                "Wife Single / Widowed": pw_status,
                "Wife Nationality": "Filipina",
                "Wife Residence": pw_res,
                "Wife Father": pw_father,
                "Wife Mother": pw_mother,
                "Parish": norm_p,
                "Place of Marriage": p_pom,
                "Date of Marriage": p_dom,
                "Marriage License No.": p_lic,
                "Officiating Priest / Minister": p_priest,
                "Priest Position / Religion": "Parish Priest / Bishop",
                "Witnesses / Sponsors": p_wit,
                "Book Number": p_book,
                "Remarks": f"Submitted by Parish Leader Admin ({norm_p})",
            }
            if btn_pl_prev or btn_pl_save:
                st.session_state["_pl_mar_preview_payload"] = dict(_pl_payload)
            if btn_pl_save:
                if not ph_name.strip() or not pw_name.strip():
                    st.error("Ilagay ang pangalan ng Husband (Groom) at Wife (Bride).")
                else:
                    master_proxy = {"role": "Master Admin", "username": f"leader.{norm_p.lower().replace(' ', '_')}"}
                    reg_out = register_new_marriage_record(
                        db=db,
                        actor=master_proxy,
                        form_data=_pl_payload,
                        drive_mgr=drive_mgr,
                    )
                    if reg_out.get("ok"):
                        st.session_state["_pl_mar_preview_payload"] = {**_pl_payload, "Record ID": reg_out["record_id"], "MC Number": reg_out["mc_number"]}
                        st.success(f"✅ Na-save ang Marriage Record `{reg_out['record_id']}` ({reg_out['mc_number']}) para sa **{norm_p}**!")
                    else:
                        st.error(reg_out.get("error") or "Hindi ma-save ang Marriage Record.")

        if st.session_state.get("_pl_mar_preview_payload"):
            _rec_pv = st.session_state["_pl_mar_preview_payload"]
            _cid_pv = str(_rec_pv.get("Record ID") or "MAR-PREVIEW")
            _dt_pv = _time_mod.strftime("%B %d, %Y")
            st.markdown(
                render_marriage_certificate_html_preview(
                    record=_rec_pv,
                    certificate_id=_cid_pv,
                    issuance_date=_dt_pv,
                    template_key=_pl_tpl_key,
                    orientation=_pl_orient,
                    signature_image_bytes=_pl_sig_bytes,
                    signature_text=_pl_sig_txt,
                ),
                unsafe_allow_html=True,
            )
            _pl_pdf = render_marriage_certificate_pdf(
                record=_rec_pv,
                certificate_id=_cid_pv,
                issuance_date=_dt_pv,
                orientation=_pl_orient,
                template_key=_pl_tpl_key,
                signature_image_bytes=_pl_sig_bytes,
                signature_text=_pl_sig_txt,
            )
            st.download_button(
                f"⬇️ Download A4 Marriage Certificate PDF ({_cid_pv}.pdf)",
                data=_pl_pdf,
                file_name=f"Marriage_Certificate_{_cid_pv}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key="dl_pl_mar_cert_pdf",
            )
            _render_inline_pdf_print_component(_pl_pdf, label=f"Print Marriage Certificate ({_cid_pv})")

    with p_tabs[1]:
        st.markdown(f"#### 📨 Request Official Marriage Certificate — {escape_html_text(norm_p)}")
        st.caption("Mag-submit ng opisyal na Marriage Certificate Request sa Master Admin (katulad ng Baptismal Certificate Requests).")
        with st.form("pl_marriage_cert_request_form", clear_on_submit=True):
            rq_c1, rq_c2 = st.columns(2)
            with rq_c1:
                rq_husb = st.text_input("Husband (Groom) Full Name *", placeholder="Buong Pangalan ng Lalaki")
                rq_dom = st.text_input("Date of Marriage (Optional)", placeholder="e.g. June 15, 2018")
            with rq_c2:
                rq_wife = st.text_input("Wife (Bride) Full Name *", placeholder="Buong Pangalan ng Babae")
                rq_purpose = st.text_input("Purpose / Dahilan ng Request *", placeholder="e.g. PSA / Civil Registry / Personal Copy")
            if st.form_submit_button("📨 I-submit ang Marriage Certificate Request sa Master Admin", type="primary", use_container_width=True):
                if not rq_husb.strip() or not rq_wife.strip() or not rq_purpose.strip():
                    st.error("Punan ang pangalan ng Husband, Wife, at Purpose ng request.")
                else:
                    import uuid as _uuid_mr
                    _req_id = f"MREQ-{_time_mod.strftime('%Y%m%d')}-{_uuid_mr.uuid4().hex[:5].upper()}"
                    _now_mr = _time_mod.strftime("%Y-%m-%d %H:%M:%S")
                    db.execute(
                        """
                        INSERT INTO marriage_certificate_requests
                        (request_id, parish, husband_name, wife_name, date_of_marriage, purpose, requested_by, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            _req_id,
                            norm_p,
                            rq_husb.strip(),
                            rq_wife.strip(),
                            rq_dom.strip(),
                            rq_purpose.strip(),
                            str(st.session_state.get("logged_in_username") or norm_p),
                            "Pending",
                            _now_mr,
                        ),
                    )
                    st.success(f"✅ Naipasa na ang Marriage Certificate Request `{_req_id}` sa Master Admin!")

        my_reqs = db.fetch_all(
            "SELECT request_id AS 'Request ID', husband_name AS 'Husband', wife_name AS 'Wife', date_of_marriage AS 'Date of Marriage', purpose AS 'Purpose', status AS 'Status', created_at AS 'Requested At' FROM marriage_certificate_requests WHERE parish = ? ORDER BY id DESC LIMIT 100",
            (norm_p,),
        )
        if my_reqs:
            st.markdown("##### 📋 Mga Naipasa Kong Marriage Certificate Requests")
            st.dataframe(pd.DataFrame(my_reqs), use_container_width=True, hide_index=True)
        else:
            st.info(f"Wala pang naipasang Marriage Certificate Request mula sa {norm_p}.")

    with p_tabs[2]:
        master_proxy = {"role": "Master Admin", "username": "parish_view_scoped"}
        all_m = search_marriage_records(db, query="", limit=600, actor=master_proxy)
        my_m = [r for r in all_m if norm_p.lower().replace(" parish", "") in str(r.get("Parish", "")).lower()]
        if my_m:
            st.dataframe(pd.DataFrame(my_m)[["Record ID", "MC Number", "Husband Name", "Wife Name", "Date of Marriage", "Parish"]], use_container_width=True, hide_index=True)
        else:
            st.info(f"Wala pang naka-encode na Marriage Record para sa {norm_p}.")


def render_marriage_portal(embedded_in_hub: bool = False) -> None:
    """Main entry point for the Master-Admin-Only CTG Marriage Records & Certification System."""
    _inject_marriage_theme_css()

    svc = _get_baptismal_services(_version=_BAP_SERVICES_VERSION)
    db = svc["db"]
    auth_svc = svc["auth"]
    drive_mgr = svc["drive"]

    ensure_marriage_tables(db)
    _resolve_or_provision_hub_synced_user(auth_svc, is_master=True)

    # Strict RBAC: Block any Parish Leader Admin from accessing Marriage Records & Certificates
    hub_is_authenticated = bool(embedded_in_hub and st.session_state.get("authenticated", False))
    hub_true_login_role = str(st.session_state.get("login_role") or "")
    hub_active_view_role = str(st.session_state.get("user_role") or hub_true_login_role or "")
    is_hub_view_master = (not hub_is_authenticated) or (hub_active_view_role in ("Master Admin", "Super Admin"))

    if hub_is_authenticated and not is_hub_view_master:
        st.info("🔒 Ang Marriage Records & Certificates ay para lamang sa Master Admin. Gamitin ang Certificate of Baptism module.")
        st.session_state["current_nav_page"] = "🕊️ Baptismal Records & Certificates"
        st.rerun()
        return

    # Master Admin Vault Gate (shares session with CTG BAPTISMAL RECORDS)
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
            """
            <div class="mar-hero">
                <span class="mar-gold-badge">🔒 Master Admin Security Vault</span>
                <h2>💍 CTG MARRIAGE CERTIFICATE — Master Admin Authentication</h2>
                <p style="margin:0;opacity:0.92;font-size:0.92rem;">
                    Ang Marriage Records &amp; Certification System ay para lamang sa <b>Master Admin</b>.
                    Mag-sign in gamit ang iyong Master Admin Sacramental Vault account.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        col_l, col_r = st.columns([1.25, 1])
        with col_l:
            with st.form("ctg_marriage_records_master_login_form"):
                in_u = st.text_input("User Name:", value=MASTER_ADMIN_BAPTISMAL_DISPLAY_USERNAME)
                in_p = st.text_input("Password:", type="password")
                if st.form_submit_button("Sign In to CTG MARRIAGE CERTIFICATE", type="primary", use_container_width=True):
                    u_clean = str(in_u or "").strip().lower()
                    if u_clean == MASTER_ADMIN_BAPTISMAL_USERNAME and verify_password_pbkdf2(in_p, MASTER_ADMIN_BAPTISMAL_PW_HASH):
                        master_obj = _resolve_or_provision_hub_synced_user(auth_svc, is_master=True)
                        st.session_state["bap_auth_user"] = master_obj
                        st.session_state["bap_master_authenticated"] = True
                        st.session_state["_bap_last_activity_ts"] = _time_mod.time()
                        st.rerun()
                    else:
                        ok_db, db_user, _ = auth_svc.authenticate(u_clean, in_p)
                        if ok_db and db_user and db_user.get("role") == "Master Admin":
                            st.session_state["bap_auth_user"] = db_user
                            st.session_state["bap_master_authenticated"] = True
                            st.session_state["_bap_last_activity_ts"] = _time_mod.time()
                            st.rerun()
                        else:
                            st.error("Invalid Master Admin User Name or Password.")
        with col_r:
            st.markdown(
                """
                <div class="mar-card">
                    <h4 style="margin-top:0;color:#F2D58A;">🔒 Protected Sacramental Registry</h4>
                    <p style="font-size:0.86rem;line-height:1.6;margin-bottom:0;color:#AAB7CA;">
                        Connected Google Drive storage links, master workbook controls, and synchronization status are strictly protected and accessible inside <b>⚙️ Marriage System Information &amp; Storage</b> after Master Admin sign-in.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        return

    user = current_user
    certificates_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generated_marriage_certificates")

    # Clean Marriage Certificate Header (Technical storage, sync, and account actions are in '⚙️ Marriage System Information & Storage' at the bottom)
    st.markdown(
        """
        <div class="mar-hero" style="margin-bottom:0.85rem;">
            <span class="mar-gold-badge">💍 Master Admin Exclusive • CTG Sacramental Registry</span>
            <h2>💍 CTG MARRIAGE CERTIFICATE — Master Admin Archive &amp; Certification Hub</h2>
            <p style="margin:0;font-size:0.88rem;opacity:0.92;">
                Official Marriage Contract Registry • Scanned JPEG Verification • Printable Marriage Certificate Issuance
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Mark session ready immediately (verified archive is pre-indexed locally; use Manual Sync in Tab 6 for live Drive refresh)
    st.session_state.setdefault("_mar_jpeg_auto_synced", True)

    _mar_side_sel = str(st.session_state.get("mar_contextual_nav") or "Dashboard").strip()
    _mar_tab_map = {
        "Dashboard": 0,
        "Global Search & Print": 1,
        "MARRIAGE JPEG Archive": 2,
        "New Marriage Registration": 3,
        "Certificate Generator": 4,
        "Official Marriage Certification": 4,
        "Generated Certificates": 4,
        "Marriage System Information & Storage": 5,
        "Google Drive Storage": 5,
    }
    _mar_t_idx = _mar_tab_map.get(_mar_side_sel, 0)
    if st.session_state.get("_mar_force_tab_jump"):
        st.session_state["_mar_force_tab_jump"] = False
        components.html(
            f"""
            <script>
            setTimeout(function() {{
                const tabs = window.parent.document.querySelectorAll('button[data-baseweb="tab"]');
                if (tabs && tabs.length > {_mar_t_idx}) {{
                    tabs[{_mar_t_idx}].click();
                }}
            }}, 120);
            </script>
            """,
            height=0,
        )

    tabs = st.tabs(
        [
            "📊 1. Dashboard",
            "🔍 2. Search ID, Marriage Image & Print",
            "🖼️ 3. MARRIAGE CERTIFICATE JPEG Archive",
            "✍️ 4. New Marriage Registration (Encode to Drive)",
            "📜 5. Official Marriage Certification",
            "⚙️ 6. Marriage System Information & Storage",
        ]
    )

    # =========================================================================
    # TAB 1: DASHBOARD
    # =========================================================================
    with tabs[0]:
        metrics = get_marriage_dashboard_metrics(db, actor=user)
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(
                f'<div class="mar-kpi"><div class="mar-kpi-label">Total Marriage Records</div>'
                f'<div class="mar-kpi-val">{metrics["total_records"]:,}</div></div>',
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                f'<div class="mar-kpi"><div class="mar-kpi-label">Linked Scanned JPEGs</div>'
                f'<div class="mar-kpi-val">{metrics["with_scanned_images"]:,}</div></div>',
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                f'<div class="mar-kpi"><div class="mar-kpi-label">New Encoded Marriages</div>'
                f'<div class="mar-kpi-val">{metrics["new_registrations"]:,}</div></div>',
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                f'<div class="mar-kpi"><div class="mar-kpi-label">Issued Marriage Certificates</div>'
                f'<div class="mar-kpi-val">{metrics["generated_certificates"]:,}</div></div>',
                unsafe_allow_html=True,
            )

        # Google Drive storage links and synchronization controls are organized inside '⚙️ Marriage System Information & Storage' below

        col_p1, col_p2 = st.columns(2)
        with col_p1:
            st.markdown("##### 🏛️ Marriage Records by Parish / Place")
            parish_df = pd.DataFrame(
                [{"Parish": k, "Marriage Records": v} for k, v in sorted(metrics["by_parish"].items(), key=lambda x: (-x[1], x[0]))]
            )
            st.dataframe(parish_df, use_container_width=True, hide_index=True)
        with col_p2:
            st.markdown("##### ✝️ Marriage Records by Officiating Priest / Minister")
            priest_df = pd.DataFrame(
                [{"Officiating Priest / Minister": k, "Solemnized Marriages": v} for k, v in sorted(metrics["by_priest"].items(), key=lambda x: (-x[1], x[0]))]
            )
            st.dataframe(priest_df, use_container_width=True, hide_index=True)

    # =========================================================================
    # TAB 2: SEARCH ID, MARRIAGE IMAGE & PRINT (WITH QUICK NUMBER JUMP — SAME AS BAPTISMAL)
    # =========================================================================
    with tabs[1]:
        st.markdown("#### 🔍 Search Marriage Record ID (Palitan Lang ang Huling Number), Verify & Print Marriage Certificate File")
        if "mar_quick_num" not in st.session_state:
            st.session_state["mar_quick_num"] = 5

        # Apply pending filter updates BEFORE widgets are instantiated to avoid StreamlitWidgetAlreadyInstantiatedError
        if st.session_state.pop("_mar_pending_clear_filters", False):
            for _mfk in ("mar_keyword_search_box", "mar_rid_filter"):
                st.session_state[_mfk] = ""
            st.session_state["mar_parish_filter_sel"] = "ALL"
        if "_mar_pending_quick_num" in st.session_state:
            _mpqn = int(st.session_state.pop("_mar_pending_quick_num"))
            st.session_state["mar_quick_num"] = _mpqn
            st.session_state["mar_quick_num_input"] = _mpqn
        if "_mar_pending_rid_filter" in st.session_state:
            st.session_state["mar_rid_filter"] = str(st.session_state.pop("_mar_pending_rid_filter"))

        q_col1, q_col2, q_col3, q_col4, q_col5 = st.columns([1.3, 0.55, 0.55, 1.4, 1.2])
        with q_col1:
            quick_num = st.number_input(
                "🔢 Quick ID Number (Huling Number Lang — hal. 5, 112, 154, 447 → MAR-00XXX):",
                min_value=1,
                max_value=99999,
                value=int(st.session_state.get("mar_quick_num", 5)),
                step=1,
                key="mar_quick_num_input",
            )
            st.session_state["mar_quick_num"] = int(quick_num)
        with q_col2:
            st.write("")
            if st.button("⬅️ Prev ID", use_container_width=True, key="mar_prev_id_btn"):
                _m_prev = max(1, int(st.session_state["mar_quick_num"]) - 1)
                st.session_state["_mar_pending_quick_num"] = _m_prev
                st.session_state["_mar_pending_rid_filter"] = str(_m_prev)
                st.rerun()
        with q_col3:
            st.write("")
            if st.button("➡️ Next ID", use_container_width=True, key="mar_next_id_btn"):
                _m_next = int(st.session_state["mar_quick_num"]) + 1
                st.session_state["_mar_pending_quick_num"] = _m_next
                st.session_state["_mar_pending_rid_filter"] = str(_m_next)
                st.rerun()
        with q_col4:
            mar_rid_filter = st.text_input(
                "🆔 Search by Record ID / Last Digits (hal. 154 o MAR-00154 o MC_154):",
                key="mar_rid_filter",
                placeholder="Type last digits e.g. 154",
            )
        with q_col5:
            st.write("")
            if st.button(f"🎯 Buksan Agad ang MAR-{int(quick_num):05d}", type="primary", use_container_width=True, key="mar_open_quick_btn"):
                st.session_state["_mar_pending_rid_filter"] = str(int(quick_num))
                st.rerun()

        fc1, fc2, fc3 = st.columns([2.2, 1.1, 0.8])
        with fc1:
            kw_query = st.text_input(
                "🔎 Keyword Search (Husband, Wife, Parents, Witnesses, License No., Priest, o Filename):",
                placeholder="Halimbawa: Francisco Bautista, Leonida Yanguas, Dominador Ucol, MC_154...",
                key="mar_keyword_search_box",
            )
        with fc2:
            mar_p_filter = st.selectbox("Parish Filter:", ["ALL"] + OFFICIAL_NINE_PARISHES, key="mar_parish_filter_sel")
        with fc3:
            st.write("")
            if st.button("🧹 Clear Filters", use_container_width=True, key="mar_clear_filters_btn"):
                st.session_state["_mar_pending_clear_filters"] = True
                st.rerun()

        eff_query = mar_rid_filter.strip() or kw_query.strip()
        matched_rows = search_marriage_records(
            db,
            query=eff_query,
            parish_filter=mar_p_filter,
            limit=250,
            actor=user,
        )
        st.caption(f"Showing {len(matched_rows)} matching Marriage Record(s) (Record ID `MAR-00001`..`MAR-00450`).")

        active_record_id = resolve_quick_marriage_id(
            mar_rid_filter.strip() if mar_rid_filter.strip() else str(st.session_state["mar_quick_num"])
        )
        if matched_rows:
            df_matches = pd.DataFrame(matched_rows)[
                [
                    "Record ID",
                    "MC Number",
                    "Husband Name",
                    "Wife Name",
                    "Date of Marriage",
                    "Place of Marriage",
                    "Marriage License No.",
                    "Officiating Priest / Minister",
                    "Scanned Image Filename",
                ]
            ]
            st.dataframe(df_matches, use_container_width=True, hide_index=True)
            sel_opts = [
                f"{r['Record ID']} ({r['MC Number']}) — {r['Husband Name']} & {r['Wife Name']} [{r['Date of Marriage'] or 'Scanned Certificate File: ' + str(r['Scanned Image Filename'])}]"
                for r in matched_rows
            ]
            default_sel_idx = 0
            for _idx_o, _r_o in enumerate(matched_rows):
                if str(_r_o.get("Record ID", "")).upper() == active_record_id.upper():
                    default_sel_idx = _idx_o
                    break
            chosen_label = st.selectbox(
                "📌 Pumili ng Marriage Record para Makita ang Buong Details + Scanned Marriage Certificate File + Print:",
                sel_opts,
                index=default_sel_idx,
                key="mar_search_pick",
            )
            active_record_id = chosen_label.split(" ")[0].strip()

        rec = get_marriage_record_by_id(db, active_record_id, actor=user)
        st.divider()
        if not rec:
            st.info(
                f"ℹ️ Walang naka-save na record sa local index para sa **{active_record_id}** (`MC_{int(st.session_state['mar_quick_num']):03d}`). "
                f"Buksan ang **'⚙️ Marriage System Information & Storage'** sa itaas upang mag-sync mula sa Google Drive o mag-encode sa Tab 4."
            )
        else:
            sel_id = rec["Record ID"]
            left_col, right_col = st.columns([1.15, 1.15])
            with left_col:
                st.markdown(
                    f"#### 📋 Marriage Record Details: `{sel_id}` (`{escape_html_text(rec.get('MC Number', ''))}`) — "
                    f"**{escape_html_text(rec.get('Husband Name', ''))} & {escape_html_text(rec.get('Wife Name', ''))}**"
                )
                detail_fields = [
                    "Record ID",
                    "MC Number",
                    "Husband Name",
                    "Husband Age / Birthdate",
                    "Husband Single / Widowed",
                    "Husband Nationality",
                    "Husband Residence",
                    "Husband Father",
                    "Husband Mother",
                    "Wife Name",
                    "Wife Age / Birthdate",
                    "Wife Single / Widowed",
                    "Wife Nationality",
                    "Wife Residence",
                    "Wife Father",
                    "Wife Mother",
                    "Date of Marriage",
                    "Place of Marriage",
                    "Parish",
                    "Marriage License No.",
                    "License Issued At / Date",
                    "Officiating Priest / Minister",
                    "Priest Position / Religion",
                    "Witnesses / Sponsors",
                    "Book Number",
                    "Page Number",
                    "Local Civil Registry No.",
                    "Scanned Image Filename",
                    "Scanned Image Drive ID",
                    "Remarks",
                ]
                st.dataframe(
                    [{"Field": k, "Value": str(rec.get(k, ""))} for k in detail_fields],
                    use_container_width=True,
                    hide_index=True,
                    height=440,
                )

                act_c1, act_c2 = st.columns(2)
                with act_c1:
                    orient_quick = st.radio(
                        "Certificate Layout:",
                        ["portrait", "landscape"],
                        horizontal=True,
                        key=f"mar_quick_orient_{sel_id}",
                    )
                with act_c2:
                    if st.button(
                        f"🖨️ Generate & Print Certificate ({sel_id})",
                        use_container_width=True,
                        type="primary",
                        key=f"mar_quick_gen_btn_{sel_id}",
                    ):
                        cert_res = generate_and_archive_marriage_certificate(
                            db=db,
                            actor=user,
                            record=rec,
                            orientation=orient_quick,
                            drive_mgr=drive_mgr,
                            output_dir="",
                        )
                        st.session_state["mar_last_generated_cert"] = cert_res

                last_cert = st.session_state.get("mar_last_generated_cert")
                if last_cert and last_cert.get("ok") and last_cert.get("record_id") == sel_id:
                    st.success(f"✅ Generated Official Marriage Certificate `{last_cert['certificate_id']}`!")
                    st.download_button(
                        f"⬇️ Download PDF Certificate ({last_cert['certificate_id']})",
                        data=last_cert["pdf_bytes"],
                        file_name=f"{last_cert['certificate_id']}_{sel_id}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key=f"mar_dl_cert_{sel_id}",
                    )
                    _render_printable_marriage_certificate_or_image_modal(
                        pdf_bytes=last_cert["pdf_bytes"],
                        title=f"{sel_id} - {rec.get('Husband Name', '')} & {rec.get('Wife Name', '')}",
                    )

            with right_col:
                st.markdown(
                    f"#### 🖼️ Scanned Marriage Certificate File (`{escape_html_text(rec.get('MC Number', ''))}` • `MARRIAGE CERTIFICATE JPEG`)"
                )
                st.caption("Ang scanned image file mula sa `MARRIAGE CERTIFICATE JPEG` ay ang mismong Marriage Certificate file na maaaring i-preview, i-rotate, i-zoom, at i-print.")
                img_drive_id = str(rec.get("Scanned Image Drive ID") or "").strip()
                img_filename = str(rec.get("Scanned Image Filename") or "").strip()

                from marriage.config import get_marriage_drive_config
                mar_drv_cfg = get_marriage_drive_config()
                mar_imgs_folder_id = mar_drv_cfg["images_folder_id"]
                st.caption(
                    f"📂 [Buksan ang `MARRIAGE CERTIFICATE JPEG` Folder sa Google Drive]({mar_drv_cfg['images_folder_url']})"
                )

                sc_m1, sc_m2 = st.columns(2)
                with sc_m1:
                    if st.button(f"🔍 Hanapin ang Marriage Certificate File ng {sel_id} sa Drive", key=f"btn_mfind_{sel_id}", use_container_width=True):
                        try:
                            s_terms = [str(rec.get("MC Number") or "").strip()]
                            h_toks = [t for t in re.split(r"[^a-zA-Z0-9]+", str(rec.get("Husband Name") or "")) if len(t) >= 3]
                            s_terms.extend(h_toks[:2])
                            st.session_state[f"_drv_mar_search_{sel_id}"] = drive_mgr.search_files_in_folder(mar_imgs_folder_id, [t for t in s_terms if t], page_size=40)
                            st.rerun()
                        except Exception:
                            st.info(f"📂 [Buksan ang MARRIAGE CERTIFICATE JPEG sa Google Drive]({mar_drv_cfg['images_folder_url']})")
                with sc_m2:
                    if st.button("📂 I-load Lahat ng Marriage Certificate Files sa Drive", key=f"btn_mscan_all_{sel_id}", use_container_width=True):
                        try:
                            st.session_state["_drv_mar_all_jpeg_files"] = drive_mgr.list_files_in_folder(mar_imgs_folder_id, page_size=1000)
                            st.rerun()
                        except Exception:
                            st.info(f"📂 [Buksan ang MARRIAGE CERTIFICATE JPEG sa Google Drive]({mar_drv_cfg['images_folder_url']})")

                cand_mar_files = []
                if img_drive_id:
                    cand_mar_files.append({"id": img_drive_id, "name": img_filename or f"{rec.get('MC Number', sel_id)}.jpeg"})
                seen_m_ids = {c["id"] for c in cand_mar_files}
                for mf in (st.session_state.get(f"_drv_mar_search_{sel_id}", []) + st.session_state.get("_drv_mar_all_jpeg_files", [])):
                    if mf.get("id") and mf["id"] not in seen_m_ids:
                        seen_m_ids.add(mf["id"])
                        cand_mar_files.append({"id": str(mf["id"]), "name": str(mf.get("name") or mf["id"])})

                if cand_mar_files:
                    m_choices = [f"{it['name']} :: {it['id']}" for it in cand_mar_files]
                    chosen_m_lbl = st.selectbox(
                        "Piliin ang Scanned Marriage Certificate File para Makita at I-print:",
                        m_choices,
                        key=f"sel_mar_img_cmp_{sel_id}",
                    )
                    chosen_m_id = chosen_m_lbl.split(" :: ")[-1].strip()
                    chosen_m_nm = chosen_m_lbl.split(" :: ")[0].strip()

                    drive_view_url = f"https://drive.google.com/file/d/{chosen_m_id}/view?usp=drivesdk"
                    st.caption(
                        f"📄 Marriage Certificate File: **`{chosen_m_nm}`** (`{chosen_m_id}`) — "
                        f"[🖨️ Buksan at I-print sa Google Drive]({drive_view_url})"
                    )

                    mv_c1, mv_c2 = st.columns(2)
                    with mv_c1:
                        if st.button("👁️ I-load at I-print ang Marriage Certificate File", type="primary", use_container_width=True, key=f"ld_mar_im_{sel_id}"):
                            try:
                                raw_mb = drive_mgr.download_file_bytes(chosen_m_id)
                                _ = render_image_preview_bytes(raw_mb, rotation_degrees=0, max_width=400)
                                st.session_state[f"_loaded_mar_rec_img_{sel_id}"] = (chosen_m_nm, chosen_m_id, raw_mb)
                                st.session_state.pop(f"_embed_mar_rec_img_{sel_id}", None)
                            except Exception:
                                st.session_state.pop(f"_loaded_mar_rec_img_{sel_id}", None)
                                st.session_state[f"_embed_mar_rec_img_{sel_id}"] = (chosen_m_nm, chosen_m_id)
                    with mv_c2:
                        if st.button("✅ Confirm Tama ang Image sa Record", use_container_width=True, key=f"mar_confirm_img_{sel_id}"):
                            confirm_marriage_image_link(
                                db=db,
                                record_id=sel_id,
                                drive_file_id=chosen_m_id,
                                filename=chosen_m_nm,
                                actor=user,
                            )
                            st.success(f"✅ Na-confirm na tugma ang Marriage Certificate File `{chosen_m_nm}` sa `{sel_id}`!")

                    if st.session_state.get(f"_loaded_mar_rec_img_{sel_id}"):
                        m_nm, m_id, m_bytes = st.session_state[f"_loaded_mar_rec_img_{sel_id}"]
                        try:
                            rot_mv = st.selectbox("Rotate Marriage Certificate Image:", [0, 90, 180, 270], key=f"mar_rot_s_{sel_id}")
                            zoom_mv = st.slider("Zoom Width (px):", min_value=400, max_value=2200, value=1000, step=100, key=f"mar_zm_s_{sel_id}")
                            disp_mb = render_image_preview_bytes(m_bytes, rotation_degrees=rot_mv, max_width=zoom_mv)
                            st.image(disp_mb, caption=f"{m_nm} ({sel_id})", use_container_width=True)
                            st.download_button(
                                f"⬇️ Download Marriage Certificate File ({m_nm})",
                                data=disp_mb,
                                file_name=m_nm or f"{sel_id}.jpeg",
                                mime="image/jpeg",
                                use_container_width=True,
                                key=f"mar_dl_raw_img_{sel_id}",
                            )
                            _render_printable_marriage_certificate_or_image_modal(
                                image_bytes=disp_mb,
                                title=f"{sel_id} - {m_nm}",
                            )
                        except Exception:
                            st.session_state.pop(f"_loaded_mar_rec_img_{sel_id}", None)
                            _render_marriage_drive_file_embed_fallback(m_id, m_nm, sel_id)
                    else:
                        _render_marriage_drive_file_embed_fallback(chosen_m_id, chosen_m_nm, sel_id)
                else:
                    st.warning("Walang naka-link na Scanned Marriage Certificate File para sa record na ito.")

    # =========================================================================
    # TAB 3: MARRIAGE CERTIFICATE JPEG ARCHIVE (WITH ROTATE, ZOOM & PRINT LIKE BAPTISMAL)
    # =========================================================================
    with tabs[2]:
        st.markdown("#### 🖼️ Scanned Marriage Certificate JPEG Archive (`1TUDlzDi-LCjxmxYorg099cs-uJlyJPzq`)")
        st.caption("Scanned Marriage Certificate files indexed from the protected Master Admin Google Drive archive (links managed in ⚙️ Marriage System Information & Storage).")
        all_recs_with_imgs = [
            r for r in search_marriage_records(db, query="", limit=600, actor=user)
            if str(r.get("Scanned Image Drive ID") or "").strip()
        ]
        filter_img_q = st.text_input(
            "🔎 Filter Scanned Marriage Certificate Files by Husband Name or MC Number:",
            value="",
            placeholder="Halimbawa: MC_005, MC_154, Bautista, De Guzman, Ordona...",
            key="mar_archive_img_filter",
        )
        if filter_img_q.strip():
            fq = filter_img_q.strip().upper()
            all_recs_with_imgs = [
                r for r in all_recs_with_imgs
                if fq in str(r.get("Scanned Image Filename", "")).upper()
                or fq in str(r.get("Husband Name", "")).upper()
                or fq in str(r.get("Wife Name", "")).upper()
                or fq in str(r.get("MC Number", "")).upper()
                or fq in str(r.get("Record ID", "")).upper()
            ]

        st.write(f"Showing **{len(all_recs_with_imgs)}** scanned Marriage Certificate file(s):")
        if all_recs_with_imgs:
            img_labels = [
                f"{r['MC Number']} | {r['Scanned Image Filename']} — {r['Husband Name']} & {r['Wife Name']} ({r['Record ID']})"
                for r in all_recs_with_imgs
            ]
            selected_img_lbl = st.selectbox("Pumili ng Scanned Marriage Certificate File para I-preview / I-rotate / I-print:", img_labels, key="mar_archive_pick")
            sel_idx = img_labels.index(selected_img_lbl)
            sel_rec = all_recs_with_imgs[sel_idx]
            fid = sel_rec["Scanned Image Drive ID"]
            fname = sel_rec["Scanned Image Filename"]
            arc_rec_id = sel_rec["Record ID"]

            v_col1, v_col2 = st.columns([1.35, 1])
            with v_col1:
                if st.button("👁️ I-download at I-preview / I-rotate / I-print ang Marriage Certificate File na Ito", type="primary", use_container_width=True, key=f"btn_arc_prev_{arc_rec_id}"):
                    try:
                        arc_b = drive_mgr.download_file_bytes(fid)
                        _ = render_image_preview_bytes(arc_b, rotation_degrees=0, max_width=400)
                        st.session_state["_active_mar_archive_preview_img"] = (fname, fid, arc_rec_id, arc_b)
                    except Exception:
                        st.session_state.pop("_active_mar_archive_preview_img", None)

                active_arc = st.session_state.get("_active_mar_archive_preview_img")
                if active_arc and active_arc[1] == fid:
                    p_nm, p_id, p_rid, p_bytes = active_arc
                    try:
                        rot_d = st.selectbox("Rotate Marriage Certificate Image (Degrees):", [0, 90, 180, 270], key="rot_mar_drv_preview")
                        zw_d = st.slider("Zoom Width (px):", min_value=400, max_value=2200, value=1100, step=100, key="zoom_mar_drv_preview")
                        rendered_b = render_image_preview_bytes(p_bytes, rotation_degrees=rot_d, max_width=zw_d)
                        st.image(rendered_b, caption=f"{p_nm} ({p_rid})", use_container_width=True)
                        st.download_button("⬇️ Download Marriage Certificate File (JPEG)", data=rendered_b, file_name=p_nm, mime="image/jpeg", use_container_width=True)
                        _render_printable_marriage_certificate_or_image_modal(image_bytes=rendered_b, title=f"{p_rid} - {p_nm}")
                    except Exception:
                        st.session_state.pop("_active_mar_archive_preview_img", None)
                        _render_marriage_drive_file_embed_fallback(fid, fname, arc_rec_id)
                else:
                    _render_marriage_drive_file_embed_fallback(fid, fname, arc_rec_id)
            with v_col2:
                st.markdown(
                    f"""
                    <div class="mar-card">
                        <h4 style="margin-top:0;color:{THEME_GOLD};">📄 {escape_html_text(fname)}</h4>
                        <p style="font-size:0.88rem;line-height:1.6;">
                            <b>Record ID:</b> {escape_html_text(sel_rec['Record ID'])}<br/>
                            <b>MC Number:</b> {escape_html_text(sel_rec['MC Number'])}<br/>
                            <b>Husband:</b> {escape_html_text(sel_rec['Husband Name'] or '—')}<br/>
                            <b>Wife:</b> {escape_html_text(sel_rec['Wife Name'] or '—')}<br/>
                            <b>Date of Marriage:</b> {escape_html_text(sel_rec['Date of Marriage'] or '—')}<br/>
                            <b>Place of Marriage:</b> {escape_html_text(sel_rec['Place of Marriage'] or '—')}<br/>
                            <b>Officiating Priest:</b> {escape_html_text(sel_rec['Officiating Priest / Minister'] or '—')}<br/>
                            <b>Drive Link:</b> <a href="https://drive.google.com/file/d/{fid}/view?usp=drivesdk" target="_blank">🖨️ Buksan at I-print sa Google Drive</a>
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                arc_orient = st.radio("Official Certificate Layout:", ["portrait", "landscape"], horizontal=True, key=f"arc_or_{arc_rec_id}")
                if st.button(f"🖨️ Generate & Print Official Marriage Certificate ({arc_rec_id})", type="primary", use_container_width=True, key=f"arc_gen_cert_{arc_rec_id}"):
                    arc_cert = generate_and_archive_marriage_certificate(
                        db=db,
                        actor=user,
                        record=sel_rec,
                        orientation=arc_orient,
                        drive_mgr=drive_mgr,
                        output_dir="",
                    )
                    st.session_state["_active_arc_mar_cert"] = arc_cert
                if st.session_state.get("_active_arc_mar_cert") and st.session_state["_active_arc_mar_cert"].get("record_id") == arc_rec_id:
                    ac_m = st.session_state["_active_arc_mar_cert"]
                    st.download_button(
                        f"⬇️ Download Official Marriage Certificate PDF ({ac_m['certificate_id']})",
                        data=ac_m["pdf_bytes"],
                        file_name=f"{ac_m['certificate_id']}_{arc_rec_id}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key=f"arc_dl_cert_{arc_rec_id}",
                    )
                    _render_printable_marriage_certificate_or_image_modal(
                        pdf_bytes=ac_m["pdf_bytes"],
                        title=f"{arc_rec_id} - {sel_rec.get('Husband Name', '')}",
                    )

    # =========================================================================
    # TAB 4: NEW MARRIAGE REGISTRATION (ENCODE TO DRIVE)
    # =========================================================================
    with tabs[3]:
        st.markdown("#### ✍️ Encode New Marriage Contract Record (Master Admin Only)")
        st.caption(
            "I-encode ang bagong Marriage Contract (Municipal Form No. 97 / CTG Marriage Register) at i-upload ang scanned image sa Google Drive."
        )
        with st.form("ctg_new_marriage_registration_form", clear_on_submit=False):
            f_c1, f_c2 = st.columns(2)
            with f_c1:
                st.markdown("##### 🤵 Husband (Groom) Information")
                h_name = st.text_input("Husband Full Name *", placeholder="First Middle Last")
                h_age = st.text_input("Husband Age / Date of Birth", placeholder="e.g. 26 years old (Born Jan 15, 1998)")
                h_status = st.selectbox("Husband Civil Status", ["Single", "Widowed", "Divorced / Annulled"])
                h_nat = st.text_input("Husband Nationality", value="Filipino")
                h_res = st.text_input("Husband Residence", placeholder="Barangay, Municipality, Province")
                h_father = st.text_input("Husband's Father", placeholder="Full Name of Groom's Father")
                h_mother = st.text_input("Husband's Mother", placeholder="Full Name of Groom's Mother")
            with f_c2:
                st.markdown("##### 👰 Wife (Bride) Information")
                w_name = st.text_input("Wife Full Name *", placeholder="First Middle Maiden-Last")
                w_age = st.text_input("Wife Age / Date of Birth", placeholder="e.g. 24 years old (Born May 20, 2000)")
                w_status = st.selectbox("Wife Civil Status", ["Single", "Widowed", "Divorced / Annulled"])
                w_nat = st.text_input("Wife Nationality", value="Filipina")
                w_res = st.text_input("Wife Residence", placeholder="Barangay, Municipality, Province")
                w_father = st.text_input("Wife's Father", placeholder="Full Name of Bride's Father")
                w_mother = st.text_input("Wife's Mother", placeholder="Full Name of Bride's Mother")

            st.divider()
            m_c1, m_c2, m_c3 = st.columns(3)
            with m_c1:
                parish_sel = st.selectbox("Parish", OFFICIAL_NINE_PARISHES, index=5)
                place_mar = st.text_input("Place of Marriage", value="Church of the Temple of God, Caba, La Union")
                date_mar = st.text_input("Date of Marriage *", placeholder="e.g. November 28, 2026")
            with m_c2:
                lic_no = st.text_input("Marriage License No.", placeholder="e.g. 2709547")
                lic_info = st.text_input("License Issued At / Date", placeholder="e.g. November 20, 2026 — Caba, La Union")
                priest_name = st.text_input("Officiating Priest / Minister", value="Msgr. Servant Troadio T. Abaquita")
                priest_pos = st.text_input("Position / Religion", value="Parish Priest / Bishop")
            with m_c3:
                witnesses = st.text_input("Witnesses / Principal Sponsors", placeholder="Full Names separated by comma")
                mc_custom = st.text_input("MC Number (Optional — Auto if blank)", placeholder="e.g. MC_450")
                book_no = st.text_input("Book Number", value="BOOK 1")
                page_no = st.text_input("Page Number / LCR No.", placeholder="e.g. 450")

            up_file = st.file_uploader(
                "📤 Upload Scanned Marriage Certificate Image / PDF to Google Drive (Optional)",
                type=["jpg", "jpeg", "png", "pdf"],
                key="mar_new_reg_uploader",
            )
            remarks_txt = st.text_area("Remarks / Notes", value="Encoded by Master Admin")

            sub_mar = st.form_submit_button(
                "💾 Save Marriage Record & Sync to Google Drive",
                use_container_width=True,
                type="primary",
            )
            if sub_mar:
                up_bytes = up_file.getvalue() if up_file is not None else None
                up_name = up_file.name if up_file is not None else ""
                reg_res = register_new_marriage_record(
                    db=db,
                    actor=user,
                    form_data={
                        "Husband Name": h_name,
                        "Husband Age / Birthdate": h_age,
                        "Husband Single / Widowed": h_status,
                        "Husband Nationality": h_nat,
                        "Husband Residence": h_res,
                        "Husband Father": h_father,
                        "Husband Mother": h_mother,
                        "Wife Name": w_name,
                        "Wife Age / Birthdate": w_age,
                        "Wife Single / Widowed": w_status,
                        "Wife Nationality": w_nat,
                        "Wife Residence": w_res,
                        "Wife Father": w_father,
                        "Wife Mother": w_mother,
                        "Parish": parish_sel,
                        "Place of Marriage": place_mar,
                        "Date of Marriage": date_mar,
                        "Marriage License No.": lic_no,
                        "License Issued At / Date": lic_info,
                        "Officiating Priest / Minister": priest_name,
                        "Priest Position / Religion": priest_pos,
                        "Witnesses / Sponsors": witnesses,
                        "MC Number": mc_custom,
                        "Book Number": book_no,
                        "Page Number": page_no,
                        "Local Civil Registry No.": page_no,
                        "Remarks": remarks_txt,
                    },
                    drive_mgr=drive_mgr,
                    uploaded_image_bytes=up_bytes,
                    uploaded_image_filename=up_name,
                    images_folder_id=DEFAULT_MARRIAGE_IMAGES_FOLDER_ID,
                )
                if reg_res.get("ok"):
                    st.success(
                        f"✅ Matagumpay na na-save ang Marriage Record **{reg_res['record_id']}** ({reg_res['mc_number']})!"
                    )
                else:
                    st.error(reg_res.get("error") or "Failed to register marriage record.")

    # =========================================================================
    # TAB 5: OFFICIAL MARRIAGE CERTIFICATE GENERATOR & ARCHIVE
    # =========================================================================
    with tabs[4]:
        st.markdown("#### 📜 Official CTG Certificate of Marriage Generator & Issued Archive")
        all_mar_records = search_marriage_records(db, query="", limit=600, actor=user)
        if all_mar_records:
            rec_options = [
                f"{r['Record ID']} ({r['MC Number']}) — {r['Husband Name']} & {r['Wife Name']} [{r['Date of Marriage']}]"
                for r in all_mar_records
            ]
            c_sel1, c_sel2 = st.columns([2.2, 1])
            with c_sel1:
                picked_lbl = st.selectbox("Pumili ng Marriage Record para gawan ng Official Certificate:", rec_options, key="mar_cert_tab_pick")
                picked_rec = all_mar_records[rec_options.index(picked_lbl)]
            with c_sel2:
                cert_orient = st.radio("Layout Orientation:", ["Portrait", "Landscape"], horizontal=True, key="mar_cert_tab_orient")

            from templates.marriage_certificate import OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES
            _mar_tpl_keys = list(OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES.keys())
            _mar_tpl_labels = [OFFICIAL_MARRIAGE_CERTIFICATE_TEMPLATES[k] for k in _mar_tpl_keys]
            _picked_mar_tpl_lbl = st.selectbox(
                "🎨 Pumili ng Marriage Certificate Template (3 A4 Portrait Designs with Church Logo & Signature):",
                _mar_tpl_labels,
                index=0,
                key="mar_cert_template_sel",
            )
            _picked_mar_tpl_key = _mar_tpl_keys[_mar_tpl_labels.index(_picked_mar_tpl_lbl)]
            with st.expander("🎨 Download Editable A4 Portrait Adobe Photoshop (.PSD) Marriage Certificate Templates (3 Designs)", expanded=False):
                if st.checkbox("⚡ I-load ang 3 Editable .PSD Files para Ma-download", value=False, key="chk_load_mar_psd_tpls"):
                    from templates.psd_certificate_builder import generate_a4_portrait_certificate_psd_bytes
                    _pm1, _pm2, _pm3 = st.columns(3)
                    with _pm1:
                        st.download_button(
                            "⬇️ 1. Classic Gold & Navy (.psd)",
                            data=generate_a4_portrait_certificate_psd_bytes("MARRIAGE", 1),
                            file_name="CTG_Marriage_Certificate_Template_1_Classic_Gold_Navy_A4_Portrait.psd",
                            mime="image/vnd.adobe.photoshop",
                            use_container_width=True,
                            key="dl_mar_psd_1",
                        )
                    with _pm2:
                        st.download_button(
                            "⬇️ 2. Emerald Sanctuary (.psd)",
                            data=generate_a4_portrait_certificate_psd_bytes("MARRIAGE", 2),
                            file_name="CTG_Marriage_Certificate_Template_2_Emerald_Sanctuary_A4_Portrait.psd",
                            mime="image/vnd.adobe.photoshop",
                            use_container_width=True,
                            key="dl_mar_psd_2",
                        )
                    with _pm3:
                        st.download_button(
                            "⬇️ 3. Royal Parchment (.psd)",
                            data=generate_a4_portrait_certificate_psd_bytes("MARRIAGE", 3),
                            file_name="CTG_Marriage_Certificate_Template_3_Royal_Parchment_A4_Portrait.psd",
                            mime="image/vnd.adobe.photoshop",
                            use_container_width=True,
                            key="dl_mar_psd_3",
                        )
                else:
                    st.caption("I-check ang box sa itaas upang i-prepare ang 3 editable Adobe Photoshop (.psd) templates.")
            _ms_c1, _ms_c2 = st.columns(2)
            with _ms_c1:
                _mar_sig_up = st.file_uploader("✍️ Mag-upload ng Signature Image (PNG/JPG — Auto-ilagay sa A4 Certificate):", type=["png", "jpg", "jpeg"], key="mar_tab5_sig_up")
            with _ms_c2:
                _mar_sig_txt = st.text_input("✍️ O I-type ang Signature Name (Calligraphic):", value=str(picked_rec.get("Officiating Priest / Minister") or "T. T. Abaquita"), key="mar_tab5_sig_txt")
            _mar_sig_bytes = _mar_sig_up.getvalue() if _mar_sig_up is not None else b""
            custom_heading = st.text_input("Certificate Heading:", value="CERTIFICATE OF MARRIAGE", key="mar_cert_heading")
            if st.button("🖨️ Generate Official Marriage Certificate PDF", type="primary", use_container_width=True, key="mar_gen_tab5_btn"):
                gen_out = generate_and_archive_marriage_certificate(
                    db=db,
                    actor=user,
                    record=picked_rec,
                    orientation=cert_orient,
                    custom_heading=custom_heading,
                    drive_mgr=drive_mgr,
                    output_dir="",
                    template_key=_picked_mar_tpl_key,
                    signature_image_bytes=_mar_sig_bytes,
                    signature_text=_mar_sig_txt,
                )
                st.session_state["mar_tab5_cert"] = gen_out
                st.session_state["mar_tab5_rec"] = picked_rec

            tab5_cert = st.session_state.get("mar_tab5_cert")
            tab5_rec = st.session_state.get("mar_tab5_rec")
            if tab5_cert and tab5_cert.get("ok") and tab5_rec:
                st.success(
                    f"✅ Official Marriage Certificate **{tab5_cert['certificate_id']}** generated for "
                    f"**{tab5_rec['Husband Name']} & {tab5_rec['Wife Name']}**!"
                )
                _render_inline_pdf_print_component(
                    tab5_cert["pdf_bytes"],
                    label=f"Print Certificate ({tab5_cert['certificate_id']})",
                )
                st.download_button(
                    "⬇️ Download Official Marriage Certificate PDF",
                    data=tab5_cert["pdf_bytes"],
                    file_name=f"{tab5_cert['certificate_id']}_{tab5_rec['Record ID']}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="mar_tab5_dl_btn",
                )

        st.divider()
        st.markdown("##### 🗂️ Archive of Generated Marriage Certificates")
        issued_certs = list_generated_marriage_certificates(db, actor=user, limit=100)
        if issued_certs:
            st.dataframe(pd.DataFrame(issued_certs), use_container_width=True, hide_index=True)
        else:
            st.caption("Wala pang na-generate na Marriage Certificate sa session na ito.")

    # =========================================================================
    # TAB 6: MARRIAGE SYSTEM INFORMATION & STORAGE (PEER BESIDE OFFICIAL MARRIAGE CERTIFICATION)
    # =========================================================================
    with tabs[5]:
        st.markdown("#### ⚙️ Marriage System Information & Storage")
        st.caption("Peer navigation panel beside **📜 Official Marriage Certification** — Master Admin account info, Connected Google Drive Links, Master Excel upload, and synchronization controls.")
        with st.expander("⚙️ Marriage System Information & Storage", expanded=True):
            mar_metrics_info = get_marriage_dashboard_metrics(db, actor=user)
            dyn_mar_total = int(mar_metrics_info.get("total_records", 0))
            dyn_mar_jpegs = int(mar_metrics_info.get("with_scanned_images", 0))
            last_mar_sync_str = st.session_state.get("mar_last_drive_sync_ts", "Active (Indexed from Google Drive & Local Vault)")

            from baptismal.config import save_sacramental_drive_links_config
            from marriage.config import get_marriage_drive_config
            cur_mar_drv = get_marriage_drive_config()
            _mar_drv_connected = bool(
                cur_mar_drv.get("root_folder_id")
                and cur_mar_drv.get("workbook_file_id")
                and cur_mar_drv.get("images_folder_id")
            )
            _mar_conn_badge = (
                "<span style='color:#10B981;font-weight:700;'>🟢 Connected &amp; Restricted (Master Admin Authorized)</span>"
                if _mar_drv_connected
                else "<span style='color:#F59E0B;font-weight:700;'>⚠️ Google Drive file not yet configured.</span>"
            )

            st.markdown("##### A. Account Information")
            st.markdown(
                f"- **Signed in as:** `{MASTER_ADMIN_BAPTISMAL_DISPLAY_USERNAME}` (`Master Admin`)"
            )
            st.divider()

            # Screenshot 4: Connected Google Drive Links card moved INSIDE Marriage System Information & Storage
            st.markdown("##### B. Connected Google Drive Links")
            st.markdown(
                f"""
                <div class="mar-card" style="margin-bottom:0.75rem;">
                    <h4 style="margin-top:0;color:#F2D58A;">📂 Connected Google Drive Links</h4>
                    <p style="margin:0 0 0.5rem 0;font-size:0.84rem;color:#AAB7CA;">
                        <b>Connection Status:</b> {_mar_conn_badge}
                    </p>
                    <ul style="font-size:0.88rem;line-height:1.75;padding-left:1.15rem;margin-bottom:0;">
                        <li><b>Marriage Root Folder:</b> <a href="{cur_mar_drv['root_folder_url']}" target="_blank">CTG MARRIAGE CERTIFICATE</a> (<code>{cur_mar_drv['root_folder_id']}</code>)</li>
                        <li><b>Marriage Excel List:</b> <a href="{cur_mar_drv['workbook_url']}" target="_blank">MARRIAGE CERT.xlsx</a> (<code>{cur_mar_drv['workbook_file_id']}</code>)</li>
                        <li><b>Scanned Images Folder:</b> <a href="{cur_mar_drv['images_folder_url']}" target="_blank">MARRIAGE CERTIFICATE JPEG</a> (<code>{cur_mar_drv['images_folder_id']}</code>)</li>
                        <li><b>Generated Certificates Folder (Zero App Storage):</b> <a href="{cur_mar_drv['certificates_folder_url']}" target="_blank">GENERATED MARRIAGE CERTIFICATES</a> (<code>{cur_mar_drv['certificates_folder_id']}</code>)</li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.divider()

            st.markdown("##### C. Master Marriage Excel & Direct Marriage Certificate Upload")
            mar_direct_up = st.file_uploader(
                "O i-upload nang direkta ang MARRIAGE CERT.xlsx o Scanned Marriage Certificate File (JPEG/PNG/PDF):",
                type=["xlsx", "jpg", "jpeg", "png", "pdf"],
                accept_multiple_files=True,
                key="mar_quick_xlsx_up",
            )
            if mar_direct_up and st.button("📥 I-load ang Marriage Records / Certificate Files Ngayon", type="primary", key="mar_info_load_xlsx_btn"):
                xlsx_cnt = 0
                img_cnt = 0
                for uf in mar_direct_up:
                    raw_b = uf.getvalue()
                    fn_low = uf.name.lower()
                    if fn_low.endswith(".xlsx"):
                        xlsx_cnt += import_marriage_records_from_excel_bytes(db, raw_b, actor=user)
                    else:
                        mc_num_p, h_guess = parse_mc_filename(uf.name)
                        rec_res = register_new_marriage_record(
                            db=db,
                            actor=user,
                            form_data={
                                "Husband Name": h_guess or os.path.splitext(uf.name)[0],
                                "Wife Name": "Recorded in Scanned Marriage Certificate",
                                "MC Number": f"MC_{mc_num_p:03d}" if mc_num_p is not None else "",
                                "Page Number": str(mc_num_p) if mc_num_p is not None else "",
                                "Scanned Image Filename": uf.name,
                                "Remarks": "Uploaded via Marriage System Information & Storage",
                            },
                            drive_mgr=drive_mgr,
                            uploaded_image_bytes=raw_b,
                            uploaded_image_filename=uf.name,
                            images_folder_id=cur_mar_drv["images_folder_id"],
                        )
                        if rec_res.get("ok"):
                            img_cnt += 1
                            norm_b = _normalize_valid_image_bytes(raw_b)
                            if norm_b:
                                st.session_state[f"_loaded_mar_rec_img_{rec_res['record_id']}"] = (
                                    uf.name,
                                    rec_res.get("drive_file_id", ""),
                                    norm_b,
                                )
                st.success(f"✅ Na-load ang {xlsx_cnt} Excel marriage record(s) at {img_cnt} scanned Marriage Certificate file(s)!")
                st.rerun()

            with st.form("mar_drive_storage_links_settings_form"):
                st.markdown("###### 🔗 Configure Marriage Google Drive Upload Links (Para Hindi Mapuno ang App Storage)")
                mc1, mc2 = st.columns(2)
                with mc1:
                    in_mar_root = st.text_input("📁 Marriage Root Folder Link / ID:", value=cur_mar_drv["root_folder_url"])
                    in_mar_imgs = st.text_input("📸 Marriage Certificate JPEG Upload Folder Link / ID:", value=cur_mar_drv["images_folder_url"])
                with mc2:
                    in_mar_wb = st.text_input("📙 Master Marriage Excel Link / ID:", value=cur_mar_drv["workbook_url"])
                    in_mar_cert = st.text_input("📜 Generated Marriage Certificates Folder Link / ID:", value=cur_mar_drv["certificates_folder_url"])
                if st.form_submit_button("💾 Save Marriage Google Drive Upload Links", type="primary", use_container_width=True):
                    save_sacramental_drive_links_config({
                        "MARRIAGE_ROOT_FOLDER_ID": in_mar_root,
                        "MARRIAGE_WORKBOOK_FILE_ID": in_mar_wb,
                        "MARRIAGE_IMAGES_FOLDER_ID": in_mar_imgs,
                        "MARRIAGE_CERTIFICATES_FOLDER_ID": in_mar_cert,
                    })
                    st.cache_resource.clear()
                    st.success("✅ Na-save na ang Google Drive Upload Links para sa Marriage Certificates!")
                    st.rerun()
            if st.button("🧹 Linisin ang Local App Storage (Clear Pushed File Blobs & Local Backups)", use_container_width=True, key="mar_clean_local_storage_btn"):
                clean_res = svc["backup"].cleanup_local_sacramental_storage()
                st.success(f"✅ Nalinis na ang local storage ({clean_res['pruned_backups']} backups pruned, {clean_res['removed_local_files']} temp files removed)!")
            st.divider()
            st.markdown("##### D. Record Synchronization")
            st.markdown(
                f"- **Sync Status:** Connected & Active | **Total Marriage Records Imported:** **{dyn_mar_total:,}** records (**{dyn_mar_jpegs:,}** linked Marriage Certificate files) | **Last Sync:** `{last_mar_sync_str}`"
            )
            if st.button(f"🔄 Manual Sync Marriage Records & JPEGs from Google Drive ({dyn_mar_total:,} Records)", use_container_width=True, type="primary", key="mar_top_sync_drive_btn"):
                with st.spinner("Ini-index ang MARRIAGE CERTIFICATE JPEG folder at MARRIAGE CERT.xlsx nang ligtas sa RAM..."):
                    sync_res = inspect_or_sync_large_marriage_workbook(
                        db=db,
                        drive_mgr=drive_mgr,
                        workbook_file_id=cur_mar_drv["workbook_file_id"],
                        images_folder_id=cur_mar_drv["images_folder_id"],
                        actor=user,
                    )
                    if sync_res.get("ok"):
                        st.session_state["mar_last_drive_sync_ts"] = _time_mod.strftime("%Y-%m-%d %I:%M:%S %p")
                        st.success(sync_res.get("message", "Drive sync complete!"))
                    else:
                        st.warning(sync_res.get("message", "Drive sync skipped."))
            st.divider()
            st.markdown("##### E. Account Actions")
            if st.button("🔒 Sign Out / Logout (CTG MARRIAGE CERTIFICATE)", use_container_width=True, key="mar_lock_vault_btn"):
                auth_svc.logout(user)
                st.session_state.pop("bap_master_authenticated", None)
                st.session_state.pop("bap_auth_user", None)
                st.rerun()


if __name__ == "__main__":
    st.set_page_config(
        page_title="CTG Marriage Records & Certification System",
        page_icon="💍",
        layout="wide",
    )
    render_marriage_portal(embedded_in_hub=False)