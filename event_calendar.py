# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
event_calendar.py — CTG Church Event Calendar & Member Birthdays Portal
=======================================================================
Dedicated, role-scoped Event Calendar and Member Birthdays module for all
10 Church of the Temple of God (CTG) Parishes:
- Automatically reads & computes Member Birthdays from the live Parish Census
  (excluding Removed / Deceased members).
- Stores Church-Wide (All Parishes) and Parish-Specific Events persistently in
  WAL-enabled SQLite / PostgreSQL via DatabaseManager.
- Enforces strict server-side RBAC & parish isolation across Master Admin,
  Diocese Admin, Parish Leader, Encoder, and Viewer roles.
- Includes visual Monthly Calendar grid (with Saturday Sabbath highlight),
  Today & Upcoming Birthday alerts, Tagalog/Ilokano/English greeting generator,
  and Excel (.xlsx) + iCalendar (.ics) exports.
"""

from __future__ import annotations
from core.security_shield import sanitize_user_error as _safe_err_msg

import calendar
from datetime import date, datetime, timedelta, timezone
from html import escape as _html_esc
import io
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from baptismal.audit_logs import AuditLogger
from baptismal.database import DatabaseManager

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None  # type: ignore

PH_TZ = timezone(timedelta(hours=8))

ALL_PARISHES_SCOPE = "ALL PARISHES (Church-Wide)"

CANONICAL_PARISHES_UPPER: List[str] = [
    "LIPAY NORTE PARISH",
    "MALANAS PARISH",
    "POBLACION PARISH",
    "DUPLAS PARISH",
    "SANTIAGO PARISH",
    "CABA PARISH",
    "MANILA PARISH",
    "ANDABUEN PARISH",
    "APAYAO PARISH",
    "HONGKONG PARISH",
]

MONTH_NAMES: List[str] = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

EVENT_CATEGORIES: List[str] = [
    "Sabbath Worship / Mass",
    "Special Thanksgiving / Anniversary",
    "Bible Study & Prayer Meeting",
    "Devotional & Fellowship",
    "Youth & Kids Fellowship",
    "Missionary Work & Outreach",
    "Indoctrination & Seminar",
    "Baptismal / Marriage Ceremony",
    "Leadership & Admin Meeting",
    "Birthday Celebration",
    "Other Church Event",
]

CATEGORY_BADGE_COLORS: Dict[str, Tuple[str, str]] = {
    "Sabbath Worship / Mass": ("#422006", "#FACC15"),
    "Special Thanksgiving / Anniversary": ("#4C1D95", "#DDD6FE"),
    "Bible Study & Prayer Meeting": ("#0C4A6E", "#7DD3FC"),
    "Devotional & Fellowship": ("#064E3B", "#6EE7B7"),
    "Youth & Kids Fellowship": ("#1E3A8A", "#93C5FD"),
    "Missionary Work & Outreach": ("#7C2D12", "#FDBA74"),
    "Indoctrination & Seminar": ("#164E63", "#67E8F9"),
    "Baptismal / Marriage Ceremony": ("#831843", "#F9A8D4"),
    "Leadership & Admin Meeting": ("#334155", "#E2E8F0"),
    "Birthday Celebration": ("#701A75", "#F0ABFC"),
    "Other Church Event": ("#1E293B", "#CBD5E1"),
}


def get_ph_today() -> date:
    return datetime.now(PH_TZ).date()


def normalize_parish_upper(raw_parish: str) -> str:
    s = re.sub(r"\s+", " ", str(raw_parish or "").strip()).upper()
    if not s or s in ("ALL", "ALL PARISHES", "ALL PARISHES (CHURCH-WIDE)", "LAHAT NG PAROKYA", "CHURCH-WIDE"):
        return ALL_PARISHES_SCOPE
    if "HONG" in s:
        return "HONGKONG PARISH"
    for p in CANONICAL_PARISHES_UPPER:
        core = p.replace(" PARISH", "").strip()
        if s == p or s == core or core in s:
            return p
    return s


def parse_birthdate_safe(raw_val: Any) -> Optional[date]:
    """Parses YYYY-MM-DD, MM/DD/YYYY, Month DD, YYYY, or pandas Timestamp into a Python date."""
    if raw_val is None:
        return None
    if isinstance(raw_val, datetime):
        return raw_val.date()
    if isinstance(raw_val, date):
        return raw_val
    s = str(raw_val).strip()
    if not s or s.lower() in ("nan", "nat", "none", "n/a", "-", "—") or s.startswith("="):
        return None
    if " " in s and re.match(r"^\d{4}-\d{2}-\d{2}\s", s):
        s = s.split(" ")[0].strip()
    for fmt in (
        "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d",
        "%m-%d-%Y", "%d-%m-%Y", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
    ):
        try:
            dt = datetime.strptime(s, fmt).date()
            if 1900 <= dt.year <= 2100:
                return dt
        except Exception:
            continue
    return None


def _is_removed_or_deceased(status_val: Any, remarks_val: Any) -> bool:
    blob = f"{str(status_val or '').upper()} {str(remarks_val or '').upper()}"
    return any(tok in blob for tok in ("DECEASED", "PATAY NA", "REMOVED", "TANGGAL NA"))


def _safe_birthday_in_year(bdate: date, year_val: int) -> date:
    """Returns member's birthday date in `year_val` (maps Feb 29 -> Feb 28 in non-leap years)."""
    try:
        return date(year_val, bdate.month, bdate.day)
    except ValueError:
        return date(year_val, 2, 28)


