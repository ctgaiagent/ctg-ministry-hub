# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
parish_crm_inbox_helpers.py — Module 4 (PARISH CRM & INBOX) Summary,
Parish Gmail Directory & Master-Admin-to-Parish Gmail Forwarding Helpers
========================================================================
- Persistent atomic storage for each Parish's official Gmail address
  (plus custom/other parish Gmail routing) via core.safe_storage.
- Clean, role-scoped Module 4 Summary KPIs & Table builder (fail-closed).
- Plain-text Gmail forwarding email builder so Master Admin can forward
  Church Questions, Prayer Requests, Counselling, or CRM records to any
  parish's Gmail along with the CTG Gabay AI draft for that parish to answer.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple
import pandas as pd

from core.safe_storage import atomic_write_json, cached_read_json

PARISH_GMAIL_DIRECTORY_FILE = "ctg_parish_gmail_directory.json"

OFFICIAL_TEN_PARISHES: List[str] = [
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

OFFICIAL_GOOGLE_FORM_QUICK_LINKS: Dict[str, str] = {
    "form_1_short": "https://forms.gle/cztotWW7VWLgNgJq5",
    "form_2_short": "https://forms.gle/8JJDhhpNh9DLzYYG8",
}

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def is_valid_email_address(email: str) -> bool:
    s = str(email or "").strip()
    return bool(s and _EMAIL_RE.match(s))


def _norm_parish_key(parish_name: str) -> str:
    raw = re.sub(r"\s+", " ", str(parish_name or "").strip()).upper()
    if not raw:
        return ""
    if "HONG" in raw:
        return "HONGKONG PARISH"
    for p in OFFICIAL_TEN_PARISHES:
        core = p.replace(" PARISH", "").strip()
        if raw == p or raw == core or core in raw:
            return p
    return raw


def load_parish_gmail_directory(path: str = PARISH_GMAIL_DIRECTORY_FILE) -> Dict[str, str]:
    """Loads the saved Parish Gmail Directory (parish_name -> gmail address)."""
    raw = cached_read_json(path, default={})
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, str] = {}
    for k, v in raw.items():
        nk = _norm_parish_key(str(k))
        ev = str(v or "").strip()
        if nk and ev:
            out[nk] = ev
    return out


def save_parish_gmail_directory(
    mapping: Dict[str, str],
    path: str = PARISH_GMAIL_DIRECTORY_FILE,
) -> Tuple[Dict[str, str], List[str]]:
    """Validates and atomically saves the Parish Gmail Directory.
    Returns (saved_clean_dict, invalid_entries_list)."""
    clean: Dict[str, str] = {}
    invalid: List[str] = []
    for k, v in (mapping or {}).items():
        nk = _norm_parish_key(str(k))
        ev = str(v or "").strip()
        if not nk or not ev:
            continue
        parts = [p.strip() for p in ev.split(",") if p.strip()]
        if parts and all(is_valid_email_address(p) for p in parts):
            clean[nk] = ", ".join(parts)
        else:
            invalid.append(f"{nk}: {ev}")
    atomic_write_json(path, clean)
    return clean, invalid


def get_parish_gmail_address(
    parish_name: str,
    directory: Optional[Dict[str, str]] = None,
    path: str = PARISH_GMAIL_DIRECTORY_FILE,
) -> str:
    """Returns the saved Gmail address for a parish (empty string if not yet configured)."""
    dir_map = directory if isinstance(directory, dict) else load_parish_gmail_directory(path)
    nk = _norm_parish_key(parish_name)
    if nk in dir_map:
        return str(dir_map[nk]).strip()
    return ""


