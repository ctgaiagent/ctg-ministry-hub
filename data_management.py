# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
data_management.py — CTG Centralized Data Management Center (Panels A, B, C, D & E)
===================================================================================
Consolidates administrative data controls into five structured, role-scoped panels:
- PANEL A — PARISH CENSUS DATA
- PANEL B — SACRAMENTAL DATA
- PANEL C — VISITOR ATTENDANCE DATA
- PANEL D — REPORTS AND EXPORTS
- PANEL E — SYSTEM DATA AND BACKUP

Strict Role & Parish Security Rules:
- Master Admin: Authorized access across all 10 parishes, historical Baptismal BOOK 1–9,
  Marriage Registry, consolidated reports, and system-wide backup/recovery tools.
- Parish Leader Admin: Authorized access strictly scoped to their assigned parish for
  Census Data, Parish Baptismal Submissions/Requests, Visitor Attendance Data, and
  Parish Reports. Never exposes BOOK 1–9, Marriage records, other parishes' data,
  or sensitive global system credentials/tokens.
"""

from core.security_shield import sanitize_user_error as _safe_err_msg
from datetime import datetime, timezone
from html import escape as _html_esc
import io
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from baptismal.audit_logs import AuditLogger
from baptismal.backup_manager import BackupManager
from baptismal.database import DatabaseManager
from visitor_attendance import (
    ALL_TEN_CTG_PARISHES,
    VisitorAttendanceService,
    build_current_hub_actor,
    normalize_ctg_ten_parish,
)

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None  # type: ignore

DATA_MANAGEMENT_PANELS: List[str] = [
    "PANEL A — PARISH CENSUS DATA",
    "PANEL B — SACRAMENTAL DATA",
    "PANEL C — VISITOR ATTENDANCE DATA",
    "PANEL D — REPORTS AND EXPORTS",
    "PANEL E — SYSTEM DATA AND BACKUP",
]


def ensure_data_management_tables(db: DatabaseManager) -> None:
    """Creates data_export_history and data_sync_history tables safely (idempotent migration)."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS data_export_history (
            export_id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_username TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            parish_scope TEXT NOT NULL,
            report_type TEXT NOT NULL,
            file_format TEXT NOT NULL,
            record_count INTEGER NOT NULL DEFAULT 0,
            exported_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS data_sync_history (
            sync_id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_username TEXT NOT NULL,
            module_name TEXT NOT NULL,
            sync_direction TEXT NOT NULL,
            status TEXT NOT NULL,
            details TEXT DEFAULT '',
            synced_at TEXT NOT NULL
        )
        """
    )


class DataManagementService:
    """
    Centralized service backing the five Data Management panels with server-side RBAC.
    Reuses existing Census, Baptismal, Marriage, Visitor Attendance, and Backup services.
    """

    def __init__(self, db: Optional[DatabaseManager] = None, audit: Optional[AuditLogger] = None):
        self.db = db or DatabaseManager()
        ensure_data_management_tables(self.db)
        self.audit = audit or AuditLogger(self.db)
        self.visitor_svc = VisitorAttendanceService(db=self.db, audit=self.audit)
        self.backup_mgr = BackupManager(db=self.db, audit=self.audit)

    def verify_actor_scope(self, actor: Dict[str, Any], requested_parish: str = "ALL") -> Tuple[bool, str, str]:
        """
        Verifies actor role and parish scope on the server side.
        Returns (is_master_admin, effective_parish_scope, actor_username).
        Raises PermissionError if a Parish Leader Admin requests another parish's data.
        """
        is_master, assigned_parish, uname = self.visitor_svc._verify_actor_context(actor)
        if not is_master:
            if requested_parish and requested_parish.upper() not in ("ALL", "") and normalize_ctg_ten_parish(requested_parish) != assigned_parish:
                raise PermissionError(
                    f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot access Data Management for '{requested_parish}'."
                )
            return False, assigned_parish, uname
        if requested_parish and requested_parish.upper() not in ("ALL", "ALL PARISHES", "LAHAT NG PAROKYA"):
            return True, normalize_ctg_ten_parish(requested_parish), uname
        return True, "ALL", uname

    # =========================================================================
    # PANEL A — PARISH CENSUS DATA HELPERS
    # =========================================================================
    def validate_and_detect_census_duplicates(
        self,
        actor: Dict[str, Any],
        census_records: List[Dict[str, Any]],
        parish_filter: str = "ALL",
    ) -> Dict[str, Any]:
        """
        Validates Parish Census records and detects duplicate member entries
        while strictly enforcing parish-level permissions.
        """
        is_master, eff_parish, _ = self.verify_actor_scope(actor, requested_parish=parish_filter)
        scoped_rows: List[Dict[str, Any]] = []
        for r in census_records:
            p_raw = str(r.get("Parish") or "").strip()
            try:
                p_norm = normalize_ctg_ten_parish(p_raw)
            except Exception:
                p_norm = p_raw
            if not is_master and p_norm != eff_parish:
                continue
            if eff_parish != "ALL" and p_norm != eff_parish:
                continue
            scoped_rows.append(r)

        seen_names: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        validation_issues: List[Dict[str, Any]] = []
        family_ids = set()

        for r in scoped_rows:
            fid = str(r.get("Family ID") or "").strip()
            fname = re.sub(r"\s+", " ", str(r.get("Full Name") or "").strip())
            bdate = str(r.get("Birthdate") or "").strip()
            parish_v = str(r.get("Parish") or "")
            if fid:
                family_ids.add(fid)

            if fname:
                k = (fname.lower(), parish_v.upper())
                seen_names.setdefault(k, []).append(r)

            issues = []
            if not fid:
                issues.append("Missing Family ID")
            if not fname:
                issues.append("Missing Full Name")
            if not str(r.get("Category") or "").strip():
                issues.append("Missing Age Category")
            if issues:
                validation_issues.append({
                    "Parish": parish_v,
                    "Family ID": fid,
                    "Full Name": fname,
                    "Issues": "; ".join(issues),
                })

        duplicates = []
        for (fn_low, pr_u), grp in seen_names.items():
            if len(grp) > 1:
                duplicates.append({
                    "Full Name": grp[0].get("Full Name", ""),
                    "Parish": grp[0].get("Parish", ""),
                    "Duplicate Count": len(grp),
                    "Family IDs": ", ".join(sorted({str(x.get("Family ID") or "") for x in grp})),
                    "Birthdates": ", ".join(sorted({str(x.get("Birthdate") or "") for x in grp})),
                })

        return {
            "scope": eff_parish,
            "total_scoped_members": len(scoped_rows),
            "total_scoped_families": len(family_ids),
            "duplicates": duplicates,
            "validation_issues": validation_issues,
        }

    # =========================================================================
    # PANEL B — SACRAMENTAL DATA HELPERS
    # =========================================================================
    def get_sacramental_data_summary(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        """
        Returns role-scoped Sacramental Data Management summary.
        - Master Admin receives Historical BOOK 1–9, Parish Submissions, Certificates, and Marriage counts.
        - Parish Leader Admin receives ONLY their assigned parish's submissions and certificate requests
          (BOOK 1–9 and Marriage System are strictly excluded and marked restricted).
        """
        is_master, eff_parish, _ = self.verify_actor_scope(actor)
        if is_master:
            hist_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM historical_records") or {}).get("c", 0))
            sub_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM new_baptism_registrations") or {}).get("c", 0))
            cert_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM generated_certificates") or {}).get("c", 0))
            try:
                mar_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM marriage_records") or {}).get("c", 0))
            except Exception:
                mar_cnt = 0
            return {
                "is_master_admin": True,
                "parish_scope": "ALL_NINE_PARISHES",
                "historical_book_1_to_9_accessible": True,
                "marriage_system_accessible": True,
                "historical_baptismal_records": hist_cnt,
                "new_baptismal_submissions": sub_cnt,
                "generated_baptismal_certificates": cert_cnt,
                "marriage_records": mar_cnt,
            }

        sub_rows = self.db.fetch_all(
            "SELECT record_id, child_name, date_of_baptism, verification_status FROM new_baptism_registrations WHERE UPPER(parish) = UPPER(%s)",
            (eff_parish,),
        )
        req_rows = self.db.fetch_all(
            "SELECT request_id, requested_person_name, request_type, status FROM certificate_requests WHERE UPPER(assigned_parish) = UPPER(%s)",
            (eff_parish,),
        )
        return {
            "is_master_admin": False,
            "parish_scope": eff_parish,
            "historical_book_1_to_9_accessible": False,
            "marriage_system_accessible": False,
            "parish_new_baptismal_submissions": len(sub_rows),
            "parish_certificate_requests": len(req_rows),
            "submissions": sub_rows,
            "requests": req_rows,
        }

    # =========================================================================
    # PANEL D — REPORTS AND EXPORTS LOGGING
    # =========================================================================
    def record_data_export(
        self,
        actor: Dict[str, Any],
        parish_scope: str,
        report_type: str,
        file_format: str,
        record_count: int,
    ) -> Dict[str, Any]:
        is_master, eff_parish, uname = self.verify_actor_scope(actor, requested_parish=parish_scope)
        role_lbl = "Master Admin" if is_master else "Parish Leader Admin"
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            """
            INSERT INTO data_export_history (
                actor_username, actor_role, parish_scope, report_type, file_format, record_count, exported_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (uname, role_lbl, eff_parish, report_type, file_format, int(record_count), now_iso),
        )
        return {
            "actor_username": uname,
            "parish_scope": eff_parish,
            "report_type": report_type,
            "file_format": file_format,
            "record_count": int(record_count),
            "exported_at": now_iso,
        }

    def list_export_history(self, actor: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        is_master, eff_parish, _ = self.verify_actor_scope(actor)
        rows = self.db.fetch_all("SELECT * FROM data_export_history ORDER BY export_id DESC")
        if is_master:
            return rows[:limit]
        return [r for r in rows if str(r.get("parish_scope") or "").upper() == eff_parish.upper()][:limit]

    # =========================================================================
    # PANEL E — SYSTEM DATA, DATABASE HEALTH & BACKUP
    # =========================================================================
    def get_database_health_and_integrity(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        """Runs SQLite integrity check and table health summary without exposing any credentials or tokens."""
        is_master, eff_parish, _ = self.verify_actor_scope(actor)
        integrity_row = self.db.fetch_one("PRAGMA integrity_check") or {}
        integrity_status = str(next(iter(integrity_row.values()), "ok")).upper()

        vis_cnt = len(self.visitor_svc.list_visitor_records(actor, parish_filter="ALL" if is_master else eff_parish))
        exp_cnt = len(self.list_export_history(actor))
        sync_rows = self.db.fetch_all("SELECT * FROM data_sync_history ORDER BY sync_id DESC")

        health: Dict[str, Any] = {
            "database_integrity": "HEALTHY (OK)" if integrity_status == "OK" else integrity_status,
            "scope": "ALL_TEN_PARISHES" if is_master else eff_parish,
            "visitor_attendance_records": vis_cnt,
            "logged_exports": exp_cnt,
            "sync_history_count": len(sync_rows),
            "credentials_exposed": False,
        }
        if is_master:
            hist_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM historical_records") or {}).get("c", 0))
            bap_sub_cnt = int((self.db.fetch_one("SELECT COUNT(*) AS c FROM new_baptism_registrations") or {}).get("c", 0))
            health["historical_baptismal_records"] = hist_cnt
            health["new_baptismal_submissions"] = bap_sub_cnt
        return health

    def record_sync_event(
        self,
        actor: Dict[str, Any],
        module_name: str,
        sync_direction: str,
        status: str,
        details: str = "",
    ) -> None:
        _, _, uname = self.verify_actor_scope(actor)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            """
            INSERT INTO data_sync_history (actor_username, module_name, sync_direction, status, details, synced_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (uname, module_name, sync_direction, status, details, now_iso),
        )


def render_data_management_portal(
    db: Optional[DatabaseManager] = None,
    census_df: Any = None,
    census_drive_configured: bool = False,
    on_open_page_fn: Optional[Callable[[str], None]] = None,
    on_sync_census_fn: Optional[Callable[[], None]] = None,
    on_hdd_backup_fn: Optional[Callable[[], Tuple[bool, str]]] = None,
    build_zip_backup_fn: Optional[Callable[[], bytes]] = None,
    build_printable_census_fn: Optional[Callable[[Any, str, str], bytes]] = None,
) -> None:
    """Renders the dedicated DATA MANAGEMENT Center with Panels A, B, C, D, and E in Streamlit."""
    if st is None:
        return
    svc = DataManagementService(db=db)
    actor = build_current_hub_actor()
    try:
        is_master, eff_parish, _ = svc.verify_actor_scope(actor)
    except PermissionError as ex:
        st.error(f"🚫 {_safe_err_msg(ex)}")
        return

    scope_label = "All 10 CTG Parishes (Master Admin)" if is_master else f"{eff_parish} (Parish Leader Scope)"
    st.markdown(
        f"""
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4A640;border-radius:10px;padding:12px 16px;margin-bottom:10px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                🗄️ CENTRALIZED DATA MANAGEMENT CENTER &bull; {_html_esc(scope_label)}
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.10rem;font-weight:800;">
                🗄️ CTG Data Management, Validation, Exports &amp; System Backup
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Unified administrative data center organized into five panels: Parish Census Data, Sacramental Data, Visitor Attendance Data, Reports &amp; Exports, and System Data &amp; Backup.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    p_tabs = st.tabs([
        "👨‍👩‍👧‍👦 PANEL A — PARISH CENSUS DATA",
        "⛪💍 PANEL B — SACRAMENTAL DATA",
        "🧑‍🤝‍🧑 PANEL C — VISITOR ATTENDANCE DATA",
        "📊 PANEL D — REPORTS AND EXPORTS",
        "💾 PANEL E — SYSTEM DATA AND BACKUP",
    ])

    census_records_list: List[Dict[str, Any]] = []
    if census_df is not None and hasattr(census_df, "to_dict"):
        try:
            census_records_list = census_df.to_dict(orient="records")
        except Exception:
            census_records_list = []

    # =========================================================================
    # PANEL A — PARISH CENSUS DATA
    # =========================================================================
    with p_tabs[0]:
        st.markdown("#### 👨‍👩‍👧‍👦 PANEL A — PARISH CENSUS DATA")
        parish_choices_a = (["ALL"] + ALL_TEN_CTG_PARISHES) if is_master else [eff_parish]
        sel_p_a = st.selectbox(
            "🏛️ Target Parish Scope (Panel A):",
            parish_choices_a,
            disabled=(not is_master),
            key="dm_panel_a_parish_sel",
        )
        cen_audit = svc.validate_and_detect_census_duplicates(actor, census_records_list, parish_filter=sel_p_a)

        ca1, ca2, ca3, ca4 = st.columns(4)
        ca1.metric("Scoped Families", f"{cen_audit['total_scoped_families']:,}")
        ca2.metric("Scoped Members", f"{cen_audit['total_scoped_members']:,}")
        ca3.metric("Duplicate Records Found", f"{len(cen_audit['duplicates']):,}")
        ca4.metric("Validation Alerts", f"{len(cen_audit['validation_issues']):,}")

        st.caption(
            f"📡 **Census Synchronization Status:** "
            f"{'🟢 Google Drive Configured' if census_drive_configured else '⚠️ Google Drive file not yet configured.'}"
        )

        nav_a1, nav_a2, nav_a3 = st.columns(3)
        with nav_a1:
            if st.button("👨‍👩‍👧‍👦 Open Family Status & Registration Center", use_container_width=True, type="primary", key="dm_a_open_reg"):
                if on_open_page_fn:
                    on_open_page_fn("➕ Magdagdag ng Miyembro & Litrato")
        with nav_a2:
            if st.button("📊 Open Parish Census & Family Directory", use_container_width=True, key="dm_a_open_dir"):
                if on_open_page_fn:
                    on_open_page_fn("📊 Parish Census & Member Manager")
        with nav_a3:
            if st.button("🔄 Refresh & Validate Census Data", use_container_width=True, key="dm_a_refresh_cen"):
                if on_sync_census_fn:
                    on_sync_census_fn()
                st.rerun()

        with st.expander(f"🔍 Duplicate Record Detection ({len(cen_audit['duplicates'])} Duplicate Group(s))", expanded=False):
            if cen_audit["duplicates"]:
                st.dataframe(cen_audit["duplicates"], use_container_width=True, hide_index=True)
            else:
                st.success("✅ No duplicate member records detected in this parish scope.")

        with st.expander(f"🛡️ Parish Data Validation & Data Correction Tools ({len(cen_audit['validation_issues'])} Issue(s))", expanded=False):
            if cen_audit["validation_issues"]:
                st.dataframe(cen_audit["validation_issues"], use_container_width=True, hide_index=True)
            else:
                st.success("✅ All scoped census records pass Family ID, Full Name, and Category validation.")

    # =========================================================================
    # PANEL B — SACRAMENTAL DATA
    # =========================================================================
    with p_tabs[1]:
        st.markdown("#### ⛪💍 PANEL B — SACRAMENTAL DATA")
        sac_info = svc.get_sacramental_data_summary(actor)
        if sac_info["is_master_admin"]:
            sb1, sb2, sb3, sb4 = st.columns(4)
            sb1.metric("Historical Baptismal (BOOK 1–9)", f"{sac_info['historical_baptismal_records']:,}")
            sb2.metric("New Baptism Submissions", f"{sac_info['new_baptismal_submissions']:,}")
            sb3.metric("Issued Baptism Certificates", f"{sac_info['generated_baptismal_certificates']:,}")
            sb4.metric("Marriage Records (Master)", f"{sac_info['marriage_records']:,}")

            b_c1, b_c2 = st.columns(2)
            with b_c1:
                if st.button("⛪ Open Baptismal Master Admin Hub & BOOK 1–9 Archive", type="primary", use_container_width=True, key="dm_b_open_bap"):
                    if on_open_page_fn:
                        on_open_page_fn("⛪ Baptismal Records & Certificates")
            with b_c2:
                if st.button("💍 Open Marriage Records & Certificate Hub (Master Admin)", use_container_width=True, key="dm_b_open_mar"):
                    if on_open_page_fn:
                        on_open_page_fn("💍 Marriage Records & Certificates")
        else:
            st.info(
                f"🔒 **Parish Leader Scope (`{eff_parish}`):** Historical Baptismal Records (BOOK 1–9) and Marriage Records "
                f"are restricted to the Master Admin. Below are your parish's New Baptismal Submissions and Certificate Requests."
            )
            pb1, pb2 = st.columns(2)
            pb1.metric("Your Parish Baptism Submissions", f"{sac_info['parish_new_baptismal_submissions']:,}")
            pb2.metric("Your Parish Certificate Requests", f"{sac_info['parish_certificate_requests']:,}")
            if st.button("⛪ Open Parish Baptismal Registration & Certificate Request Portal", type="primary", use_container_width=True, key="dm_b_open_leader_bap"):
                if on_open_page_fn:
                    on_open_page_fn("⛪ Baptismal Records & Certificates")

    # =========================================================================
    # PANEL C — VISITOR ATTENDANCE DATA
    # =========================================================================
    with p_tabs[2]:
        st.markdown("#### 🧑‍🤝‍🧑 PANEL C — VISITOR ATTENDANCE DATA")
        parish_choices_c = (["ALL"] + ALL_TEN_CTG_PARISHES) if is_master else [eff_parish]
        sel_p_c = st.selectbox(
            "🏛️ Target Parish Scope (Panel C):",
            parish_choices_c,
            disabled=(not is_master),
            key="dm_panel_c_parish_sel",
        )
        vis_sums = svc.visitor_svc.get_summaries(actor, parish_filter=sel_p_c)
        vis_dups = svc.visitor_svc.detect_duplicate_visitors(actor, parish_filter=sel_p_c)
        vis_issues = svc.visitor_svc.validate_attendance_records(actor, parish_filter=sel_p_c)

        vc1, vc2, vc3, vc4 = st.columns(4)
        vc1.metric("Attendance Entries", f"{vis_sums['total_entries']:,}")
        vc2.metric("Total Visitors", f"{vis_sums['total_visitors']:,}")
        vc3.metric("Duplicate Visitor Entries", f"{len(vis_dups):,}")
        vc4.metric("Validation Notes", f"{len(vis_issues):,}")

        v_act1, v_act2, v_act3 = st.columns(3)
        with v_act1:
            if st.button("🧑‍🤝‍🧑 Open Visitor Attendance Portal", type="primary", use_container_width=True, key="dm_c_open_vis"):
                if on_open_page_fn:
                    on_open_page_fn("🧑‍🤝‍🧑 Visitor Attendance")
        with v_act2:
            st.download_button(
                "📥 Export Visitor Attendance (.xlsx)",
                data=svc.visitor_svc.export_to_excel_bytes(actor, parish_filter=sel_p_c),
                file_name=f"CTG_Visitor_Attendance_{sel_p_c.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dm_c_dl_vis_xlsx",
            )
        with v_act3:
            st.download_button(
                "🖨️ Printable Visitor Report (.html)",
                data=svc.visitor_svc.build_printable_attendance_report_html(actor, parish_filter=sel_p_c),
                file_name=f"CTG_Visitor_Attendance_{sel_p_c.replace(' ', '_')}.html",
                mime="text/html",
                use_container_width=True,
                key="dm_c_dl_vis_html",
            )

        with st.expander(f"🔍 Duplicate Visitor Detection ({len(vis_dups)} Duplicate(s))", expanded=False):
            if vis_dups:
                st.dataframe(vis_dups, use_container_width=True, hide_index=True)
            else:
                st.success("✅ No duplicate visitor entries detected.")

        with st.expander(f"🛡️ Attendance Data Validation ({len(vis_issues)} Item(s))", expanded=False):
            if vis_issues:
                st.dataframe(vis_issues, use_container_width=True, hide_index=True)
            else:
                st.success("✅ All visitor attendance records have complete contact, address, and ISO date fields.")

    # =========================================================================
    # PANEL D — REPORTS AND EXPORTS
    # =========================================================================
    with p_tabs[3]:
        st.markdown("#### 📊 PANEL D — REPORTS AND EXPORTS")
        parish_choices_d = (["ALL"] + ALL_TEN_CTG_PARISHES) if is_master else [eff_parish]
        sel_p_d = st.selectbox(
            "🏛️ Report Parish Scope:",
            parish_choices_d,
            disabled=(not is_master),
            key="dm_panel_d_parish_sel",
        )
        rep_c1, rep_c2 = st.columns(2)
        with rep_c1:
            st.download_button(
                "📥 Download Visitor Attendance Consolidated Excel (.xlsx)",
                data=svc.visitor_svc.export_to_excel_bytes(actor, parish_filter=sel_p_d),
                file_name=f"CTG_Report_Visitor_Attendance_{sel_p_d.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dm_d_dl_vis_xlsx",
            )
        with rep_c2:
            st.download_button(
                "🖨️ Download Printable Visitor Attendance Report (.html)",
                data=svc.visitor_svc.build_printable_attendance_report_html(actor, parish_filter=sel_p_d),
                file_name=f"CTG_Printable_Visitor_Attendance_{sel_p_d.replace(' ', '_')}.html",
                mime="text/html",
                use_container_width=True,
                key="dm_d_dl_vis_html",
            )

        if census_df is not None and hasattr(census_df, "to_csv"):
            scoped_cdf = census_df
            if sel_p_d != "ALL" and "Parish" in census_df.columns:
                scoped_cdf = census_df[census_df["Parish"].astype(str).str.upper() == sel_p_d.upper()]
            rc1, rc2 = st.columns(2)
            with rc1:
                st.download_button(
                    f"📥 Download Authorized Census CSV ({len(scoped_cdf)} Records)",
                    data=scoped_cdf.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"CTG_Census_{sel_p_d.replace(' ', '_')}.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="dm_d_dl_cen_csv",
                )
            with rc2:
                if build_printable_census_fn is not None:
                    st.download_button(
                        f"🖨️ Download Printable Census Report ({sel_p_d})",
                        data=build_printable_census_fn(scoped_cdf, f"Parish Census Report — {sel_p_d}", sel_p_d),
                        file_name=f"CTG_Printable_Census_{sel_p_d.replace(' ', '_')}.html",
                        mime="text/html",
                        use_container_width=True,
                        key="dm_d_dl_cen_html",
                    )

        st.divider()
        st.markdown("##### 🗂️ Data Export History")
        exp_hist = svc.list_export_history(actor)
        if exp_hist:
            st.dataframe(exp_hist, use_container_width=True, hide_index=True)
        else:
            st.caption("No logged export events yet in this session.")

    # =========================================================================
    # PANEL E — SYSTEM DATA AND BACKUP
    # =========================================================================
    with p_tabs[4]:
        st.markdown("#### 💾 PANEL E — SYSTEM DATA AND BACKUP")
        health = svc.get_database_health_and_integrity(actor)
        he1, he2, he3, he4 = st.columns(4)
        he1.metric("Database Integrity", health["database_integrity"])
        he2.metric("Authorized Scope", health["scope"])
        he3.metric("Visitor Records", f"{health['visitor_attendance_records']:,}")
        he4.metric("Sync History Events", f"{health['sync_history_count']:,}")

        st.caption(
            f"☁️ **Google Drive Storage Status:** "
            f"{'🟢 Configured & Ready' if census_drive_configured else '⚠️ Google Drive file not yet configured (Local Database Active).'} "
            f"• 🔒 **Credentials & OAuth Tokens:** Strictly hidden from UI."
        )

        be1, be2, be3 = st.columns(3)
        with be1:
            if st.button("🧹 Run Storage Cleanup & Integrity Verification", use_container_width=True, key="dm_e_cleanup_btn"):
                clean_res = svc.backup_mgr.cleanup_local_sacramental_storage()
                svc.record_sync_event(actor, "System Storage", "LOCAL_CLEANUP", "SUCCESS", json.dumps(clean_res))
                st.success(f"✅ Storage verified & cleaned ({clean_res['pruned_backups']} old backups pruned)!")
        with be2:
            if is_master and on_hdd_backup_fn is not None:
                if st.button("💽 Backup to Hard Drive", use_container_width=True, key="dm_e_hdd_btn"):
                    ok_h, msg_h = on_hdd_backup_fn()
                    svc.record_sync_event(actor, "Hard Drive Backup", "EXPORT", "SUCCESS" if ok_h else "WARNING", msg_h)
                    if ok_h:
                        st.success(msg_h)
                    else:
                        st.warning(msg_h)
        with be3:
            if is_master and build_zip_backup_fn is not None:
                st.download_button(
                    "📦 Download Full ZIP Backup",
                    data=build_zip_backup_fn(),
                    file_name="Backup_all_dta_in_App_Ctg-ministry-hub.zip",
                    mime="application/zip",
                    use_container_width=True,
                    key="dm_e_zip_dl_btn",
                )