def extract_member_birthdays(
    census_records: List[Dict[str, Any]],
    allowed_parishes: Optional[List[str]] = None,
    reference_date: Optional[date] = None,
    parish_filter: str = "ALL",
    month_filter: int = 0,
    category_filter: str = "ALL",
    search_query: str = "",
) -> List[Dict[str, Any]]:
    """
    Extracts active/non-deceased member birthdays from Census records with strict parish scoping,
    exact countdown days, and upcoming turning age.
    """
    today = reference_date or get_ph_today()
    allowed_set = (
        {normalize_parish_upper(p) for p in allowed_parishes if str(p or "").strip()}
        if allowed_parishes is not None
        else None
    )
    pf_norm = "" if str(parish_filter or "ALL").upper() in ("ALL", "ALL PARISHES", ALL_PARISHES_SCOPE.upper()) else normalize_parish_upper(parish_filter)
    cf_up = str(category_filter or "ALL").strip().upper()
    q_low = str(search_query or "").strip().lower()

    out: List[Dict[str, Any]] = []
    seen_keys = set()

    for r in (census_records or []):
        if not isinstance(r, dict):
            continue
        if _is_removed_or_deceased(r.get("Status"), r.get("Remarks")):
            continue
        full_name = re.sub(r"\s+", " ", str(r.get("Full Name") or "").strip())
        if not full_name:
            continue
        parish_norm = normalize_parish_upper(str(r.get("Parish") or ""))
        if allowed_set is not None and parish_norm not in allowed_set:
            continue
        if pf_norm and parish_norm != pf_norm:
            continue

        bdate = parse_birthdate_safe(r.get("Birthdate"))
        if bdate is None:
            continue
        if month_filter and bdate.month != int(month_filter):
            continue

        cat_val = str(r.get("Category") or "").strip()
        if cf_up not in ("ALL", "") and cf_up not in cat_val.upper():
            continue

        dedup_k = (parish_norm, full_name.lower(), bdate.isoformat())
        if dedup_k in seen_keys:
            continue
        seen_keys.add(dedup_k)

        if q_low:
            blob = f"{full_name} {parish_norm} {r.get('Family ID', '')} {cat_val} {r.get('Contact No.', '')}".lower()
            if q_low not in blob:
                continue

        bday_this_yr = _safe_birthday_in_year(bdate, today.year)
        if bday_this_yr >= today:
            next_bday = bday_this_yr
        else:
            next_bday = _safe_birthday_in_year(bdate, today.year + 1)

        days_until = (next_bday - today).days
        turning_age = max(0, next_bday.year - bdate.year)
        current_age = today.year - bdate.year - ((today.month, today.day) < (bdate.month, bdate.day))

        if days_until == 0:
            countdown_lbl = "🎂 TODAY!"
        elif days_until == 1:
            countdown_lbl = "🎉 Tomorrow"
        else:
            countdown_lbl = f"In {days_until} days"

        out.append({
            "Full Name": full_name,
            "Parish": parish_norm,
            "Family ID": str(r.get("Family ID") or "").strip(),
            "Birthdate": bdate.isoformat(),
            "Birth Month": MONTH_NAMES[bdate.month - 1],
            "Birth Month Num": bdate.month,
            "Birth Day": bdate.day,
            "Birthday (MMM DD)": f"{MONTH_NAMES[bdate.month - 1][:3]} {bdate.day:02d}",
            "Current Age": max(0, current_age),
            "Turning Age": turning_age,
            "Category": cat_val or "Unspecified",
            "Status": str(r.get("Status") or "ACTIVE").strip(),
            "Contact No.": str(r.get("Contact No.") or "").strip(),
            "Next Birthday": next_bday.isoformat(),
            "Days Until": days_until,
            "Countdown": countdown_lbl,
        })

    out.sort(key=lambda x: (x["Days Until"], x["Birth Month Num"], x["Birth Day"], x["Full Name"]))
    return out


def build_birthday_greeting_message(member_name: str, parish_name: str, turning_age: int, language: str = "Tagalog") -> str:
    """Generates a warm, ready-to-send pastoral birthday greeting in Tagalog, Ilokano, or English."""
    lang = str(language or "Tagalog").strip().lower()
    parish_disp = parish_name.title() if parish_name else "Church of the Temple of God"
    if lang.startswith("ilo"):
        return (
            f"🎂 Naragsak a Panagkasangay, {member_name}! 🎉\n\n"
            f"Manipud iti pamilya ti Church of the Temple of God — {parish_disp}, "
            f"agkararagkami a bendisionannaka ti Apo iti nasalun-at a bagi, kappia, ken naruay a grasya "
            f"iti maika-{turning_age} a tawen ti biagmo. Sapay koma ta agtultuloy ti napudno a panagserbim iti Dios! 🙏✨"
        )
    if lang.startswith("eng"):
        return (
            f"🎂 Happy {turning_age}th Birthday, {member_name}! 🎉\n\n"
            f"Warmest greetings from your Church of the Temple of God — {parish_disp} family! "
            f"We pray that the Lord blesses you with good health, joy, peace, and abundant grace as you enter this new year of life. "
            f"May God continue to guide and strengthen you always! 🙏✨"
        )
    return (
        f"🎂 Maligayang Kaarawan, {member_name}! 🎉\n\n"
        f"Mula sa iyong pamilya sa Church of the Temple of God — {parish_disp}, "
        f"ipinapanalangin namin na pagpalain ka ng Panginoon ng mabuting kalusugan, kapayapaan, at masaganang biyaya "
        f"sa iyong ika-{turning_age} kaarawan. Nawa'y patuloy kang gabayan at palakasin ng Diyos sa iyong buhay at paglilingkod! 🙏✨"
    )