def build_parish_forward_email_content(
    target_parish: str,
    category_label: str,
    sender_name: str,
    sender_email: str,
    contact_no: str,
    address: str,
    church_status: str,
    sub_date: str,
    pref_contact: str,
    topic: str,
    details: str,
    ai_draft: str = "",
    admin_instruction: str = "",
) -> Tuple[str, str]:
    """Builds a clean, ready-to-send plain-text email (subject, body) when Master Admin forwards
    a Church Question, Prayer Request, Counselling, or CRM record to a target parish's Gmail
    so that parish leader can craft or edit the reply."""
    p_clean = str(target_parish or "Assigned Parish").strip()
    cat_clean = str(category_label or "Parish Inbox").strip()
    topic_clean = str(topic or cat_clean).strip()
    subject = f"[CTG Action Required — {p_clean}] {cat_clean}: {topic_clean} ({sender_name})"

    clean_draft = re.sub(r"^\[Urgency Analysis:.*?\]\s*", "", str(ai_draft or "").strip(), flags=re.IGNORECASE)
    instr_block = (
        f"TAGUBILIN NG MASTER ADMIN:\n{admin_instruction.strip()}\n\n"
        if str(admin_instruction or "").strip()
        else ""
    )
    draft_block = (
        f"AUTO-GENERATED AI DRAFT (PUWEDENG I-EDIT NG PAROKYA):\n"
        f"--------------------------------------------------\n"
        f"{clean_draft}\n"
        f"--------------------------------------------------\n\n"
        if clean_draft
        else "(Wala pang AI draft — maaari kayong gumawa o mag-generate ng AI draft sa CTG Ministry Hub.)\n\n"
    )

    body = (
        f"Magandang araw, {p_clean} Leadership!\n\n"
        f"Ipinasa po sa inyo ng Master Admin ang sumusunod na {cat_clean} upang kayo ang gumawa "
        f"o mag-edit ng opisyal na tugon para sa nagpadala.\n\n"
        f"{instr_block}"
        f"MGA DETALYE NG NAG-SUBMIT:\n"
        f"--------------------------------------------------\n"
        f"Pangalan: {sender_name or 'N/A'}\n"
        f"Parokya: {p_clean}\n"
        f"Katayuan sa Simbahan: {church_status or 'N/A'}\n"
        f"Email Address (Gmail): {sender_email or 'Walang Email'}\n"
        f"Contact / Mobile No.: {contact_no or 'N/A'}\n"
        f"Tirahan: {address or 'N/A'}\n"
        f"Petsa ng Submission: {sub_date or 'N/A'}\n"
        f"Gustong Uri ng Tugon: {pref_contact or 'Email / SMS'}\n"
        f"Kategorya: {cat_clean}\n"
        f"Paksa: {topic_clean}\n\n"
        f"BUONG MENSAHE / TANONG / KAHILINGAN:\n"
        f"{details or '(Walang karagdagang detalye)'}\n"
        f"--------------------------------------------------\n\n"
        f"{draft_block}"
        f"PAANO MAG-RESPOND:\n"
        f"1. Mag-login sa CTG Ministry Hub -> 4. Parish CRM & Inbox.\n"
        f"2. Buksan ang rekord ni {sender_name or 'Nag-request'} at i-edit ang AI Draft ayon sa inyong pastoral na sagot.\n"
        f"3. I-click ang 'Tapos Na — Ipasa kay Master Admin para sa Approval' upang ma-review at maipadala sa Gmail ng nag-request, "
        f"o i-reply ang inyong pinal na sagot sa email na ito.\n\n"
        f"Maraming salamat at pagpalain ng Panginoon ang inyong paglilingkod!\n"
        f"— CTG Ministry Hub (Master Admin Routing)"
    )
    return subject, body


def _first_non_empty_val(row: Any, keys: List[str], default: str = "") -> str:
    for k in keys:
        try:
            v = row.get(k, "")
        except Exception:
            v = ""
        s = str(v if v is not None else "").strip()
        if s and s.lower() not in ("nan", "none", "nat"):
            return s
    return default


