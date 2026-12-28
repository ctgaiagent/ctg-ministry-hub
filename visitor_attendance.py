# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
visitor_attendance.py — CTG Visitor Attendance & Parish Activity Monitoring System
===================================================================================
Dedicated, standalone module for recording and monitoring visitors attending church
activities across all 10 CTG Parishes (independent of Parish Census & Family Registration).

Access Rules (Enforced Server-Side):
- Master Admin:
  - View visitor attendance across all 10 parishes.
  - Search and filter all records.
  - View consolidated parish-based and date-based summaries.
  - Export Excel (.xlsx) and Printable HTML reports for all parishes.
  - Manage attendance settings.
- Parish Leader Admin:
  - View and encode visitor attendance strictly for their assigned parish only.
  - Cannot view, query, export, or modify other parishes' visitor records.
  - Cannot bypass parish-level security via URL parameters, session state, or direct arguments.
"""

from core.security_shield import sanitize_user_error as _safe_err_msg
from datetime import datetime, timezone
from html import escape as _html_esc
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from baptismal.audit_logs import AuditLogger
from baptismal.database import DatabaseManager

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None  # type: ignore

ALL_TEN_CTG_PARISHES: List[str] = [
    "Lipay Norte Parish",
    "Malanas Parish",
    "Poblacion Parish",
    "Duplas Parish",
    "Santiago Parish",
    "Caba Parish",
    "Manila Parish",
    "Andabuen Parish",
    "Apayao Parish",
    "Hong Kong Parish",
]

PARISH_CANONICAL_MAP: Dict[str, str] = {
    "LIPAY NORTE": "Lipay Norte Parish",
    "LIPAY NORTE PARISH": "Lipay Norte Parish",
    "MALANAS": "Malanas Parish",
    "MALANAS PARISH": "Malanas Parish",
    "POBLACION": "Poblacion Parish",
    "POBLACION PARISH": "Poblacion Parish",
    "DUPLAS": "Duplas Parish",
    "DUPLAS PARISH": "Duplas Parish",
    "SANTIAGO": "Santiago Parish",
    "SANTIAGO PARISH": "Santiago Parish",
    "CABA": "Caba Parish",
    "CABA PARISH": "Caba Parish",
    "MANILA": "Manila Parish",
    "MANILA PARISH": "Manila Parish",
    "ANDABUEN": "Andabuen Parish",
    "ANDABUEN PARISH": "Andabuen Parish",
    "APAYAO": "Apayao Parish",
    "APAYAO PARISH": "Apayao Parish",
    "HONG KONG": "Hong Kong Parish",
    "HONGKONG": "Hong Kong Parish",
    "HONG KONG PARISH": "Hong Kong Parish",
    "HONGKONG PARISH": "Hong Kong Parish",
}

DEFAULT_CHURCH_ACTIVITIES: List[str] = [
    "Saturday Worship Service",
    "Bible Study & Prayer Meeting",
    "House Visitation & Fellowship",
    "Missionary Work & Evangelism",
    "Indoctrination Session",
    "Youth & Young Adults Fellowship",
    "Special Thanksgiving Service",
    "Outreach & Community Ministry",
]

VISITOR_TYPE_OPTIONS: List[str] = [
    "First-Time Visitor",
    "Returning Visitor",
]


def normalize_ctg_ten_parish(parish_raw: str) -> str:
    """Normalizes any parish string to one of the 10 official CTG parishes, or raises ValueError."""
    cleaned = re.sub(r"\s+", " ", str(parish_raw or "").strip()).upper()
    if cleaned in PARISH_CANONICAL_MAP:
        return PARISH_CANONICAL_MAP[cleaned]
    for k, v in PARISH_CANONICAL_MAP.items():
        if k in cleaned:
            return v
    raise ValueError(f"Invalid or unsupported CTG parish: '{parish_raw}'")


def ensure_visitor_attendance_tables(db: DatabaseManager) -> None:
    """Creates visitor_attendance_records and visitor_attendance_settings tables safely (idempotent migration)."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS visitor_attendance_records (
            visitor_id TEXT PRIMARY KEY,
            visitor_name TEXT NOT NULL,
            date_of_visit TEXT NOT NULL,
            parish TEXT NOT NULL,
            church_activity TEXT NOT NULL,
            contact_number TEXT DEFAULT '',
            address TEXT DEFAULT '',
            visitor_type TEXT NOT NULL DEFAULT 'First-Time Visitor',
            number_of_visitors INTEGER NOT NULL DEFAULT 1,
            remarks TEXT DEFAULT '',
            encoded_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS visitor_attendance_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS inactive_attendance_records (
            inactive_id TEXT PRIMARY KEY,
            member_name TEXT NOT NULL,
            family_id TEXT DEFAULT '',
            date_of_attendance TEXT NOT NULL,
            parish TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Adult / Senior',
            church_activity TEXT NOT NULL,
            contact_number TEXT DEFAULT '',
            address TEXT DEFAULT '',
            attendance_type TEXT NOT NULL DEFAULT 'Attended Worship Service',
            number_of_attendees INTEGER NOT NULL DEFAULT 1,
            remarks TEXT DEFAULT '',
            encoded_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS inactive_attendance_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )



def extract_visitor_names_from_weekly_report_record(rec: Dict[str, Any]) -> List[str]:
    """
    Extracts visitor names from a Parish Weekly Report record (from 'visitors', 'visitor_names',
    'mass_remarks', or 'remarks' where 'Visitors:' / 'Visitors;' / 'Visitor:' / 'Bisita:' appears).
    """
    if not isinstance(rec, dict):
        return []
    names: List[str] = []
    for direct_key in ("visitors", "visitor_names"):
        val = rec.get(direct_key)
        if isinstance(val, list):
            for item in val:
                s = str(item or "").strip()
                if s and s not in names:
                    names.append(s)
        elif isinstance(val, str) and val.strip():
            for part in re.split(r"[;,\n|]+", val):
                s = part.strip(" .:-")
                if len(s) >= 2 and s not in names:
                    names.append(s)

    for rem_key in ("mass_remarks", "remarks"):
        rem_txt = str(rec.get(rem_key) or "").strip()
        if not rem_txt:
            continue
        for line in re.split(r"[\n|]+", rem_txt):
            m = re.search(r"\b(?:Visitors?|Bisita)\s*[:;\-]\s*(.+)", line, flags=re.IGNORECASE)
            if not m:
                continue
            seg = m.group(1).strip()
            # Stop at next known section header if present on the same line
            seg = re.split(
                r"\b(?:House\s+Church|Online\s+Mass|Mission(?:ary)?\s+(?:diay|Work)|House\s+Visitation|Indoctrination|ATTENDANCE)\b",
                seg,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()
            for token in re.split(r"[;,]+", seg):
                clean_nm = re.sub(r"\s+", " ", token).strip(" .:-")
                if (
                    len(clean_nm) >= 2
                    and not any(
                        kw in clean_nm.upper()
                        for kw in ("MASS", "PAMPAMILYA", "EVANGELIO", "HOUSE CHURCH", "ONLINE", "VISITOR", "NONE", "WALA", "N/A")
                    )
                ):
                    clean_nm = re.sub(
                        r"\b([A-Za-z]+)\s+([a-zA-Z])$",
                        lambda mx: f"{mx.group(1)} {mx.group(2).upper()}.",
                        clean_nm,
                    )
                    if clean_nm not in names:
                        names.append(clean_nm)
    return names

def _normalize_weekly_report_date_to_iso(raw_date: str, month_name: str = "", year_default: int = 2027) -> str:
    """Normalizes MM/DD/YY or MM/DD/YYYY from a Weekly Report into YYYY-MM-DD."""
    s = str(raw_date or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return s
    m = re.match(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})$", s)
    if m:
        mm, dd, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if yy < 100:
            yy += 2000
        return f"{yy:04d}-{mm:02d}-{dd:02d}"
    months_map = {
        "JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4, "MAY": 5, "JUNE": 6,
        "JULY": 7, "AUGUST": 8, "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12,
    }
    mm_fallback = months_map.get(str(month_name or "").strip().upper(), 1)
    return f"{year_default:04d}-{mm_fallback:02d}-01"


class VisitorAttendanceService:
    """
    Server-side RBAC-enforced service for managing Visitor Attendance across all 10 CTG Parishes.
    Never trusts browser or session-state role values alone when server account context is available.
    """

    def __init__(self, db: Optional[DatabaseManager] = None, audit: Optional[AuditLogger] = None):
        self.db = db or DatabaseManager()
        ensure_visitor_attendance_tables(self.db)
        self.audit = audit or AuditLogger(self.db)

    def _verify_actor_context(self, actor: Dict[str, Any]) -> Tuple[bool, str, str]:
        """
        Verifies the actor's role and assigned parish on the server side.
        Returns (is_master_admin, canonical_assigned_parish, actor_username).
        """
        if not actor or not isinstance(actor, dict):
            raise PermissionError("Access Denied: Missing authenticated user context.")
        username = str(actor.get("username") or actor.get("account_id") or "").strip().lower()
        claimed_role = str(actor.get("role") or "").strip()
        claimed_login_role = str(actor.get("login_role") or claimed_role).strip()
        raw_parish = str(actor.get("assigned_parish") or "").strip()

        sec_row = None
        try:
            sec_row = self.db.fetch_one(
                "SELECT role, assigned_parish, account_status FROM security_admin_accounts WHERE LOWER(username) = %s",
                (username,),
            )
        except Exception:
            sec_row = None

        db_row = None
        try:
            db_row = self.db.fetch_one(
                "SELECT role, assigned_parish, is_active FROM baptismal_accounts WHERE LOWER(username) = %s OR account_id = %s",
                (username, str(actor.get("account_id") or "")),
            )
        except Exception:
            db_row = None

        if sec_row:
            st_status = str(sec_row.get("account_status") or "ACTIVE").upper()
            if st_status in ("INACTIVE", "SUSPENDED", "REVOKED", "LOCKED"):
                raise PermissionError(f"Access Denied: Account '{username}' is currently {st_status}.")
            server_role = str(sec_row.get("role") or "")
            server_parish = str(sec_row.get("assigned_parish") or raw_parish)
        elif db_row:
            if not int(db_row.get("is_active") or 0):
                raise PermissionError(f"Access Denied: Account '{username}' is deactivated.")
            server_role = str(db_row.get("role") or "")
            server_parish = str(db_row.get("assigned_parish") or raw_parish)
        else:
            server_role = claimed_role
            server_parish = raw_parish

        if claimed_login_role and claimed_login_role not in ("Master Admin", "Super Admin"):
            is_master = False
        else:
            is_master = (server_role in ("Master Admin", "Super Admin")) and (
                claimed_role in ("Master Admin", "Super Admin")
            )

        if is_master:
            return True, "ALL_TEN_PARISHES", username or "master_admin"

        if server_role not in ("Parish Leader Admin", "Parish Leader", "Diocese Admin", "Encoder"):
            raise PermissionError("Access Denied: Only authorized Master Admin or Parish Leader Admin accounts may access Visitor Attendance.")

        if not server_parish or server_parish.upper() in ("ALL", "ALL_NINE_PARISHES", "ALL_TEN_PARISHES"):
            raise PermissionError("Access Denied: Parish Leader Admin must have a specific assigned parish.")

        canon_parish = normalize_ctg_ten_parish(server_parish)
        return False, canon_parish, username or "parish_leader"

    def sync_visitors_from_weekly_reports(
        self,
        weekly_records_path: str = "ctg_weekly_monitoring_records.json",
        weekly_records_dict: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Automatically pulls and synchronizes visitor attendance entries reported by parishes
        in their Weekly Reports ('ctg_weekly_monitoring_records.json') into visitor_attendance_records.
        Uses deterministic IDs (VIS-PWR-...) so repeated syncs never duplicate entries.
        """
        import os as _os
        data_map: Dict[str, Any] = {}
        if isinstance(weekly_records_dict, dict):
            data_map = weekly_records_dict
        elif _os.path.exists(weekly_records_path):
            try:
                with open(weekly_records_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data_map = loaded
            except Exception:
                data_map = {}

        # Always clear all auto-synced Weekly Report visitor rows first (including legacy 'Inactive Member (Weekly Report)' / 'weekly_report_inactive_sync')
        # so Total Attendance Entries and Total Visitors Headcount match ONLY the exact current Visitors count in Weekly Reports!
        try:
            self.db.execute(
                "DELETE FROM visitor_attendance_records WHERE visitor_id LIKE %s OR visitor_id LIKE %s OR encoded_by IN (%s, %s) OR visitor_type = %s",
                ("VIS-PWR-%", "VIS-INA-%", "weekly_report_auto_sync", "weekly_report_inactive_sync", "Inactive Member (Weekly Report)"),
            )
        except Exception:
            pass

        if not data_map:
            try:
                InactiveAttendanceService(db=self.db, audit=self.audit).sync_inactive_from_weekly_reports(
                    weekly_records_path=weekly_records_path,
                    weekly_records_dict={},
                )
            except Exception:
                pass
            return 0

        _month_rank = {m.upper(): i for i, m in enumerate(MONTHS_2027_LIST)}
        _week_rank = {w.upper(): i for i, w in enumerate(WEEKS_2027_LIST)}
        def _sort_rec_key(item_kv):
            rk_s, r_d = item_kv
            if not isinstance(r_d, dict):
                return (99, 99, rk_s)
            m_s = str(r_d.get("month") or (rk_s.split("__")[1] if "__" in rk_s else "JANUARY")).strip().upper()
            w_s = str(r_d.get("week") or (rk_s.split("__")[2] if rk_s.count("__") >= 2 else "1ST WEEK")).strip().upper()
            return (_month_rank.get(m_s, 99), _week_rank.get(w_s, 99), rk_s)

        seen_visitors_by_parish: Dict[str, set] = {}
        synced_count = 0
        now_iso = datetime.now(timezone.utc).isoformat()
        for rec_key, rec in sorted(data_map.items(), key=_sort_rec_key):
            if not isinstance(rec, dict) or not rec.get("has_data") or rec.get("no_report_locked") or rec.get("explicitly_deleted"):
                continue
            raw_parish = str(rec.get("parish") or rec_key.split("__")[0]).strip()
            try:
                canon_parish = normalize_ctg_ten_parish(raw_parish)
            except ValueError:
                continue
            month_str = str(rec.get("month") or (rec_key.split("__")[1] if "__" in rec_key else "January")).strip().title()
            week_str = str(rec.get("week") or (rec_key.split("__")[2] if rec_key.count("__") >= 2 else "1st Week")).strip()
            iso_date = _normalize_weekly_report_date_to_iso(str(rec.get("report_date") or ""), month_name=month_str)
            p_code = re.sub(r"[^A-Z]", "", canon_parish.upper())[:4]
            w_code = re.sub(r"[^A-Z0-9]", "", f"{month_str[:3].upper()}{week_str[:2].upper()}")
            activity_lbl = f"Saturday Worship Service (Weekly Report — {month_str} {week_str})"
            rem_lbl = f"Synced from {canon_parish} Weekly Report ({month_str} - {week_str}, Date: {rec.get('report_date') or iso_date})"

            def _upsert_synced_row(det_vid: str, nm_val: str, act_val: str, vtype_val: str, rem_val: str, enc_val: str) -> None:
                existing = self.db.fetch_one(
                    "SELECT visitor_id FROM visitor_attendance_records WHERE visitor_id = %s",
                    (det_vid,),
                )
                if existing:
                    self.db.execute(
                        """
                        UPDATE visitor_attendance_records
                        SET visitor_name = %s,
                            date_of_visit = %s,
                            parish = %s,
                            church_activity = %s,
                            visitor_type = %s,
                            remarks = %s,
                            updated_at = %s
                        WHERE visitor_id = %s
                        """,
                        (nm_val, iso_date, canon_parish, act_val, vtype_val, rem_val, now_iso, det_vid),
                    )
                else:
                    self.db.execute(
                        """
                        INSERT INTO visitor_attendance_records (
                            visitor_id, visitor_name, date_of_visit, parish, church_activity,
                            contact_number, address, visitor_type, number_of_visitors, remarks,
                            encoded_by, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            det_vid,
                            nm_val,
                            iso_date,
                            canon_parish,
                            act_val,
                            "",
                            canon_parish,
                            vtype_val,
                            1,
                            rem_val,
                            enc_val,
                            now_iso,
                            now_iso,
                        ),
                    )

            # 1. Sync Visitors (structured visitors_records or legacy remarks/visitor_names)
            vis_entries = []
            for v_rec in (rec.get("visitors_records") or []):
                if isinstance(v_rec, dict) and str(v_rec.get("name", "") or "").strip():
                    acts = []
                    if int(v_rec.get("mass", 0) or 0) > 0: acts.append("Mass")
                    if int(v_rec.get("pampamilya", 0) or 0) > 0: acts.append("Pampamilya")
                    if int(v_rec.get("online", 0) or 0) > 0: acts.append("Online")
                    if canon_parish != "HONGKONG PARISH":
                        if int(v_rec.get("youth", 0) or 0) > 0: acts.append("Youth Fell.")
                        if int(v_rec.get("kids", 0) or 0) > 0: acts.append("Kids Fell.")
                    if int(v_rec.get("adal", 0) or 0) > 0: acts.append("Adal")
                    act_s = f"{activity_lbl} [{', '.join(acts)}]" if acts else activity_lbl
                    extra_r = str(v_rec.get("remarks", ""))
                    vis_entries.append((
                        str(v_rec.get("name", "") or "").strip(),
                        act_s,
                        f"{rem_lbl} — {extra_r}".strip(" —") if extra_r else rem_lbl,
                    ))
            if not vis_entries:
                for v_nm in extract_visitor_names_from_weekly_report_record(rec):
                    if str(v_nm or '').strip():
                        vis_entries.append((str(v_nm or '').strip(), activity_lbl, rem_lbl))

            p_seen = seen_visitors_by_parish.setdefault(canon_parish, set())
            for idx, (v_nm, v_act, v_rem) in enumerate(vis_entries, start=1):
                norm_v_nm = re.sub(r"\s+", " ", v_nm.strip().lower())
                v_type_lbl = "Returning Visitor" if norm_v_nm in p_seen else "First-Time Visitor"
                if norm_v_nm:
                    p_seen.add(norm_v_nm)
                _upsert_synced_row(
                    f"VIS-PWR-{p_code}-{w_code}-{idx:02d}",
                    v_nm,
                    v_act,
                    v_type_lbl,
                    v_rem,
                    "weekly_report_auto_sync",
                )
                synced_count += 1

            # Note: Attended Inactive Members ('Inactive Member (Weekly Report)' / 'weekly_report_inactive_sync')
            # are synced exclusively into inactive_attendance_records below so Visitor Attendance KPI totals
            # (Total Attendance Entries & Total Visitors Headcount) reflect ONLY actual Visitors!
        try:
            InactiveAttendanceService(db=self.db, audit=self.audit).sync_inactive_from_weekly_reports(
                weekly_records_path=weekly_records_path,
                weekly_records_dict=data_map,
            )
        except Exception:
            pass
        return synced_count

    def _next_visitor_id(self) -> str:
        year_now = datetime.now(timezone.utc).year
        rows = self.db.fetch_all("SELECT visitor_id FROM visitor_attendance_records")
        max_seq = 0
        for r in rows:
            vid = str(r.get("visitor_id") or "")
            m = re.search(r"(\d+)$", vid)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        return f"VIS-{year_now}-{max_seq + 1:05d}"

    def record_visitor_attendance(
        self,
        actor: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Creates a new Visitor Attendance record with strict server-side parish RBAC."""
        is_master, assigned_parish, actor_uname = self._verify_actor_context(actor)

        visitor_name = re.sub(r"\s+", " ", str(payload.get("visitor_name") or "").strip())
        if not visitor_name:
            raise ValueError("Visitor Name is required.")

        date_of_visit = str(payload.get("date_of_visit") or "").strip()
        if not date_of_visit:
            date_of_visit = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        requested_parish_raw = str(payload.get("parish") or assigned_parish).strip()
        target_parish = normalize_ctg_ten_parish(requested_parish_raw)

        if not is_master and target_parish != assigned_parish:
            self.audit.log_event(
                account_id=actor_uname,
                event_type="VISITOR_ATTENDANCE_CROSS_PARISH_DENIED",
                outcome="DENIED",
                metadata={"assigned_parish": assigned_parish, "attempted_parish": target_parish},
            )
            raise PermissionError(
                f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot encode visitor attendance for '{target_parish}'."
            )

        church_activity = str(payload.get("church_activity") or DEFAULT_CHURCH_ACTIVITIES[0]).strip() or DEFAULT_CHURCH_ACTIVITIES[0]
        contact_number = str(payload.get("contact_number") or "").strip()
        address = str(payload.get("address") or "").strip()
        visitor_type = str(payload.get("visitor_type") or "First-Time Visitor").strip()
        if visitor_type not in VISITOR_TYPE_OPTIONS:
            visitor_type = "First-Time Visitor"

        try:
            number_of_visitors = max(1, int(payload.get("number_of_visitors") or 1))
        except Exception:
            number_of_visitors = 1

        remarks = str(payload.get("remarks") or "").strip()
        visitor_id = self._next_visitor_id()
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            INSERT INTO visitor_attendance_records (
                visitor_id, visitor_name, date_of_visit, parish, church_activity,
                contact_number, address, visitor_type, number_of_visitors, remarks,
                encoded_by, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                visitor_id,
                visitor_name,
                date_of_visit,
                target_parish,
                church_activity,
                contact_number,
                address,
                visitor_type,
                number_of_visitors,
                remarks,
                actor_uname,
                now_iso,
                now_iso,
            ),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="VISITOR_ATTENDANCE_RECORDED",
            outcome="SUCCESS",
            related_record_id=visitor_id,
            metadata={
                "parish": target_parish,
                "visitor_name": visitor_name,
                "date_of_visit": date_of_visit,
                "visitor_type": visitor_type,
                "number_of_visitors": number_of_visitors,
            },
        )
        return self.get_visitor_record(actor, visitor_id)

    def get_visitor_record(self, actor: Dict[str, Any], visitor_id: str) -> Dict[str, Any]:
        is_master, assigned_parish, _ = self._verify_actor_context(actor)
        row = self.db.fetch_one(
            "SELECT * FROM visitor_attendance_records WHERE visitor_id = %s",
            (visitor_id,),
        )
        if not row:
            raise KeyError(f"Visitor record '{visitor_id}' not found.")
        if not is_master and normalize_ctg_ten_parish(row["parish"]) != assigned_parish:
            raise PermissionError("Access Denied: Cannot view another parish's visitor record.")
        return dict(row)

    def update_visitor_record(
        self,
        actor: Dict[str, Any],
        visitor_id: str,
        updates: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Updates an existing visitor record with strict server-side parish ownership verification."""
        is_master, assigned_parish, actor_uname = self._verify_actor_context(actor)
        existing = self.db.fetch_one(
            "SELECT * FROM visitor_attendance_records WHERE visitor_id = %s",
            (visitor_id,),
        )
        if not existing:
            raise KeyError(f"Visitor record '{visitor_id}' not found.")
        rec_parish = normalize_ctg_ten_parish(existing["parish"])
        if not is_master and rec_parish != assigned_parish:
            raise PermissionError(
                f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot modify visitor record in '{rec_parish}'."
            )

        new_parish = rec_parish
        if "parish" in updates and str(updates["parish"] or "").strip():
            cand_parish = normalize_ctg_ten_parish(str(updates["parish"]))
            if not is_master and cand_parish != assigned_parish:
                raise PermissionError("Access Denied: Parish Leader Admin cannot transfer a visitor record to another parish.")
            new_parish = cand_parish

        new_name = re.sub(r"\s+", " ", str(updates.get("visitor_name", existing["visitor_name"]) or "").strip()) or existing["visitor_name"]
        new_date = str(updates.get("date_of_visit", existing["date_of_visit"]) or "").strip() or existing["date_of_visit"]
        new_act = str(updates.get("church_activity", existing["church_activity"]) or "").strip() or existing["church_activity"]
        new_contact = str(updates.get("contact_number", existing["contact_number"]) or "").strip()
        new_addr = str(updates.get("address", existing["address"]) or "").strip()
        new_type = str(updates.get("visitor_type", existing["visitor_type"]) or "").strip()
        if new_type not in VISITOR_TYPE_OPTIONS:
            new_type = existing["visitor_type"]
        try:
            new_num = max(1, int(updates.get("number_of_visitors", existing["number_of_visitors"]) or 1))
        except Exception:
            new_num = int(existing["number_of_visitors"] or 1)
        new_rem = str(updates.get("remarks", existing["remarks"]) or "").strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            UPDATE visitor_attendance_records
            SET visitor_name = %s,
                date_of_visit = %s,
                parish = %s,
                church_activity = %s,
                contact_number = %s,
                address = %s,
                visitor_type = %s,
                number_of_visitors = %s,
                remarks = %s,
                updated_at = %s
            WHERE visitor_id = %s
            """,
            (
                new_name,
                new_date,
                new_parish,
                new_act,
                new_contact,
                new_addr,
                new_type,
                new_num,
                new_rem,
                now_iso,
                visitor_id,
            ),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="VISITOR_ATTENDANCE_UPDATED",
            outcome="SUCCESS",
            related_record_id=visitor_id,
            metadata={"parish": new_parish, "visitor_name": new_name},
        )
        return self.get_visitor_record(actor, visitor_id)

    def delete_visitor_record(self, actor: Dict[str, Any], visitor_id: str) -> bool:
        is_master, assigned_parish, actor_uname = self._verify_actor_context(actor)
        existing = self.db.fetch_one(
            "SELECT * FROM visitor_attendance_records WHERE visitor_id = %s",
            (visitor_id,),
        )
        if not existing:
            return False
        rec_parish = normalize_ctg_ten_parish(existing["parish"])
        if not is_master and rec_parish != assigned_parish:
            raise PermissionError("Access Denied: Cannot delete another parish's visitor record.")
        self.db.execute("DELETE FROM visitor_attendance_records WHERE visitor_id = %s", (visitor_id,))
        self.audit.log_event(
            account_id=actor_uname,
            event_type="VISITOR_ATTENDANCE_DELETED",
            outcome="SUCCESS",
            related_record_id=visitor_id,
            metadata={"parish": rec_parish},
        )
        return True

    def list_visitor_records(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
        date_from: str = "",
        date_to: str = "",
        visitor_type_filter: str = "ALL",
        activity_filter: str = "ALL",
    ) -> List[Dict[str, Any]]:
        """
        Lists visitor attendance records with strict backend parish isolation.
        If a Parish Leader Admin passes parish_filter for another parish, raises PermissionError.
        """
        is_master, assigned_parish, _ = self._verify_actor_context(actor)

        if not is_master:
            if parish_filter and parish_filter.upper() not in ("ALL", "") and normalize_ctg_ten_parish(parish_filter) != assigned_parish:
                raise PermissionError(
                    f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot query visitor records for '{parish_filter}'."
                )
            effective_parish = assigned_parish
        else:
            if parish_filter and parish_filter.upper() not in ("ALL", "ALL PARISHES", "LAHAT NG PAROKYA"):
                effective_parish = normalize_ctg_ten_parish(parish_filter)
            else:
                effective_parish = "ALL"

        rows = self.db.fetch_all(
            "SELECT * FROM visitor_attendance_records ORDER BY date_of_visit DESC, visitor_id DESC"
        )
        results: List[Dict[str, Any]] = []
        q = str(search_query or "").strip().lower()
        df_s = str(date_from or "").strip()
        dt_s = str(date_to or "").strip()
        vt_s = str(visitor_type_filter or "ALL").strip()
        ac_s = str(activity_filter or "ALL").strip()

        for r in rows:
            rec_p = normalize_ctg_ten_parish(r["parish"])
            if effective_parish != "ALL" and rec_p != effective_parish:
                continue
            if vt_s not in ("ALL", "") and str(r.get("visitor_type") or "") != vt_s:
                continue
            if ac_s not in ("ALL", "") and str(r.get("church_activity") or "") != ac_s:
                continue
            d_vis = str(r.get("date_of_visit") or "")
            if df_s and d_vis < df_s:
                continue
            if dt_s and d_vis > dt_s:
                continue
            if q:
                blob = " ".join(
                    str(r.get(k) or "")
                    for k in ("visitor_id", "visitor_name", "parish", "church_activity", "contact_number", "address", "visitor_type", "remarks")
                ).lower()
                if q not in blob:
                    continue
            results.append(dict(r))
        return results

    def get_summaries(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
    ) -> Dict[str, Any]:
        """Computes Parish-based Attendance Summary, Date-based Attendance Summary, and KPI totals."""
        records = self.list_visitor_records(actor, parish_filter=parish_filter)
        total_records = len(records)
        total_visitors_headcount = sum(int(r.get("number_of_visitors") or 1) for r in records)
        first_time_count = sum(
            int(r.get("number_of_visitors") or 1)
            for r in records
            if str(r.get("visitor_type") or "") == "First-Time Visitor"
        )
        returning_count = sum(
            int(r.get("number_of_visitors") or 1)
            for r in records
            if str(r.get("visitor_type") or "") == "Returning Visitor"
        )

        parish_buckets: Dict[str, Dict[str, Any]] = {}
        date_buckets: Dict[str, Dict[str, Any]] = {}

        for r in records:
            p_name = normalize_ctg_ten_parish(r["parish"])
            v_cnt = int(r.get("number_of_visitors") or 1)
            is_ft = (str(r.get("visitor_type") or "") == "First-Time Visitor")
            if p_name not in parish_buckets:
                parish_buckets[p_name] = {
                    "Parish": p_name,
                    "Attendance Entries": 0,
                    "Total Visitors": 0,
                    "First-Time Visitors": 0,
                    "Returning Visitors": 0,
                }
            parish_buckets[p_name]["Attendance Entries"] += 1
            parish_buckets[p_name]["Total Visitors"] += v_cnt
            if is_ft:
                parish_buckets[p_name]["First-Time Visitors"] += v_cnt
            else:
                parish_buckets[p_name]["Returning Visitors"] += v_cnt

            d_key = str(r.get("date_of_visit") or "Unspecified")
            if d_key not in date_buckets:
                date_buckets[d_key] = {
                    "Date of Visit": d_key,
                    "Attendance Entries": 0,
                    "Total Visitors": 0,
                    "First-Time Visitors": 0,
                    "Returning Visitors": 0,
                }
            date_buckets[d_key]["Attendance Entries"] += 1
            date_buckets[d_key]["Total Visitors"] += v_cnt
            if is_ft:
                date_buckets[d_key]["First-Time Visitors"] += v_cnt
            else:
                date_buckets[d_key]["Returning Visitors"] += v_cnt

        parish_summary = sorted(parish_buckets.values(), key=lambda x: (-x["Total Visitors"], x["Parish"]))
        date_summary = sorted(date_buckets.values(), key=lambda x: x["Date of Visit"], reverse=True)

        return {
            "total_entries": total_records,
            "total_visitors": total_visitors_headcount,
            "first_time_visitors": first_time_count,
            "returning_visitors": returning_count,
            "parish_summary": parish_summary,
            "date_summary": date_summary,
        }

    def detect_duplicate_visitors(self, actor: Dict[str, Any], parish_filter: str = "ALL") -> List[Dict[str, Any]]:
        """Detects duplicate visitor attendance entries (same normalized Visitor Name + Date of Visit + Parish)."""
        records = self.list_visitor_records(actor, parish_filter=parish_filter)
        seen: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
        for r in records:
            key = (
                re.sub(r"\s+", " ", str(r.get("visitor_name") or "").strip().lower()),
                str(r.get("date_of_visit") or "").strip(),
                normalize_ctg_ten_parish(r["parish"]),
            )
            seen.setdefault(key, []).append(r)
        dups: List[Dict[str, Any]] = []
        for (nm, dt, pr), group in seen.items():
            if len(group) > 1:
                dups.append({
                    "Visitor Name": group[0]["visitor_name"],
                    "Date of Visit": dt,
                    "Parish": pr,
                    "Duplicate Count": len(group),
                    "Visitor IDs": ", ".join(g["visitor_id"] for g in group),
                })
        return dups

    def validate_attendance_records(self, actor: Dict[str, Any], parish_filter: str = "ALL") -> List[Dict[str, Any]]:
        """Validates visitor records for missing contact/address or date format anomalies."""
        records = self.list_visitor_records(actor, parish_filter=parish_filter)
        issues: List[Dict[str, Any]] = []
        for r in records:
            row_issues = []
            if not str(r.get("contact_number") or "").strip():
                row_issues.append("Missing Contact Number")
            if not str(r.get("address") or "").strip():
                row_issues.append("Missing Address")
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(r.get("date_of_visit") or "")):
                row_issues.append("Non-ISO Date Format")
            if row_issues:
                issues.append({
                    "Visitor ID": r["visitor_id"],
                    "Visitor Name": r["visitor_name"],
                    "Parish": r["parish"],
                    "Date of Visit": r["date_of_visit"],
                    "Validation Notes": "; ".join(row_issues),
                })
        return issues

    def export_to_excel_bytes(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
    ) -> bytes:
        """Exports authorized Visitor Attendance records and Parish/Date summaries to an Excel (.xlsx) workbook."""
        import openpyxl

        records = self.list_visitor_records(actor, parish_filter=parish_filter, search_query=search_query)
        sums = self.get_summaries(actor, parish_filter=parish_filter)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "VISITOR ATTENDANCE"
        headers = [
            "Visitor ID",
            "Visitor Name",
            "Date of Visit",
            "Parish",
            "Church Activity / Event",
            "Contact Number",
            "Address",
            "First-Time / Returning",
            "Number of Visitors",
            "Remarks",
            "Encoded By",
            "Updated At",
        ]
        ws.append(headers)
        for r in records:
            ws.append([
                r.get("visitor_id", ""),
                r.get("visitor_name", ""),
                r.get("date_of_visit", ""),
                r.get("parish", ""),
                r.get("church_activity", ""),
                r.get("contact_number", ""),
                r.get("address", ""),
                r.get("visitor_type", ""),
                int(r.get("number_of_visitors") or 1),
                r.get("remarks", ""),
                r.get("encoded_by", ""),
                r.get("updated_at", ""),
            ])
        ws.append([])
        ws.append(["TOTAL ENTRIES", len(records), "TOTAL VISITORS", sums["total_visitors"], "FIRST-TIME", sums["first_time_visitors"], "RETURNING", sums["returning_visitors"]])

        ws_p = wb.create_sheet("PARISH SUMMARY")
        ws_p.append(["Parish", "Attendance Entries", "Total Visitors", "First-Time Visitors", "Returning Visitors"])
        for ps in sums["parish_summary"]:
            ws_p.append([ps["Parish"], ps["Attendance Entries"], ps["Total Visitors"], ps["First-Time Visitors"], ps["Returning Visitors"]])

        ws_d = wb.create_sheet("DATE SUMMARY")
        ws_d.append(["Date of Visit", "Attendance Entries", "Total Visitors", "First-Time Visitors", "Returning Visitors"])
        for ds in sums["date_summary"]:
            ws_d.append([ds["Date of Visit"], ds["Attendance Entries"], ds["Total Visitors"], ds["First-Time Visitors"], ds["Returning Visitors"]])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def build_printable_attendance_report_html(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
    ) -> bytes:
        """Builds a clean, print-ready HTML report of authorized Visitor Attendance records."""
        records = self.list_visitor_records(actor, parish_filter=parish_filter, search_query=search_query)
        sums = self.get_summaries(actor, parish_filter=parish_filter)
        scope_title = parish_filter if parish_filter not in ("ALL", "") else "All Authorized Parishes"
        rows_html = []
        for idx, r in enumerate(records, start=1):
            rows_html.append(
                f"<tr>"
                f"<td>{idx}</td>"
                f"<td>{_html_esc(str(r.get('visitor_id', '')))}</td>"
                f"<td><b>{_html_esc(str(r.get('visitor_name', '')))}</b></td>"
                f"<td>{_html_esc(str(r.get('date_of_visit', '')))}</td>"
                f"<td>{_html_esc(str(r.get('parish', '')))}</td>"
                f"<td>{_html_esc(str(r.get('church_activity', '')))}</td>"
                f"<td>{_html_esc(str(r.get('visitor_type', '')))}</td>"
                f"<td style='text-align:center;'>{int(r.get('number_of_visitors') or 1)}</td>"
                f"<td>{_html_esc(str(r.get('contact_number', '')))}</td>"
                f"<td>{_html_esc(str(r.get('address', '')))}</td>"
                f"<td>{_html_esc(str(r.get('remarks', '')))}</td>"
                f"</tr>"
            )
        body_rows = "\n".join(rows_html) or "<tr><td colspan='11' style='text-align:center;'>No visitor attendance records found.</td></tr>"
        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>CTG Visitor Attendance Printable Report — {_html_esc(scope_title)}</title>
<style>
  body {{ font-family: Arial, sans-serif; color: #0B1730; margin: 20px; }}
  h2 {{ margin-bottom: 4px; color: #10213D; }}
  .meta {{ font-size: 13px; color: #475569; margin-bottom: 14px; }}
  .summary-grid {{ display: flex; gap: 14px; margin-bottom: 16px; flex-wrap: wrap; }}
  .summary-box {{ border: 1px solid #CBD5E1; border-left: 4px solid #D4A640; padding: 8px 14px; border-radius: 6px; background: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border: 1px solid #CBD5E1; padding: 6px 8px; text-align: left; }}
  th {{ background: #10213D; color: #FFFFFF; }}
  @media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:12px;">
    <button onclick="window.print()" style="background:#10213D;color:#FFF;border:2px solid #D4A640;padding:8px 16px;border-radius:6px;font-weight:bold;cursor:pointer;">🖨️ Print Visitor Attendance Report</button>
  </div>
  <h2>Church of the Temple of God — Visitor Attendance Report</h2>
  <div class="meta">Scope: <b>{_html_esc(scope_title)}</b> &bull; Generated: {_html_esc(datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))}</div>
  <div class="summary-grid">
    <div class="summary-box"><b>Total Entries:</b> {sums['total_entries']}</div>
    <div class="summary-box"><b>Total Visitors:</b> {sums['total_visitors']}</div>
    <div class="summary-box"><b>First-Time Visitors:</b> {sums['first_time_visitors']}</div>
    <div class="summary-box"><b>Returning Visitors:</b> {sums['returning_visitors']}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th><th>Visitor ID</th><th>Visitor Name</th><th>Date of Visit</th><th>Parish</th>
        <th>Church Activity</th><th>Visitor Type</th><th>Count</th><th>Contact No.</th><th>Address</th><th>Remarks</th>
      </tr>
    </thead>
    <tbody>
      {body_rows}
    </tbody>
  </table>
</body>
</html>"""
        return html.encode("utf-8")

    def get_attendance_settings(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        self._verify_actor_context(actor)
        row = self.db.fetch_one(
            "SELECT setting_value FROM visitor_attendance_settings WHERE setting_key = %s",
            ("attendance_config",),
        )
        default_cfg = {
            "activities": list(DEFAULT_CHURCH_ACTIVITIES),
            "enable_duplicate_warning": True,
            "default_visitor_type": "First-Time Visitor",
        }
        if row and row.get("setting_value"):
            try:
                loaded = json.loads(row["setting_value"])
                default_cfg.update(loaded)
            except Exception:
                pass
        return default_cfg

    def update_attendance_settings(self, actor: Dict[str, Any], new_settings: Dict[str, Any]) -> Dict[str, Any]:
        is_master, _, actor_uname = self._verify_actor_context(actor)
        if not is_master:
            raise PermissionError("Access Denied: Only Master Admin can modify Visitor Attendance settings.")
        cur = self.get_attendance_settings(actor)
        cur.update(new_settings)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute("DELETE FROM visitor_attendance_settings WHERE setting_key = %s", ("attendance_config",))
        self.db.execute(
            "INSERT INTO visitor_attendance_settings (setting_key, setting_value, updated_by, updated_at) VALUES (%s, %s, %s, %s)",
            ("attendance_config", json.dumps(cur), actor_uname, now_iso),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="VISITOR_ATTENDANCE_SETTINGS_UPDATED",
            outcome="SUCCESS",
            metadata=cur,
        )
        return cur


def build_current_hub_actor() -> Dict[str, Any]:
    """Extracts the current authenticated user context from Streamlit session_state for server-side verification."""
    if st is None:
        return {}
    role = str(st.session_state.get("user_role") or "Parish Leader")
    login_role = str(st.session_state.get("login_role") or role)
    assigned_parish = str(st.session_state.get("assigned_parish") or "LIPAY NORTE PARISH")
    username = str(st.session_state.get("logged_in_username") or st.session_state.get("current_user_name") or role).strip()
    return {
        "username": username,
        "role": role,
        "login_role": login_role,
        "assigned_parish": assigned_parish,
    }



MONTHS_2027_LIST: List[str] = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

WEEKS_2027_LIST: List[str] = [
    "1st Week", "2nd Week", "3rd Week", "4th Week", "5th Week",
]

TEMPLATE_2027_INACTIVE_ROSTER: Dict[str, Dict[str, List[str]]] = {
    "Lipay Norte Parish": {
        "ADULTS": [
            "Alfredo Jr. Tadina", "Noella Ann B. Abutin", "Eric S. Claro", "Hazam S. Claro",
            "Roselyn T. Claro", "Felomina C. Claro", "Melgar Ammang", "Celly C. Ammang",
            "Reginald B. Claro", "Avelino Valdez", "Alejandria Valdez", "Abe Valdez",
            "Vic Valdez", "Dan Valdez", "Manolito Peralta",
        ],
        "YOUTHS": [
            "Daniel S. Bilar", "Geneveve S. Bilar", "Christ Paul Claro", "Hezelyn T. Claro",
            "Trisha Mae L. Castañeda", "Lemce Raglem C. Ammang", "Jerome F. Claro",
        ],
        "KIDS": [
            "Ian Nathaniel Claro", "Mariah Ycel C. Ammang",
        ],
    },
    "Malanas Parish": {
        "ADULTS": [],
        "YOUTHS": ["Jessa O. Vizcarra"],
        "KIDS": [],
    },
    "Poblacion Parish": {
        "ADULTS": [
            "Josie Agasen", "Jhayford Benabice", "Dexter C. Laquidan", "Felix C. Laquidan",
            "Agapito Timbreza", "Marvine Timbreza", "Marjorie C. Timbreza",
            "Renalyn C. Tejada", "Maricel C. Tejada",
        ],
        "YOUTHS": [
            "Arjay Agasen", "Xyrel Timbreza", "Queen Lyrah Panganioban",
        ],
        "KIDS": ["Kasandra Astive"],
    },
    "Duplas Parish": {
        "ADULTS": [
            "Martine Balisong", "Estrella Balisong", "Edna Balisong", "Manuel Balisong",
        ],
        "YOUTHS": [],
        "KIDS": [],
    },
    "Santiago Parish": {
        "ADULTS": [
            "Princess Mae Emboltorio", "Louiegin P. Emboltorio", "J P. Emboltorio", "Teodoro D. Millan",
        ],
        "YOUTHS": ["Luke Alcantara", "Timothy A. Millan"],
        "KIDS": [],
    },
    "Caba Parish": {
        "ADULTS": [
            "Marlita Balcita", "Virsilio Cayat", "Ocmar Jr. A. Cavinta", "Gerlynmar A. Cavinta",
        ],
        "YOUTHS": [],
        "KIDS": [],
    },
    "Manila Parish": {
        "ADULTS": [
            "Marjorie Tanael", "Rolly E. Sanidad", "Jomar E. Sanidad",
            "Crisjon E. Sanidad", "Rose Ann E. Sanidad", "Joan Claro",
        ],
        "YOUTHS": ["Hannah Althea Mae Payuyo", "Nicole Candong"],
        "KIDS": [],
    },
    "Andabuen Parish": {
        "ADULTS": [
            "Fausto B. Bautista Jr.", "Leomida A. Cerdan", "Sonny R. Antonio", "Flordiliza G. Cervera",
            "Gevirlyn Labide Canlas", "Virgilio Labide Jr.", "Gesalyn Labide", "Arsenio Caasi",
            "Margarita Caasi", "Ana Pacli", "Gina C. Canta", "Angelito M. Laguisma",
            "Jennifer M. Laguisma", "Judimar S. Carolino", "Jovie Nillo", "Mean Joy Nillo",
            "Jesusas Andaya", "Domingo Orenia",
        ],
        "YOUTHS": [
            "Ruth Anne T. Bautista", "Christian C. Caalim", "Shairly C. Caalim",
            "Regie Jr. A. Cerdan", "Rejohn Paul A. Cerdan", "Jenny C. Antonio",
            "Angeline Labide", "Demir Canta", "Rafael G. Olarte", "Jeffrey Andaya",
            "John Reshlev Andaya", "Precious Joy Andaya",
        ],
        "KIDS": ["Giezarine A. Cerdan", "Sonny Jr. C. Antonio"],
    },
    "Apayao Parish": {
        "ADULTS": ["Jose D. Diwayan"],
        "YOUTHS": ["Melchizedek Tecne", "Meishaelle Tecne"],
        "KIDS": [],
    },
    "Hong Kong Parish": {
        "ADULTS": [],
        "YOUTHS": [],
        "KIDS": [],
    },
}


def _compute_2027_saturday_date_mm_dd_yy(month_name: str, week_name: str, year_val: int = 2027) -> str:
    """Computes the exact Saturday date (MM-DD-YY) for any (month_name, week_name) in 2027."""
    import calendar as _cal
    m_map = {m.upper(): idx for idx, m in enumerate(MONTHS_2027_LIST, 1)}
    m_num = m_map.get(str(month_name or "January").strip().upper(), 1)
    saturdays = []
    _, num_days = _cal.monthrange(year_val, m_num)
    for d in range(1, num_days + 1):
        if _cal.weekday(year_val, m_num, d) == _cal.SATURDAY:
            saturdays.append(f"{m_num:02d}-{d:02d}-{str(year_val)[-2:]}")
    w_digits = re.sub(r"\D", "", str(week_name or "1"))
    w_idx = max(0, (int(w_digits) - 1) if w_digits else 0)
    if not saturdays:
        return f"{m_num:02d}-02-{str(year_val)[-2:]}"
    return saturdays[min(w_idx, len(saturdays) - 1)]


def _resolve_2027_grid_date(rec: Dict[str, Any], month_name: str, week_name: str) -> str:
    auto_dt = _compute_2027_saturday_date_mm_dd_yy(month_name, week_name, 2027)
    saved_dt = str((rec or {}).get("report_date") or "").strip().replace("/", "-")
    if not saved_dt:
        return auto_dt
    if saved_dt == "01-02-27" and (str(month_name).strip().upper() != "JANUARY" or str(week_name).strip().upper() != "1ST WEEK"):
        return auto_dt
    return saved_dt


def _load_weekly_report_entry_for_grid(canon_parish: str, month_name: str, week_name: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    import os as _os
    db_path = "ctg_weekly_monitoring_records.json"
    all_db: Dict[str, Any] = {}
    if _os.path.exists(db_path):
        try:
            with open(db_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                all_db = loaded
        except Exception:
            all_db = {}
    p_up = "HONGKONG PARISH" if "HONG" in canon_parish.upper() else canon_parish.upper()
    rec_key = f"{p_up}__{month_name.upper()}__{week_name}"
    rec = dict(all_db.get(rec_key) or all_db.get(rec_key.upper()) or {})
    return rec_key, rec, all_db


def _save_and_dual_sync_weekly_grid_record(canon_parish: str, month_name: str, week_name: str, report_date: str, updated_rec: Dict[str, Any]) -> Tuple[bool, str]:
    p_up = "HONGKONG PARISH" if "HONG" in canon_parish.upper() else canon_parish.upper()
    updated_rec["parish"] = p_up
    updated_rec["month"] = month_name
    updated_rec["week"] = week_name
    updated_rec["report_date"] = report_date
    updated_rec["has_data"] = True
    try:
        import sys as _sys
        main_mod = _sys.modules.get("__main__")
        if main_mod and hasattr(main_mod, "save_weekly_monitoring_record"):
            return main_mod.save_weekly_monitoring_record(p_up, month_name, week_name, report_date, updated_rec)
    except Exception:
        pass
    rec_key, _, all_db = _load_weekly_report_entry_for_grid(canon_parish, month_name, week_name)
    all_db[rec_key] = updated_rec
    try:
        with open("ctg_weekly_monitoring_records.json", "w", encoding="utf-8") as f:
            json.dump(all_db, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return True, f"Na-save ang Attendance para sa {p_up} ({month_name} - {week_name})!"


def _delete_weekly_grid_record(canon_parish: str, month_name: str, week_name: str) -> Tuple[bool, str]:
    """Deletes/resets the weekly report attendance data for (canon_parish, month_name, week_name) so mistakes can be re-encoded without duplicates."""
    p_up = "HONGKONG PARISH" if "HONG" in canon_parish.upper() else canon_parish.upper()
    try:
        import sys as _sys
        main_mod = _sys.modules.get("__main__")
        if main_mod and hasattr(main_mod, "delete_populated_weekly_record"):
            main_mod.delete_populated_weekly_record(p_up, month_name, week_name)
            return True, f"Matagumpay na na-delete at na-reset ang data ng {p_up} ({month_name} - {week_name})!"
    except Exception:
        pass
    rec_key, _, all_db = _load_weekly_report_entry_for_grid(canon_parish, month_name, week_name)
    if rec_key in all_db:
        all_db.pop(rec_key, None)
        try:
            with open("ctg_weekly_monitoring_records.json", "w", encoding="utf-8") as f:
                json.dump(all_db, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return True, f"Matagumpay na na-delete at na-reset ang data ng {p_up} ({month_name} - {week_name})!"


def _compute_record_inact_and_vis_totals(rec: Dict[str, Any], is_hk: bool) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int]]:
    act = {
        "mass": int(rec.get("mass_a", 0) or 0) + (0 if is_hk else (int(rec.get("mass_y", 0) or 0) + int(rec.get("mass_k", 0) or 0))),
        "pampamilya": int(rec.get("pampamilya_a", 0) or 0) + (0 if is_hk else (int(rec.get("pampamilya_y", 0) or 0) + int(rec.get("pampamilya_k", 0) or 0))),
        "online": int(rec.get("online_a", 0) or 0) + (0 if is_hk else (int(rec.get("online_y", 0) or 0) + int(rec.get("online_k", 0) or 0))),
        "youth": 0 if is_hk else int(rec.get("youth_y", 0) or 0),
        "kids": 0 if is_hk else int(rec.get("kids_k", 0) or 0),
        "adal": int(rec.get("adal_a", 0) or 0) + (0 if is_hk else (int(rec.get("adal_y", 0) or 0) + int(rec.get("adal_k", 0) or 0))),
    }
    inact_list = list(rec.get("inactive_raw_rows") or [])
    if not inact_list:
        inact_list = (
            list(rec.get("inactive_adults_records") or [])
            + (0 if is_hk else list(rec.get("inactive_youths_records") or []))
            + (0 if is_hk else list(rec.get("inactive_kids_records") or []))
            if not is_hk else list(rec.get("inactive_adults_records") or [])
        )
    inact = {"mass": 0, "pampamilya": 0, "online": 0, "youth": 0, "kids": 0, "adal": 0}
    for ir in inact_list:
        if isinstance(ir, dict):
            inact["mass"] += 1 if int(ir.get("mass", 0) or 0) > 0 else 0
            inact["pampamilya"] += 1 if int(ir.get("pampamilya", 0) or 0) > 0 else 0
            inact["online"] += 1 if int(ir.get("online", 0) or 0) > 0 else 0
            if not is_hk:
                inact["youth"] += 1 if int(ir.get("youth", 0) or 0) > 0 else 0
                inact["kids"] += 1 if int(ir.get("kids", 0) or 0) > 0 else 0
            inact["adal"] += 1 if int(ir.get("adal", 0) or 0) > 0 else 0

    vis = {"mass": 0, "pampamilya": 0, "online": 0, "youth": 0, "kids": 0, "adal": 0}
    for vr in (rec.get("visitors_records") or []):
        if isinstance(vr, dict):
            vis["mass"] += 1 if int(vr.get("mass", 0) or 0) > 0 else 0
            vis["pampamilya"] += 1 if int(vr.get("pampamilya", 0) or 0) > 0 else 0
            vis["online"] += 1 if int(vr.get("online", 0) or 0) > 0 else 0
            if not is_hk:
                vis["youth"] += 1 if int(vr.get("youth", 0) or 0) > 0 else 0
                vis["kids"] += 1 if int(vr.get("kids", 0) or 0) > 0 else 0
            vis["adal"] += 1 if int(vr.get("adal", 0) or 0) > 0 else 0
    return act, inact, vis


def _extract_attended_ministry_areas_str(item: Dict[str, Any], is_hk: bool) -> str:
    areas = []
    if int(item.get("mass", 0) or 0) > 0:
        areas.append("Mass")
    if int(item.get("pampamilya", 0) or 0) > 0:
        areas.append("Pampamilya")
    if int(item.get("online", 0) or 0) > 0:
        areas.append("Online Ministry")
    if not is_hk and int(item.get("youth", 0) or 0) > 0:
        areas.append("Youth Fellowship")
    if not is_hk and int(item.get("kids", 0) or 0) > 0:
        areas.append("Kids Fellowship")
    if int(item.get("adal", 0) or 0) > 0:
        areas.append("Adal ti Evangelio")
    return ", ".join(areas)


def _build_2027_full_year_person_attendance_summary_rows(
    all_db: Dict[str, Any],
    p_up: str,
    is_hk: bool,
    mode: str,
    current_month: str = "",
    current_week: str = "",
    current_date: str = "",
    live_current_items: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Builds the chronological 2027 (Jan–Dec, 1st–5th Week) attendance summary rows for a parish,
    listing ONLY: Name, Ministry Areas Attended, Date Attended (with Month & Week), and Auto-Detected First-Time vs Returning status."""
    seen_counts: Dict[str, int] = {}
    rows_out: List[Dict[str, Any]] = []

    for m_it in MONTHS_2027_LIST:
        for w_it in WEEKS_2027_LIST:
            r_k = f"{p_up}__{m_it.upper()}__{w_it}"
            w_rec = dict(all_db.get(r_k) or all_db.get(r_k.upper()) or {})
            if m_it == current_month and w_it == current_week and live_current_items is not None:
                items_for_wk = live_current_items
                sat_dt = str(current_date or "").strip() or _resolve_2027_grid_date(w_rec, m_it, w_it)
            else:
                sat_dt = _resolve_2027_grid_date(w_rec, m_it, w_it)
                if mode == "visitors":
                    items_for_wk = list(w_rec.get("visitors_records") or [])
                    if not items_for_wk:
                        for v_nm in extract_visitor_names_from_weekly_report_record(w_rec):
                            if str(v_nm or "").strip():
                                items_for_wk.append({"name": str(v_nm).strip(), "mass": 1})
                else:
                    items_for_wk = (
                        list(w_rec.get("inactive_adults_records") or [])
                        + ([] if is_hk else list(w_rec.get("inactive_youths_records") or []))
                        + ([] if is_hk else list(w_rec.get("inactive_kids_records") or []))
                    )
                    if not items_for_wk and w_rec.get("inactive_raw_rows"):
                        items_for_wk = list(w_rec.get("inactive_raw_rows") or [])

            for it in items_for_wk:
                if not isinstance(it, dict):
                    continue
                raw_name = str(it.get("name", "") or "").strip()
                areas_str = _extract_attended_ministry_areas_str(it, is_hk)
                if not areas_str:
                    continue
                if not raw_name or raw_name.startswith("(Unnamed Inactive Row"):
                    off_lbl = it.get("row_offset") or it.get("no") or ""
                    disp_name = raw_name if raw_name else f"Unnamed Inactive Member #{off_lbl}".strip()
                    norm_k = f"__UNNAMED__{off_lbl}"
                else:
                    disp_name = raw_name
                    norm_k = re.sub(r"[^A-Z0-9]", "", raw_name.upper())

                seen_counts[norm_k] = seen_counts.get(norm_k, 0) + 1
                visit_no = seen_counts[norm_k]
                if mode == "visitors":
                    status_lbl = "🟢 First-Time Visitor" if visit_no == 1 else f"🔵 Returning Visitor ({visit_no}x Attended)"
                else:
                    status_lbl = "🟢 First-Time Visitor (Inactive Return)" if visit_no == 1 else f"🔵 Returning Visitor ({visit_no}x Attended)"

                rows_out.append({
                    "_month": m_it,
                    "_week": w_it,
                    "_date": sat_dt,
                    "_is_first_time": (visit_no == 1),
                    "_mass": 1 if int(it.get("mass", 0) or 0) > 0 else 0,
                    "_pampamilya": 1 if int(it.get("pampamilya", 0) or 0) > 0 else 0,
                    "_online": 1 if int(it.get("online", 0) or 0) > 0 else 0,
                    "_youth": 0 if is_hk else (1 if int(it.get("youth", 0) or 0) > 0 else 0),
                    "_kids": 0 if is_hk else (1 if int(it.get("kids", 0) or 0) > 0 else 0),
                    "_adal": 1 if int(it.get("adal", 0) or 0) > 0 else 0,
                    "Pangalan (Name)": disp_name,
                    "Ministry Areas na Dinaluhan": areas_str,
                    "Petsa ng Pagdalo (Date & Week)": f"{sat_dt} ({m_it} — {w_it})",
                    "Status (First-Time / Returning)": status_lbl,
                })
    return rows_out


def _render_weekly_attendance_summary_auto_calculated_card(
    rec: Dict[str, Any],
    is_hk: bool,
    inact_sums: Dict[str, int],
    vis_sums: Dict[str, int],
    parish_name: str = "",
    current_month: str = "January",
    current_week: str = "1st Week",
    current_date: str = "",
    mode: str = "visitors",
    live_current_items: Optional[List[Dict[str, Any]]] = None,
    key_prefix: str = "sum2027",
    section_number: int = 1,
) -> None:
    """Renders the focused 2027 All-Weeks & All-Months Summary Record (WEEKLY ATTENDANCE SUMMARY (AUTO-CALCULATED)):
    Shows ONLY Name, Ministry Areas Attended, Date Attended, and Auto-Detected First-Time vs Returning status,
    without 'Pumili ng Saklaw' and with a TOTAL row & Total Summary bar at the bottom of each summary."""
    if st is None:
        return
    eff_month_for_load = current_month if current_month in MONTHS_2027_LIST else "January"
    eff_week_for_load = current_week if current_week in WEEKS_2027_LIST else "1st Week"
    _, _, all_db = _load_weekly_report_entry_for_grid(
        parish_name or str(rec.get("parish") or "Lipay Norte Parish"),
        eff_month_for_load,
        eff_week_for_load,
    )
    p_up = "HONGKONG PARISH" if (is_hk or "HONG" in str(parish_name or rec.get("parish", "")).upper()) else (str(parish_name or rec.get("parish") or "LIPAY NORTE PARISH").upper())
    mode_badge = "🧑‍🤝‍🧑 Visitors Attendance" if mode == "visitors" else "🟡 Inactive Attendance"

    with st.expander(
        f"{section_number}. Summary Record para sa Lahat ng Weeks & Buwan sa Buong Taon ng 2027 ({p_up} — Jan–Dec 2027) — {mode_badge}",
        expanded=True,
    ):
        full_year_rows = _build_2027_full_year_person_attendance_summary_rows(
            all_db=all_db,
            p_up=p_up,
            is_hk=is_hk,
            mode=mode,
            current_month=eff_month_for_load,
            current_week=eff_week_for_load,
            current_date=current_date,
            live_current_items=live_current_items,
        )

        # Filter by selected Month & Week if specific Month/Week is selected; fallback to full_year_rows if specific week has 0 rows
        filtered_rows = list(full_year_rows)
        if current_month in MONTHS_2027_LIST:
            m_matched = [r for r in filtered_rows if r.get("_month") == current_month]
            if current_week in WEEKS_2027_LIST:
                mw_matched = [r for r in m_matched if r.get("_week") == current_week]
                if mw_matched:
                    filtered_rows = mw_matched
                elif m_matched:
                    filtered_rows = m_matched
            elif m_matched:
                filtered_rows = m_matched

        tot_entries = len(filtered_rows)
        tot_first_time = sum(1 for r in filtered_rows if r.get("_is_first_time"))
        tot_returning = tot_entries - tot_first_time
        tot_mass = sum(int(r.get("_mass", 0) or 0) for r in filtered_rows)
        tot_pamp = sum(int(r.get("_pampamilya", 0) or 0) for r in filtered_rows)
        tot_onl = sum(int(r.get("_online", 0) or 0) for r in filtered_rows)
        tot_yth = sum(int(r.get("_youth", 0) or 0) for r in filtered_rows)
        tot_kds = sum(int(r.get("_kids", 0) or 0) for r in filtered_rows)
        tot_adl = sum(int(r.get("_adal", 0) or 0) for r in filtered_rows)

        ministry_tot_str = (
            f"Mass: {tot_mass} | Pampamilya: {tot_pamp} | Online Ministry: {tot_onl} | "
            + ("" if is_hk else f"Youth Fellowship: {tot_yth} | Kids Fellowship: {tot_kds} | ")
            + f"Adal ti Evangelio: {tot_adl}"
        )

        display_rows = []
        for idx_r, r_item in enumerate(filtered_rows, 1):
            display_rows.append({
                "No.": str(idx_r),
                "Parokya (PARISH)": p_up,
                "Buwan (2027)": str(r_item.get("_month") or eff_month_for_load),
                "Linggo (WEEK)": str(r_item.get("_week") or eff_week_for_load),
                "DATE (MM-DD-YY)": str(r_item.get("_date") or current_date),
                "Pangalan (Name)": r_item["Pangalan (Name)"],
                "Ministry Areas na Dinaluhan": r_item["Ministry Areas na Dinaluhan"],
                "Status (First-Time / Returning)": r_item["Status (First-Time / Returning)"],
            })

        # Add TOTAL row at the bottom of the Summary table
        display_rows.append({
            "No.": "TOTAL",
            "Parokya (PARISH)": f"TOTAL ({'VISITORS' if mode == 'visitors' else 'INACTIVE'}):",
            "Buwan (2027)": current_month,
            "Linggo (WEEK)": current_week,
            "DATE (MM-DD-YY)": current_date,
            "Pangalan (Name)": f"Kabuuang Bilang: {tot_entries} Attendee(s)",
            "Ministry Areas na Dinaluhan": ministry_tot_str,
            "Status (First-Time / Returning)": f"First-Time: {tot_first_time} | Returning: {tot_returning}",
        })

        st.dataframe(display_rows, use_container_width=True, hide_index=True)
        st.markdown(
            f"<div style='background:#10213D;border:1px solid #34445E;border-left:4px solid #10B981;border-radius:8px;padding:10px 14px;margin-top:6px;color:#F8FAFC;font-size:0.86rem;'>"
            f"<b>📊 TOTAL ({mode_badge.upper()} — {_html_esc(p_up)}):</b> "
            f"<b>{tot_entries}</b> Total Record(s) &bull; "
            f"🟢 First-Time: <b>{tot_first_time}</b> &bull; "
            f"🔵 Returning: <b>{tot_returning}</b> &bull; "
            f"<b>{_html_esc(ministry_tot_str)}</b>"
            f"</div>",
            unsafe_allow_html=True,
        )


def render_combined_visitors_and_inactive_summary_portal(db: Optional[DatabaseManager] = None) -> None:
    """Renders the unified Visitors Attendance & Inactive Attendance Summary Dashboard:
    - Top Filters ONLY: Parokya (PARISH):, Buwan (2027):, Linggo (WEEK):, DATE (MM-DD-YY): (NO 'Pumili ng Saklaw')
    - Section 1: 1. Summary Record para sa Lahat ng Weeks & Buwan sa Buong Taon ng 2027 ({PARISH} — Jan–Dec 2027) — Visitors Attendance (with TOTAL at bottom)
    - Section 2: 2. Summary Record para sa Lahat ng Weeks & Buwan sa Buong Taon ng 2027 ({PARISH} — Jan–Dec 2027) — Inactive Attendance (with TOTAL at bottom)
    """
    if st is None:
        return
    vis_svc = VisitorAttendanceService(db=db)
    inact_svc = InactiveAttendanceService(db=vis_svc.db)
    actor = build_current_hub_actor()
    try:
        is_master, assigned_parish, _ = vis_svc._verify_actor_context(actor)
    except PermissionError as ex:
        st.error(f"🚫 {_safe_err_msg(ex)}")
        return

    try:
        import os as _os_vis
        _wk_f = "ctg_weekly_monitoring_records.json"
        _wk_sig = (
            f"{_os_vis.path.getmtime(_wk_f)}:{_os_vis.path.getsize(_wk_f)}"
            if _os_vis.path.exists(_wk_f)
            else "empty"
        )
        if st.session_state.get("_vis_inact_last_sync_sig") != _wk_sig:
            vis_svc.sync_visitors_from_weekly_reports()
            inact_svc.sync_inactive_from_weekly_reports()
            st.session_state["_vis_inact_last_sync_sig"] = _wk_sig
    except Exception:
        pass

    parish_choices = ALL_TEN_CTG_PARISHES if is_master else [assigned_parish]
    scope_badge = "All 10 CTG Parishes (Master Admin)" if is_master else f"{assigned_parish} (Parish Leader Scope)"

    st.markdown(
        f"""
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4A640;border-radius:10px;padding:14px 16px;margin-bottom:12px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                🧑‍🤝‍🧑🟡 CTG VISITORS ATTENDANCE &amp; INACTIVE ATTENDANCE SUMMARY (2027) &bull; {_html_esc(scope_badge)}
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.10rem;font-weight:800;">
                🧑‍🤝‍🧑 Visitors Attendance &amp; 🟡 Inactive Attendance — 2027 Summary Records (Jan–Dec 2027)
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Pinagsamang Summary Record para sa Lahat ng Weeks at Buwan sa Buong Taon ng 2027 (1. Visitors Attendance Summary &amp; 2. Inactive Attendance Summary) na may Total sa ibaba ng bawat summary.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    month_filter_options = list(MONTHS_2027_LIST) + ["Lahat ng Buwan (Jan–Dec 2027)"]
    week_filter_options = list(WEEKS_2027_LIST) + ["Lahat ng Weeks (1st–5th Week)"]

    fg_c1, fg_c2, fg_c3, fg_c4 = st.columns([1.4, 1.0, 1.0, 1.0])
    with fg_c1:
        sel_parish = st.selectbox(
            "🏛️ Parokya (PARISH):",
            parish_choices,
            disabled=(not is_master),
            key="combined_vis_inact_2027_parish",
        )
    with fg_c2:
        sel_month = st.selectbox(
            "📅 Buwan (2027):",
            month_filter_options,
            index=0,
            key="combined_vis_inact_2027_month",
        )
    with fg_c3:
        sel_week = st.selectbox(
            "🗓️ Linggo (WEEK):",
            week_filter_options,
            index=0,
            key="combined_vis_inact_2027_week",
        )

    eff_m = sel_month if sel_month in MONTHS_2027_LIST else "January"
    eff_w = sel_week if sel_week in WEEKS_2027_LIST else "1st Week"
    _, cur_rec, _ = _load_weekly_report_entry_for_grid(sel_parish, eff_m, eff_w)
    default_dt_str = _resolve_2027_grid_date(cur_rec, eff_m, eff_w)

    with fg_c4:
        sel_date = st.text_input(
            "📆 DATE (MM-DD-YY):",
            value=default_dt_str,
            key=f"combined_vis_inact_2027_date_{sel_parish}_{eff_m}_{eff_w}",
        )

    is_hk_sel = ("HONG" in str(sel_parish).upper())
    _, inact_sums_card, vis_sums_card = _compute_record_inact_and_vis_totals(cur_rec, is_hk_sel)

    # 1. Summary Record para sa Lahat ng Weeks & Buwan sa Buong Taon ng 2027 — Visitors Attendance
    _render_weekly_attendance_summary_auto_calculated_card(
        cur_rec,
        is_hk_sel,
        inact_sums_card,
        vis_sums_card,
        parish_name=sel_parish,
        current_month=sel_month,
        current_week=sel_week,
        current_date=sel_date,
        mode="visitors",
        live_current_items=None,
        key_prefix="vis_sum2027",
        section_number=1,
    )

    # 2. Summary Record para sa Lahat ng Weeks & Buwan sa Buong Taon ng 2027 — Inactive Attendance
    _render_weekly_attendance_summary_auto_calculated_card(
        cur_rec,
        is_hk_sel,
        inact_sums_card,
        vis_sums_card,
        parish_name=sel_parish,
        current_month=sel_month,
        current_week=sel_week,
        current_date=sel_date,
        mode="inactive",
        live_current_items=None,
        key_prefix="inact_sum2027",
        section_number=2,
    )


def render_visitor_attendance_portal(db: Optional[DatabaseManager] = None) -> None:
    """Renders the unified Visitors & Inactive Attendance 2027 Summary Records page in Streamlit."""
    if st is None:
        return
    render_combined_visitors_and_inactive_summary_portal(db=db)
    return
    svc = VisitorAttendanceService(db=db)
    actor = build_current_hub_actor()
    try:
        is_master, assigned_parish, _ = svc._verify_actor_context(actor)
    except PermissionError as ex:
        st.error(f"🚫 {_safe_err_msg(ex)}")
        return

    parish_choices = ALL_TEN_CTG_PARISHES if is_master else [assigned_parish]
    scope_badge = "All 10 CTG Parishes (Master Admin)" if is_master else f"{assigned_parish} (Parish Leader Scope)"

    st.markdown(
        f"""
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4A640;border-radius:10px;padding:14px 16px;margin-bottom:12px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                🧑‍🤝‍🧑 CTG VISITOR ATTENDANCE &amp; ACTIVITY MONITORING &bull; {_html_esc(scope_badge)}
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.10rem;font-weight:800;">
                🧑‍🤝‍🧑 Visitor Attendance Dashboard &amp; Parish Visitor Registry
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Dedicated visitor tracking independent of Parish Census &amp; Family Registration — record first-time and returning visitors across church activities.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    nav_sw_c1, nav_sw_c2 = st.columns([3.2, 1.2])
    with nav_sw_c2:
        if st.button("🟡 Open Inactive Attendance Dashboard", use_container_width=True, key="btn_jump_to_inactive_att_dash"):
            st.session_state["current_nav_page"] = "🟡 Inactive Attendance"
            st.rerun()

    # Automatically pull & sync Visitors reported in the parishes' Weekly Reports
    try:
        svc.sync_visitors_from_weekly_reports()
    except Exception:
        pass

    cfg = svc.get_attendance_settings(actor)
    activities_list = cfg.get("activities") or list(DEFAULT_CHURCH_ACTIVITIES)

    active_parish_flt = "ALL" if is_master else assigned_parish
    sums = svc.get_summaries(actor, parish_filter=active_parish_flt)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric("Total Attendance Entries", f"{sums['total_entries']:,}")
    with k2:
        st.metric("Total Visitors Headcount", f"{sums['total_visitors']:,}")
    with k3:
        st.metric("First-Time Visitors", f"{sums['first_time_visitors']:,}")
    with k4:
        st.metric("Returning Visitors", f"{sums['returning_visitors']:,}")

    tab_labels = [
        "📊 1. Visitor Attendance Dashboard & Summaries",
        "➕ 2. Add New Visitor / Record Attendance",
        "🔍 3. Attendance History",
        "🎛️ 4. Control Panel (Export & Printable)",
    ]
    if is_master:
        tab_labels.append("⚙️ 5. Attendance Settings (Master Admin)")

    tabs = st.tabs(tab_labels)

    with tabs[0]:
        st.markdown("#### 📋 Attendance: (VISITORS) — 2027 Weekly Report Live Grid (`Cols S–Z`)")
        st.caption(
            "Eksaktong template para sa bawat Leaders Admin (`PARISH WEEKLY REPORT` → **`Attendance: (VISITORS)`**): "
            "Ilagay ang pangalan ng bisita sa **`VISITORS (Col T)`** at i-check (`1`) ang dinaluhang gawain (`Mass`, `Pampamilya`, `Online Ministry`, `Youth Fellowship`, `Kids Fellowship`, `Adal ti Evangelio`)."
        )
        vg_c1, vg_c2, vg_c3, vg_c4 = st.columns([1.4, 1.0, 1.0, 1.0])
        with vg_c1:
            vg_parish = st.selectbox("🏛️ Parokya (PARISH):", parish_choices, disabled=(not is_master), key="vis_2027_grid_parish")
        with vg_c2:
            vg_month = st.selectbox("📅 Buwan (2027):", MONTHS_2027_LIST, index=0, key="vis_2027_grid_month")
        with vg_c3:
            vg_week = st.selectbox("🗓️ Linggo (WEEK):", WEEKS_2027_LIST, index=0, key="vis_2027_grid_week")
        _, vg_rec, _ = _load_weekly_report_entry_for_grid(vg_parish, vg_month, vg_week)
        with vg_c4:
            vg_date = st.text_input("📆 DATE (MM-DD-YY):", value=_resolve_2027_grid_date(vg_rec, vg_month, vg_week), key=f"vis_2027_grid_date_{vg_parish}_{vg_month}_{vg_week}")

        is_hk_vg = (vg_parish == "Hong Kong Parish")
        saved_vis_recs = list(vg_rec.get("visitors_records") or [])
        if not saved_vis_recs:
            for ex_vnm in extract_visitor_names_from_weekly_report_record(vg_rec):
                saved_vis_recs.append({"name": ex_vnm, "mass": 1})

        vis_grid_rows = []
        max_vis_slots = max(12, len(saved_vis_recs) + 4)
        for s_idx in range(max_vis_slots):
            vr_item = saved_vis_recs[s_idx] if s_idx < len(saved_vis_recs) and isinstance(saved_vis_recs[s_idx], dict) else {}
            row_d: Dict[str, Any] = {
                "No.": s_idx + 1,
                "VISITORS (Col T)": str(vr_item.get("name", "") or "").strip(),
                "Mass": bool(int(vr_item.get("mass", 0) or 0) > 0),
                "Pampamilya": bool(int(vr_item.get("pampamilya", 0) or 0) > 0),
                "Online Ministry": bool(int(vr_item.get("online", 0) or 0) > 0),
            }
            if not is_hk_vg:
                row_d["Youth Fellowship"] = bool(int(vr_item.get("youth", 0) or 0) > 0)
                row_d["Kids Fellowship"] = bool(int(vr_item.get("kids", 0) or 0) > 0)
            row_d["Adal ti Evangelio"] = bool(int(vr_item.get("adal", 0) or 0) > 0)
            vis_grid_rows.append(row_d)

        edited_vis_grid = st.data_editor(
            vis_grid_rows,
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            key=f"vis_2027_live_editor_{vg_parish}_{vg_month}_{vg_week}",
        )
        ed_vis_list = edited_vis_grid if isinstance(edited_vis_grid, list) else (
            edited_vis_grid.to_dict("records") if hasattr(edited_vis_grid, "to_dict") else vis_grid_rows
        )
        vis_sums_now = {"mass": 0, "pampamilya": 0, "online": 0, "youth": 0, "kids": 0, "adal": 0}
        clean_vis_to_save = []
        for idx_r, r_v in enumerate(ed_vis_list, 1):
            nm_v = str(r_v.get("VISITORS (Col T)", "") or "").strip()
            if not nm_v:
                continue
            m_b = 1 if r_v.get("Mass") else 0
            p_b = 1 if r_v.get("Pampamilya") else 0
            o_b = 1 if r_v.get("Online Ministry") else 0
            y_b = 0 if is_hk_vg else (1 if r_v.get("Youth Fellowship") else 0)
            k_b = 0 if is_hk_vg else (1 if r_v.get("Kids Fellowship") else 0)
            ad_b = 1 if r_v.get("Adal ti Evangelio") else 0
            vis_sums_now["mass"] += m_b
            vis_sums_now["pampamilya"] += p_b
            vis_sums_now["online"] += o_b
            vis_sums_now["youth"] += y_b
            vis_sums_now["kids"] += k_b
            vis_sums_now["adal"] += ad_b
            clean_vis_to_save.append({
                "no": idx_r, "name": nm_v,
                "mass": m_b, "pampamilya": p_b, "online": o_b,
                "youth": y_b, "kids": k_b, "adal": ad_b,
            })

        _, inact_sums_for_card, _ = _compute_record_inact_and_vis_totals(vg_rec, is_hk_vg)

        st.info(
            f"**VISITORS TOTAL (`Cols U–Z`):** "
            f"Mass: **{vis_sums_now['mass']}** • Pampamilya: **{vis_sums_now['pampamilya']}** • "
            f"Online Ministry: **{vis_sums_now['online']}** • "
            + ("" if is_hk_vg else f"Youth Fellowship: **{vis_sums_now['youth']}** • Kids Fellowship: **{vis_sums_now['kids']}** • ")
            + f"Adal ti Evangelio: **{vis_sums_now['adal']}**"
        )
        v_btn_c1, v_btn_c2 = st.columns([2.2, 1.1])
        with v_btn_c1:
            if st.button(
                f"💾 I-save & Dual-Sync Attendance: (VISITORS) sa Weekly Report & Google Drive ({vg_parish} — {vg_month} {vg_week})",
                type="primary",
                use_container_width=True,
                key="btn_save_vis_2027_grid_to_drive",
            ):
                vg_rec["visitors_records"] = clean_vis_to_save
                vg_rec["visitors"] = [x["name"] for x in clean_vis_to_save]
                ok_sv, msg_sv = _save_and_dual_sync_weekly_grid_record(vg_parish, vg_month, vg_week, vg_date, vg_rec)
                svc.sync_visitors_from_weekly_reports()
                if ok_sv:
                    st.success(f"✅ {msg_sv}")
                else:
                    st.warning(msg_sv)
                st.rerun()
        with v_btn_c2:
            if st.button(
                f"🗑️ I-delete / I-reset ang Data ({vg_month} {vg_week})",
                use_container_width=True,
                key=f"btn_del_vis_2027_grid_{vg_parish}_{vg_month}_{vg_week}",
            ):
                vg_rec["visitors_records"] = []
                vg_rec["visitors"] = []
                ok_dv, msg_dv = _save_and_dual_sync_weekly_grid_record(vg_parish, vg_month, vg_week, vg_date, vg_rec)
                svc.sync_visitors_from_weekly_reports()
                st.success(f"🗑️ Na-delete na ang Visitors data para sa {vg_parish} ({vg_month} {vg_week})!")
                st.rerun()

        _render_weekly_attendance_summary_auto_calculated_card(
            vg_rec, is_hk_vg, inact_sums_for_card, vis_sums_now,
            parish_name=vg_parish, current_month=vg_month, current_week=vg_week, current_date=vg_date,
            mode="visitors", live_current_items=clean_vis_to_save, key_prefix="vis_sum2027"
        )
        dash_p_sel = vg_parish if not is_master else "ALL"

        dl_c1, dl_c2 = st.columns(2)
        with dl_c1:
            xlsx_bytes = svc.export_to_excel_bytes(actor, parish_filter=dash_p_sel)
            st.download_button(
                "📥 Export Visitor Attendance to Excel (.xlsx)",
                data=xlsx_bytes,
                file_name=f"CTG_Visitor_Attendance_{dash_p_sel.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="vis_dash_dl_xlsx_btn",
            )
        with dl_c2:
            html_bytes = svc.build_printable_attendance_report_html(actor, parish_filter=dash_p_sel)
            st.download_button(
                "🖨️ Download Printable Attendance Report (.html)",
                data=html_bytes,
                file_name=f"CTG_Visitor_Attendance_Printable_{dash_p_sel.replace(' ', '_')}.html",
                mime="text/html",
                use_container_width=True,
                key="vis_dash_dl_html_btn",
            )

    with tabs[1]:
        st.markdown("#### ➕ Add New Visitor & Record Visitor Attendance")
        with st.form("ctg_record_visitor_attendance_form", clear_on_submit=False):
            fc1, fc2 = st.columns(2)
            with fc1:
                v_name = st.text_input("Visitor Name *", placeholder="Hal. Juan Dela Cruz")
                v_date = st.text_input("Date of Visit (YYYY-MM-DD) *", value=datetime.now().strftime("%Y-%m-%d"))
                v_parish = st.selectbox("Parish *", parish_choices, disabled=(not is_master))
                v_act = st.selectbox("Church Activity / Event *", activities_list)
            with fc2:
                v_type = st.selectbox("First-Time Visitor / Returning Visitor *", VISITOR_TYPE_OPTIONS)
                v_num = st.number_input("Number of Visitors *", min_value=1, max_value=500, value=1, step=1)
                v_contact = st.text_input("Contact Number (optional)", placeholder="Hal. 09171234567")
                v_addr = st.text_input("Address (optional)", placeholder="Barangay, Municipality / City")
            v_rem = st.text_area("Remarks", placeholder="Additional notes, invited by, prayer request, or follow-up details...")
            submitted = st.form_submit_button("💾 Record Visitor Attendance", type="primary", use_container_width=True)
            if submitted:
                try:
                    rec = svc.record_visitor_attendance(
                        actor=actor,
                        payload={
                            "visitor_name": v_name,
                            "date_of_visit": v_date,
                            "parish": v_parish,
                            "church_activity": v_act,
                            "visitor_type": v_type,
                            "number_of_visitors": v_num,
                            "contact_number": v_contact,
                            "address": v_addr,
                            "remarks": v_rem,
                        },
                    )
                    st.success(
                        f"✅ Recorded Visitor Attendance **{rec['visitor_id']}** for **{rec['visitor_name']}** "
                        f"({rec['parish']} • {rec['date_of_visit']})!"
                    )
                    st.rerun()
                except Exception as ex:
                    st.error(f"⚠️ {_safe_err_msg(ex)}")

    with tabs[2]:
        st.markdown("#### 🔍 Attendance History (Synced from Parish Weekly Reports)")
        sf1, sf2, sf3, sf4 = st.columns(4)
        with sf1:
            q_vis = st.text_input("🔎 Search Visitor Name, ID, Address, or Remarks:", key="vis_hist_q")
        with sf2:
            p_vis_flt = st.selectbox(
                "🏛️ Parish Filter:",
                (["ALL"] + ALL_TEN_CTG_PARISHES) if is_master else [assigned_parish],
                disabled=(not is_master),
                key="vis_hist_p_flt",
            )
        with sf3:
            t_vis_flt = st.selectbox("Visitor Type:", ["ALL"] + VISITOR_TYPE_OPTIONS, key="vis_hist_t_flt")
        with sf4:
            a_vis_flt = st.selectbox("Church Activity:", ["ALL"] + activities_list, key="vis_hist_a_flt")

        matched_vis = svc.list_visitor_records(
            actor=actor,
            parish_filter=p_vis_flt,
            search_query=q_vis,
            visitor_type_filter=t_vis_flt,
            activity_filter=a_vis_flt,
        )
        st.caption(f"Showing **{len(matched_vis)}** visitor attendance record(s) (sourced from Parish Weekly Reports & Registry).")
        if matched_vis:
            st.dataframe(matched_vis, use_container_width=True, hide_index=True)
        else:
            st.info("Walang nahanap na visitor attendance record para sa napiling filter.")

    with tabs[3]:
        st.markdown("#### 🎛️ Control Panel — Export Filtered Attendance & Printable Filtered Report")
        st.caption(
            "Ang Visitors Attendance ay awtomatikong kinukuha mula sa **Weekly Report** ng bawat Parokya (`Remarks / Visitors`). "
            "Gamitin ang Control Panel sa ibaba upang i-export o i-print ang filtered visitor attendance records."
        )
        cp_c1, cp_c2, cp_c3 = st.columns(3)
        with cp_c1:
            st.download_button(
                "📥 Export Filtered Attendance to Excel (.xlsx)",
                data=svc.export_to_excel_bytes(actor, parish_filter=p_vis_flt, search_query=q_vis),
                file_name="CTG_Filtered_Visitor_Attendance.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="vis_cp_tab_dl_xlsx",
            )
        with cp_c2:
            st.download_button(
                "🖨️ Printable Filtered Attendance Report (.html)",
                data=svc.build_printable_attendance_report_html(actor, parish_filter=p_vis_flt, search_query=q_vis),
                file_name="CTG_Filtered_Visitor_Attendance_Report.html",
                mime="text/html",
                use_container_width=True,
                key="vis_cp_tab_dl_html",
            )
        with cp_c3:
            if st.button("🔄 Sync Visitors from Weekly Reports Now", type="primary", use_container_width=True, key="vis_cp_tab_sync_pwr_btn"):
                n_s = svc.sync_visitors_from_weekly_reports()
                st.success(f"✅ Na-sync ang {n_s} visitor record(s) mula sa Weekly Reports!")
                st.rerun()

    if is_master and len(tabs) > 4:
        with tabs[4]:
            st.markdown("#### ⚙️ Visitor Attendance Settings (Master Admin Only)")
            cur_acts_str = "\n".join(activities_list)
            with st.form("vis_attendance_settings_form"):
                new_acts_raw = st.text_area(
                    "Configured Church Activities / Events (One per line):",
                    value=cur_acts_str,
                    height=180,
                )
                dup_warn = st.checkbox(
                    "Enable Duplicate Visitor Detection Warning",
                    value=bool(cfg.get("enable_duplicate_warning", True)),
                )
                if st.form_submit_button("💾 Save Visitor Attendance Settings", type="primary", use_container_width=True):
                    cleaned_acts = [ln.strip() for ln in new_acts_raw.splitlines() if ln.strip()] or list(DEFAULT_CHURCH_ACTIVITIES)
                    svc.update_attendance_settings(
                        actor,
                        {"activities": cleaned_acts, "enable_duplicate_warning": dup_warn},
                    )
                    st.success("✅ Visitor Attendance settings updated!")
                    st.rerun()


INACTIVE_CATEGORY_OPTIONS: List[str] = [
    "Adult / Senior",
    "Youth",
    "Kid",
]

INACTIVE_ATTENDANCE_TYPE_OPTIONS: List[str] = [
    "Attended Worship Service",
    "Returning Inactive Member",
    "Visited / Follow-Up Attended",
    "Reactivation Candidate",
]


class InactiveAttendanceService:
    """
    Server-side RBAC-enforced service for managing Inactive Member Attendance across all 10 CTG Parishes.
    Mirrors VisitorAttendanceService workflow while tracking Category (Adult/Senior, Youth, Kid),
    Family ID, and automatic synchronization from Parish Weekly Reports.
    """

    def __init__(self, db: Optional[DatabaseManager] = None, audit: Optional[AuditLogger] = None):
        self.db = db or DatabaseManager()
        ensure_visitor_attendance_tables(self.db)
        self.audit = audit or AuditLogger(self.db)
        self._vis_helper = VisitorAttendanceService(db=self.db, audit=self.audit)

    def _verify_actor_context(self, actor: Dict[str, Any]) -> Tuple[bool, str, str]:
        return self._vis_helper._verify_actor_context(actor)

    def sync_inactive_from_weekly_reports(
        self,
        weekly_records_path: str = "ctg_weekly_monitoring_records.json",
        weekly_records_dict: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Automatically pulls and synchronizes attended Inactive Members reported by parishes
        in their Weekly Reports ('inactive_adults_records', 'inactive_youths_records', 'inactive_kids_records')
        into inactive_attendance_records using deterministic IDs (INA-PWR-...) so repeated syncs never duplicate.
        Excludes Youth and Kid categories for Hong Kong Parish.
        """
        import os as _os
        data_map: Dict[str, Any] = {}
        if isinstance(weekly_records_dict, dict):
            data_map = weekly_records_dict
        elif _os.path.exists(weekly_records_path):
            try:
                with open(weekly_records_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data_map = loaded
            except Exception:
                data_map = {}

        try:
            self.db.execute(
                "DELETE FROM inactive_attendance_records WHERE inactive_id LIKE %s OR encoded_by = %s",
                ("INA-PWR-%", "weekly_report_inactive_sync"),
            )
        except Exception:
            pass
        if not data_map:
            return 0

        synced_count = 0
        now_iso = datetime.now(timezone.utc).isoformat()
        for rec_key, rec in data_map.items():
            if not isinstance(rec, dict) or not rec.get("has_data") or rec.get("no_report_locked") or rec.get("explicitly_deleted"):
                continue
            raw_parish = str(rec.get("parish") or rec_key.split("__")[0]).strip()
            try:
                canon_parish = normalize_ctg_ten_parish(raw_parish)
            except ValueError:
                continue
            month_str = str(rec.get("month") or (rec_key.split("__")[1] if "__" in rec_key else "January")).strip().title()
            week_str = str(rec.get("week") or (rec_key.split("__")[2] if rec_key.count("__") >= 2 else "1st Week")).strip()
            iso_date = _normalize_weekly_report_date_to_iso(str(rec.get("report_date") or ""), month_name=month_str)
            p_code = re.sub(r"[^A-Z]", "", canon_parish.upper())[:4]
            w_code = re.sub(r"[^A-Z0-9]", "", f"{month_str[:3].upper()}{week_str[:2].upper()}")

            inact_buckets: List[Tuple[str, List[Dict[str, Any]]]] = [
                ("Adult / Senior", rec.get("inactive_adults_records") or []),
            ]
            if canon_parish != "Hong Kong Parish":
                inact_buckets.extend([
                    ("Youth", rec.get("inactive_youths_records") or []),
                    ("Kid", rec.get("inactive_kids_records") or []),
                ])

            seq_idx = 0
            for cat_label, grp_list in inact_buckets:
                for i_rec in grp_list:
                    if not isinstance(i_rec, dict):
                        continue
                    nm_val = re.sub(r"\s+", " ", str(i_rec.get("name", "") or "").strip())
                    if not nm_val:
                        continue
                    acts_i = []
                    if int(i_rec.get("mass", 0) or 0) > 0:
                        acts_i.append("Mass")
                    if int(i_rec.get("pampamilya", 0) or 0) > 0:
                        acts_i.append("Pampamilya")
                    if int(i_rec.get("online", 0) or 0) > 0:
                        acts_i.append("Online")
                    if canon_parish != "Hong Kong Parish":
                        if int(i_rec.get("youth", 0) or 0) > 0:
                            acts_i.append("Youth Fell.")
                        if int(i_rec.get("kids", 0) or 0) > 0:
                            acts_i.append("Kids Fell.")
                    if int(i_rec.get("adal", 0) or 0) > 0:
                        acts_i.append("Adal")
                    if not acts_i:
                        continue
                    seq_idx += 1
                    det_id = f"INA-PWR-{p_code}-{w_code}-{seq_idx:02d}"
                    act_val = f"Saturday Worship Service ({month_str} {week_str}) [{', '.join(acts_i)}]"
                    extra_rem = str(i_rec.get("remarks", "") or "").strip()
                    rem_val = f"Synced from {canon_parish} Weekly Report ({month_str} - {week_str}, Date: {rec.get('report_date') or iso_date})"
                    if extra_rem:
                        rem_val = f"{rem_val} — {extra_rem}"
                    fam_id_val = str(i_rec.get("family_id", "") or "").strip()

                    existing = self.db.fetch_one(
                        "SELECT inactive_id FROM inactive_attendance_records WHERE inactive_id = %s",
                        (det_id,),
                    )
                    if existing:
                        self.db.execute(
                            """
                            UPDATE inactive_attendance_records
                            SET member_name = %s,
                                family_id = %s,
                                date_of_attendance = %s,
                                parish = %s,
                                category = %s,
                                church_activity = %s,
                                attendance_type = %s,
                                remarks = %s,
                                updated_at = %s
                            WHERE inactive_id = %s
                            """,
                            (
                                nm_val,
                                fam_id_val,
                                iso_date,
                                canon_parish,
                                cat_label,
                                act_val,
                                "Attended Worship Service",
                                rem_val,
                                now_iso,
                                det_id,
                            ),
                        )
                    else:
                        self.db.execute(
                            """
                            INSERT INTO inactive_attendance_records (
                                inactive_id, member_name, family_id, date_of_attendance, parish,
                                category, church_activity, contact_number, address, attendance_type,
                                number_of_attendees, remarks, encoded_by, created_at, updated_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                det_id,
                                nm_val,
                                fam_id_val,
                                iso_date,
                                canon_parish,
                                cat_label,
                                act_val,
                                "",
                                canon_parish,
                                "Attended Worship Service",
                                1,
                                rem_val,
                                "weekly_report_inactive_sync",
                                now_iso,
                                now_iso,
                            ),
                        )
                    synced_count += 1
        return synced_count

    def _next_inactive_id(self) -> str:
        year_now = datetime.now(timezone.utc).year
        rows = self.db.fetch_all("SELECT inactive_id FROM inactive_attendance_records")
        max_seq = 0
        for r in rows:
            iid = str(r.get("inactive_id") or "")
            m = re.search(r"(\d+)$", iid)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        return f"INA-{year_now}-{max_seq + 1:05d}"

    def record_inactive_attendance(
        self,
        actor: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Creates a new Inactive Member Attendance record with strict server-side parish RBAC."""
        is_master, assigned_parish, actor_uname = self._verify_actor_context(actor)

        member_name = re.sub(r"\s+", " ", str(payload.get("member_name") or "").strip())
        if not member_name:
            raise ValueError("Inactive Member Name is required.")

        date_of_attendance = str(payload.get("date_of_attendance") or "").strip()
        if not date_of_attendance:
            date_of_attendance = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        requested_parish_raw = str(payload.get("parish") or assigned_parish).strip()
        target_parish = normalize_ctg_ten_parish(requested_parish_raw)

        if not is_master and target_parish != assigned_parish:
            self.audit.log_event(
                account_id=actor_uname,
                event_type="INACTIVE_ATTENDANCE_CROSS_PARISH_DENIED",
                outcome="DENIED",
                metadata={"assigned_parish": assigned_parish, "attempted_parish": target_parish},
            )
            raise PermissionError(
                f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot encode inactive attendance for '{target_parish}'."
            )

        category = str(payload.get("category") or "Adult / Senior").strip()
        if category not in INACTIVE_CATEGORY_OPTIONS or target_parish == "Hong Kong Parish":
            category = "Adult / Senior"

        family_id = str(payload.get("family_id") or "").strip()
        church_activity = str(payload.get("church_activity") or DEFAULT_CHURCH_ACTIVITIES[0]).strip() or DEFAULT_CHURCH_ACTIVITIES[0]
        contact_number = str(payload.get("contact_number") or "").strip()
        address = str(payload.get("address") or "").strip()
        attendance_type = str(payload.get("attendance_type") or "Attended Worship Service").strip()
        if attendance_type not in INACTIVE_ATTENDANCE_TYPE_OPTIONS:
            attendance_type = "Attended Worship Service"

        try:
            number_of_attendees = max(1, int(payload.get("number_of_attendees") or 1))
        except Exception:
            number_of_attendees = 1

        remarks = str(payload.get("remarks") or "").strip()
        inactive_id = self._next_inactive_id()
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            INSERT INTO inactive_attendance_records (
                inactive_id, member_name, family_id, date_of_attendance, parish,
                category, church_activity, contact_number, address, attendance_type,
                number_of_attendees, remarks, encoded_by, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                inactive_id,
                member_name,
                family_id,
                date_of_attendance,
                target_parish,
                category,
                church_activity,
                contact_number,
                address,
                attendance_type,
                number_of_attendees,
                remarks,
                actor_uname,
                now_iso,
                now_iso,
            ),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="INACTIVE_ATTENDANCE_RECORDED",
            outcome="SUCCESS",
            related_record_id=inactive_id,
            metadata={
                "parish": target_parish,
                "member_name": member_name,
                "category": category,
                "date_of_attendance": date_of_attendance,
            },
        )
        return self.get_inactive_record(actor, inactive_id)

    def get_inactive_record(self, actor: Dict[str, Any], inactive_id: str) -> Dict[str, Any]:
        is_master, assigned_parish, _ = self._verify_actor_context(actor)
        row = self.db.fetch_one(
            "SELECT * FROM inactive_attendance_records WHERE inactive_id = %s",
            (inactive_id,),
        )
        if not row:
            raise KeyError(f"Inactive attendance record '{inactive_id}' not found.")
        if not is_master and normalize_ctg_ten_parish(row["parish"]) != assigned_parish:
            raise PermissionError("Access Denied: Cannot view another parish's inactive attendance record.")
        return dict(row)

    def list_inactive_records(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
        date_from: str = "",
        date_to: str = "",
        category_filter: str = "ALL",
        activity_filter: str = "ALL",
    ) -> List[Dict[str, Any]]:
        """Lists inactive attendance records with strict backend parish isolation."""
        is_master, assigned_parish, _ = self._verify_actor_context(actor)

        if not is_master:
            if parish_filter and parish_filter.upper() not in ("ALL", "") and normalize_ctg_ten_parish(parish_filter) != assigned_parish:
                raise PermissionError(
                    f"Access Denied: Parish Leader Admin for '{assigned_parish}' cannot query inactive records for '{parish_filter}'."
                )
            effective_parish = assigned_parish
        else:
            if parish_filter and parish_filter.upper() not in ("ALL", "ALL PARISHES", "LAHAT NG PAROKYA"):
                effective_parish = normalize_ctg_ten_parish(parish_filter)
            else:
                effective_parish = "ALL"

        rows = self.db.fetch_all(
            "SELECT * FROM inactive_attendance_records ORDER BY date_of_attendance DESC, inactive_id DESC"
        )
        results: List[Dict[str, Any]] = []
        q = str(search_query or "").strip().lower()
        df_s = str(date_from or "").strip()
        dt_s = str(date_to or "").strip()
        cat_s = str(category_filter or "ALL").strip()
        ac_s = str(activity_filter or "ALL").strip()

        for r in rows:
            rec_p = normalize_ctg_ten_parish(r["parish"])
            if effective_parish != "ALL" and rec_p != effective_parish:
                continue
            if cat_s not in ("ALL", "") and str(r.get("category") or "") != cat_s:
                continue
            if ac_s not in ("ALL", "") and str(r.get("church_activity") or "") != ac_s:
                continue
            d_att = str(r.get("date_of_attendance") or "")
            if df_s and d_att < df_s:
                continue
            if dt_s and d_att > dt_s:
                continue
            if q:
                blob = " ".join(
                    str(r.get(k) or "")
                    for k in ("inactive_id", "member_name", "family_id", "parish", "category", "church_activity", "contact_number", "address", "attendance_type", "remarks")
                ).lower()
                if q not in blob:
                    continue
            results.append(dict(r))
        return results

    def get_summaries(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
    ) -> Dict[str, Any]:
        """Computes Parish-based Inactive Attendance Summary, Date-based Summary, and Category KPI totals."""
        records = self.list_inactive_records(actor, parish_filter=parish_filter)
        total_records = len(records)
        total_attendees = sum(int(r.get("number_of_attendees") or 1) for r in records)
        adults_seniors_count = sum(
            int(r.get("number_of_attendees") or 1)
            for r in records
            if str(r.get("category") or "Adult / Senior") == "Adult / Senior"
        )
        youths_kids_count = sum(
            int(r.get("number_of_attendees") or 1)
            for r in records
            if str(r.get("category") or "") in ("Youth", "Kid")
        )

        parish_buckets: Dict[str, Dict[str, Any]] = {}
        date_buckets: Dict[str, Dict[str, Any]] = {}

        for r in records:
            p_name = normalize_ctg_ten_parish(r["parish"])
            cnt = int(r.get("number_of_attendees") or 1)
            is_ad = (str(r.get("category") or "Adult / Senior") == "Adult / Senior")
            if p_name not in parish_buckets:
                parish_buckets[p_name] = {
                    "Parish": p_name,
                    "Attendance Entries": 0,
                    "Total Inactive Attendees": 0,
                    "Adults / Seniors": 0,
                    "Youths & Kids": 0,
                }
            parish_buckets[p_name]["Attendance Entries"] += 1
            parish_buckets[p_name]["Total Inactive Attendees"] += cnt
            if is_ad:
                parish_buckets[p_name]["Adults / Seniors"] += cnt
            else:
                parish_buckets[p_name]["Youths & Kids"] += cnt

            d_key = str(r.get("date_of_attendance") or "Unspecified")
            if d_key not in date_buckets:
                date_buckets[d_key] = {
                    "Date of Attendance": d_key,
                    "Attendance Entries": 0,
                    "Total Inactive Attendees": 0,
                    "Adults / Seniors": 0,
                    "Youths & Kids": 0,
                }
            date_buckets[d_key]["Attendance Entries"] += 1
            date_buckets[d_key]["Total Inactive Attendees"] += cnt
            if is_ad:
                date_buckets[d_key]["Adults / Seniors"] += cnt
            else:
                date_buckets[d_key]["Youths & Kids"] += cnt

        parish_summary = sorted(parish_buckets.values(), key=lambda x: (-x["Total Inactive Attendees"], x["Parish"]))
        date_summary = sorted(date_buckets.values(), key=lambda x: x["Date of Attendance"], reverse=True)

        return {
            "total_entries": total_records,
            "total_inactive_attendees": total_attendees,
            "adults_seniors_attended": adults_seniors_count,
            "youths_kids_attended": youths_kids_count,
            "parish_summary": parish_summary,
            "date_summary": date_summary,
        }

    def export_to_excel_bytes(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
        category_filter: str = "ALL",
    ) -> bytes:
        """Exports authorized Inactive Member Attendance records and Parish/Date summaries to an Excel (.xlsx) workbook."""
        import openpyxl

        records = self.list_inactive_records(
            actor,
            parish_filter=parish_filter,
            search_query=search_query,
            category_filter=category_filter,
        )
        sums = self.get_summaries(actor, parish_filter=parish_filter)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "INACTIVE ATTENDANCE"
        headers = [
            "Record ID",
            "Inactive Member Name",
            "Family ID",
            "Date of Attendance",
            "Parish",
            "Category",
            "Church Activity / Worship Service",
            "Attendance / Follow-Up Type",
            "Count",
            "Contact Number",
            "Address",
            "Remarks",
            "Encoded By",
            "Updated At",
        ]
        ws.append(headers)
        for r in records:
            ws.append([
                r.get("inactive_id", ""),
                r.get("member_name", ""),
                r.get("family_id", ""),
                r.get("date_of_attendance", ""),
                r.get("parish", ""),
                r.get("category", ""),
                r.get("church_activity", ""),
                r.get("attendance_type", ""),
                int(r.get("number_of_attendees") or 1),
                r.get("contact_number", ""),
                r.get("address", ""),
                r.get("remarks", ""),
                r.get("encoded_by", ""),
                r.get("updated_at", ""),
            ])
        ws.append([])
        ws.append([
            "TOTAL ENTRIES", len(records),
            "TOTAL INACTIVE ATTENDEES", sums["total_inactive_attendees"],
            "ADULTS / SENIORS", sums["adults_seniors_attended"],
            "YOUTHS & KIDS", sums["youths_kids_attended"],
        ])

        ws_p = wb.create_sheet("PARISH SUMMARY")
        ws_p.append(["Parish", "Attendance Entries", "Total Inactive Attendees", "Adults / Seniors", "Youths & Kids"])
        for ps in sums["parish_summary"]:
            ws_p.append([ps["Parish"], ps["Attendance Entries"], ps["Total Inactive Attendees"], ps["Adults / Seniors"], ps["Youths & Kids"]])

        ws_d = wb.create_sheet("DATE SUMMARY")
        ws_d.append(["Date of Attendance", "Attendance Entries", "Total Inactive Attendees", "Adults / Seniors", "Youths & Kids"])
        for ds in sums["date_summary"]:
            ws_d.append([ds["Date of Attendance"], ds["Attendance Entries"], ds["Total Inactive Attendees"], ds["Adults / Seniors"], ds["Youths & Kids"]])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def build_printable_attendance_report_html(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        search_query: str = "",
        category_filter: str = "ALL",
    ) -> bytes:
        """Builds a clean, print-ready HTML report of authorized Inactive Member Attendance records."""
        records = self.list_inactive_records(
            actor,
            parish_filter=parish_filter,
            search_query=search_query,
            category_filter=category_filter,
        )
        sums = self.get_summaries(actor, parish_filter=parish_filter)
        scope_title = parish_filter if parish_filter not in ("ALL", "") else "All Authorized Parishes"
        rows_html = []
        for idx, r in enumerate(records, start=1):
            rows_html.append(
                f"<tr>"
                f"<td>{idx}</td>"
                f"<td>{_html_esc(str(r.get('inactive_id', '')))}</td>"
                f"<td><b>{_html_esc(str(r.get('member_name', '')))}</b></td>"
                f"<td>{_html_esc(str(r.get('family_id', '')))}</td>"
                f"<td>{_html_esc(str(r.get('date_of_attendance', '')))}</td>"
                f"<td>{_html_esc(str(r.get('parish', '')))}</td>"
                f"<td>{_html_esc(str(r.get('category', '')))}</td>"
                f"<td>{_html_esc(str(r.get('church_activity', '')))}</td>"
                f"<td>{_html_esc(str(r.get('attendance_type', '')))}</td>"
                f"<td style='text-align:center;'>{int(r.get('number_of_attendees') or 1)}</td>"
                f"<td>{_html_esc(str(r.get('remarks', '')))}</td>"
                f"</tr>"
            )
        body_rows = "\n".join(rows_html) or "<tr><td colspan='11' style='text-align:center;'>No inactive member attendance records found.</td></tr>"
        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>CTG Inactive Member Attendance Printable Report — {_html_esc(scope_title)}</title>
<style>
  body {{ font-family: Arial, sans-serif; color: #0B1730; margin: 20px; }}
  h2 {{ margin-bottom: 4px; color: #10213D; }}
  .meta {{ font-size: 13px; color: #475569; margin-bottom: 14px; }}
  .summary-grid {{ display: flex; gap: 14px; margin-bottom: 16px; flex-wrap: wrap; }}
  .summary-box {{ border: 1px solid #CBD5E1; border-left: 4px solid #D4A640; padding: 8px 14px; border-radius: 6px; background: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border: 1px solid #CBD5E1; padding: 6px 8px; text-align: left; }}
  th {{ background: #10213D; color: #FFFFFF; }}
  @media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:12px;">
    <button onclick="window.print()" style="background:#10213D;color:#FFF;border:2px solid #D4A640;padding:8px 16px;border-radius:6px;font-weight:bold;cursor:pointer;">🖨️ Print Inactive Attendance Report</button>
  </div>
  <h2>Church of the Temple of God — Inactive Member Attendance Report</h2>
  <div class="meta">Scope: <b>{_html_esc(scope_title)}</b> &bull; Generated: {_html_esc(datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))}</div>
  <div class="summary-grid">
    <div class="summary-box"><b>Total Entries:</b> {sums['total_entries']}</div>
    <div class="summary-box"><b>Total Inactive Attendees:</b> {sums['total_inactive_attendees']}</div>
    <div class="summary-box"><b>Adults / Seniors:</b> {sums['adults_seniors_attended']}</div>
    <div class="summary-box"><b>Youths &amp; Kids:</b> {sums['youths_kids_attended']}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th><th>Record ID</th><th>Inactive Member Name</th><th>Family ID</th><th>Date</th><th>Parish</th>
        <th>Category</th><th>Church Activity</th><th>Follow-Up Type</th><th>Count</th><th>Remarks</th>
      </tr>
    </thead>
    <tbody>
      {body_rows}
    </tbody>
  </table>
</body>
</html>"""
        return html.encode("utf-8")


def render_inactive_attendance_portal(db: Optional[DatabaseManager] = None) -> None:
    """Renders the unified Visitors & Inactive Attendance 2027 Summary Records page in Streamlit."""
    if st is None:
        return
    render_combined_visitors_and_inactive_summary_portal(db=db)
    return
    svc = InactiveAttendanceService(db=db)
    actor = build_current_hub_actor()
    try:
        is_master, assigned_parish, _ = svc._verify_actor_context(actor)
    except PermissionError as ex:
        st.error(f"🚫 {_safe_err_msg(ex)}")
        return

    parish_choices = ALL_TEN_CTG_PARISHES if is_master else [assigned_parish]
    scope_badge = "All 10 CTG Parishes (Master Admin)" if is_master else f"{assigned_parish} (Parish Leader Scope)"

    st.markdown(
        f"""
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4A640;border-radius:10px;padding:14px 16px;margin-bottom:12px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                🟡 CTG INACTIVE MEMBER ATTENDANCE &amp; REACTIVATION MONITORING &bull; {_html_esc(scope_badge)}
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.10rem;font-weight:800;">
                🟡 Inactive Attendance Dashboard &amp; Parish Inactive Member Attendance Registry
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Dedicated dashboard for tracking and following up Inactive Members who attend Sabbath worship services and parish activities (auto-synced from Parish Weekly Reports).
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    sw_c1, sw_c2, sw_c3 = st.columns([2.2, 1.2, 1.2])
    with sw_c2:
        if st.button("🧑‍🤝‍🧑 Open Visitor Attendance Dashboard", use_container_width=True, key="btn_jump_to_visitor_att_dash"):
            st.session_state["current_nav_page"] = "🧑‍🤝‍🧑 Visitor Attendance"
            st.rerun()
    with sw_c3:
        if is_master or "HONG" not in str(assigned_parish or "").upper():
            if st.button("📖 Open Devotional Dashboard", use_container_width=True, key="btn_jump_to_devotional_dash"):
                st.session_state["current_nav_page"] = "📖 Devotional Dashboard"
                st.rerun()

    # Automatically pull & sync Attended Inactive Members reported in the parishes' Weekly Reports
    try:
        svc.sync_inactive_from_weekly_reports()
    except Exception:
        pass

    cfg = svc._vis_helper.get_attendance_settings(actor)
    activities_list = cfg.get("activities") or list(DEFAULT_CHURCH_ACTIVITIES)

    active_parish_flt = "ALL" if is_master else assigned_parish
    sums = svc.get_summaries(actor, parish_filter=active_parish_flt)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric("Total Attendance Entries", f"{sums['total_entries']:,}")
    with k2:
        st.metric("Total Inactive Attendees", f"{sums['total_inactive_attendees']:,}")
    with k3:
        st.metric("Adults / Seniors Attended", f"{sums['adults_seniors_attended']:,}")
    with k4:
        st.metric("Youths & Kids Attended", f"{sums['youths_kids_attended']:,}")

    tab_labels = [
        "📊 1. Inactive Attendance Dashboard & Summaries",
        "➕ 2. Add Inactive Member Attendance",
        "🔍 3. Inactive Attendance History",
        "🎛️ 4. Control Panel (Export & Printable)",
    ]
    if is_master:
        tab_labels.append("⚙️ 5. Inactive Attendance Settings (Master Admin)")

    tabs = st.tabs(tab_labels)

    with tabs[0]:
        st.markdown("#### 📋 Attendance: (INACTIVE MEMBERS) — 2027 Weekly Report Live Grid (`Cols K–R`)")
        st.caption(
            "Eksaktong template para sa bawat Leaders Admin (`PARISH WEEKLY REPORT` → **`Attendance: (INACTIVE MEMBERS)`**): "
            "Naka-grupo sa **`ADULTS`**, **`YOUTHS`**, at **`KIDS`** (`Col K/L` ang pangalan, at i-check ang `1` sa `Cols M–R`: `Mass`, `Pampamilya`, `Online Ministry`, `Youth Fellowship`, `Kids Fellowship`, `Adal ti Evangelio`)."
        )
        ig_c1, ig_c2, ig_c3, ig_c4 = st.columns([1.4, 1.0, 1.0, 1.0])
        with ig_c1:
            ig_parish = st.selectbox("🏛️ Parokya (PARISH):", parish_choices, disabled=(not is_master), key="inact_2027_grid_parish")
        with ig_c2:
            ig_month = st.selectbox("📅 Buwan (2027):", MONTHS_2027_LIST, index=0, key="inact_2027_grid_month")
        with ig_c3:
            ig_week = st.selectbox("🗓️ Linggo (WEEK):", WEEKS_2027_LIST, index=0, key="inact_2027_grid_week")
        _, ig_rec, _ = _load_weekly_report_entry_for_grid(ig_parish, ig_month, ig_week)
        with ig_c4:
            ig_date = st.text_input("📆 DATE (MM-DD-YY):", value=_resolve_2027_grid_date(ig_rec, ig_month, ig_week), key=f"inact_2027_grid_date_{ig_parish}_{ig_month}_{ig_week}")

        is_hk_ig = (ig_parish == "Hong Kong Parish")
        tpl_roster = TEMPLATE_2027_INACTIVE_ROSTER.get(ig_parish, {"ADULTS": [], "YOUTHS": [], "KIDS": []})

        def _build_inact_category_rows(cat_key: str, rec_field_key: str) -> List[Dict[str, Any]]:
            saved_list = list(ig_rec.get(rec_field_key) or [])
            # Also include any rows from inactive_raw_rows belonging to cat_key (including unnamed inactive rows!)
            for raw_it in (ig_rec.get("inactive_raw_rows") or []):
                if isinstance(raw_it, dict) and str(raw_it.get("category") or "ADULTS").upper() == cat_key:
                    if raw_it not in saved_list:
                        saved_list.append(raw_it)
            saved_by_norm = {}
            unnamed_saved = []
            for it in saved_list:
                if not isinstance(it, dict):
                    continue
                nm_s = str(it.get("name", "") or "").strip()
                if nm_s:
                    saved_by_norm[re.sub(r"[^A-Z0-9]", "", nm_s.upper())] = it
                else:
                    has_m = any(int(it.get(k_a, 0) or 0) > 0 for k_a in ("mass", "pampamilya", "online", "youth", "kids", "adal"))
                    if has_m:
                        unnamed_saved.append(it)
            ordered_names = list(tpl_roster.get(cat_key, []))
            for it in saved_list:
                if isinstance(it, dict):
                    nm_s = str(it.get("name", "") or "").strip()
                    n_k = re.sub(r"[^A-Z0-9]", "", nm_s.upper())
                    if nm_s and not any(re.sub(r"[^A-Z0-9]", "", x.upper()) == n_k for x in ordered_names):
                        ordered_names.append(nm_s)
            rows_out = []
            for idx_n, nm_val in enumerate(ordered_names, 1):
                nk = re.sub(r"[^A-Z0-9]", "", nm_val.upper())
                sv = saved_by_norm.get(nk, {})
                r_d: Dict[str, Any] = {
                    "No.": idx_n,
                    "INACTIVE MEMBER (Col K/L)": nm_val,
                    "Mass": bool(int(sv.get("mass", 0) or 0) > 0),
                    "Pampamilya": bool(int(sv.get("pampamilya", 0) or 0) > 0),
                    "Online Ministry": bool(int(sv.get("online", 0) or 0) > 0),
                }
                if not is_hk_ig:
                    r_d["Youth Fellowship"] = bool(int(sv.get("youth", 0) or 0) > 0)
                    r_d["Kids Fellowship"] = bool(int(sv.get("kids", 0) or 0) > 0)
                r_d["Adal ti Evangelio"] = bool(int(sv.get("adal", 0) or 0) > 0)
                rows_out.append(r_d)
            for u_it in unnamed_saved:
                off_u = u_it.get("row_offset", len(rows_out) + 1)
                r_d_u: Dict[str, Any] = {
                    "No.": len(rows_out) + 1,
                    "INACTIVE MEMBER (Col K/L)": f"(Unnamed Inactive Row #{off_u})",
                    "Mass": bool(int(u_it.get("mass", 0) or 0) > 0),
                    "Pampamilya": bool(int(u_it.get("pampamilya", 0) or 0) > 0),
                    "Online Ministry": bool(int(u_it.get("online", 0) or 0) > 0),
                }
                if not is_hk_ig:
                    r_d_u["Youth Fellowship"] = bool(int(u_it.get("youth", 0) or 0) > 0)
                    r_d_u["Kids Fellowship"] = bool(int(u_it.get("kids", 0) or 0) > 0)
                r_d_u["Adal ti Evangelio"] = bool(int(u_it.get("adal", 0) or 0) > 0)
                rows_out.append(r_d_u)
            if not rows_out:
                empty_d: Dict[str, Any] = {
                    "No.": 1, "INACTIVE MEMBER (Col K/L)": "",
                    "Mass": False, "Pampamilya": False, "Online Ministry": False,
                }
                if not is_hk_ig:
                    empty_d["Youth Fellowship"] = False
                    empty_d["Kids Fellowship"] = False
                empty_d["Adal ti Evangelio"] = False
                rows_out.append(empty_d)
            return rows_out

        st.markdown("##### 🧑 ADULTS — `Attendance: (INACTIVE MEMBERS)`")
        ed_inact_adults = st.data_editor(
            _build_inact_category_rows("ADULTS", "inactive_adults_records"),
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            key=f"inact_2027_adults_{ig_parish}_{ig_month}_{ig_week}",
        )
        if not is_hk_ig:
            st.markdown("##### 👦 YOUTHS — `Attendance: (INACTIVE MEMBERS)`")
            ed_inact_youths = st.data_editor(
                _build_inact_category_rows("YOUTHS", "inactive_youths_records"),
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                key=f"inact_2027_youths_{ig_parish}_{ig_month}_{ig_week}",
            )
            st.markdown("##### 👶 KIDS — `Attendance: (INACTIVE MEMBERS)`")
            ed_inact_kids = st.data_editor(
                _build_inact_category_rows("KIDS", "inactive_kids_records"),
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                key=f"inact_2027_kids_{ig_parish}_{ig_month}_{ig_week}",
            )
        else:
            ed_inact_youths = []
            ed_inact_kids = []

        inact_sums_now = {"mass": 0, "pampamilya": 0, "online": 0, "youth": 0, "kids": 0, "adal": 0}

        def _extract_inact_list(ed_obj) -> List[Dict[str, Any]]:
            raw_l = ed_obj if isinstance(ed_obj, list) else (ed_obj.to_dict("records") if hasattr(ed_obj, "to_dict") else [])
            out_l = []
            for idx_i, r_i in enumerate(raw_l, 1):
                nm_i = str(r_i.get("INACTIVE MEMBER (Col K/L)", "") or "").strip()
                if not nm_i:
                    continue
                m_b = 1 if r_i.get("Mass") else 0
                p_b = 1 if r_i.get("Pampamilya") else 0
                o_b = 1 if r_i.get("Online Ministry") else 0
                y_b = 0 if is_hk_ig else (1 if r_i.get("Youth Fellowship") else 0)
                k_b = 0 if is_hk_ig else (1 if r_i.get("Kids Fellowship") else 0)
                ad_b = 1 if r_i.get("Adal ti Evangelio") else 0
                inact_sums_now["mass"] += m_b
                inact_sums_now["pampamilya"] += p_b
                inact_sums_now["online"] += o_b
                inact_sums_now["youth"] += y_b
                inact_sums_now["kids"] += k_b
                inact_sums_now["adal"] += ad_b
                out_l.append({
                    "no": idx_i, "name": nm_i,
                    "mass": m_b, "pampamilya": p_b, "online": o_b,
                    "youth": y_b, "kids": k_b, "adal": ad_b,
                })
            return out_l

        clean_inact_adults = _extract_inact_list(ed_inact_adults)
        clean_inact_youths = _extract_inact_list(ed_inact_youths) if not is_hk_ig else []
        clean_inact_kids = _extract_inact_list(ed_inact_kids) if not is_hk_ig else []

        vis_sums_for_card = {"mass": 0, "pampamilya": 0, "online": 0, "youth": 0, "kids": 0, "adal": 0}
        for vr_c in (ig_rec.get("visitors_records") or []):
            if isinstance(vr_c, dict):
                vis_sums_for_card["mass"] += int(vr_c.get("mass", 0) or 0)
                vis_sums_for_card["pampamilya"] += int(vr_c.get("pampamilya", 0) or 0)
                vis_sums_for_card["online"] += int(vr_c.get("online", 0) or 0)
                if not is_hk_ig:
                    vis_sums_for_card["youth"] += int(vr_c.get("youth", 0) or 0)
                    vis_sums_for_card["kids"] += int(vr_c.get("kids", 0) or 0)
                vis_sums_for_card["adal"] += int(vr_c.get("adal", 0) or 0)

        st.info(
            f"**INACTIVE TOTAL (`Cols M–R`):** "
            f"Mass: **{inact_sums_now['mass']}** • Pampamilya: **{inact_sums_now['pampamilya']}** • "
            f"Online Ministry: **{inact_sums_now['online']}** • "
            + ("" if is_hk_ig else f"Youth Fellowship: **{inact_sums_now['youth']}** • Kids Fellowship: **{inact_sums_now['kids']}** • ")
            + f"Adal ti Evangelio: **{inact_sums_now['adal']}**"
        )
        i_btn_c1, i_btn_c2 = st.columns([2.2, 1.1])
        with i_btn_c1:
            if st.button(
                f"💾 I-save & Dual-Sync Attendance: (INACTIVE MEMBERS) sa Weekly Report & Google Drive ({ig_parish} — {ig_month} {ig_week})",
                type="primary",
                use_container_width=True,
                key="btn_save_inact_2027_grid_to_drive",
            ):
                def _normalize_saved_inact(lst, cat_lbl):
                    out_norm = []
                    for item in lst:
                        nm = str(item.get("name", "") or "").strip()
                        m_off = re.search(r"#(\d+)\)", nm)
                        d_cp = dict(item)
                        d_cp["category"] = cat_lbl
                        if nm.startswith("(Unnamed Inactive Row") and m_off:
                            d_cp["name"] = ""
                            d_cp["row_offset"] = int(m_off.group(1))
                        out_norm.append(d_cp)
                    return out_norm
                ig_rec["inactive_adults_records"] = _normalize_saved_inact(clean_inact_adults, "ADULTS")
                ig_rec["inactive_youths_records"] = _normalize_saved_inact(clean_inact_youths, "YOUTHS")
                ig_rec["inactive_kids_records"] = _normalize_saved_inact(clean_inact_kids, "KIDS")
                ig_rec["inactive_raw_rows"] = (
                    ig_rec["inactive_adults_records"]
                    + ig_rec["inactive_youths_records"]
                    + ig_rec["inactive_kids_records"]
                )
                ok_si, msg_si = _save_and_dual_sync_weekly_grid_record(ig_parish, ig_month, ig_week, ig_date, ig_rec)
                svc.sync_inactive_from_weekly_reports()
                if ok_si:
                    st.success(f"✅ {msg_si}")
                else:
                    st.warning(msg_si)
                st.rerun()
        with i_btn_c2:
            if st.button(
                f"🗑️ I-delete / I-reset ang Data ({ig_month} {ig_week})",
                use_container_width=True,
                key=f"btn_del_inact_2027_grid_{ig_parish}_{ig_month}_{ig_week}",
            ):
                ig_rec["inactive_adults_records"] = []
                ig_rec["inactive_youths_records"] = []
                ig_rec["inactive_kids_records"] = []
                ig_rec["inactive_raw_rows"] = []
                ok_di, msg_di = _save_and_dual_sync_weekly_grid_record(ig_parish, ig_month, ig_week, ig_date, ig_rec)
                svc.sync_inactive_from_weekly_reports()
                st.success(f"🗑️ Na-delete na ang Inactive Attendance data para sa {ig_parish} ({ig_month} {ig_week})!")
                st.rerun()

        _render_weekly_attendance_summary_auto_calculated_card(
            ig_rec, is_hk_ig, inact_sums_now, vis_sums_for_card,
            parish_name=ig_parish, current_month=ig_month, current_week=ig_week, current_date=ig_date,
            mode="inactive", live_current_items=(clean_inact_adults + clean_inact_youths + clean_inact_kids),
            key_prefix="inact_sum2027"
        )
        dash_p_sel = ig_parish if not is_master else "ALL"

        dl_c1, dl_c2 = st.columns(2)
        with dl_c1:
            xlsx_bytes = svc.export_to_excel_bytes(actor, parish_filter=dash_p_sel)
            st.download_button(
                "📥 Export Inactive Attendance to Excel (.xlsx)",
                data=xlsx_bytes,
                file_name=f"CTG_Inactive_Attendance_{dash_p_sel.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="inact_dash_dl_xlsx_btn",
            )
        with dl_c2:
            html_bytes = svc.build_printable_attendance_report_html(actor, parish_filter=dash_p_sel)
            st.download_button(
                "🖨️ Download Printable Inactive Attendance Report (.html)",
                data=html_bytes,
                file_name=f"CTG_Inactive_Attendance_Printable_{dash_p_sel.replace(' ', '_')}.html",
                mime="text/html",
                use_container_width=True,
                key="inact_dash_dl_html_btn",
            )

    with tabs[1]:
        st.markdown("#### ➕ Add Inactive Member Attendance Record")
        with st.form("ctg_record_inactive_attendance_form", clear_on_submit=False):
            fc1, fc2 = st.columns(2)
            with fc1:
                i_name = st.text_input("Inactive Member Name *", placeholder="Hal. Pedro Dela Cruz")
                i_fid = st.text_input("Family ID (optional)", placeholder="Hal. CTG-LN-FAM-0005")
                i_date = st.text_input("Date of Attendance (YYYY-MM-DD) *", value=datetime.now().strftime("%Y-%m-%d"))
                i_parish = st.selectbox("Parish *", parish_choices, disabled=(not is_master))
                i_act = st.selectbox("Church Activity / Worship Service *", activities_list)
            with fc2:
                cat_opts = ["Adult / Senior"] if i_parish == "Hong Kong Parish" else INACTIVE_CATEGORY_OPTIONS
                i_cat = st.selectbox("Category (Adults, Youths, Kids) *", cat_opts)
                i_type = st.selectbox("Attendance / Follow-Up Type *", INACTIVE_ATTENDANCE_TYPE_OPTIONS)
                i_num = st.number_input("Number of Attendees *", min_value=1, max_value=500, value=1, step=1)
                i_contact = st.text_input("Contact Number (optional)", placeholder="Hal. 09171234567")
                i_addr = st.text_input("Address (optional)", placeholder="Barangay, Municipality / City")
            i_rem = st.text_area("Remarks", placeholder="Additional notes, services attended (Mass, Pampamilya, Adal), or pastoral follow-up...")
            submitted_i = st.form_submit_button("💾 Record Inactive Member Attendance", type="primary", use_container_width=True)
            if submitted_i:
                try:
                    rec_i = svc.record_inactive_attendance(
                        actor=actor,
                        payload={
                            "member_name": i_name,
                            "family_id": i_fid,
                            "date_of_attendance": i_date,
                            "parish": i_parish,
                            "category": "Adult / Senior" if i_parish == "Hong Kong Parish" else i_cat,
                            "church_activity": i_act,
                            "attendance_type": i_type,
                            "number_of_attendees": i_num,
                            "contact_number": i_contact,
                            "address": i_addr,
                            "remarks": i_rem,
                        },
                    )
                    st.success(
                        f"✅ Recorded Inactive Member Attendance **{rec_i['inactive_id']}** for **{rec_i['member_name']}** "
                        f"({rec_i['parish']} • {rec_i['category']} • {rec_i['date_of_attendance']})!"
                    )
                    st.rerun()
                except Exception as ex:
                    st.error(f"⚠️ {_safe_err_msg(ex)}")

    with tabs[2]:
        st.markdown("#### 🔍 Inactive Attendance History (Synced from Parish Weekly Reports)")
        sf1, sf2, sf3, sf4 = st.columns(4)
        with sf1:
            q_inact = st.text_input("🔎 Search Member Name, ID, Family ID, or Remarks:", key="inact_hist_q")
        with sf2:
            p_inact_flt = st.selectbox(
                "🏛️ Parish Filter:",
                (["ALL"] + ALL_TEN_CTG_PARISHES) if is_master else [assigned_parish],
                disabled=(not is_master),
                key="inact_hist_p_flt",
            )
        with sf3:
            c_inact_flt = st.selectbox("Category:", ["ALL"] + INACTIVE_CATEGORY_OPTIONS, key="inact_hist_c_flt")
        with sf4:
            a_inact_flt = st.selectbox("Church Activity:", ["ALL"] + activities_list, key="inact_hist_a_flt")

        matched_inact = svc.list_inactive_records(
            actor=actor,
            parish_filter=p_inact_flt,
            search_query=q_inact,
            category_filter=c_inact_flt,
            activity_filter=a_inact_flt,
        )
        st.caption(f"Showing **{len(matched_inact)}** inactive member attendance record(s) (sourced from Parish Weekly Reports & Registry).")
        if matched_inact:
            st.dataframe(matched_inact, use_container_width=True, hide_index=True)
        else:
            st.info("Walang nahanap na inactive member attendance record para sa napiling filter.")

    with tabs[3]:
        st.markdown("#### 🎛️ Control Panel — Export Filtered Inactive Attendance & Printable Filtered Report")
        st.caption(
            "Ang Inactive Attendance ay awtomatikong kinukuha mula sa **Weekly Report (🟡 Inactive Members Attendance Checkboxes)** "
            "ng bawat Parokya. Gamitin ang Control Panel sa ibaba upang i-export o i-print ang filtered records."
        )
        cp_c1, cp_c2, cp_c3 = st.columns(3)
        with cp_c1:
            st.download_button(
                "📥 Export Filtered Inactive Attendance to Excel (.xlsx)",
                data=svc.export_to_excel_bytes(actor, parish_filter=p_inact_flt, search_query=q_inact, category_filter=c_inact_flt),
                file_name="CTG_Filtered_Inactive_Attendance.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="inact_cp_tab_dl_xlsx",
            )
        with cp_c2:
            st.download_button(
                "🖨️ Printable Filtered Inactive Attendance Report (.html)",
                data=svc.build_printable_attendance_report_html(actor, parish_filter=p_inact_flt, search_query=q_inact, category_filter=c_inact_flt),
                file_name="CTG_Filtered_Inactive_Attendance_Report.html",
                mime="text/html",
                use_container_width=True,
                key="inact_cp_tab_dl_html",
            )
        with cp_c3:
            if st.button("🔄 Sync Inactive Attendance from Weekly Reports Now", type="primary", use_container_width=True, key="inact_cp_tab_sync_pwr_btn"):
                n_s = svc.sync_inactive_from_weekly_reports()
                st.success(f"✅ Na-sync ang {n_s} inactive member attendance record(s) mula sa Weekly Reports!")
                st.rerun()

    if is_master and len(tabs) > 4:
        with tabs[4]:
            st.markdown("#### ⚙️ Inactive Attendance Settings (Master Admin Only)")
            cur_acts_str = "\n".join(activities_list)
            with st.form("inact_attendance_settings_form"):
                new_acts_raw = st.text_area(
                    "Configured Church Activities / Worship Services (One per line):",
                    value=cur_acts_str,
                    height=180,
                )
                dup_warn = st.checkbox(
                    "Enable Duplicate Inactive Attendance Detection Warning",
                    value=bool(cfg.get("enable_duplicate_warning", True)),
                )
                if st.form_submit_button("💾 Save Inactive Attendance Settings", type="primary", use_container_width=True):
                    cleaned_acts = [ln.strip() for ln in new_acts_raw.splitlines() if ln.strip()] or list(DEFAULT_CHURCH_ACTIVITIES)
                    svc._vis_helper.update_attendance_settings(
                        actor,
                        {"activities": cleaned_acts, "enable_duplicate_warning": dup_warn},
                    )
                    st.success("✅ Inactive Attendance settings updated!")
                    st.rerun()


def reset_all_visitor_and_inactive_attendance_records(db_path: Optional[str] = None) -> Tuple[int, int]:
    """Clears all uploaded/saved records in Visitor Attendance and Inactive Attendance tables
    (part of 1. Parish Operations & Reports reset) without touching any Sacramental or Census records."""
    svc = VisitorAttendanceService(db=DatabaseManager(db_path) if db_path else None)
    db = svc.db
    vis_rows = db.fetch_all("SELECT visitor_id FROM visitor_attendance_records")
    ina_rows = db.fetch_all("SELECT * FROM inactive_attendance_records")
    db.execute("DELETE FROM visitor_attendance_records")
    db.execute("DELETE FROM inactive_attendance_records")
    return len(vis_rows), len(ina_rows)