def ensure_event_calendar_tables(db: DatabaseManager) -> None:
    """Creates the persistent `church_events` table safely (idempotent)."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS church_events (
            event_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            event_date TEXT NOT NULL,
            start_time TEXT DEFAULT '',
            end_time TEXT DEFAULT '',
            parish TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Sabbath Worship / Mass',
            location TEXT DEFAULT '',
            organizer TEXT DEFAULT '',
            description TEXT DEFAULT '',
            is_recurring_annual INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_church_events_date ON church_events(event_date)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_church_events_parish ON church_events(parish)")


class EventCalendarService:
    """Server-side RBAC-enforced service for managing Church-Wide & Parish Events."""

    def __init__(self, db: Optional[DatabaseManager] = None, audit: Optional[AuditLogger] = None):
        self.db = db or DatabaseManager()
        ensure_event_calendar_tables(self.db)
        self.audit = audit or AuditLogger(self.db)

    @staticmethod
    def _verify_actor(actor: Dict[str, Any]) -> Tuple[str, List[str], str]:
        """Returns (effective_role, allowed_parishes_upper, actor_username)."""
        if not actor or not isinstance(actor, dict):
            raise PermissionError("Access Denied: Missing authenticated actor.")
        role = str(actor.get("login_role") or actor.get("role") or "Viewer").strip()
        uname = str(actor.get("username") or role).strip().lower()
        if role in ("Master Admin", "Super Admin"):
            return "Master Admin", list(CANONICAL_PARISHES_UPPER), uname
        raw_allowed = actor.get("allowed_parishes")
        if isinstance(raw_allowed, list) and raw_allowed:
            allowed = [normalize_parish_upper(p) for p in raw_allowed if str(p or "").strip()]
        else:
            ap = str(actor.get("assigned_parish") or "").strip()
            allowed = [normalize_parish_upper(ap)] if ap else []
        allowed = [p for p in allowed if p != ALL_PARISHES_SCOPE]
        return role, allowed, uname

    def create_event(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        role, allowed, uname = self._verify_actor(actor)
        if role == "Viewer":
            raise PermissionError("Access Denied: Read-Only (Viewer) accounts cannot create calendar events.")

        title = re.sub(r"\s+", " ", str(payload.get("title") or "").strip())
        if not title:
            raise ValueError("Event Title is required.")

        ev_date = parse_birthdate_safe(payload.get("event_date"))
        if ev_date is None:
            raise ValueError("Valid Event Date (YYYY-MM-DD) is required.")

        req_parish = normalize_parish_upper(str(payload.get("parish") or ""))
        if role != "Master Admin":
            if req_parish == ALL_PARISHES_SCOPE:
                raise PermissionError("Access Denied: Only Master Admin can create Church-Wide (All Parishes) events.")
            if req_parish not in allowed:
                raise PermissionError(
                    f"Access Denied: Account for '{', '.join(allowed)}' cannot create events for '{req_parish}'."
                )

        category = str(payload.get("category") or EVENT_CATEGORIES[0]).strip() or EVENT_CATEGORIES[0]
        start_time = str(payload.get("start_time") or "").strip()
        end_time = str(payload.get("end_time") or "").strip()
        location = str(payload.get("location") or "").strip()
        organizer = str(payload.get("organizer") or "").strip()
        description = str(payload.get("description") or "").strip()
        is_rec = 1 if payload.get("is_recurring_annual") else 0

        event_id = f"EVT-{ev_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            INSERT INTO church_events (
                event_id, title, event_date, start_time, end_time, parish,
                category, location, organizer, description, is_recurring_annual,
                created_by, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event_id, title, ev_date.isoformat(), start_time, end_time, req_parish,
                category, location, organizer, description, is_rec, uname, now_iso, now_iso,
            ),
        )
        self.audit.log_event(
            account_id=uname,
            event_type="CALENDAR_EVENT_CREATED",
            outcome="SUCCESS",
            related_record_id=event_id,
            metadata={"parish": req_parish, "title": title, "event_date": ev_date.isoformat()},
        )
        return self.get_event(actor, event_id)

    def get_event(self, actor: Dict[str, Any], event_id: str) -> Dict[str, Any]:
        role, allowed, _ = self._verify_actor(actor)
        row = self.db.fetch_one("SELECT * FROM church_events WHERE event_id = %s", (event_id,))
        if not row:
            raise KeyError(f"Event '{event_id}' not found.")
        p_norm = normalize_parish_upper(row["parish"])
        if role != "Master Admin" and p_norm != ALL_PARISHES_SCOPE and p_norm not in allowed:
            raise PermissionError("Access Denied: Cannot view another parish's private event.")
        return dict(row)

    def update_event(self, actor: Dict[str, Any], event_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        role, allowed, uname = self._verify_actor(actor)
        if role == "Viewer":
            raise PermissionError("Access Denied: Viewer accounts cannot edit events.")
        existing = self.db.fetch_one("SELECT * FROM church_events WHERE event_id = %s", (event_id,))
        if not existing:
            raise KeyError(f"Event '{event_id}' not found.")
        old_parish = normalize_parish_upper(existing["parish"])
        if role != "Master Admin" and old_parish not in allowed:
            raise PermissionError("Access Denied: You can only edit events belonging to your assigned parish.")

        new_parish = old_parish
        if updates.get("parish"):
            cand_p = normalize_parish_upper(str(updates["parish"]))
            if role != "Master Admin" and (cand_p == ALL_PARISHES_SCOPE or cand_p not in allowed):
                raise PermissionError("Access Denied: Cannot move event outside your authorized parish.")
            new_parish = cand_p

        new_title = re.sub(r"\s+", " ", str(updates.get("title", existing["title"]) or "").strip()) or existing["title"]
        parsed_dt = parse_birthdate_safe(updates.get("event_date", existing["event_date"]))
        new_date = parsed_dt.isoformat() if parsed_dt else existing["event_date"]
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            UPDATE church_events
            SET title = %s, event_date = %s, start_time = %s, end_time = %s,
                parish = %s, category = %s, location = %s, organizer = %s,
                description = %s, is_recurring_annual = %s, updated_at = %s
            WHERE event_id = %s
            """,
            (
                new_title,
                new_date,
                str(updates.get("start_time", existing["start_time"]) or "").strip(),
                str(updates.get("end_time", existing["end_time"]) or "").strip(),
                new_parish,
                str(updates.get("category", existing["category"]) or EVENT_CATEGORIES[0]).strip(),
                str(updates.get("location", existing["location"]) or "").strip(),
                str(updates.get("organizer", existing["organizer"]) or "").strip(),
                str(updates.get("description", existing["description"]) or "").strip(),
                1 if updates.get("is_recurring_annual", existing["is_recurring_annual"]) else 0,
                now_iso,
                event_id,
            ),
        )
        self.audit.log_event(
            account_id=uname,
            event_type="CALENDAR_EVENT_UPDATED",
            outcome="SUCCESS",
            related_record_id=event_id,
            metadata={"parish": new_parish, "title": new_title},
        )
        return self.get_event(actor, event_id)

    def delete_event(self, actor: Dict[str, Any], event_id: str) -> bool:
        role, allowed, uname = self._verify_actor(actor)
        if role in ("Viewer", "Encoder"):
            raise PermissionError(f"Access Denied: Role '{role}' is not permitted to delete events.")
        existing = self.db.fetch_one("SELECT * FROM church_events WHERE event_id = %s", (event_id,))
        if not existing:
            return False
        p_norm = normalize_parish_upper(existing["parish"])
        if role != "Master Admin" and p_norm not in allowed:
            raise PermissionError("Access Denied: You can only delete events belonging to your assigned parish.")
        self.db.execute("DELETE FROM church_events WHERE event_id = %s", (event_id,))
        self.audit.log_event(
            account_id=uname,
            event_type="CALENDAR_EVENT_DELETED",
            outcome="SUCCESS",
            related_record_id=event_id,
            metadata={"parish": p_norm, "title": existing.get("title", "")},
        )
        return True

    def list_events(
        self,
        actor: Dict[str, Any],
        parish_filter: str = "ALL",
        year_filter: int = 0,
        month_filter: int = 0,
        category_filter: str = "ALL",
        search_query: str = "",
    ) -> List[Dict[str, Any]]:
        """Lists authorized events (Church-Wide + authorized parish(es)), expanding annual recurring events for the queried year."""
        role, allowed, _ = self._verify_actor(actor)
        pf_raw = str(parish_filter or "ALL").strip()
        pf_norm = "" if pf_raw.upper() in ("ALL", "ALL PARISHES") else normalize_parish_upper(pf_raw)
        if role != "Master Admin" and pf_norm and pf_norm != ALL_PARISHES_SCOPE and pf_norm not in allowed:
            raise PermissionError(f"Access Denied: Cannot query events for unauthorized parish '{parish_filter}'.")

        rows = self.db.fetch_all("SELECT * FROM church_events ORDER BY event_date ASC, start_time ASC")
        q_low = str(search_query or "").strip().lower()
        cat_f = str(category_filter or "ALL").strip()

        results: List[Dict[str, Any]] = []
        for r in rows:
            p_norm = normalize_parish_upper(r["parish"])
            if role != "Master Admin" and p_norm != ALL_PARISHES_SCOPE and p_norm not in allowed:
                continue
            if pf_norm:
                if pf_norm == ALL_PARISHES_SCOPE and p_norm != ALL_PARISHES_SCOPE:
                    continue
                if pf_norm != ALL_PARISHES_SCOPE and p_norm not in (pf_norm, ALL_PARISHES_SCOPE):
                    continue
            if cat_f not in ("ALL", "") and str(r.get("category") or "") != cat_f:
                continue

            ev_dt = parse_birthdate_safe(r.get("event_date"))
            if ev_dt is None:
                continue
            is_rec = bool(int(r.get("is_recurring_annual") or 0))
            eff_dt = _safe_birthday_in_year(ev_dt, year_filter) if (is_rec and year_filter) else ev_dt
            if year_filter and not is_rec and eff_dt.year != int(year_filter):
                continue
            if month_filter and eff_dt.month != int(month_filter):
                continue

            if q_low:
                blob = " ".join(
                    str(r.get(k) or "") for k in ("event_id", "title", "parish", "category", "location", "organizer", "description")
                ).lower()
                if q_low not in blob:
                    continue

            item = dict(r)
            item["effective_date"] = eff_dt.isoformat()
            item["effective_month"] = eff_dt.month
            item["effective_day"] = eff_dt.day
            results.append(item)

        results.sort(key=lambda x: (x["effective_date"], str(x.get("start_time") or "")))
        return results