def build_module4_summary_metrics_and_table(
    sources: List[Tuple[str, pd.DataFrame]],
    is_master: bool,
    allowed_parishes: List[str],
    normalize_match_fn: Callable[[str, str], bool],
    parish_filter: str = "Lahat ng Parokya",
) -> Tuple[Dict[str, int], pd.DataFrame]:
    """Builds strictly role-scoped Summary KPI counts and a structured Summary DataFrame
    for Module 4 (Parish Inbox or Church CRM)."""
    rows: List[Dict[str, str]] = []
    stats: Dict[str, int] = {
        "total": 0,
        "pending": 0,
        "assigned": 0,
        "for_approval": 0,
        "approved_sent": 0,
    }
    allowed_clean = [str(p).strip() for p in (allowed_parishes or []) if str(p or "").strip()]
    if not is_master and not allowed_clean:
        return stats, pd.DataFrame()

    for cat_label, df_src in (sources or []):
        if df_src is None or df_src.empty:
            continue
        for _, r in df_src.iterrows():
            parish_val = _first_non_empty_val(r, ["Parish", "Assigned Parish", "Parokya"], "Unassigned Parish")
            if not is_master:
                if not any(normalize_match_fn(parish_val, ap) for ap in allowed_clean):
                    continue
            elif parish_filter and parish_filter != "Lahat ng Parokya":
                if parish_filter == "Unassigned Parish":
                    if parish_val not in ("", "Unassigned Parish"):
                        continue
                elif not normalize_match_fn(parish_val, parish_filter):
                    continue

            status_val = _first_non_empty_val(r, ["Admin Status", "Approval Status", "Status"], "Pending Review")
            st_low = status_val.lower()
            stats["total"] += 1
            if "approved & sent" in st_low:
                stats["approved_sent"] += 1
            elif "for master admin approval" in st_low:
                stats["for_approval"] += 1
            elif "assigned to parish" in st_low or "forwarded" in st_low:
                stats["assigned"] += 1
            elif "rejected" not in st_low:
                stats["pending"] += 1

            sender_name = _first_non_empty_val(r, ["Full Name", "Name", "Pangalan", "Visitor Name"], "N/A")
            email_val = _first_non_empty_val(r, ["Email", "Email Address", "E-mail"], "Walang Email")
            contact_val = _first_non_empty_val(r, ["Contact No.", "Contact Number", "Phone", "Mobile"], "N/A")
            address_val = _first_non_empty_val(r, ["Address", "Tirahan", "Current Address"], "N/A")
            sub_date = _first_non_empty_val(r, ["Timestamp", "Submission Date", "Date", "Created time", "_created_time"], "N/A")
            pref_c = _first_non_empty_val(
                r,
                [
                    "Response Type", "Preferred Contact", "Gustong Uri ng Tugon",
                    "Preferred Contact (First-Time)", "Preferred Contact (Returning)",
                    "Preferred Contact (Member)", "Preferred Contact (Indoctrination)",
                ],
                "Email / SMS",
            )
            topic_val = _first_non_empty_val(
                r,
                ["Prayer Title", "Question Topic", "Counselling Type", "Church Status", "Service Type", "Title"],
                cat_label,
            )
            details_val = _first_non_empty_val(
                r,
                [
                    "Prayer Details", "Question Details", "Situation Details",
                    "First-Time Visitor Notes", "Returning Visitor Notes",
                    "Member Update Notes", "Indoctrination Notes",
                    "Request Details", "Details", "Message",
                ],
                "",
            )
            handled_val = _first_non_empty_val(r, ["Approved By", "Reviewed By", "Handled By", "Submitted By"], "Pending")
            draft_val = _first_non_empty_val(r, ["AI Draft Reply", "AI Reply", "Draft Reply", "Reply"], "")

            rows.append({
                "Petsa": sub_date,
                "Kategorya": cat_label,
                "Pangalan": sender_name,
                "Parokya": parish_val,
                "Paksa": topic_val,
                "Email (Gmail)": email_val,
                "Contact No.": contact_val,
                "Tirahan": address_val,
                "Gustong Tugon": pref_c,
                "Detalye / Mensahe": (details_val[:140] + "…") if len(details_val) > 140 else details_val,
                "AI Draft": "✅ Handa" if draft_val else "⏳ Wala Pa",
                "Status": status_val,
                "Huling Nag-proseso": handled_val,
            })

    df_summary = pd.DataFrame(rows) if rows else pd.DataFrame()
    return stats, df_summary