def render_monthly_calendar_grid_html(
    year_val: int,
    month_num: int,
    events: List[Dict[str, Any]],
    birthdays: List[Dict[str, Any]],
    show_events: bool = True,
    show_birthdays: bool = True,
    today_date: Optional[date] = None,
) -> str:
    """Renders a clean, responsive 7-column (Sun–Sat) dark navy & gold monthly calendar grid HTML."""
    today = today_date or get_ph_today()
    cal = calendar.Calendar(firstweekday=6)  # Sunday first -> Saturday (Sabbath) is the 7th column!
    month_weeks = cal.monthdatescalendar(year_val, month_num)

    ev_by_day: Dict[int, List[Dict[str, Any]]] = {}
    if show_events:
        for ev in events:
            dt = parse_birthdate_safe(ev.get("effective_date") or ev.get("event_date"))
            if dt and dt.month == month_num:
                ev_by_day.setdefault(dt.day, []).append(ev)

    bday_by_day: Dict[int, List[Dict[str, Any]]] = {}
    if show_birthdays:
        for bd in birthdays:
            if int(bd.get("Birth Month Num") or 0) == month_num:
                bday_by_day.setdefault(int(bd.get("Birth Day") or 1), []).append(bd)

    day_headers = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat (Sabbath)"]
    th_html = "".join(
        f"<th style='padding:8px 6px;text-align:center;font-size:0.78rem;font-weight:800;"
        f"background:{'#422006' if idx == 6 else '#10213D'};"
        f"color:{'#FACC15' if idx == 6 else '#F8FAFC'};border:1px solid #34445E;'>{lbl}</th>"
        for idx, lbl in enumerate(day_headers)
    )

    body_rows: List[str] = []
    for week in month_weeks:
        tds: List[str] = []
        for col_idx, d_obj in enumerate(week):
            in_month = (d_obj.month == month_num)
            is_today = (d_obj == today)
            is_sabbath = (col_idx == 6)

            bg = "#0B131E" if not in_month else ("#16263E" if is_sabbath else "#111C2E")
            border_css = "2px solid #D4AF37" if is_today else "1px solid #2A3B55"
            num_color = "#475569" if not in_month else ("#FACC15" if (is_today or is_sabbath) else "#E2E8F0")
            today_pill = (
                " <span style='background:#D4AF37;color:#0B131E;font-size:0.62rem;font-weight:800;"
                "padding:1px 5px;border-radius:999px;'>TODAY</span>"
                if is_today
                else ""
            )

            chips: List[str] = []
            if in_month:
                day_evs = ev_by_day.get(d_obj.day, [])
                for ev in day_evs[:3]:
                    cat_bg, cat_fg = CATEGORY_BADGE_COLORS.get(str(ev.get("category") or ""), ("#1E3A8A", "#DBEAFE"))
                    t_short = str(ev.get("title") or "")[:24]
                    p_tag = "All" if normalize_parish_upper(ev.get("parish", "")) == ALL_PARISHES_SCOPE else str(ev.get("parish", "")).replace(" PARISH", "")[:10]
                    chips.append(
                        f"<div title='{_html_esc(ev.get('title'))} ({_html_esc(ev.get('parish'))})' "
                        f"style='background:{cat_bg};color:{cat_fg};border-left:3px solid {cat_fg};"
                        f"font-size:0.70rem;font-weight:600;padding:2px 5px;border-radius:4px;margin-top:3px;"
                        f"white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
                        f"📅 {_html_esc(t_short)} <span style='opacity:0.8;font-size:0.64rem;'>({_html_esc(p_tag)})</span></div>"
                    )
                if len(day_evs) > 3:
                    chips.append(f"<div style='font-size:0.66rem;color:#93C5FD;margin-top:2px;'>+{len(day_evs) - 3} more event(s)</div>")

                day_bdays = bday_by_day.get(d_obj.day, [])
                for bd in day_bdays[:3]:
                    b_nm = str(bd.get("Full Name") or "")[:22]
                    chips.append(
                        f"<div title='Birthday: {_html_esc(bd.get('Full Name'))} — {_html_esc(bd.get('Parish'))}' "
                        f"style='background:#3B0764;color:#F5D0FE;border-left:3px solid #E879F9;"
                        f"font-size:0.70rem;font-weight:600;padding:2px 5px;border-radius:4px;margin-top:3px;"
                        f"white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
                        f"🎂 {_html_esc(b_nm)}</div>"
                    )
                if len(day_bdays) > 3:
                    chips.append(f"<div style='font-size:0.66rem;color:#F0ABFC;margin-top:2px;'>+{len(day_bdays) - 3} more birthday(s)</div>")

            tds.append(
                f"<td style='vertical-align:top;background:{bg};border:{border_css};padding:6px;height:106px;width:14.28%;'>"
                f"<div style='font-size:0.80rem;font-weight:800;color:{num_color};margin-bottom:3px;'>{d_obj.day}{today_pill}</div>"
                f"{''.join(chips)}"
                f"</td>"
            )
        body_rows.append(f"<tr>{''.join(tds)}</tr>")

    return (
        "<div style='width:100%;overflow-x:auto;border-radius:10px;border:1px solid #34445E;margin-bottom:12px;'>"
        "<table style='width:100%;min-width:740px;border-collapse:collapse;table-layout:fixed;'>"
        f"<thead><tr>{th_html}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table></div>"
    )


def export_calendar_and_birthdays_excel_bytes(
    events: List[Dict[str, Any]],
    birthdays: List[Dict[str, Any]],
    scope_label: str = "All Parishes",
    year_val: int = 2027,
) -> bytes:
    """Exports Events and Member Birthdays to a formatted 3-sheet Excel workbook (.xlsx)."""
    wb = openpyxl.Workbook()
    navy_fill = PatternFill("solid", fgColor="10213D")
    gold_fill = PatternFill("solid", fgColor="F5E8C7")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_sheet(ws, title_text: str, headers: List[str], rows_data: List[List[Any]]) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        c0 = ws.cell(1, 1, title_text)
        c0.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
        c0.fill = navy_fill
        c0.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 26

        for ci, h in enumerate(headers, 1):
            hc = ws.cell(2, ci, h)
            hc.font = Font(name="Calibri", size=10, bold=True, color="10213D")
            hc.fill = gold_fill
            hc.border = border
            hc.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[2].height = 22

        for r_idx, r_vals in enumerate(rows_data, 3):
            for ci, val in enumerate(r_vals, 1):
                cell = ws.cell(r_idx, ci, val)
                cell.font = Font(name="Calibri", size=10)
                cell.border = border
                cell.alignment = Alignment(vertical="center", wrap_text=True)

        ws.freeze_panes = "A3"
        for ci in range(1, len(headers) + 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = 22 if ci <= 4 else 18

    # Sheet 1: Monthly Summary
    ws_sum = wb.active
    ws_sum.title = "MONTHLY SUMMARY"
    sum_rows = []
    for m_idx, m_name in enumerate(MONTH_NAMES, 1):
        m_ev_cnt = sum(1 for e in events if int(e.get("effective_month") or (parse_birthdate_safe(e.get("event_date")).month if parse_birthdate_safe(e.get("event_date")) else 0)) == m_idx)
        m_bd_cnt = sum(1 for b in birthdays if int(b.get("Birth Month Num") or 0) == m_idx)
        sum_rows.append([m_name, m_ev_cnt, m_bd_cnt, m_ev_cnt + m_bd_cnt])
    sum_rows.append(["TOTAL", len(events), len(birthdays), len(events) + len(birthdays)])
    _style_sheet(
        ws_sum,
        f"CTG EVENT CALENDAR & MEMBER BIRTHDAYS SUMMARY ({year_val}) — {scope_label}",
        ["Month", "Church / Parish Events", "Member Birthdays", "Combined Total"],
        sum_rows,
    )

    # Sheet 2: Church Events
    ws_ev = wb.create_sheet("CHURCH EVENTS")
    ev_rows = [
        [
            e.get("event_id", ""),
            e.get("effective_date") or e.get("event_date", ""),
            f"{e.get('start_time', '')} - {e.get('end_time', '')}".strip(" -"),
            e.get("title", ""),
            e.get("parish", ""),
            e.get("category", ""),
            e.get("location", ""),
            e.get("organizer", ""),
            "Yes" if int(e.get("is_recurring_annual") or 0) else "No",
            e.get("description", ""),
        ]
        for e in events
    ]
    _style_sheet(
        ws_ev,
        f"CTG CHURCH & PARISH EVENTS ({year_val}) — {scope_label}",
        ["Event ID", "Date", "Time", "Event Title", "Parish Scope", "Category", "Location", "Organizer", "Annual", "Description"],
        ev_rows,
    )

    # Sheet 3: Member Birthdays
    ws_bd = wb.create_sheet("MEMBER BIRTHDAYS")
    bd_rows = [
        [
            b.get("Birth Month", ""),
            b.get("Birthday (MMM DD)", ""),
            b.get("Full Name", ""),
            b.get("Parish", ""),
            b.get("Family ID", ""),
            b.get("Birthdate", ""),
            b.get("Current Age", ""),
            b.get("Turning Age", ""),
            b.get("Category", ""),
            b.get("Contact No.", ""),
            b.get("Countdown", ""),
        ]
        for b in sorted(birthdays, key=lambda x: (x["Birth Month Num"], x["Birth Day"], x["Full Name"]))
    ]
    _style_sheet(
        ws_bd,
        f"CTG MEMBER BIRTHDAYS DIRECTORY ({year_val}) — {scope_label}",
        ["Month", "Birthday", "Full Name", "Parish", "Family ID", "Birthdate", "Current Age", "Turning Age", "Category", "Contact No.", "Upcoming Status"],
        bd_rows,
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_calendar_ics_bytes(
    events: List[Dict[str, Any]],
    birthdays: List[Dict[str, Any]],
    year_val: int = 2027,
    include_events: bool = True,
    include_birthdays: bool = True,
) -> bytes:
    """Exports Events and Member Birthdays as a standard RFC-5545 iCalendar (.ics) file for Google/Apple Calendar."""
    def _ics_esc(val: Any) -> str:
        s = str(val or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
        return s

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Church of the Temple of God//CTG Ministry Hub 2027//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:CTG Ministry Events & Birthdays",
    ]

    if include_events:
        for ev in events:
            dt = parse_birthdate_safe(ev.get("effective_date") or ev.get("event_date"))
            if not dt:
                continue
            dt_end = dt + timedelta(days=1)
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{_ics_esc(ev.get('event_id', uuid.uuid4().hex))}@ctgministryhub",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{dt.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{dt_end.strftime('%Y%m%d')}",
                f"SUMMARY:{_ics_esc(ev.get('title'))} ({_ics_esc(ev.get('parish'))})",
                f"LOCATION:{_ics_esc(ev.get('location') or ev.get('parish'))}",
                f"DESCRIPTION:{_ics_esc(ev.get('category'))} — {_ics_esc(ev.get('description'))}",
            ])
            if int(ev.get("is_recurring_annual") or 0):
                lines.append("RRULE:FREQ=YEARLY")
            lines.append("END:VEVENT")

    if include_birthdays:
        for bd in birthdays:
            orig_dt = parse_birthdate_safe(bd.get("Birthdate"))
            if not orig_dt:
                continue
            b_dt = _safe_birthday_in_year(orig_dt, year_val)
            b_end = b_dt + timedelta(days=1)
            age_in_yr = max(0, year_val - orig_dt.year)
            uid_slug = re.sub(r"[^A-Za-z0-9]", "", str(bd.get("Full Name", "")))[:20]
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:bday-{uid_slug}-{orig_dt.strftime('%Y%m%d')}@ctgministryhub",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{b_dt.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{b_end.strftime('%Y%m%d')}",
                f"SUMMARY:🎂 Birthday: {_ics_esc(bd.get('Full Name'))} ({_ics_esc(bd.get('Parish'))})",
                f"DESCRIPTION:Turning {age_in_yr} years old • {_ics_esc(bd.get('Category'))} • {_ics_esc(bd.get('Parish'))}",
                "RRULE:FREQ=YEARLY",
                "END:VEVENT",
            ])

    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def render_event_calendar_portal(
    census_df: Any = None,
    user_role: str = "Master Admin",
    login_role: str = "",
    assigned_parish: str = "LIPAY NORTE PARISH",
    allowed_parishes: Optional[List[str]] = None,
    username: str = "master_admin",
    db: Optional[DatabaseManager] = None,
) -> None:
    """Renders the complete Event Calendar & Member Birthdays Portal inside Streamlit."""
    if st is None:
        return

    svc = EventCalendarService(db=db)
    eff_login_role = str(login_role or user_role or "Viewer")
    eff_allowed = (
        list(CANONICAL_PARISHES_UPPER)
        if eff_login_role in ("Master Admin", "Super Admin")
        else [normalize_parish_upper(p) for p in (allowed_parishes or [assigned_parish]) if str(p or "").strip()]
    )
    actor = {
        "username": username or eff_login_role,
        "role": user_role,
        "login_role": eff_login_role,
        "assigned_parish": assigned_parish,
        "allowed_parishes": eff_allowed,
    }
    is_master = eff_login_role in ("Master Admin", "Super Admin")
    can_write = eff_login_role not in ("Viewer",)
    can_delete = eff_login_role not in ("Viewer", "Encoder")

    census_records: List[Dict[str, Any]] = []
    if census_df is not None and hasattr(census_df, "to_dict"):
        try:
            census_records = census_df.to_dict(orient="records")
        except Exception:
            census_records = []

    today = get_ph_today()
    scope_badge = (
        "All 10 CTG Parishes (Global Master View)"
        if is_master
        else (", ".join(eff_allowed) if len(eff_allowed) <= 2 else f"{len(eff_allowed)} Authorized Parishes")
    )

    st.markdown(
        f"""
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4AF37;border-radius:10px;padding:12px 16px;margin-bottom:10px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                📅🎂 CHURCH OF THE TEMPLE OF GOD &bull; {_html_esc(scope_badge)}
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.14rem;font-weight:800;">
                📅 Event Calendar &amp; Member Birthdays Directory
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Awtomatikong naka-sync ang mga Birthdays ng lahat ng miyembro mula sa Parish Census kasama ang mga Church-Wide at Parish Events (Sabado / Sabbath highlighted).
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    all_scoped_bdays = extract_member_birthdays(
        census_records=census_records,
        allowed_parishes=eff_allowed,
        reference_date=today,
    )
    all_scoped_events = svc.list_events(actor, parish_filter="ALL")

    today_bdays = [b for b in all_scoped_bdays if b["Days Until"] == 0]
    next7_bdays = [b for b in all_scoped_bdays if 0 <= b["Days Until"] <= 7]
    this_mo_bdays = [b for b in all_scoped_bdays if b["Birth Month Num"] == today.month]
    upcoming_evs = [e for e in all_scoped_events if str(e.get("effective_date") or "") >= today.isoformat()]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🎂 Birthdays Today", len(today_bdays))
    k2.metric("🎉 Next 7 Days Birthdays", len(next7_bdays))
    k3.metric(f"🗓️ {MONTH_NAMES[today.month - 1]} Birthdays", len(this_mo_bdays))
    k4.metric("📅 Upcoming Events", len(upcoming_evs))

    if today_bdays:
        names_today = ", ".join(f"**{b['Full Name']}** ({b['Parish']}, turning {b['Turning Age']})" for b in today_bdays[:8])
        st.success(f"🎂 **Happy Birthday Today ({today.strftime('%B %d, %Y')})!** {names_today}")

    parish_filter_opts = (["ALL"] + CANONICAL_PARISHES_UPPER) if is_master else (
        (["ALL"] + eff_allowed) if len(eff_allowed) > 1 else eff_allowed
    )

    tabs = st.tabs([
        "🗓️ 1. Monthly Calendar",
        "🎂 2. Member Birthdays & Greetings",
        "📌 3. Manage Church & Parish Events",
        "📥 4. Export Calendar (.ics & .xlsx)",
    ])

    # =========================================================================
    # TAB 1: VISUAL MONTHLY CALENDAR GRID
    # =========================================================================
    with tabs[0]:
        f1, f2, f3, f4 = st.columns([1.2, 0.8, 1.5, 1.1])
        with f1:
            sel_month_name = st.selectbox(
                "📅 Buwan (Month):",
                MONTH_NAMES,
                index=today.month - 1,
                key="evcal_grid_month",
            )
            sel_month_num = MONTH_NAMES.index(sel_month_name) + 1
        with f2:
            year_opts = [2026, 2027, 2028]
            def_y_idx = year_opts.index(today.year) if today.year in year_opts else 1
            sel_year = int(st.selectbox("📆 Taon (Year):", year_opts, index=def_y_idx, key="evcal_grid_year"))
        with f3:
            sel_cal_parish = st.selectbox(
                "🏛️ Parokya (Parish Scope):",
                parish_filter_opts,
                disabled=(len(parish_filter_opts) <= 1),
                key="evcal_grid_parish",
            )
        with f4:
            st.write("")
            chk_show_ev = st.checkbox("📅 Show Events", value=True, key="evcal_chk_events")
            chk_show_bd = st.checkbox("🎂 Show Birthdays", value=True, key="evcal_chk_bdays")

        month_events = svc.list_events(
            actor,
            parish_filter=sel_cal_parish,
            year_filter=sel_year,
            month_filter=sel_month_num,
        )
        month_bdays = extract_member_birthdays(
            census_records=census_records,
            allowed_parishes=eff_allowed,
            reference_date=today,
            parish_filter=sel_cal_parish,
            month_filter=sel_month_num,
        )

        st.markdown(f"#### 🗓️ {sel_month_name} {sel_year} — Calendar View ({sel_cal_parish})")
        st.markdown(
            render_monthly_calendar_grid_html(
                year_val=sel_year,
                month_num=sel_month_num,
                events=month_events,
                birthdays=month_bdays,
                show_events=chk_show_ev,
                show_birthdays=chk_show_bd,
                today_date=today,
            ),
            unsafe_allow_html=True,
        )

        c_ev_list, c_bd_list = st.columns(2)
        with c_ev_list:
            st.markdown(f"##### 📅 Events in {sel_month_name} {sel_year} ({len(month_events)})")
            if month_events:
                st.dataframe(
                    [
                        {
                            "Date": e.get("effective_date"),
                            "Time": f"{e.get('start_time', '')} {('- ' + e.get('end_time', '')) if e.get('end_time') else ''}".strip(),
                            "Event": e.get("title"),
                            "Parish": e.get("parish"),
                            "Category": e.get("category"),
                            "Location": e.get("location"),
                        }
                        for e in month_events
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info(f"Wala pang naka-schedule na event para sa {sel_month_name} {sel_year}.")

        with c_bd_list:
            st.markdown(f"##### 🎂 Birthday Celebrants in {sel_month_name} ({len(month_bdays)})")
            if month_bdays:
                st.dataframe(
                    [
                        {
                            "Day": f"{sel_month_name[:3]} {b['Birth Day']:02d}",
                            "Full Name": b["Full Name"],
                            "Parish": b["Parish"],
                            "Turning Age": max(0, sel_year - int(b["Birthdate"][:4])),
                            "Category": b["Category"],
                        }
                        for b in sorted(month_bdays, key=lambda x: (x["Birth Day"], x["Full Name"]))
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info(f"Walang nakalistang member birthday sa {sel_month_name} para sa napiling parokya.")

    # =========================================================================
    # TAB 2: MEMBER BIRTHDAYS & GREETING GENERATOR
    # =========================================================================
    with tabs[1]:
        st.markdown("#### 🎉 Upcoming Birthdays (Next 30 Days)")
        next30 = [b for b in all_scoped_bdays if 0 <= b["Days Until"] <= 30]
        if next30:
            st.dataframe(
                [
                    {
                        "Countdown": b["Countdown"],
                        "Birthday": b["Birthday (MMM DD)"],
                        "Full Name": b["Full Name"],
                        "Parish": b["Parish"],
                        "Turning Age": b["Turning Age"],
                        "Category": b["Category"],
                        "Contact No.": b["Contact No."],
                    }
                    for b in next30
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Walang upcoming member birthday sa susunod na 30 araw para sa napiling sakop.")

        if all_scoped_bdays:
            with st.expander("💌 Pastoral Birthday Greeting Generator (Tagalog / Ilokano / English)", expanded=False):
                gc1, gc2 = st.columns([1.8, 1.0])
                with gc1:
                    cel_opts = [f"{b['Full Name']} — {b['Parish']} ({b['Birthday (MMM DD)']}, Turning {b['Turning Age']})" for b in all_scoped_bdays]
                    picked_cel_lbl = st.selectbox("Pumili ng Birthday Celebrant:", cel_opts, key="evcal_greet_cel")
                    picked_cel = all_scoped_bdays[cel_opts.index(picked_cel_lbl)]
                with gc2:
                    greet_lang = st.selectbox("Wika ng Pagbati:", ["Tagalog", "Ilokano", "English"], key="evcal_greet_lang")
                greeting_txt = build_birthday_greeting_message(
                    picked_cel["Full Name"],
                    picked_cel["Parish"],
                    picked_cel["Turning Age"],
                    language=greet_lang,
                )
                st.text_area("Ready-to-Copy Birthday Greeting (Messenger / SMS):", value=greeting_txt, height=130, key="evcal_greet_out")

        st.divider()
        st.markdown("#### 📋 Complete Member Birthdays Directory")
        bf1, bf2, bf3, bf4 = st.columns(4)
        with bf1:
            bd_q = st.text_input("🔎 Search Name / Family ID:", placeholder="Hal. Claro, Bautista...", key="evcal_bd_q")
        with bf2:
            bd_p = st.selectbox("🏛️ Parish:", parish_filter_opts, disabled=(len(parish_filter_opts) <= 1), key="evcal_bd_p")
        with bf3:
            bd_m_lbl = st.selectbox("📅 Birth Month:", ["All Months"] + MONTH_NAMES, key="evcal_bd_m")
            bd_m_num = 0 if bd_m_lbl == "All Months" else (MONTH_NAMES.index(bd_m_lbl) + 1)
        with bf4:
            bd_cat = st.selectbox("👥 Category:", ["ALL", "SENIOR CITIZEN", "ADULT", "YOUTH", "KID"], key="evcal_bd_cat")

        filtered_bdays = extract_member_birthdays(
            census_records=census_records,
            allowed_parishes=eff_allowed,
            reference_date=today,
            parish_filter=bd_p,
            month_filter=bd_m_num,
            category_filter=bd_cat,
            search_query=bd_q,
        )
        st.caption(f"Showing **{len(filtered_bdays)}** member birthday record(s) from live Parish Census.")
        if filtered_bdays:
            st.dataframe(
                [
                    {
                        "Birth Month": b["Birth Month"],
                        "Birthday": b["Birthday (MMM DD)"],
                        "Full Name": b["Full Name"],
                        "Parish": b["Parish"],
                        "Family ID": b["Family ID"],
                        "Birthdate": b["Birthdate"],
                        "Age": b["Current Age"],
                        "Category": b["Category"],
                        "Status": b["Status"],
                        "Contact No.": b["Contact No."],
                        "Upcoming": b["Countdown"],
                    }
                    for b in sorted(filtered_bdays, key=lambda x: (x["Birth Month Num"], x["Birth Day"], x["Full Name"]))
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Walang nahanap na birthday record para sa napiling filter.")

    # =========================================================================
    # TAB 3: MANAGE CHURCH & PARISH EVENTS
    # =========================================================================
    with tabs[2]:
        if can_write:
            st.markdown("#### ➕ Magdagdag ng Bagong Church o Parish Event")
            parish_create_opts = ([ALL_PARISHES_SCOPE] + CANONICAL_PARISHES_UPPER) if is_master else eff_allowed
            with st.form("ctg_add_calendar_event_form", clear_on_submit=True):
                ec1, ec2 = st.columns(2)
                with ec1:
                    ev_title = st.text_input("Event Title *", placeholder="Hal. Monthly Thanksgiving Service / Youth Camp")
                    ev_date_in = st.date_input("Event Date *", value=today)
                    ev_parish_in = st.selectbox("Target Parish *", parish_create_opts, disabled=(len(parish_create_opts) <= 1))
                    ev_cat_in = st.selectbox("Category *", EVENT_CATEGORIES)
                with ec2:
                    ev_start = st.text_input("Start Time (Optional)", placeholder="Hal. 09:00 AM")
                    ev_end = st.text_input("End Time (Optional)", placeholder="Hal. 12:00 PM")
                    ev_loc = st.text_input("Venue / Location", placeholder="Hal. CTG Main Sanctuary / Parish Chapel")
                    ev_org = st.text_input("Officiant / Organizer", placeholder="Hal. Parish Priest / Youth Leaders")
                ev_desc = st.text_area("Event Details / Notes (Optional)", placeholder="Agenda, dress code, assigned officers, o mahalagang paalala...")
                ev_rec = st.checkbox("🔁 Recurring Annual Event (Awtomatikong lilitaw bawat taon)", value=False)
                if st.form_submit_button("💾 I-save sa Event Calendar", type="primary", use_container_width=True):
                    try:
                        created = svc.create_event(
                            actor,
                            {
                                "title": ev_title,
                                "event_date": ev_date_in.isoformat(),
                                "start_time": ev_start,
                                "end_time": ev_end,
                                "parish": ev_parish_in,
                                "category": ev_cat_in,
                                "location": ev_loc,
                                "organizer": ev_org,
                                "description": ev_desc,
                                "is_recurring_annual": ev_rec,
                            },
                        )
                        st.success(f"✅ Naidagdag na ang event **`{created['title']}`** ({created['event_date']} • {created['parish']})!")
                        st.rerun()
                    except Exception as ex:
                        st.error(f"⚠️ {_safe_err_msg(ex)}")
        else:
            st.info("🔒 Read-Only (Viewer) mode — maaari mong tingnan at i-export ang calendar ngunit hindi maaaring magdagdag o magbura ng event.")

        st.divider()
        st.markdown("#### 📋 All Scheduled Church & Parish Events")
        cur_events = svc.list_events(actor, parish_filter="ALL")
        if cur_events:
            st.dataframe(
                [
                    {
                        "Event ID": e["event_id"],
                        "Date": e["event_date"],
                        "Time": f"{e.get('start_time', '')} {('- ' + e.get('end_time', '')) if e.get('end_time') else ''}".strip(),
                        "Title": e["title"],
                        "Parish": e["parish"],
                        "Category": e["category"],
                        "Location": e.get("location", ""),
                        "Annual": "Yes" if int(e.get("is_recurring_annual") or 0) else "No",
                        "Created By": e.get("created_by", ""),
                    }
                    for e in cur_events
                ],
                use_container_width=True,
                hide_index=True,
            )

            manageable_evs = [
                e for e in cur_events
                if is_master or normalize_parish_upper(e["parish"]) in eff_allowed
            ]
            if can_delete and manageable_evs:
                with st.expander("🗑️ Delete Scheduled Event", expanded=False):
                    del_opts = [f"{e['event_id']} — {e['event_date']} | {e['title']} ({e['parish']})" for e in manageable_evs]
                    picked_del = st.selectbox("Pumili ng Event na Buburahin:", del_opts, key="evcal_del_sel")
                    del_id = picked_del.split(" — ")[0].strip()
                    if st.button("🗑️ Delete Selected Event", use_container_width=True, key="evcal_del_btn"):
                        try:
                            svc.delete_event(actor, del_id)
                            st.success(f"✅ Nabura na ang event `{del_id}`.")
                            st.rerun()
                        except Exception as ex:
                            st.error(f"⚠️ {_safe_err_msg(ex)}")
        else:
            st.info("Wala pang naka-schedule na Church o Parish Event. Gamitin ang form sa itaas upang magdagdag.")

    # =========================================================================
    # TAB 4: EXPORT CALENDAR (.ICS & .XLSX)
    # =========================================================================
    with tabs[3]:
        st.markdown("#### 📥 Export Events & Member Birthdays (Google Calendar / Apple Calendar / Excel)")
        ex1, ex2 = st.columns(2)
        with ex1:
            exp_parish = st.selectbox("🏛️ Export Parish Scope:", parish_filter_opts, disabled=(len(parish_filter_opts) <= 1), key="evcal_exp_p")
        with ex2:
            exp_year = int(st.selectbox("📆 Calendar Year:", [2026, 2027, 2028], index=1, key="evcal_exp_y"))

        exp_events = svc.list_events(actor, parish_filter=exp_parish, year_filter=exp_year)
        exp_bdays = extract_member_birthdays(
            census_records=census_records,
            allowed_parishes=eff_allowed,
            reference_date=today,
            parish_filter=exp_parish,
        )
        safe_p_slug = re.sub(r"[^A-Za-z0-9]+", "_", exp_parish).strip("_")

        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                f"📗 Download Excel Calendar & Birthdays ({exp_year}.xlsx)",
                data=export_calendar_and_birthdays_excel_bytes(exp_events, exp_bdays, scope_label=exp_parish, year_val=exp_year),
                file_name=f"CTG_Event_Calendar_and_Birthdays_{safe_p_slug}_{exp_year}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True,
                key="evcal_dl_xlsx_btn",
            )
        with dl2:
            st.download_button(
                f"📆 Download iCalendar File (.ics — Google / Apple Calendar)",
                data=export_calendar_ics_bytes(exp_events, exp_bdays, year_val=exp_year),
                file_name=f"CTG_Calendar_and_Birthdays_{safe_p_slug}_{exp_year}.ics",
                mime="text/calendar",
                use_container_width=True,
                key="evcal_dl_ics_btn",
            )
        st.caption(
            "💡 **Tip:** I-download ang `.ics` file at i-double-click sa Mac/iPhone o i-import sa Google Calendar (Settings → Import & Export) "
            "para awtomatikong lumabas lahat ng Church Events at Member Birthdays sa iyong calendar!"
        )