def render_master_admin_parish_gmail_directory_panel(st_module: Any, key_prefix: str = "m4_gmail_dir") -> Dict[str, str]:
    """Renders the Master-Admin-only Parish Gmail Directory editor so Master Admin can save
    the Gmail address of every parish (and any other/custom parish) for 1-click forwarding."""
    cur_dir = load_parish_gmail_directory()
    configured_cnt = sum(1 for p in OFFICIAL_TEN_PARISHES if cur_dir.get(p))
    with st_module.expander(
        f"📧 Master Admin: Parish Gmail Directory (Para sa Pag-forward ng Questions / Requests sa Ibang Parokya — {configured_cnt}/10 Configured)",
        expanded=False,
    ):
        st_module.caption(
            "Ilagay dito ang opisyal na **Gmail address ng bawat parokya** (o ibang parokya/pastor). "
            "Kapag nag-forward ang Master Admin ng Tanong, Prayer Request, Counselling, o CRM record sa isang parokya, "
            "awtomatiko itong ipapadala sa kanilang Gmail kasama ang AI Draft upang sila ang gumawa at mag-edit ng sagot."
        )
        with st_module.form(f"{key_prefix}_form"):
            new_map: Dict[str, str] = {}
            c1, c2 = st_module.columns(2)
            for idx_p, p_name in enumerate(OFFICIAL_TEN_PARISHES):
                col_t = c1 if idx_p % 2 == 0 else c2
                with col_t:
                    new_map[p_name] = st_module.text_input(
                        f"📧 {p_name} Gmail:",
                        value=cur_dir.get(p_name, ""),
                        placeholder=f"hal. {p_name.lower().replace(' parish', '').replace(' ', '')}.ctg@gmail.com",
                        key=f"{key_prefix}_in_{idx_p}",
                    ).strip()
            st_module.markdown("**➕ Ibang Parokya / Additional Pastor Gmail (Optional):**")
            new_map["OTHER PARISH / CUSTOM"] = st_module.text_input(
                "📧 Ibang Parokya / Custom Default Gmail:",
                value=cur_dir.get("OTHER PARISH / CUSTOM", ""),
                placeholder="hal. otherparish.ctg@gmail.com",
                key=f"{key_prefix}_in_custom",
            ).strip()
            if st_module.form_submit_button("💾 I-save ang Parish Gmail Directory", type="primary", use_container_width=True):
                saved_d, invalid_list = save_parish_gmail_directory(new_map)
                if invalid_list:
                    st_module.warning(f"⚠️ May hindi valid na email format na nilaktawan: `{'; '.join(invalid_list)}`")
                st_module.success(f"✅ Na-save na ang Parish Gmail Directory ({len(saved_d)} valid email entry/entries)!")
                st_module.rerun()
    return cur_dir


def render_module4_summary_and_guide(
    st_module: Any,
    section_title: str,
    sources: List[Tuple[str, pd.DataFrame]],
    is_master: bool,
    allowed_parishes: List[str],
    normalize_match_fn: Callable[[str, str], bool],
    dev_mode: str,
    render_metric_card_fn: Callable[..., None],
    render_mobile_cards_fn: Callable[..., None],
    key_prefix: str = "m4_sum",
) -> None:
    """Renders the live Summary KPI Cards, Complete Summary Table (or Mobile Cards), CSV Export,
    and Step-by-Step Auto AI + Gmail Response Guide for Module 4 (Parish CRM & Inbox)."""
    parish_flt = "Lahat ng Parokya"
    if is_master:
        parish_flt = st_module.selectbox(
            "🏛️ Salain ang Summary ayon sa Parokya:",
            ["Lahat ng Parokya"] + OFFICIAL_TEN_PARISHES + ["Unassigned Parish"],
            key=f"{key_prefix}_parish_flt",
        )

    stats, df_sum = build_module4_summary_metrics_and_table(
        sources=sources,
        is_master=is_master,
        allowed_parishes=allowed_parishes,
        normalize_match_fn=normalize_match_fn,
        parish_filter=parish_flt,
    )

    st_module.markdown(f"#### 📊 Summary Overview — {section_title}")
    cards = [
        ("Total Records", stats["total"], f"Scope: {parish_flt if is_master else (allowed_parishes[0] if allowed_parishes else 'Assigned')}", "info"),
        ("Pending Review", stats["pending"], "Bagong pasok / walang tugon", "warning" if stats["pending"] > 0 else "success"),
        ("Assigned / Forwarded", stats["assigned"] + stats["for_approval"], f"For Approval: {stats['for_approval']}", "info"),
        ("Approved & Sent", stats["approved_sent"], "Naipadala na sa Gmail / SMS", "success"),
    ]
    if dev_mode == "Mobile Phone Preview":
        for lbl, val, sub_t, tone in cards:
            render_metric_card_fn(lbl, val, sub_t, tone)
    elif dev_mode == "Tablet Preview":
        for i in range(0, len(cards), 2):
            cols = st_module.columns(2)
            for j, (lbl, val, sub_t, tone) in enumerate(cards[i:i + 2]):
                with cols[j]:
                    render_metric_card_fn(lbl, val, sub_t, tone)
    else:
        cols = st_module.columns(4)
        for j, (lbl, val, sub_t, tone) in enumerate(cards):
            with cols[j]:
                render_metric_card_fn(lbl, val, sub_t, tone)

    with st_module.expander(f"📋 Kumpletong Summary Table ({len(df_sum)} Rekord — Lahat ng Mahahalagang Detalye)", expanded=(len(df_sum) > 0 and dev_mode != "Mobile Phone Preview")):
        if df_sum.empty:
            st_module.info("Wala pang rekord sa summary para sa napiling parokya. Lalabas dito agad ang lahat ng bagong submission mula sa Google Forms.")
        else:
            if dev_mode == "Mobile Phone Preview":
                render_mobile_cards_fn(df_sum.to_dict(orient="records"), primary_key="Pangalan", status_key="Status")
            else:
                st_module.dataframe(df_sum, use_container_width=True, hide_index=True)
            st_module.download_button(
                f"📥 Download {section_title} Summary (.csv)",
                data=df_sum.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"CTG_{re.sub(r'[^A-Za-z0-9]+', '_', section_title).strip('_')}_Summary.csv",
                mime="text/csv",
                use_container_width=True,
                key=f"{key_prefix}_dl_csv",
            )

    with st_module.expander("📧 Paano Mag-respond Gamit ang Auto AI Draft, Gmail & Parish Forwarding (Gabay)", expanded=False):
        st_module.markdown(
            """
1. **Awtomatikong AI Draft (`CTG Gabay AI`):** Kapag may bagong pumasok mula sa Google Form, awtomatikong gumagawa ang AI ng magalang at pastoral na draft reply (Tagalog, Ilokano, o English). Puwede ring pindutin ang **`🤖 Bumuo ng AI Draft`** o **`⚡ Auto-Draft Lahat ng Pending Ngayon`**.
2. **Pag-edit ng Parish Leaders:** Puwedeng buksan ng Parish Leader ang nakatalagang rekord ng kanilang parokya, i-edit ang **Email Subject** at **AI Draft**, pindutin ang **`💾 I-save Muna ang Draft`**, at kapag tapos na ay pindutin ang **`📥 Tapos Na — Ipasa kay Master Admin para sa Approval`**.
3. **Master Admin Parish Gmail Forwarding:** Sa ilalim ng **🅰️ Ipasa sa Partikular na Parokya**, pumili ng parokya o maglagay ng Gmail ng ibang parokya at pindutin ang **`📧 Ipasa sa Parokya + I-send sa Kanilang Gmail`** upang matanggap nila ang buong tanong/detalye at AI draft sa kanilang Gmail at sila ang gumawa ng sagot.
4. **Final Gmail Reply sa Nag-submit:** Pagka-review at pagka-edit ng Master Admin, pindutin ang **`🚀 Approve & Send sa Gmail`** upang direktang maipadala ang pinal na tugon sa Gmail ng nag-submit (at awtomatikong ma-markahan bilang `✅ Approved & Sent`).
            """
        )
