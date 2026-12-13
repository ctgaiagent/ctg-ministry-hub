# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
import logging as _st_logging
for _st_lg in (
    "streamlit",
    "streamlit.runtime",
    "streamlit.runtime.scriptrunner_utils",
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state",
    "streamlit.runtime.state.session_state_proxy",
):
    _st_logging.getLogger(_st_lg).setLevel(_st_logging.ERROR)

"""
ui_components.py — Reusable Enterprise UI/UX Components for CTG Ministries Database
=====================================================================================
Design System:
- Top Bar Solid Navy: #10213D (100% solid, non-transparent, zero blur)
- Primary:            #0B1730
- Secondary:          #142747
- Accent Gold:        #D4A640
- Soft Gold:          #F2D58A
- Royal Blue Accent:  #2563EB
- Background:         #0B101B
- Card Background:    #17243A
- Border:             #34445E
- Text:               #F8FAFC
- Muted Text:         #AAB7CA
- Success:            #10B981
- Warning:            #F59E0B
- Danger:             #EF4444
"""

from html import escape as _html_esc
from typing import Any, Callable, Dict, List, Optional, Tuple
try:
    import streamlit as st
    import streamlit.components.v1 as components
except ImportError:  # pragma: no cover — allows headless unit testing without Streamlit
    st = None  # type: ignore
    components = None  # type: ignore

DESIGN_TOKENS: Dict[str, str] = {
    "topbar_navy": "#10213D",
    "topbar_cell_bg": "#162B4D",
    "primary": "#0B1730",
    "secondary": "#142747",
    "accent_gold": "#D4A640",
    "soft_gold": "#F2D58A",
    "royal_blue": "#2563EB",
    "background": "#0B101B",
    "card_bg": "#17243A",
    "border": "#34445E",
    "text": "#F8FAFC",
    "muted_text": "#AAB7CA",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
}


# Centralized Parish Census Google Drive Configuration (Unconfigured / empty until new replacement IDs are provided)
CENSUS_DRIVE_FOLDER_ID: str = ""
CENSUS_MASTER_WORKBOOK_ID: str = ""
CENSUS_EXPORT_FOLDER_ID: str = ""

MOBILE_MODULE_NAMES: List[str] = [
    "Parish Operations & Reports",
    "Census & Member Directory",
    "Sacramental Certificates",
    "Admin Control & Queue",
    "Community & System",
]

DEVICE_PREVIEW_OPTIONS: List[str] = [
    "Desktop Preview",
    "Tablet Preview",
    "Mobile Phone Preview",
]

# Stable internal page IDs mapped to legacy app_mode strings for 100% backward compatibility
PAGE_ID_TO_APP_MODE: Dict[str, str] = {
    "home_overview": "🧭 Parish Leader Portal (Wizard & Summary)",
    "group_parish_operations": "GROUP_DASHBOARD::PARISH_OPERATIONS",
    "group_census_directory": "GROUP_DASHBOARD::CENSUS_DIRECTORY",
    "group_sacramental_certs": "GROUP_DASHBOARD::SACRAMENTAL_CERTS",
    "group_admin_control": "GROUP_DASHBOARD::ADMIN_CONTROL",
    "group_community_system": "GROUP_DASHBOARD::COMMUNITY_SYSTEM",
    "weekly_report": "📑 Weekly Report & Parish Monitoring",
    "outreach_visitation": "🏠 House Visitation, Missionary Work, Indoctrination & Remarks",
    "census_manager": "📊 Parish Census & Member Manager",
    "add_member": "➕ Magdagdag ng Miyembro & Litrato",
    "additional_census_tools": "⚙️ Additional Census Tools & Data Management",
    "notion_crm": "🤝 Church CRM: Visitors & Members",
    "baptismal_portal": "⛪ Baptismal Records & Certificates",
    "marriage_portal": "💍 Marriage Records & Certificates",
    "live_activity": "📈 Live Activity & Update Dashboard",
    "master_approval_queue": "🛡️ Master Admin Controller & Approval Queue",
    "parish_inbox": "📥 Parish Inbox & Action Hub",
    "announcement_broadcaster": "📢 Announcement Broadcaster",
    "prayer_wall": "🙏 Prayer Wall & Categorizer",
    "ministry_messenger": "🗣️ Ministry Messenger (Admin & Users Chat)",
    "ai_assistant": "💬 AI Chat Assistant",
    "app_settings": "🛠️ App Settings",
    "visitor_attendance": "🧑‍🤝‍🧑 Visitor Attendance",
    "inactive_attendance": "🟡 Inactive Attendance",
    "devotional_dashboard": "📖 Devotional Dashboard",
    "security_access": "🔐 Security Access",
    "data_management": "🗄️ Data Management",
    "event_calendar": "📅 Event Calendar & Birthdays",
}

APP_MODE_TO_PAGE_ID: Dict[str, str] = {v: k for k, v in PAGE_ID_TO_APP_MODE.items()}



_BARE_SESSION_STATE: Dict[str, Any] = {}


def _get_state_dict() -> Any:
    """Returns st.session_state when running inside an active Streamlit ScriptRunContext, or _BARE_SESSION_STATE in unit-test bare mode."""
    if st is None:
        return _BARE_SESSION_STATE
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        if get_script_run_ctx(suppress_warning=True) is None:
            return _BARE_SESSION_STATE
    except Exception:
        pass
    return st.session_state


def _esc(val: Any) -> str:
    return _html_esc(str(val or ""), quote=True)


def _detect_device_view_mode_from_headers(headers: Optional[Dict[str, Any]]) -> str:
    """Infer a sensible initial layout from request headers; CSS media queries remain authoritative."""
    if not headers:
        return "Desktop Preview"

    normalized = {str(key).lower(): str(value or "").strip().lower() for key, value in headers.items()}
    user_agent = normalized.get("user-agent", "")
    mobile_hint = normalized.get("sec-ch-ua-mobile", "")
    platform_hint = normalized.get("sec-ch-ua-platform", "").strip('" ')

    if mobile_hint == "?1":
        return "Mobile Phone Preview"
    if any(token in user_agent for token in ("ipad", "tablet", "kindle", "silk")):
        return "Tablet Preview"
    if "android" in user_agent:
        return "Mobile Phone Preview" if "mobile" in user_agent else "Tablet Preview"
    if any(token in user_agent for token in ("iphone", "ipod", "windows phone", "mobile")):
        return "Mobile Phone Preview"
    if platform_hint in {"android", "chrome os"}:
        return "Tablet Preview"
    return "Desktop Preview"


def get_active_device_view_mode() -> str:
    """Returns the current whole-app device view mode ('Desktop Preview', 'Tablet Preview', or 'Mobile Phone Preview')."""
    state = _get_state_dict()
    if "ctg_device_view_mode" not in state:
        detected_default = "Desktop Preview"
        if st is not None and state is not _BARE_SESSION_STATE:
            try:
                ctx = getattr(st, "context", None)
                hdrs = getattr(ctx, "headers", None) if ctx is not None else None
                if hdrs:
                    detected_default = _detect_device_view_mode_from_headers(dict(hdrs))
            except Exception:
                detected_default = "Desktop Preview"
        state["ctg_device_view_mode"] = detected_default
    mode = str(state.get("ctg_device_view_mode", "Desktop Preview") or "Desktop Preview")
    if mode not in DEVICE_PREVIEW_OPTIONS:
        mode = "Desktop Preview"
    return mode


def set_active_device_view_mode(mode: str) -> None:
    """
    Sets the whole-app device view mode in session_state and synchronizes all selector
    widget keys so Desktop, Tablet, and Mobile views never conflict or fight each other.
    """
    if mode in DEVICE_PREVIEW_OPTIONS:
        state = _get_state_dict()
        state["ctg_device_view_mode"] = mode
        state["ctg_device_view_selector_widget"] = mode
        state.pop("top_master_device_preview_sel", None)
        state.pop("mob_master_device_preview_sel", None)


def _on_device_view_widget_change() -> None:
    """Callback fired only when the user changes the device view selectbox."""
    state = _get_state_dict()
    picked = str(state.get("ctg_device_view_selector_widget", "Desktop Preview") or "Desktop Preview")
    if picked in DEVICE_PREVIEW_OPTIONS:
        state["ctg_device_view_mode"] = picked
        if picked == "Mobile Phone Preview":
            state["ctg_sidebar_expanded"] = False
        elif picked == "Desktop Preview":
            state["ctg_sidebar_expanded"] = True


def is_sidebar_expanded() -> bool:
    """Returns True when the application sidebar navigation panel is open."""
    state = _get_state_dict()
    if "ctg_sidebar_expanded" not in state:
        state["ctg_sidebar_expanded"] = True
    return bool(state.get("ctg_sidebar_expanded", True))


def toggle_sidebar_state() -> bool:
    """Toggles the application sidebar open/closed state in Streamlit session_state."""
    state = _get_state_dict()
    cur = is_sidebar_expanded()
    state["ctg_sidebar_expanded"] = not cur
    return not cur


def inject_enterprise_theme_css() -> None:
    """
    Applies unified enterprise Navy/Gold dark-mode styling across all panels, login screen,
    tables, forms, dropdowns/expanders, tabs, and charts.
    Enforces both automatic real-device responsiveness (@media (max-width: 1024px) & @media (max-width: 640px))
    AND whole-app simulated viewport mode when the user selects 'Tablet Preview' or 'Mobile Phone Preview'.
    """
    t = DESIGN_TOKENS
    sb_open = is_sidebar_expanded()
    dev_mode = get_active_device_view_mode()

    if sb_open:
        sidebar_state_css = f"""
        section[data-testid="stSidebar"] {{
            background-color: {t["primary"]} !important;
            border-right: 1px solid {t["border"]} !important;
            width: 20.0rem !important;
            min-width: 20.0rem !important;
            max-width: 20.0rem !important;
            margin-left: 0px !important;
            transform: none !important;
            opacity: 1 !important;
            visibility: visible !important;
            pointer-events: auto !important;
            transition: width 0.16s ease, min-width 0.16s ease, max-width 0.16s ease !important;
        }}
        section[data-testid="stSidebar"] > div {{
            background-color: {t["primary"]} !important;
            width: 20.0rem !important;
            min-width: 20.0rem !important;
            max-width: 20.0rem !important;
            overflow-x: hidden !important;
        }}
        """
    else:
        sidebar_state_css = """
        section[data-testid="stSidebar"] {
            margin-left: 0px !important;
            width: 0px !important;
            min-width: 0px !important;
            max-width: 0px !important;
            padding: 0px !important;
            overflow: hidden !important;
            border-right: none !important;
            opacity: 0 !important;
            visibility: hidden !important;
            pointer-events: none !important;
            transition: width 0.16s ease, min-width 0.16s ease, max-width 0.16s ease !important;
        }
        section[data-testid="stSidebar"] > div {
            width: 0px !important;
            min-width: 0px !important;
            max-width: 0px !important;
            padding: 0px !important;
            overflow: hidden !important;
        }
        """

    mobile_drawer_css = (
        f"""
        section[data-testid="stSidebar"] {{
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            height: 100vh !important;
            z-index: 999995 !important;
            width: 82vw !important;
            min-width: 260px !important;
            max-width: 310px !important;
            box-shadow: 10px 0 32px rgba(0, 0, 0, 0.88) !important;
            border-right: 1.5px solid {t["accent_gold"]} !important;
        }}
        section[data-testid="stSidebar"] > div {{
            width: 100% !important;
            min-width: 100% !important;
            max-width: 100% !important;
            height: 100vh !important;
            overflow-y: auto !important;
        }}
        """
        if sb_open
        else ""
    )

    # Whole-app simulated viewport CSS when user switches to 'Mobile Phone Preview' or 'Tablet Preview'
    simulated_viewport_css = ""
    if dev_mode == "Mobile Phone Preview":
        simulated_viewport_css = f"""
        /* Whole-App Mobile Phone Viewport Simulation (430px Centered Phone Frame) */
        section[data-testid="stSidebar"] {{
            display: none !important;
        }}
        section.main > div.block-container,
        div[data-testid="stAppViewBlockContainer"],
        div[data-testid="stMainBlockContainer"] {{
            max-width: 430px !important;
            width: 100% !important;
            margin-left: auto !important;
            margin-right: auto !important;
            margin-top: 8px !important;
            padding: 10px 10px 28px 10px !important;
            background-color: {t["background"]} !important;
            border: 2px solid {t["accent_gold"]} !important;
            border-radius: 22px !important;
            box-shadow: 0 14px 44px rgba(0, 0, 0, 0.85) !important;
        }}
        div[data-testid="stVerticalBlock"] > div:has(#ctg-sticky-top-header-marker),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) {{
            position: relative !important;
            top: 0 !important;
            z-index: 10 !important;
            margin-bottom: 10px !important;
            padding: 6px 8px !important;
        }}
        section.main [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            gap: 6px !important;
        }}
        section.main [data-testid="column"] {{
            min-width: 100% !important;
            flex: 1 1 100% !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] {{
            flex-wrap: nowrap !important;
            gap: 5px !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="column"] {{
            min-width: 22% !important;
            flex: 1 1 22% !important;
        }}
        .ctg-mobile-hide-artwork {{
            display: none !important;
        }}
        .ctg-ui-card, .ctg-metric-card, .full-text-card {{
            padding: 8px 10px !important;
            border-width: 1px !important;
            border-radius: 8px !important;
            min-height: auto !important;
        }}
        .ctg-metric-value {{
            font-size: 15px !important;
            line-height: 1.3 !important;
        }}
        .ctg-metric-label {{
            font-size: 11.5px !important;
        }}
        .ctg-metric-sub, .stCaption {{
            font-size: 12.5px !important;
        }}
        .stSelectbox label, .stTextInput label {{
            font-size: 13.5px !important;
        }}
        .stButton > button, .stDownloadButton > button {{
            min-height: 40px !important;
            font-size: 13.5px !important;
            border-radius: 8px !important;
            padding: 6px 10px !important;
        }}
        section.main h1 {{
            font-size: 20px !important;
            line-height: 1.35 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            padding-top: 2px !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h2 {{
            font-size: 1.02rem !important;
            line-height: 1.35 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            padding-top: 2px !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h3 {{
            font-size: 0.94rem !important;
            line-height: 1.38 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            padding-top: 2px !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h4, section.main h5 {{
            font-size: 0.87rem !important;
            line-height: 1.36 !important;
            margin-top: 0.30rem !important;
            margin-bottom: 0.40rem !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        .pmr-banner {{
            font-size: 0.98rem !important;
            padding: 8px 10px !important;
            line-height: 1.3 !important;
        }}
        .pmr-subbanner {{
            font-size: 0.80rem !important;
            padding: 8px 10px !important;
            line-height: 1.35 !important;
        }}
        .ph-time-badge {{
            font-size: 0.72rem !important;
            padding: 4px 8px !important;
        }}
        .ctg-section-banner {{
            font-size: 0.90rem !important;
            padding: 8px 11px !important;
            line-height: 1.35 !important;
        }}
        .ctg-module-header {{
            padding: 10px 12px !important;
            gap: 8px !important;
        }}
        [data-baseweb="tab-list"] {{
            overflow-x: auto !important;
            flex-wrap: nowrap !important;
            -webkit-overflow-scrolling: touch !important;
            padding: 5px 6px !important;
        }}
        button[data-baseweb="tab"] {{
            white-space: nowrap !important;
            padding: 6px 10px !important;
            font-size: 0.78rem !important;
            flex-shrink: 0 !important;
        }}
        """
    elif dev_mode == "Tablet Preview":
        simulated_viewport_css = f"""
        /* Whole-App Tablet Viewport Simulation (820px Centered Tablet Frame) */
        section[data-testid="stSidebar"] {{
            display: none !important;
        }}
        section.main > div.block-container,
        div[data-testid="stAppViewBlockContainer"],
        div[data-testid="stMainBlockContainer"] {{
            max-width: 820px !important;
            width: 100% !important;
            margin-left: auto !important;
            margin-right: auto !important;
            margin-top: 8px !important;
            padding: 12px 14px 28px 14px !important;
            background-color: {t["background"]} !important;
            border: 2px solid {t["accent_gold"]} !important;
            border-radius: 18px !important;
            box-shadow: 0 14px 44px rgba(0, 0, 0, 0.80) !important;
        }}
        div[data-testid="stVerticalBlock"] > div:has(#ctg-sticky-top-header-marker),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) {{
            position: relative !important;
            top: 0 !important;
            z-index: 10 !important;
            margin-bottom: 10px !important;
            padding: 7px 10px !important;
        }}
        section.main [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            gap: 8px !important;
        }}
        section.main [data-testid="column"] {{
            min-width: 47% !important;
            flex: 1 1 47% !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] {{
            flex-wrap: nowrap !important;
            gap: 6px !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="column"] {{
            min-width: 22% !important;
            flex: 1 1 22% !important;
        }}
        section.main h1 {{
            font-size: 1.24rem !important;
            line-height: 1.35 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h2 {{
            font-size: 1.12rem !important;
            line-height: 1.35 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h3 {{
            font-size: 1.02rem !important;
            line-height: 1.36 !important;
            margin-top: 0.35rem !important;
            margin-bottom: 0.45rem !important;
            word-break: break-word !important;
            overflow-wrap: anywhere !important;
        }}
        section.main h4, section.main h5 {{
            font-size: 0.94rem !important;
            line-height: 1.36 !important;
            word-break: break-word !important;
        }}
        .pmr-banner {{
            font-size: 1.08rem !important;
            padding: 10px 12px !important;
            line-height: 1.3 !important;
        }}
        .pmr-subbanner {{
            font-size: 0.88rem !important;
            padding: 8px 10px !important;
            line-height: 1.35 !important;
        }}
        [data-baseweb="tab-list"] {{
            overflow-x: auto !important;
            flex-wrap: nowrap !important;
            -webkit-overflow-scrolling: touch !important;
        }}
        button[data-baseweb="tab"] {{
            white-space: nowrap !important;
            padding: 7px 11px !important;
            font-size: 0.80rem !important;
            flex-shrink: 0 !important;
        }}
        """

    st.markdown(
        f"""
        <style>
        div[data-testid="stElementToolbar"] {{
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
        }}
        div[data-testid="stElementToolbar"] button,
        div[data-testid="stElementToolbarButton"] button {{
            min-height: 24px !important;
            height: 24px !important;
            width: 24px !important;
            padding: 2px !important;
        }}
        /* 1. Completely remove native Streamlit header bar and all duplicate/floating sidebar toggles */
        header[data-testid="stHeader"],
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        div[data-testid="collapsedControl"],
        div[data-testid="stSidebarCollapsedControl"],
        button[data-testid="stSidebarCollapseButton"],
        button[data-testid="stExpandSidebarButton"],
        section[data-testid="stSidebar"] button[kind="header"],
        section[data-testid="stSidebar"] button[kind="headerNoPadding"],
        header button[kind="header"],
        header button[kind="headerNoPadding"] {{
            display: none !important;
            visibility: hidden !important;
            opacity: 0 !important;
            width: 0px !important;
            height: 0px !important;
            padding: 0px !important;
            margin: 0px !important;
            border: none !important;
            pointer-events: none !important;
            overflow: hidden !important;
        }}

        /* 2. Main application canvas layout (prevent horizontal page overflow on all devices) */

        /* SMOOTH INSTANT PAGE TRANSITIONS: Keep content crisp and visible during page switches (zero blank flash) */
        section.main [data-stale="true"],
        [data-testid="stMain"] [data-stale="true"],
        [data-testid="stAppViewBlockContainer"] [data-stale="true"],
        .main [data-stale="true"] {{
            opacity: 1 !important;
            visibility: visible !important;
            transition: none !important;
        }}
        [data-testid="stSkeleton"],
        .stSkeleton {{
            display: none !important;
        }}
        /* CENTERED 12-SPOKE RADIAL LOADING SPINNER OVERLAY (Shown cleanly in the exact center during Refresh / Reruns) */
        @keyframes ctgRadialSpin {{
            from {{ transform: translate(-50%, -50%) rotate(0deg); }}
            to {{ transform: translate(-50%, -50%) rotate(360deg); }}
        }}
        @keyframes ctgInlineRadialSpin {{
            from {{ transform: rotate(0deg); }}
            to {{ transform: rotate(360deg); }}
        }}
        [data-testid="stStatusWidget"] {{
            position: fixed !important;
            inset: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            top: 0 !important;
            left: 0 !important;
            right: 0 !important;
            bottom: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            background: rgba(11, 16, 27, 0.36) !important;
            z-index: 999999 !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            pointer-events: none !important;
            border: none !important;
            border-radius: 0 !important;
            box-shadow: none !important;
            visibility: visible !important;
            opacity: 1 !important;
        }}
        [data-testid="stStatusWidget"] > * {{
            opacity: 0 !important;
            width: 0 !important;
            height: 0 !important;
            overflow: hidden !important;
            position: absolute !important;
            pointer-events: none !important;
        }}
        [data-testid="stStatusWidget"]::before {{
            content: "" !important;
            position: fixed !important;
            top: 50% !important;
            left: 50% !important;
            transform: translate(-50%, -50%) !important;
            width: 96px !important;
            height: 96px !important;
            background: rgba(16, 33, 61, 0.92) !important;
            border: 1.5px solid rgba(212, 166, 64, 0.65) !important;
            border-radius: 20px !important;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.50) !important;
            z-index: 999999 !important;
        }}
        [data-testid="stStatusWidget"]::after {{
            content: "" !important;
            position: fixed !important;
            top: 50% !important;
            left: 50% !important;
            width: 58px !important;
            height: 58px !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Cg fill='%23CBD5E1'%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='1.00' transform='rotate(0 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.91' transform='rotate(30 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.83' transform='rotate(60 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.75' transform='rotate(90 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.66' transform='rotate(120 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.58' transform='rotate(150 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.50' transform='rotate(180 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.41' transform='rotate(210 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.33' transform='rotate(240 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.25' transform='rotate(270 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.16' transform='rotate(300 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.08' transform='rotate(330 50 50)'/%3E%3C/g%3E%3C/svg%3E") !important;
            background-size: contain !important;
            background-repeat: no-repeat !important;
            background-position: center !important;
            animation: ctgRadialSpin 0.95s steps(12, end) infinite !important;
            z-index: 1000000 !important;
        }}
        /* Centered Radial Spinner styling for explicit st.spinner(...) blocks */
        div[data-testid="stSpinner"] {{
            display: flex !important;
            justify-content: center !important;
            align-items: center !important;
            padding: 14px 18px !important;
            margin: 10px auto !important;
            background: rgba(16, 33, 61, 0.90) !important;
            border: 1px solid rgba(212, 166, 64, 0.55) !important;
            border-radius: 14px !important;
            max-width: 440px !important;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
        }}
        div[data-testid="stSpinner"] > div > i,
        div[data-testid="stSpinner"] svg {{
            width: 30px !important;
            height: 30px !important;
            border: none !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Cg fill='%23CBD5E1'%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='1.00' transform='rotate(0 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.91' transform='rotate(30 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.83' transform='rotate(60 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.75' transform='rotate(90 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.66' transform='rotate(120 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.58' transform='rotate(150 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.50' transform='rotate(180 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.41' transform='rotate(210 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.33' transform='rotate(240 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.25' transform='rotate(270 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.16' transform='rotate(300 50 50)'/%3E%3Crect x='46' y='6' width='8' height='24' rx='4' opacity='0.08' transform='rotate(330 50 50)'/%3E%3C/g%3E%3C/svg%3E") !important;
            background-size: contain !important;
            background-repeat: no-repeat !important;
            background-position: center !important;
            animation: ctgInlineRadialSpin 0.95s steps(12, end) infinite !important;
        }}

        html, body, .stApp {{
            background-color: {t["background"]} !important;
            color: {t["text"]} !important;
            overflow-x: hidden !important;
            max-width: 100vw !important;
        }}
        section.main,
        [data-testid="stMain"] {{
            flex: 1 1 0% !important;
            width: 100% !important;
            max-width: 100% !important;
            margin-left: 0px !important;
            overflow-x: clip !important;
        }}
        section.main > div.block-container,
        div[data-testid="stAppViewBlockContainer"],
        div[data-testid="stMainBlockContainer"],
        .block-container {{
            padding-top: 0.45rem !important;
            padding-bottom: 2.2rem !important;
            padding-left: 1.0rem !important;
            padding-right: 1.0rem !important;
            max-width: 100% !important;
        }}

        /* 3. Standardized Dropdown / Expander Design Standard Across Entire Application */
        [data-testid="stExpander"],
        [data-testid="stExpander"] details {{
            background-color: {t["secondary"]} !important;
            border: 1px solid {t["border"]} !important;
            border-radius: 9px !important;
            margin-bottom: 8px !important;
            overflow: hidden !important;
        }}
        [data-testid="stExpander"] summary {{
            background-color: {t["topbar_navy"]} !important;
            color: {t["text"]} !important;
            font-weight: 700 !important;
            font-size: 0.85rem !important;
            padding: 9px 13px !important;
            min-height: 42px !important;
            display: flex !important;
            align-items: center !important;
            border-radius: 8px !important;
        }}
        [data-testid="stExpander"] summary:hover {{
            border-color: {t["accent_gold"]} !important;
            color: {t["soft_gold"]} !important;
        }}
        [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{
            background-color: {t["secondary"]} !important;
            padding: 10px 12px !important;
            border-top: 1px solid {t["border"]} !important;
            overflow: visible !important;
        }}

        /* 4. Sidebar state & compact enterprise formatting */
        {sidebar_state_css}
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
        section[data-testid="stSidebar"] .block-container {{
            padding-top: 0.55rem !important;
            padding-left: 0.68rem !important;
            padding-right: 0.68rem !important;
            padding-bottom: 1.15rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stExpander"] {{
            margin-bottom: 5px !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stExpander"] summary {{
            font-size: 0.79rem !important;
            padding: 7px 10px !important;
            min-height: 38px !important;
        }}
        section[data-testid="stSidebar"] .stButton > button {{
            font-size: 0.79rem !important;
            padding: 0.34rem 0.65rem !important;
            min-height: 36px !important;
            border-radius: 7px !important;
            text-align: left !important;
            justify-content: flex-start !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"],
        section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"],
        section[data-testid="stSidebar"] .stButton > button[data-testid="baseButton-primary"] {{
            background-color: #1D4ED8 !important;
            color: #FFFFFF !important;
            border: 1px solid #3B82F6 !important;
            border-left: 3px solid #93C5FD !important;
            font-weight: 700 !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p,
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] span,
        section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] p,
        section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] span {{
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }}

        /* 5. Solid, Opaque Global Top Navigation Bar (#10213D with Gold Border #D4A640 — Sticky on Scroll) */
        div[data-testid="stVerticalBlock"] > div:has(#ctg-sticky-top-header-marker),
        div[data-testid="stLayoutWrapper"]:has(#ctg-sticky-top-header-marker),
        div[data-testid="stElementContainer"]:has(#ctg-sticky-top-header-marker) {{
            position: sticky !important;
            top: 0px !important;
            z-index: 999990 !important;
            background-color: {t["topbar_navy"]} !important;
            overflow: visible !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) {{
            position: sticky !important;
            top: 0px !important;
            z-index: 999990 !important;
            background-color: {t["topbar_navy"]} !important;
            background-image: none !important;
            border: 1px solid #2A3F5F !important;
            border-radius: 10px !important;
            padding: 7px 10px !important;
            margin-bottom: 10px !important;
            box-shadow: 0 6px 18px #050A14 !important;
            backdrop-filter: none !important;
            -webkit-backdrop-filter: none !important;
            opacity: 1 !important;
            overflow: visible !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] {{
            align-items: center !important;
            gap: 0.40rem !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) .stButton > button,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stPopover"] > div > button {{
            background-color: {t["topbar_cell_bg"]} !important;
            color: {t["text"]} !important;
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 0.79rem !important;
            min-height: 38px !important;
            padding: 4px 8px !important;
            box-shadow: none !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) .stButton > button:hover,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stPopover"] > div > button:hover {{
            background-color: #1E334D !important;
            border-color: #60A5FA !important;
            color: #FFFFFF !important;
        }}

        /* 6. Enterprise Cards, Metrics, Module Headers & Responsive Tables */
        .ctg-ui-card {{
            background-color: {t["card_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 10px;
            padding: 13px 15px;
        }}
        .ctg-ui-card:hover {{
            border-color: {t["accent_gold"]};
        }}
        .ctg-metric-card {{
            background-color: {t["secondary"]};
            border: 1px solid {t["border"]};
            border-top: 3px solid {t["accent_gold"]};
            border-radius: 10px;
            padding: 11px 13px;
            min-height: 86px;
        }}
        .ctg-metric-label {{
            font-size: 0.71rem;
            color: {t["muted_text"]};
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        .ctg-metric-value {{
            font-size: 1.28rem;
            color: {t["text"]};
            font-weight: 800;
            margin-top: 3px;
            line-height: 1.15;
        }}
        .ctg-metric-sub {{
            font-size: 0.70rem;
            color: {t["soft_gold"]};
            margin-top: 3px;
        }}
        .ctg-sb-section-label {{
            font-size: 0.68rem;
            font-weight: 800;
            color: {t["soft_gold"]};
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin: 8px 0 5px 2px;
        }}
        .ctg-breadcrumbs {{
            font-size: 0.76rem;
            color: {t["muted_text"]};
            padding: 2px 2px 8px 2px;
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
        }}
        .ctg-breadcrumbs strong {{
            color: {t["soft_gold"]};
        }}
        .ctg-module-header {{
            background-color: {t["topbar_navy"]};
            border: 1px solid {t["border"]};
            border-left: 4px solid {t["accent_gold"]};
            border-radius: 10px;
            padding: 12px 16px;
            margin-bottom: 12px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
        }}
        [data-testid="stDataFrame"] {{
            overflow: visible !important;
            max-width: 100% !important;
        }}
        .record-table-wrap {{
            overflow-x: auto !important;
            max-width: 100% !important;
            -webkit-overflow-scrolling: touch !important;
        }}

        /* 6b. PRO ENTERPRISE TYPOGRAPHY, HIGH-CONTRAST CONTRAST FIXES, ALIGNED LABELS, NORMAL BOXES & RESPONSIVE TABS */
        html, body, [class*="css"] {{
            font-size: 14px !important;
            line-height: 1.45 !important;
        }}
        .block-container {{
            max-width: 1400px !important;
        }}
        section.main h1 {{
            font-size: 1.45rem !important;
            font-weight: 700 !important;
            line-height: 1.30 !important;
            letter-spacing: -0.01em !important;
            margin: 0.25rem 0 0.50rem 0 !important;
            color: {t["text"]} !important;
            word-wrap: break-word !important;
            overflow-wrap: break-word !important;
        }}
        section.main h2 {{
            font-size: 1.20rem !important;
            font-weight: 600 !important;
            line-height: 1.32 !important;
            margin: 0.35rem 0 0.45rem 0 !important;
            color: {t["text"]} !important;
            word-wrap: break-word !important;
            overflow-wrap: break-word !important;
        }}
        section.main h3 {{
            font-size: 1.05rem !important;
            font-weight: 600 !important;
            line-height: 1.35 !important;
            margin: 0.30rem 0 0.40rem 0 !important;
            color: {t["text"]} !important;
            word-wrap: break-word !important;
            overflow-wrap: break-word !important;
        }}
        section.main h4 {{
            font-size: 0.95rem !important;
            font-weight: 700 !important;
            line-height: 1.35 !important;
            margin: 0.35rem 0 0.35rem 0 !important;
            color: {t["soft_gold"]} !important;
            word-wrap: break-word !important;
            overflow-wrap: break-word !important;
        }}
        section.main h5, section.main h6 {{
            font-size: 0.88rem !important;
            font-weight: 700 !important;
            line-height: 1.35 !important;
            margin: 0.28rem 0 0.30rem 0 !important;
        }}
        section.main p, section.main li {{
            font-size: 14px !important;
            line-height: 1.48 !important;
        }}
        section.main .stCaption, section.main [data-testid="stCaptionContainer"] p {{
            font-size: 12.5px !important;
            line-height: 1.40 !important;
            color: {t["muted_text"]} !important;
        }}
        /* Limit oversized icons/emojis inside buttons */
        .stButton img {{
            max-height: 20px !important;
            width: auto !important;
        }}
        /* Clean, Uniform Form Cards, Normal Input Boxes & Aligned Label Heights (fixes 2-line labels like CANDLE HOLDER:) */
        [data-testid="stForm"] {{
            background-color: #131F30 !important;
            border: 1px solid {t["border"]} !important;
            border-radius: 10px !important;
            padding: 16px 18px !important;
            margin-bottom: 12px !important;
            box-shadow: 0 3px 12px rgba(0, 0, 0, 0.22) !important;
        }}
        div[data-testid="stTextInput"] label,
        div[data-testid="stSelectbox"] label,
        div[data-testid="stNumberInput"] label,
        div[data-testid="stDateInput"] label {{
            font-size: 12.5px !important;
            font-weight: 600 !important;
            color: #CBD5E1 !important;
            min-height: 2.3rem !important;
            display: flex !important;
            align-items: flex-end !important;
            margin-bottom: 3px !important;
            line-height: 1.25 !important;
        }}
        div[data-testid="stTextArea"] label,
        div[data-testid="stMultiSelect"] label,
        div[data-testid="stFileUploader"] label,
        div[data-testid="stRadio"] label {{
            font-size: 12.5px !important;
            font-weight: 600 !important;
            color: #CBD5E1 !important;
            margin-bottom: 3px !important;
            line-height: 1.30 !important;
        }}
        div[data-baseweb="input"] input,
        .stTextInput input, .stNumberInput input, .stDateInput input {{
            font-size: 14px !important;
            min-height: 38px !important;
            height: 38px !important;
            padding: 6px 11px !important;
            border-radius: 6px !important;
            background-color: #0F1A2B !important;
            color: #F1F5F9 !important;
            -webkit-text-fill-color: #F1F5F9 !important;
        }}
        .stTextArea textarea, [data-baseweb="textarea"] textarea {{
            font-size: 14px !important;
            min-height: 75px !important;
            line-height: 1.45 !important;
            padding: 8px 11px !important;
            border-radius: 6px !important;
            background-color: #0F1A2B !important;
            color: #F1F5F9 !important;
            -webkit-text-fill-color: #F1F5F9 !important;
        }}
        div[data-baseweb="select"] > div {{
            min-height: 38px !important;
            font-size: 14px !important;
            border-radius: 6px !important;
            background-color: #0F1A2B !important;
            color: #F1F5F9 !important;
        }}
        [data-baseweb="base-input"], [data-baseweb="select"] > div {{
            border-radius: 6px !important;
            border-color: {t["border"]} !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
        }}
        [data-baseweb="base-input"]:focus-within, [data-baseweb="select"] > div:focus-within {{
            border-color: #3B82F6 !important;
            box-shadow: 0 0 0 1px #3B82F6 !important;
        }}
        /* Eye-Friendly Royal Navy & Slate Buttons, Popovers & Download Buttons (Zero Harsh Yellow Glare) */
        section.main div.stButton > button,
        [data-testid="stMain"] div.stButton > button,
        section.main div[data-testid="stPopover"] > button,
        section.main div[data-testid="stPopover"] > div > button,
        [data-testid="stMain"] div[data-testid="stPopover"] button,
        section.main div[data-testid="stDownloadButton"] > button,
        [data-testid="stMain"] div[data-testid="stDownloadButton"] > button,
        [data-testid="stFormSubmitButton"] > button {{
            background-color: #16253A !important;
            color: #F8FAFC !important;
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
            font-size: 13.5px !important;
            font-weight: 600 !important;
            padding: 0.45rem 0.95rem !important;
            min-height: 40px !important;
            line-height: 1.25 !important;
            transition: all 0.16s ease-in-out !important;
        }}
        section.main div.stButton > button p,
        section.main div.stButton > button span,
        [data-testid="stMain"] div.stButton > button p,
        [data-testid="stMain"] div.stButton > button span,
        section.main div[data-testid="stPopover"] button p,
        [data-testid="stMain"] div[data-testid="stPopover"] button p,
        section.main div[data-testid="stDownloadButton"] > button p,
        [data-testid="stMain"] div[data-testid="stDownloadButton"] > button p,
        [data-testid="stFormSubmitButton"] > button p {{
            color: #F8FAFC !important;
        }}
        section.main div.stButton > button[kind="primary"],
        [data-testid="stMain"] div.stButton > button[kind="primary"],
        section.main div[data-testid="stDownloadButton"] > button[kind="primary"],
        [data-testid="stMain"] div[data-testid="stDownloadButton"] > button[kind="primary"],
        [data-testid="stFormSubmitButton"] > button[kind="primary"],
        button[data-testid="stBaseButton-primary"],
        button[data-testid="baseButton-primary"],
        div[data-testid="stDownloadButton"] button[data-testid="stBaseButton-primary"],
        div[data-testid="stDownloadButton"] button[data-testid="baseButton-primary"] {{
            background-color: #1D4ED8 !important;
            border: 1px solid #3B82F6 !important;
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }}
        section.main div.stButton > button:hover,
        [data-testid="stMain"] div.stButton > button:hover,
        section.main div[data-testid="stPopover"] button:hover,
        [data-testid="stMain"] div[data-testid="stPopover"] button:hover,
        section.main div[data-testid="stDownloadButton"] > button:hover,
        [data-testid="stMain"] div[data-testid="stDownloadButton"] > button:hover,
        [data-testid="stFormSubmitButton"] > button:hover {{
            background-color: #1E3554 !important;
            border-color: #60A5FA !important;
            color: #FFFFFF !important;
        }}
        section.main div.stButton > button[kind="primary"]:hover,
        [data-testid="stMain"] div.stButton > button[kind="primary"]:hover,
        section.main div[data-testid="stDownloadButton"] > button[kind="primary"]:hover,
        [data-testid="stMain"] div[data-testid="stDownloadButton"] > button[kind="primary"]:hover,
        [data-testid="stFormSubmitButton"] > button[kind="primary"]:hover,
        button[data-testid="stBaseButton-primary"]:hover,
        button[data-testid="baseButton-primary"]:hover {{
            background-color: #2563EB !important;
            border-color: #93C5FD !important;
            color: #FFFFFF !important;
        }}
        /* High-Contrast Alert Boxes (st.info / st.warning / st.success / st.error — fixes unreadable white-on-white alerts) */
        div[data-testid="stAlert"] {{
            background-color: #132238 !important;
            border: 1px solid #3B82F6 !important;
            border-left: 4px solid #3B82F6 !important;
            border-radius: 8px !important;
            padding: 0.75rem 1rem !important;
            margin-bottom: 10px !important;
        }}
        div[data-testid="stAlert"] p,
        div[data-testid="stAlert"] div,
        div[data-testid="stAlert"] span,
        div[data-testid="stAlert"] li {{
            color: #F1F5F9 !important;
            font-size: 13.5px !important;
            line-height: 1.50 !important;
        }}
        [data-testid="stMetric"] {{
            background-color: #131F30 !important;
            border: 1px solid {t["border"]} !important;
            border-top: 3px solid #3B82F6 !important;
            border-radius: 10px !important;
            padding: 11px 14px !important;
            min-height: 80px !important;
        }}
        [data-testid="stMetricLabel"] p {{
            font-size: 11.5px !important;
            text-transform: uppercase !important;
            letter-spacing: 0.04em !important;
            color: {t["muted_text"]} !important;
        }}
        [data-testid="stMetricValue"] div {{
            font-size: 1.30rem !important;
            font-weight: 800 !important;
            color: {t["text"]} !important;
            line-height: 1.20 !important;
        }}
        [data-testid="stFileUploaderDropzone"] {{
            padding: 10px 14px !important;
            border-radius: 8px !important;
            border: 1px dashed {t["border"]} !important;
            background-color: #0F1A2B !important;
        }}
        /* Easy-to-Access Horizontally Scrollable Tabs */
        div[data-baseweb="tab-list"] {{
            display: flex !important;
            overflow-x: auto !important;
            white-space: nowrap !important;
            flex-wrap: nowrap !important;
            gap: 6px !important;
            padding: 5px 7px !important;
            border-radius: 8px !important;
            scrollbar-width: thin !important;
            -webkit-overflow-scrolling: touch !important;
        }}
        button[data-baseweb="tab"] {{
            font-size: 13.5px !important;
            font-weight: 600 !important;
            padding: 8px 14px !important;
            border-radius: 6px 6px 0 0 !important;
            background-color: #131F30 !important;
            color: #CBD5E1 !important;
            white-space: nowrap !important;
            flex-shrink: 0 !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            background-color: #1E3554 !important;
            color: #93C5FD !important;
            border-bottom: 2px solid #3B82F6 !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] p,
        button[data-baseweb="tab"][aria-selected="true"] span {{
            color: #93C5FD !important;
        }}
        hr {{
            margin: 0.75rem 0 !important;
            border-color: {t["border"]} !important;
            opacity: 0.55 !important;
        }}
        /* Responsive Tablet & Landscape Phone (<= 900px): Max 2 columns so 4-col forms never get cramped */
        @media (max-width: 900px) {{
            section.main div[data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.6rem !important;
            }}
            section.main div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
                min-width: 47% !important;
                flex: 1 1 47% !important;
            }}
        }}
        /* Portrait Mobile Phone (<= 600px): Full-width input boxes for easy typing */
        @media (max-width: 600px) {{
            section.main div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
                min-width: 100% !important;
                flex: 1 1 100% !important;
            }}
            section.main > div.block-container,
            .block-container {{
                padding-left: 0.65rem !important;
                padding-right: 0.65rem !important;
            }}
        }}

        /* 7. Whole-App Simulated Device View CSS (when Tablet Preview or Mobile Phone Preview is selected) */
        {simulated_viewport_css}

        /* 7b. Exact Mobile Typography & Compact Card Rules (Mobile <= 767px and Tablet 768px–1023px) */
        @media (max-width: 767px) {{
            section[data-testid="stSidebar"] {{
                display: none !important;
            }}
            .ctg-mobile-hide-artwork {{
                display: none !important;
            }}
            section.main h1 {{
                font-size: 20px !important;
                line-height: 1.32 !important;
                text-transform: none !important;
                word-break: break-word !important;
                overflow-wrap: anywhere !important;
            }}
            section.main h2, section.main h3, .ctg-section-banner {{
                font-size: 16px !important;
                line-height: 1.35 !important;
                text-transform: none !important;
                word-break: break-word !important;
                overflow-wrap: anywhere !important;
            }}
            section.main h4, section.main h5, .ctg-metric-value {{
                font-size: 15px !important;
                line-height: 1.34 !important;
                word-break: break-word !important;
            }}
            section.main p, section.main li, .full-text-card {{
                font-size: 14px !important;
                line-height: 1.42 !important;
            }}
            .stCaption, .ctg-metric-sub, small {{
                font-size: 12.5px !important;
                line-height: 1.35 !important;
            }}
            .stSelectbox label, .stTextInput label, .stNumberInput label {{
                font-size: 13.5px !important;
                line-height: 1.32 !important;
            }}
            .ctg-metric-label {{
                font-size: 11.5px !important;
                line-height: 1.28 !important;
            }}
            .ctg-ui-card, .ctg-metric-card, .full-text-card {{
                padding: 8px 10px !important;
                border-width: 1px !important;
                border-radius: 8px !important;
                min-height: auto !important;
            }}
            .stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {{
                min-height: 44px !important;
                width: 100% !important;
                font-size: 14.5px !important;
                line-height: 1.3 !important;
                white-space: normal !important;
                word-break: break-word !important;
                border-radius: 8px !important;
                padding: 8px 12px !important;
            }}
            /* PHONE-ONLY FORM & TEXT BOX FIT (Desktop >= 768px untouched) */
            section.main > div.block-container,
            div[data-testid="stAppViewBlockContainer"],
            div[data-testid="stMainBlockContainer"],
            .block-container {{
                padding-left: 0.65rem !important;
                padding-right: 0.65rem !important;
                max-width: 100vw !important;
                overflow-x: hidden !important;
            }}
            [data-testid="stForm"] {{
                padding: 0.85rem 0.7rem !important;
                border-radius: 10px !important;
                width: 100% !important;
                box-sizing: border-box !important;
            }}
            section.main [data-testid="stHorizontalBlock"],
            [data-testid="stForm"] [data-testid="stHorizontalBlock"] {{
                flex-direction: column !important;
                flex-wrap: wrap !important;
                gap: 0.55rem !important;
                width: 100% !important;
            }}
            /* MOBILE PHONE HEADER COMPACT SIZING (All module headers & topbar) */
            .ctg-module-header {{
                padding: 8px 10px !important;
                gap: 6px !important;
                flex-direction: column !important;
                align-items: flex-start !important;
                border-radius: 8px !important;
                margin-bottom: 8px !important;
            }}
            .ctg-module-header > div:first-child {{
                min-width: 0 !important;
                width: 100% !important;
            }}
            .ctg-module-header > div:first-child > div > div:first-child {{
                font-size: 15.5px !important;
                line-height: 1.28 !important;
                word-break: break-word !important;
            }}
            .ctg-module-header > div:first-child > div > div:nth-child(2) {{
                font-size: 12px !important;
                line-height: 1.32 !important;
            }}
            .ctg-module-header img {{
                width: 34px !important;
                height: 34px !important;
                min-width: 34px !important;
            }}
            /* MOBILE PHONE ALL TEXT BOXES, SELECTS, TEXTAREAS & INPUTS FULL FIT */
            .stTextInput, .stTextArea, .stSelectbox, .stMultiSelect, .stDateInput, .stNumberInput {{
                width: 100% !important;
                max-width: 100% !important;
                box-sizing: border-box !important;
            }}
            .stTextInput input, .stTextArea textarea, .stNumberInput input, .stDateInput input,
            [data-baseweb="input"] input, [data-baseweb="textarea"] textarea,
            [data-baseweb="select"] > div {{
                font-size: 15px !important;
                min-height: 40px !important;
                width: 100% !important;
                max-width: 100% !important;
                box-sizing: border-box !important;
            }}
            section.main [data-testid="column"],
            [data-testid="stForm"] [data-testid="column"] {{
                width: 100% !important;
                min-width: 100% !important;
                max-width: 100% !important;
                flex: 1 1 100% !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] {{
                flex-direction: row !important;
                flex-wrap: wrap !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="column"] {{
                min-width: 30% !important;
                width: auto !important;
                flex: 1 1 30% !important;
            }}
            [data-testid="stWidgetLabel"] p,
            .stTextInput label, .stTextArea label, .stSelectbox label, .stNumberInput label, .stDateInput label {{
                font-size: 14px !important;
                font-weight: 600 !important;
                line-height: 1.35 !important;
                white-space: normal !important;
                word-break: break-word !important;
                margin-bottom: 4px !important;
            }}
            .stTextInput input,
            .stNumberInput input,
            .stDateInput input,
            .stTextArea textarea,
            [data-baseweb="input"] input,
            [data-baseweb="textarea"] textarea {{
                font-size: 16px !important;
                line-height: 1.4 !important;
                min-height: 44px !important;
                padding: 9px 12px !important;
                width: 100% !important;
                max-width: 100% !important;
                box-sizing: border-box !important;
            }}
            .stTextArea textarea,
            [data-baseweb="textarea"] textarea {{
                min-height: 88px !important;
            }}
            [data-baseweb="select"] > div {{
                min-height: 44px !important;
                font-size: 16px !important;
                width: 100% !important;
                box-sizing: border-box !important;
            }}
            [data-baseweb="tab-list"] {{
                overflow-x: auto !important;
                flex-wrap: nowrap !important;
                -webkit-overflow-scrolling: touch !important;
                gap: 4px !important;
            }}
            [data-baseweb="tab"] {{
                flex-shrink: 0 !important;
                font-size: 13.5px !important;
                padding: 8px 12px !important;
            }}
        }}
        @media (min-width: 768px) and (max-width: 1023px) {{
            section.main [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 8px !important;
            }}
            section.main [data-testid="column"] {{
                min-width: 47% !important;
                flex: 1 1 47% !important;
            }}
            .ctg-ui-card, .ctg-metric-card {{
                padding: 10px 12px !important;
                border-radius: 8px !important;
            }}
        }}

        /* 8. TABLET RESPONSIVE STRATEGY (Real Tablet Screen 641px – 1024px) */
        @media (max-width: 1024px) {{
            section.main > div.block-container,
            div[data-testid="stAppViewBlockContainer"],
            div[data-testid="stMainBlockContainer"],
            .block-container {{
                padding-left: 0.70rem !important;
                padding-right: 0.70rem !important;
                padding-top: 0.40rem !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) {{
                padding: 6px 8px !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 6px !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="column"] {{
                min-width: 31% !important;
                flex: 1 1 31% !important;
            }}
            section.main [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.55rem !important;
            }}
            section.main [data-testid="column"] {{
                min-width: 47% !important;
                flex: 1 1 47% !important;
            }}
            .ctg-metric-value {{
                font-size: 1.25rem !important;
            }}
            .stButton > button, [data-baseweb="select"] > div {{
                min-height: 42px !important;
            }}
        }}

        /* 9. MOBILE PHONE RESPONSIVE STRATEGY (Real Mobile Screen <= 640px) */
        @media (max-width: 640px) {{
            {mobile_drawer_css}
            section.main > div.block-container,
            div[data-testid="stAppViewBlockContainer"],
            div[data-testid="stMainBlockContainer"],
            .block-container {{
                max-width: 100% !important;
                margin: 0 !important;
                border: none !important;
                border-radius: 0 !important;
                padding-left: 0.45rem !important;
                padding-right: 0.45rem !important;
                padding-top: 0.30rem !important;
                padding-bottom: 3.5rem !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) {{
                position: relative !important;
                top: 0 !important;
                padding: 6px 8px !important;
                margin-bottom: 8px !important;
            }}
            div[data-testid="stVerticalBlock"] > div:has(#ctg-sticky-top-header-marker) {{
                position: relative !important;
                top: 0 !important;
            }}
            section.main [data-testid="stHorizontalBlock"],
            section.main [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 6px !important;
            }}
            section.main [data-testid="column"],
            section.main [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] [data-testid="column"] {{
                min-width: 100% !important;
                flex: 1 1 100% !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="column"],
            div[data-testid="stVerticalBlockBorderWrapper"]:has(#ctg-sticky-top-header-marker) [data-testid="stHorizontalBlock"] [data-testid="column"] {{
                min-width: 30% !important;
                flex: 1 1 30% !important;
            }}
            .ctg-module-header {{
                padding: 10px 12px !important;
                gap: 8px !important;
            }}
            .ctg-metric-card {{
                min-height: 72px !important;
                padding: 9px 11px !important;
                margin-bottom: 4px !important;
            }}
            .ctg-ui-card {{
                padding: 10px 12px !important;
                min-height: auto !important;
            }}
            .stButton > button, .stDownloadButton > button {{
                min-height: 42px !important;
                width: 100% !important;
                font-size: 0.86rem !important;
            }}
            [data-baseweb="tab-list"] {{
                overflow-x: auto !important;
                flex-wrap: nowrap !important;
                -webkit-overflow-scrolling: touch !important;
            }}
            button[data-baseweb="tab"] {{
                white-space: nowrap !important;
                padding: 7px 11px !important;
                font-size: 0.79rem !important;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    # System-wide responsive hardening shared by every route and embedded module.
    # Keep wide datasets readable through contained horizontal scrolling rather than
    # shrinking column text or clipping editable cells on narrow screens.
    st.markdown(
        """
        <style>
        /* Global sizing and overflow safety */
        *, *::before, *::after { box-sizing: border-box; }
        html, body, .stApp, [data-testid="stAppViewContainer"] {
            max-width: 100%;
            overflow-x: hidden !important;
        }
        section.main, [data-testid="stMain"] { min-width: 0 !important; }
        section.main [data-testid="stVerticalBlock"],
        section.main [data-testid="stHorizontalBlock"],
        section.main [data-testid="column"] { min-width: 0; }
        section.main img, section.main video, section.main iframe,
        section.main canvas, section.main svg { max-width: 100%; }
        section.main pre, section.main code { overflow-wrap: anywhere; }
        section.main p, section.main li, section.main label,
        section.main [data-testid="stMarkdownContainer"] { overflow-wrap: anywhere; }

        /* Data grids stay usable on phones and do not force the whole page wider. */
        section.main [data-testid="stDataFrame"],
        section.main [data-testid="stDataEditor"],
        section.main [data-testid="stTable"],
        section.main .stTable {
            width: 100% !important;
            max-width: 100% !important;
            min-width: 0 !important;
            overflow-x: auto !important;
            overscroll-behavior-x: contain;
            -webkit-overflow-scrolling: touch;
        }
        section.main [data-testid="stDataFrame"] > div,
        section.main [data-testid="stDataEditor"] > div {
            max-width: 100% !important;
        }
        section.main [data-testid="stTable"] table,
        section.main .stMarkdown table {
            max-width: 100% !important;
            border-collapse: separate;
            border-spacing: 0;
        }
        section.main [data-testid="stDataFrame"] canvas,
        section.main [data-testid="stDataEditor"] canvas { max-width: none !important; }

        /* Forms, alerts, popovers and dialog surfaces fit the available content width. */
        section.main [data-testid="stForm"],
        section.main [data-testid="stAlert"],
        section.main [data-testid="stNotificationContent"],
        section.main [data-testid="stPopover"] { max-width: 100%; }
        [data-testid="stPopoverBody"], [role="dialog"] {
            max-width: min(94vw, 720px) !important;
            overflow-x: hidden;
        }
        section.main [data-baseweb="select"] > div,
        section.main [data-baseweb="input"] > div,
        section.main [data-baseweb="textarea"] > div { max-width: 100%; }

        /* Tablet: avoid cramped four/five-column controls while retaining two-up cards. */
        @media (min-width: 768px) and (max-width: 1023px) {
            section.main [data-testid="stHorizontalBlock"] {
                flex-wrap: wrap !important;
                align-items: stretch !important;
                gap: 0.65rem !important;
            }
            section.main [data-testid="stHorizontalBlock"] > [data-testid="column"] {
                min-width: min(47%, 280px) !important;
                flex: 1 1 47% !important;
            }
            section.main [data-testid="stDataFrame"],
            section.main [data-testid="stDataEditor"] { max-width: 100% !important; }
        }

        /* Phone: stacked forms, comfortable controls, contained tables, and scrollable tabs. */
        @media (max-width: 767px) {
            section.main > div.block-container,
            section.main [data-testid="stAppViewBlockContainer"],
            section.main [data-testid="stMainBlockContainer"] {
                width: 100% !important;
                max-width: 100vw !important;
                min-width: 0 !important;
                padding-left: 0.55rem !important;
                padding-right: 0.55rem !important;
            }
            section.main [data-testid="stHorizontalBlock"] {
                width: 100% !important;
                min-width: 0 !important;
                flex-wrap: wrap !important;
                gap: 0.55rem !important;
            }
            section.main [data-testid="stHorizontalBlock"] > [data-testid="column"] {
                width: 100% !important;
                min-width: 100% !important;
                max-width: 100% !important;
                flex: 1 1 100% !important;
            }
            section.main [data-testid="stForm"] {
                padding: 0.75rem !important;
                margin-left: 0 !important;
                margin-right: 0 !important;
            }
            section.main input, section.main textarea,
            section.main [data-baseweb="select"] > div,
            section.main [data-testid="stDateInput"] input,
            section.main [data-testid="stNumberInput"] input {
                width: 100% !important;
                max-width: 100% !important;
                min-height: 44px !important;
                font-size: 16px !important;
            }
            section.main textarea { min-height: 96px !important; }
            section.main [data-testid="stDataFrame"],
            section.main [data-testid="stDataEditor"],
            section.main [data-testid="stTable"],
            section.main .stTable {
                width: 100% !important;
                max-width: calc(100vw - 1.1rem) !important;
                overflow-x: auto !important;
                border-radius: 8px;
            }
            section.main [data-testid="stDataEditor"] { min-height: 180px; }
            section.main [data-testid="stDataFrame"] canvas,
            section.main [data-testid="stDataEditor"] canvas { max-width: none !important; }
            section.main [data-testid="stMarkdownContainer"] table {
                display: block !important;
                width: 100% !important;
                overflow-x: auto !important;
                white-space: nowrap !important;
                -webkit-overflow-scrolling: touch;
            }
            section.main [data-baseweb="tab-list"] {
                display: flex !important;
                flex-wrap: nowrap !important;
                overflow-x: auto !important;
                overflow-y: hidden !important;
                max-width: 100% !important;
                scroll-snap-type: x proximity;
                scrollbar-width: thin;
                -webkit-overflow-scrolling: touch;
            }
            section.main button[data-baseweb="tab"] {
                flex: 0 0 auto !important;
                scroll-snap-align: start;
                min-height: 42px !important;
            }
            section.main .stButton > button,
            section.main .stDownloadButton > button,
            section.main [data-testid="stFormSubmitButton"] > button {
                min-height: 44px !important;
                white-space: normal !important;
                overflow-wrap: anywhere !important;
            }
            [data-testid="stPopoverBody"], [role="dialog"] {
                width: calc(100vw - 1rem) !important;
                max-width: calc(100vw - 1rem) !important;
            }
        }

        /* Respect users who prefer less motion. */
        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                scroll-behavior: auto !important;
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, tone: str = "success") -> str:
    """Returns a solid, high-contrast status badge HTML snippet (no transparent glass)."""
    tone_map = {
        "success": ("#064E3B", "#34D399", "#10B981"),
        "warning": ("#78350F", "#FBBF24", "#F59E0B"),
        "danger": ("#7F1D1D", "#F87171", "#EF4444"),
        "info": ("#0C4A6E", "#7DD3FC", "#38BDF8"),
        "gold": ("#422006", "#F2D58A", "#D4A640"),
    }
    bg, fg, bd = tone_map.get(tone, tone_map["info"])
    return (
        f"<span style='display:inline-flex;align-items:center;gap:5px;background-color:{bg};"
        f"color:{fg};border:1px solid {bd};font-size:0.70rem;font-weight:800;"
        f"padding:2px 9px;border-radius:999px;white-space:nowrap;'>"
        f"{_esc(label)}</span>"
    )


def render_breadcrumbs(trail: List[str]) -> None:
    """Renders a clean breadcrumb trail at the top of the current page."""
    if not trail:
        return
    parts = [_esc(x) for x in trail[:-1]]
    last = f"<strong>{_esc(trail[-1])}</strong>"
    joined = " <span style='color:#64748B;'>/</span> ".join(parts + [last])
    st.markdown(f"<div class='ctg-breadcrumbs'>{joined}</div>", unsafe_allow_html=True)


def render_module_page_header(
    title: str,
    subtitle: str = "",
    logo_b64: str = "",
    logo_mime: str = "image/png",
    scope_label: str = "",
    badge_label: str = "Active Module",
) -> None:
    """Renders a unified enterprise header card across all application modules and panels (compact text-only on mobile without large decorative logo image)."""
    t = DESIGN_TOKENS
    dev_mode = get_active_device_view_mode()
    if dev_mode == "Mobile Phone Preview":
        sub_m = (
            f"<div style='font-size:12.5px;color:{t['muted_text']};margin-top:2px;line-height:1.35;'>{_esc(subtitle)}</div>"
            if subtitle
            else ""
        )
        scope_m = (
            f"<span style='font-size:11.5px;color:{t['soft_gold']};font-weight:700;'>{_esc(scope_label)}</span>"
            if scope_label
            else ""
        )
        st.markdown(
            f"<div style='background-color:{t['topbar_navy']};border:1px solid {t['border']};border-left:3px solid {t['accent_gold']};"
            f"border-radius:8px;padding:8px 10px;margin-bottom:8px;'>"
            f"<div style='display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;'>"
            f"<div style='font-size:18px;font-weight:800;color:{t['text']};line-height:1.28;word-break:break-word;'>{_esc(title)}</div>"
            f"{scope_m}</div>"
            f"{sub_m}</div>",
            unsafe_allow_html=True,
        )
        return
    if logo_b64:
        logo_el = (
            f"<img class='ctg-mobile-hide-artwork' src='data:{logo_mime};base64,{logo_b64}' alt='CTG Logo' "
            f"style='width:48px;height:48px;min-width:48px;object-fit:contain;background-color:#0B1730;padding:3px;border-radius:50%;"
            f"border:1.5px solid #334155;box-shadow:0 2px 8px rgba(0,0,0,0.35);flex-shrink:0;' />"
        )
    else:
        logo_el = (
            f"<div style='width:46px;height:46px;min-width:46px;border-radius:50%;background-color:{t['primary']};"
            f"border:2px solid {t['accent_gold']};display:flex;align-items:center;justify-content:center;"
            f"font-weight:900;color:{t['soft_gold']};font-size:0.88rem;flex-shrink:0;'>CTG</div>"
        )
    sub_html = (
        f"<div style='font-size:0.81rem;color:{t['muted_text']};margin-top:3px;line-height:1.35;'>{_esc(subtitle)}</div>"
        if subtitle
        else ""
    )
    scope_html = (
        f"<div style='text-align:right;flex-shrink:0;'>"
        f"{render_status_badge(badge_label, 'gold')}"
        + (f"<div style='font-size:0.72rem;color:{t['soft_gold']};font-weight:700;margin-top:4px;'>{_esc(scope_label)}</div>" if scope_label else "")
        + "</div>"
    )
    st.markdown(
        f"<div class='ctg-module-header'>"
        f"<div style='display:flex;align-items:center;gap:10px;flex:1;min-width:180px;'>"
        f"{logo_el}"
        f"<div style='min-width:0;flex:1;'>"
        f"<div style='font-size:1.04rem;font-weight:800;color:{t['text']};line-height:1.25;'>{_esc(title)}</div>"
        f"{sub_html}"
        f"</div></div>"
        f"{scope_html}"
        f"</div>",
        unsafe_allow_html=True,
    )


def render_dashboard_header(
    title: str,
    subtitle: str,
    scope_label: str,
    ph_datetime_str: str,
    status_label: str = "System Online",
    status_tone: str = "success",
) -> None:
    """Renders a solid enterprise dashboard header card."""
    t = DESIGN_TOKENS
    badge_html = render_status_badge(status_label, tone=status_tone)
    st.markdown(
        f"<div style='background-color:{t['topbar_navy']};"
        f"border:1px solid {t['border']};border-left:4px solid {t['accent_gold']};"
        f"border-radius:10px;padding:13px 16px;margin-bottom:12px;"
        f"display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;'>"
        f"<div>"
        f"<div style='font-size:1.15rem;font-weight:800;color:{t['text']};line-height:1.25;'>{_esc(title)}</div>"
        f"<div style='font-size:0.81rem;color:{t['muted_text']};margin-top:3px;'>{_esc(subtitle)}</div>"
        f"</div>"
        f"<div style='text-align:right;'>"
        f"{badge_html}"
        f"<div style='font-size:0.73rem;color:{t['soft_gold']};font-weight:700;margin-top:4px;'>Scope: {_esc(scope_label)}</div>"
        f"<div style='font-size:0.69rem;color:{t['muted_text']};margin-top:2px;'>{_esc(ph_datetime_str)}</div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )


def render_metric_card(label: str, value: Any, subtext: str = "", tone: str = "gold") -> None:
    """Renders a crisp metric card matching the CTG design tokens."""
    t = DESIGN_TOKENS
    top_colors = {
        "gold": t["accent_gold"],
        "success": t["success"],
        "warning": t["warning"],
        "danger": t["danger"],
        "info": "#38BDF8",
    }
    top_c = top_colors.get(tone, t["accent_gold"])
    sub_html = f"<div class='ctg-metric-sub'>{_esc(subtext)}</div>" if subtext else ""
    st.markdown(
        f"<div class='ctg-metric-card' style='border-top-color:{top_c};'>"
        f"<div class='ctg-metric-label'>{_esc(label)}</div>"
        f"<div class='ctg-metric-value'>{_esc(value)}</div>"
        f"{sub_html}"
        f"</div>",
        unsafe_allow_html=True,
    )


def render_quick_action_card(
    title: str,
    description: str,
    button_label: str,
    key: str,
    on_click_page: Optional[str] = None,
    badge_text: str = "",
) -> bool:
    """Renders a quick action card with a native Streamlit button. Returns True when clicked."""
    t = DESIGN_TOKENS
    badge_html = f"<div style='margin-bottom:5px;'>{render_status_badge(badge_text, 'gold')}</div>" if badge_text else ""
    st.markdown(
        f"<div class='ctg-ui-card' style='min-height:96px;margin-bottom:6px;'>"
        f"{badge_html}"
        f"<div style='font-size:0.89rem;font-weight:800;color:{t['text']};'>{_esc(title)}</div>"
        f"<div style='font-size:0.75rem;color:{t['muted_text']};margin-top:3px;line-height:1.35;'>{_esc(description)}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    clicked = st.button(button_label, key=key, use_container_width=True)
    if clicked and on_click_page:
        st.session_state["current_nav_page"] = on_click_page
        st.rerun()
    return clicked


def render_activity_feed(items: List[Dict[str, Any]], empty_text: str = "No recent activity recorded.") -> None:
    """Renders a clean, scannable activity feed without overflowing vertical height."""
    t = DESIGN_TOKENS
    if not items:
        st.info(empty_text)
        return
    for item in items:
        title = item.get("title", "Activity")
        actor = item.get("actor", "System")
        ts = item.get("timestamp", "")
        detail = item.get("detail", "")
        tone = item.get("tone", "info")
        border_c = t.get(tone, "#38BDF8")
        st.markdown(
            f"<div style='background-color:{t['card_bg']};border:1px solid {t['border']};"
            f"border-left:4px solid {border_c};border-radius:8px;padding:8px 12px;margin-bottom:7px;'>"
            f"<div style='display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;'>"
            f"<strong style='color:{t['text']};font-size:0.83rem;'>{_esc(title)}</strong>"
            f"<span style='color:{t['muted_text']};font-size:0.70rem;white-space:nowrap;'>{_esc(ts)}</span>"
            f"</div>"
            f"<div style='color:{t['soft_gold']};font-size:0.73rem;margin-top:2px;'>{_esc(actor)}</div>"
            f"<div style='color:{t['muted_text']};font-size:0.76rem;margin-top:3px;'>{_esc(detail)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )


def render_parish_online_device_preview(
    parish_monitor_items: List[Dict[str, Any]],
    device_mode: str,
    online_admin_count: int,
) -> None:
    """
    Renders a pure read-only visual preview of the Online Parish Monitor for
    Desktop Preview, Tablet Preview, or Mobile Phone Preview without mutating session state.
    """
    t = DESIGN_TOKENS
    if device_mode == "Mobile Phone Preview":
        frame_label = "📱 Mobile Phone Preview (Single-Column Stack • 390px)"
    elif device_mode == "Tablet Preview":
        frame_label = "📲 Tablet Preview (Two-Column Layout • 768px)"
    else:
        frame_label = "🖥️ Desktop Preview (Multi-Column Executive Grid • 1440px)"
    on_names = [it.get("parish", "") for it in parish_monitor_items if it.get("is_online")]
    on_summary = ", ".join(on_names) if on_names else "Master Admin Active"
    st.markdown(
        f"<div style='background-color:{t['primary']};border:1px solid {t['accent_gold']};border-radius:8px;padding:7px 10px;margin-top:4px;font-size:0.74rem;'>"
        f"<strong style='color:{t['soft_gold']};'>{_esc(frame_label)}</strong> &bull; "
        f"<span style='color:#34D399;font-weight:700;'>● {online_admin_count} Online</span> ({_esc(on_summary)})"
        f"</div>",
        unsafe_allow_html=True,
    )


def _render_notifications_popover_body(
    notifications: List[Dict[str, Any]],
    unread_count: int,
    read_ids: set,
    on_mark_all_read: Callable[[], None],
    on_delete_notif: Callable[[str], None],
    on_open_notifications_view: Optional[Callable[[], None]],
) -> None:
    t = DESIGN_TOKENS
    st.markdown("#### Notifications")
    st.caption(f"Unread: **{unread_count}** • Total: **{len(notifications)}**")
    if notifications:
        b_col1, b_col2 = st.columns(2)
        with b_col1:
            if st.button("Mark all read", use_container_width=True, key="top_notif_mark_read"):
                st.session_state["_ctg_read_notif_ids"] = [n.get("id", "") for n in notifications]
                on_mark_all_read()
                st.rerun()
        with b_col2:
            if on_open_notifications_view and st.button("View all", use_container_width=True, key="top_notif_view_all"):
                on_open_notifications_view()
                st.rerun()
        for nf in reversed(notifications[-8:]):
            nid = nf.get("id", "")
            is_unread = nid not in read_ids
            nc1, nc2 = st.columns([0.84, 0.16])
            with nc1:
                badge = "🆕 " if is_unread else ""
                st.markdown(
                    f"<div style='background-color:{t['card_bg']};color:{t['text']};border-left:3px solid {t['accent_gold']};"
                    f"padding:6px 8px;border-radius:6px;margin-bottom:5px;font-size:0.75rem;'>"
                    f"<b>{badge}{_esc(nf.get('title'))}</b><br>"
                    f"<span style='color:{t['soft_gold']};'>{_esc(nf.get('sender'))}</span> • "
                    f"<span style='color:{t['muted_text']};font-size:0.68rem;'>{_esc(nf.get('timestamp'))}</span><br>"
                    f"{_esc(str(nf.get('details', ''))[:110])}</div>",
                    unsafe_allow_html=True,
                )
            with nc2:
                if st.button("✕", key=f"top_del_nf_{nid}", help="Dismiss"):
                    on_delete_notif(nid)
                    st.rerun()
    else:
        st.info("No new notifications.")


def _render_user_profile_popover_body(
    username: str,
    display_name: str,
    role: str,
    assigned_scope: str,
    online_leaders: List[Dict[str, Any]],
    parish_monitor_items: Optional[List[Dict[str, Any]]],
    on_open_profile: Callable[[], None],
    on_logout: Callable[[], None],
) -> None:
    t = DESIGN_TOKENS
    is_master = (role == "Master Admin")
    st.markdown(f"**{_esc(display_name or username)}**")
    st.caption(f"Username: `{username or 'active_user'}` • Role: **{role}**")
    st.caption(f"Assigned Scope: **{assigned_scope}**")
    if st.button("Role Overview Dashboard", use_container_width=True, key="top_pop_role_dash_btn"):
        st.session_state["current_nav_page"] = PAGE_ID_TO_APP_MODE["home_overview"]
        st.rerun()

    st.divider()
    cur_dev_mode = get_active_device_view_mode()
    if st.session_state.get("ctg_device_view_selector_widget") != cur_dev_mode:
        st.session_state["ctg_device_view_selector_widget"] = cur_dev_mode
    st.selectbox(
        "📱 Whole-App Device View Mode (Desktop / Tablet / Mobile Phone):",
        DEVICE_PREVIEW_OPTIONS,
        key="ctg_device_view_selector_widget",
        on_change=_on_device_view_widget_change,
    )
    if is_master and parish_monitor_items:
        render_parish_online_device_preview(
            parish_monitor_items=parish_monitor_items,
            device_mode=cur_dev_mode,
            online_admin_count=len(online_leaders),
        )

    st.divider()
    st.markdown(f"**Online Leaders in System ({len(online_leaders)} Online)**")
    for ol in online_leaders[:8]:
        st.markdown(
            f"<div style='background-color:{t['card_bg']};border:1px solid {t['border']};"
            f"border-left:3px solid {t['success']};padding:5px 8px;border-radius:6px;margin-bottom:4px;font-size:0.75rem;'>"
            f"<span style='color:#34D399;font-weight:700;'>● Online</span> — <b>{_esc(ol.get('name'))}</b><br>"
            f"<span style='color:{t['muted_text']};font-size:0.68rem;'>{_esc(ol.get('role'))} • {_esc(ol.get('scope'))}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
    st.divider()
    p_c1, p_c2 = st.columns(2)
    with p_c1:
        if st.button("Profile Settings", use_container_width=True, key="top_pop_profile_btn"):
            on_open_profile()
            st.rerun()
    with p_c2:
        if st.button("Logout", type="primary", use_container_width=True, key="top_pop_logout"):
            on_logout()



def render_census_drive_configuration(
    census_drive_folder_id: str = "",
    census_master_workbook_id: str = "",
    census_export_folder_id: str = "",
    is_admin: bool = True,
) -> bool:
    """
    Renders the centralized Parish Census Google Drive configuration status.
    Returns True only when CENSUS_MASTER_WORKBOOK_ID or CENSUS_DRIVE_FOLDER_ID is configured.
    When unconfigured, shows a clear 'Google Drive file not yet configured' message to authorized
    administrators without crashing the application or attempting sync with old IDs.
    """
    t = DESIGN_TOKENS
    eff_folder = str(census_drive_folder_id or CENSUS_DRIVE_FOLDER_ID or "").strip()
    eff_workbook = str(census_master_workbook_id or CENSUS_MASTER_WORKBOOK_ID or "").strip()
    eff_export = str(census_export_folder_id or CENSUS_EXPORT_FOLDER_ID or "").strip()
    is_configured = bool(eff_workbook or eff_folder)

    if not is_configured:
        if is_admin and st is not None:
            st.markdown(
                f"<div style='background-color:{t['card_bg']};border:1px solid {t['warning']};"
                f"border-left:4px solid {t['warning']};border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:13px;'>"
                f"<strong style='color:#FBBF24;'>⚠️ Google Drive file not yet configured</strong><br>"
                f"<span style='color:{t['muted_text']};font-size:12px;'>"
                f"Parish Census &amp; Member Directory Google Drive links have been cleared for replacement. "
                f"Local Census search, family records, and Excel export remain 100% active. "
                f"Configure <code>CENSUS_DRIVE_FOLDER_ID</code>, <code>CENSUS_MASTER_WORKBOOK_ID</code>, and "
                f"<code>CENSUS_EXPORT_FOLDER_ID</code> when replacement Drive files are ready.</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        return False
    return True


def render_mobile_navigation(
    user_role: str = "Master Admin",
    login_role: str = "",
    current_app_mode: str = "",
) -> str:
    """
    MOBILE PHONE ONLY: Replaces the long vertical sidebar with TWO compact dropdowns:
    - DROPDOWN 1 — SELECT MODULE (Parish Operations & Reports, Census & Member Directory,
      Sacramental Certificates, Admin Control & Queue, Community & System)
    - DROPDOWN 2 — SELECT PAGE (Dynamically displays only the available pages belonging to the selected module)
    Selecting a page opens its actual existing application route and preserves active page selection.
    """
    state = _get_state_dict()
    eff_role = str(user_role or state.get("user_role", "Master Admin") or "Master Admin")
    eff_login = str(login_role or state.get("login_role", eff_role) or eff_role)
    eff_mode = str(current_app_mode or state.get("current_nav_page", PAGE_ID_TO_APP_MODE["weekly_report"]))

    groups = get_role_navigation_groups(user_role=eff_role, login_role=eff_login)
    module_names: List[str] = []
    module_to_items: Dict[str, List[Dict[str, str]]] = {}
    page_id_to_module: Dict[str, str] = {}

    for idx, grp in enumerate(groups):
        clean_mod_name = MOBILE_MODULE_NAMES[idx] if idx < len(MOBILE_MODULE_NAMES) else grp["title"]
        module_names.append(clean_mod_name)
        module_to_items[clean_mod_name] = grp["items"]
        for it in grp["items"]:
            page_id_to_module[it["page_id"]] = clean_mod_name

    active_page_id = APP_MODE_TO_PAGE_ID.get(eff_mode, "weekly_report")
    active_mod_name = page_id_to_module.get(active_page_id, module_names[0])

    last_synced_mode = state.get("_ctg_mob_nav_last_synced_mode")
    if last_synced_mode != eff_mode:
        state["ctg_mobile_nav_module_select"] = active_mod_name
        active_items = module_to_items.get(active_mod_name, [])
        matched_lbl = next((it["label"] for it in active_items if it["page_id"] == active_page_id), None)
        if matched_lbl:
            state["ctg_mobile_nav_page_select"] = matched_lbl
        elif active_items:
            state["ctg_mobile_nav_page_select"] = active_items[0]["label"]
        state["_ctg_mob_nav_last_synced_mode"] = eff_mode

    if state.get("ctg_mobile_nav_module_select") not in module_names:
        state["ctg_mobile_nav_module_select"] = active_mod_name

    if st is None:
        return eff_mode

    def _on_mob_module_change() -> None:
        st_d = _get_state_dict()
        picked_mod = str(st_d.get("ctg_mobile_nav_module_select", module_names[0]))
        mod_items = module_to_items.get(picked_mod, [])
        if mod_items:
            first_item = mod_items[0]
            st_d["ctg_mobile_nav_page_select"] = first_item["label"]
            target_route = PAGE_ID_TO_APP_MODE[first_item["page_id"]]
            st_d["current_nav_page"] = target_route
            st_d["_ctg_mob_nav_last_synced_mode"] = target_route

    def _on_mob_page_change() -> None:
        st_d = _get_state_dict()
        picked_mod = str(st_d.get("ctg_mobile_nav_module_select", module_names[0]))
        picked_lbl = str(st_d.get("ctg_mobile_nav_page_select", ""))
        mod_items = module_to_items.get(picked_mod, [])
        for it in mod_items:
            if it["label"] == picked_lbl:
                target_route = PAGE_ID_TO_APP_MODE[it["page_id"]]
                st_d["current_nav_page"] = target_route
                st_d["_ctg_mob_nav_last_synced_mode"] = target_route
                break

    nav_c1, nav_c2 = st.columns(2)
    with nav_c1:
        selected_module = st.selectbox(
            "1. Select Module:",
            module_names,
            key="ctg_mobile_nav_module_select",
            on_change=_on_mob_module_change,
        )
    avail_pages = module_to_items.get(selected_module, [])
    avail_page_labels = [it["label"] for it in avail_pages]
    if avail_page_labels and state.get("ctg_mobile_nav_page_select") not in avail_page_labels:
        state["ctg_mobile_nav_page_select"] = avail_page_labels[0]

    with nav_c2:
        selected_page_lbl = st.selectbox(
            "2. Select Page:",
            avail_page_labels if avail_page_labels else ["Weekly Report & Monitoring"],
            key="ctg_mobile_nav_page_select",
            on_change=_on_mob_page_change,
        )

    for it in avail_pages:
        if it["label"] == selected_page_lbl:
            target_mode = PAGE_ID_TO_APP_MODE[it["page_id"]]
            if target_mode != state.get("current_nav_page") and eff_mode != PAGE_ID_TO_APP_MODE["home_overview"]:
                state["current_nav_page"] = target_mode
                state["_ctg_mob_nav_last_synced_mode"] = target_mode
                st.rerun()
            break

    return str(state.get("current_nav_page", eff_mode))


def render_tablet_navigation(
    user_role: str = "Master Admin",
    login_role: str = "",
    current_app_mode: str = "",
) -> str:
    """
    TABLET VIEW (768px–1023px / Tablet Preview): Renders a compact collapsible navigation
    drawer/popover so tablet screens have their own dedicated compact navigation layout.
    """
    state = _get_state_dict()
    eff_role = str(user_role or state.get("user_role", "Master Admin") or "Master Admin")
    eff_login = str(login_role or state.get("login_role", eff_role) or eff_role)
    eff_mode = str(current_app_mode or state.get("current_nav_page", PAGE_ID_TO_APP_MODE["weekly_report"]))
    groups = get_role_navigation_groups(user_role=eff_role, login_role=eff_login)
    active_page_id = APP_MODE_TO_PAGE_ID.get(eff_mode, "home_overview")

    if st is None:
        return eff_mode

    for grp in groups:
        grp_page_ids = {it["page_id"] for it in grp["items"]}
        is_grp_active = active_page_id in grp_page_ids
        with st.expander(grp["title"], expanded=is_grp_active):
            t_cols = st.columns(2)
            for idx, it in enumerate(grp["items"]):
                pid = it["page_id"]
                is_cur = (pid == active_page_id)
                lbl = f"▸ {it['label']}" if is_cur else it["label"]
                with t_cols[idx % 2]:
                    if st.button(
                        lbl,
                        key=f"tab_nav_item_{grp['group_id']}_{pid}",
                        use_container_width=True,
                        type="primary" if is_cur else "secondary",
                    ):
                        target_mode = PAGE_ID_TO_APP_MODE[pid]
                        if target_mode != state.get("current_nav_page"):
                            state["current_nav_page"] = target_mode
                        st.rerun()
    return str(state.get("current_nav_page", eff_mode))


def render_mobile_profile(
    username: str,
    display_name: str,
    role: str,
    assigned_scope: str,
    online_leaders: List[Dict[str, Any]],
    parish_monitor_items: Optional[List[Dict[str, Any]]],
    on_open_profile: Callable[[], None],
    on_logout: Callable[[], None],
) -> None:
    """
    Renders a compact mobile profile dropdown containing user name, role, parish information,
    and authorized Master Admin device preview controls without any oversized profile-image block.
    """
    _render_user_profile_popover_body(
        username=username,
        display_name=display_name,
        role=role,
        assigned_scope=assigned_scope,
        online_leaders=online_leaders,
        parish_monitor_items=parish_monitor_items,
        on_open_profile=on_open_profile,
        on_logout=on_logout,
    )


def _render_sidebar_navigation_dropdown_popover_body(
    display_name: str,
    role: str,
    assigned_scope: str,
    logo_b64: str,
    on_refresh: Callable[[], None],
    on_logout: Callable[[], None],
) -> None:
    """
    Renders the complete Sidebar Navigation menu inside a clean top-bar Dropdown Popover
    for Mobile Phone Preview and Tablet Preview so all 5 Sidebar Navigation Groups and
    system controls are accessible directly inside the mobile/tablet header.
    """
    render_user_profile_card(
        display_name=display_name,
        role=role,
        assigned_scope=assigned_scope,
        logo_b64=logo_b64,
        is_online=True,
    )
    current_app_mode = str(st.session_state.get("current_nav_page", PAGE_ID_TO_APP_MODE["home_overview"]))
    login_role = str(st.session_state.get("login_role", "") or role)
    groups = get_role_navigation_groups(user_role=role, login_role=login_role)
    active_page_id = APP_MODE_TO_PAGE_ID.get(current_app_mode, "home_overview")

    st.caption("📋 **Sidebar Navigation Menu**")
    for grp in groups:
        grp_page_ids = {it["page_id"] for it in grp["items"]}
        is_grp_active = active_page_id in grp_page_ids
        with st.expander(grp["title"], expanded=is_grp_active):
            for it in grp["items"]:
                pid = it["page_id"]
                is_cur = (pid == active_page_id)
                lbl = f"▸ {it['label']}" if is_cur else it["label"]
                if st.button(
                    lbl,
                    key=f"mob_dd_nav_item_{grp['group_id']}_{pid}",
                    use_container_width=True,
                    type="primary" if is_cur else "secondary",
                ):
                    target_mode = PAGE_ID_TO_APP_MODE[pid]
                    st.session_state["ctg_sidebar_expanded"] = False
                    if target_mode != st.session_state.get("current_nav_page"):
                        st.session_state["current_nav_page"] = target_mode
                    st.rerun()

    st.divider()
    dd_c1, dd_c2 = st.columns(2)
    with dd_c1:
        if st.button("🔄 Sync Data", use_container_width=True, key="mob_dd_sync_btn"):
            on_refresh()
            st.rerun()
    with dd_c2:
        if st.button("🚪 Logout", type="primary", use_container_width=True, key="mob_dd_logout_btn"):
            on_logout()


def render_global_topbar(
    username: str,
    display_name: str,
    role: str,
    assigned_scope: str,
    ph_datetime_str: str,
    system_online: bool,
    notifications: List[Dict[str, Any]],
    online_leaders: List[Dict[str, Any]],
    on_refresh: Callable[[], None],
    on_mark_all_read: Callable[[], None],
    on_delete_notif: Callable[[str], None],
    on_open_profile: Callable[[], None],
    on_logout: Callable[[], None],
    on_open_notifications_view: Optional[Callable[[], None]] = None,
    logo_b64: str = "",
    parish_monitor_items: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """
    Unified, Solid Dark Navy (#10213D), Non-Transparent Top Navigation Bar across all authenticated pages.
    Uses a single unified set of widget keys across Desktop, Tablet, and Mobile Phone views so switching
    between Mobile Phone Preview and Desktop Preview works instantaneously with zero conflict.
    """
    t = DESIGN_TOKENS
    sb_open = is_sidebar_expanded()
    dev_mode = get_active_device_view_mode()
    toggle_icon_lbl = "◧ ❮" if sb_open else "◧ ❯"
    toggle_help = "Close sidebar navigation panel" if sb_open else "Open sidebar navigation panel"

    read_ids = set(st.session_state.get("_ctg_read_notif_ids", []))
    unread_notifs = [n for n in notifications if n.get("id", "") not in read_ids]
    unread_count = len(unread_notifs)

    status_dot = "● System Online" if system_online else "● System Offline"
    status_fg = "#34D399" if system_online else "#FBBF24"
    status_bd = "#10B981" if system_online else "#F59E0B"

    initials = "".join(w[0] for w in (display_name or role or "U").split()[:2] if w).upper() or "CT"
    user_pill_lbl = f"{initials} ({len(online_leaders)})" if dev_mode in ("Mobile Phone Preview", "Tablet Preview") else f"{initials}  {role} ({len(online_leaders)} Online)"

    if logo_b64:
        logo_html = (
            f"<img src='data:image/png;base64,{logo_b64}' alt='CTG Logo' "
            f"style='width:34px;height:34px;border-radius:50%;object-fit:contain;background-color:#0B1730;padding:2px;"
            f"border:1.5px solid #334155;flex-shrink:0;' />"
        )
    else:
        logo_html = (
            f"<div style='width:32px;height:32px;border-radius:50%;background-color:{t['primary']};"
            f"border:1.5px solid {t['accent_gold']};display:flex;align-items:center;justify-content:center;"
            f"font-size:0.72rem;font-weight:900;color:{t['soft_gold']};flex-shrink:0;'>CTG</div>"
        )

    with st.container(border=True):
        st.markdown('<div id="ctg-sticky-top-header-marker" style="display:none;"></div>', unsafe_allow_html=True)

        if dev_mode == "Mobile Phone Preview":
            small_logo_html = (
                f"<img src='data:image/png;base64,{logo_b64}' alt='CTG' "
                f"style='width:26px;height:26px;border-radius:50%;object-fit:contain;background-color:#0B1730;padding:1.5px;border:1px solid #334155;flex-shrink:0;' />"
                if logo_b64
                else f"<div style='width:24px;height:24px;border-radius:50%;background-color:{t['primary']};border:1px solid {t['accent_gold']};"
                     f"display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:900;color:{t['soft_gold']};flex-shrink:0;'>CTG</div>"
            )
            st.markdown(
                f"<div style='background-color:{t['topbar_cell_bg']};border:1px solid {t['accent_gold']};"
                f"border-radius:8px;padding:6px 8px;margin-bottom:6px;display:flex;align-items:center;justify-content:space-between;gap:6px;'>"
                f"<div style='display:flex;align-items:center;gap:6px;min-width:0;flex:1;'>"
                f"{small_logo_html}"
                f"<div style='min-width:0;line-height:1.15;'>"
                f"<div style='font-size:14px;font-weight:800;color:{t['text']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>CTG Ministries</div>"
                f"<div style='font-size:11px;color:{t['soft_gold']};font-weight:700;'>{_esc(assigned_scope)}</div>"
                f"</div></div>"
                f"<div style='text-align:right;flex-shrink:0;line-height:1.15;'>"
                f"<div style='font-size:11.5px;font-weight:800;color:{status_fg};'>● Online</div>"
                f"</div></div>",
                unsafe_allow_html=True,
            )
            mc1, mc2, mc3, mc4 = st.columns(4)
            with mc1:
                if st.button("🏠", key="top_navbar_mobile_home_btn", use_container_width=True, help="Role Overview Dashboard"):
                    _get_state_dict()["current_nav_page"] = PAGE_ID_TO_APP_MODE["home_overview"]
                    st.rerun()
            with mc2:
                with st.popover(f"🔔 {unread_count}", use_container_width=True):
                    _render_notifications_popover_body(
                        notifications, unread_count, read_ids, on_mark_all_read, on_delete_notif, on_open_notifications_view
                    )
            with mc3:
                if st.button("🔄", key="top_navbar_global_refresh_btn", use_container_width=True, help="Refresh live data"):
                    on_refresh()
                    st.rerun()
            with mc4:
                with st.popover(user_pill_lbl, use_container_width=True):
                    render_mobile_profile(
                        username, display_name, role, assigned_scope, online_leaders, parish_monitor_items, on_open_profile, on_logout
                    )
            render_mobile_navigation(
                user_role=role,
                login_role=str(_get_state_dict().get("login_role", role) or role),
                current_app_mode=str(_get_state_dict().get("current_nav_page", PAGE_ID_TO_APP_MODE["weekly_report"])),
            )
        elif dev_mode == "Tablet Preview":
            st.markdown(
                f"<div style='background-color:{t['topbar_cell_bg']};border:1px solid {t['accent_gold']};"
                f"border-radius:8px;padding:7px 10px;margin-bottom:6px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;'>"
                f"<div style='display:flex;align-items:center;gap:8px;min-width:0;flex:1;'>"
                f"{logo_html}"
                f"<div style='min-width:0;line-height:1.2;'>"
                f"<div style='font-size:0.92rem;font-weight:900;color:{t['text']};'>Church of the Temple of God</div>"
                f"<div style='font-size:0.68rem;color:{t['soft_gold']};font-weight:700;'>One Church &bull; One Faith &bull; One Family</div>"
                f"</div></div>"
                f"<div style='text-align:right;flex-shrink:0;line-height:1.15;'>"
                f"<div style='font-size:0.70rem;font-weight:800;color:{status_fg};'>{status_dot}</div>"
                f"<div style='font-size:0.62rem;color:{t['muted_text']};'>{_esc(ph_datetime_str)}</div>"
                f"</div></div>",
                unsafe_allow_html=True,
            )
            tc1, tc2, tc3, tc4 = st.columns(4)
            with tc1:
                with st.popover("◧ Navigation ▾", use_container_width=True, help="Open compact tablet navigation"):
                    render_tablet_navigation(
                        user_role=role,
                        login_role=str(_get_state_dict().get("login_role", role) or role),
                        current_app_mode=str(_get_state_dict().get("current_nav_page", PAGE_ID_TO_APP_MODE["weekly_report"])),
                    )
            with tc2:
                with st.popover(f"🔔 {unread_count}", use_container_width=True):
                    _render_notifications_popover_body(
                        notifications, unread_count, read_ids, on_mark_all_read, on_delete_notif, on_open_notifications_view
                    )
            with tc3:
                if st.button("🔄 Refresh", key="top_navbar_global_refresh_btn", use_container_width=True, help="Refresh live data"):
                    on_refresh()
                    st.rerun()
            with tc4:
                with st.popover(user_pill_lbl, use_container_width=True):
                    _render_user_profile_popover_body(
                        username, display_name, role, assigned_scope, online_leaders, parish_monitor_items, on_open_profile, on_logout
                    )
        else:
            c_nav, c_brand, c_status, c_bell, c_ref, c_user = st.columns([0.48, 2.55, 1.35, 0.62, 0.75, 1.45])
            with c_nav:
                if st.button(
                    toggle_icon_lbl,
                    key="top_navbar_sidebar_panel_toggle_btn",
                    use_container_width=True,
                    help=toggle_help,
                ):
                    toggle_sidebar_state()
                    st.rerun()

            with c_brand:
                st.markdown(
                    f"<div style='background-color:{t['topbar_cell_bg']};"
                    f"border:1px solid {t['accent_gold']};border-radius:8px;padding:4px 12px;"
                    f"display:flex;align-items:center;gap:10px;min-height:38px;'>"
                    f"{logo_html}"
                    f"<div style='min-width:0;line-height:1.15;'>"
                    f"<div style='font-size:0.96rem;font-weight:900;color:{t['text']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
                    f"Church of the Temple of God</div>"
                    f"<div style='font-size:0.70rem;color:{t['soft_gold']};font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
                    f"One Church &bull; One Faith &bull; One Family</div>"
                    f"</div></div>",
                    unsafe_allow_html=True,
                )

            with c_status:
                st.markdown(
                    f"<div style='background-color:{t['primary']};border:1px solid {status_bd};"
                    f"border-radius:8px;padding:4px 10px;text-align:center;line-height:1.2;min-height:38px;"
                    f"display:flex;flex-direction:column;justify-content:center;'>"
                    f"<div style='font-size:0.73rem;font-weight:800;color:{status_fg};'>{status_dot}</div>"
                    f"<div style='font-size:0.65rem;color:{t['text']};font-weight:600;'>{_esc(ph_datetime_str)}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

            with c_bell:
                with st.popover(f"🔔 {unread_count}", use_container_width=True):
                    _render_notifications_popover_body(
                        notifications, unread_count, read_ids, on_mark_all_read, on_delete_notif, on_open_notifications_view
                    )

            with c_ref:
                if st.button(
                    "🔄 Refresh",
                    key="top_navbar_global_refresh_btn",
                    use_container_width=True,
                    help="Refresh live data without resetting login or form state",
                ):
                    on_refresh()
                    st.rerun()

            with c_user:
                with st.popover(user_pill_lbl, use_container_width=True):
                    _render_user_profile_popover_body(
                        username, display_name, role, assigned_scope, online_leaders, parish_monitor_items, on_open_profile, on_logout
                    )

    _prev_sb_js = _get_state_dict().get("_ctg_last_rendered_sb_open")
    _need_topbar_js = (_prev_sb_js is None) or (_prev_sb_js != sb_open)
    if components is not None and _need_topbar_js:
        _get_state_dict()["_ctg_last_rendered_sb_open"] = sb_open
        sb_flag_js = "true" if sb_open else "false"
        components.html(
            f"""
            <script>
            (function() {{
                const pDoc = window.parent.document;
                const sbOpen = {sb_flag_js};
                const marker = pDoc.getElementById('ctg-sticky-top-header-marker');
                if (marker) {{
                    const borderWrap = marker.closest('[data-testid="stVerticalBlockBorderWrapper"]');
                    if (borderWrap) {{
                        borderWrap.style.position = 'sticky';
                        borderWrap.style.top = '0px';
                        borderWrap.style.zIndex = '999990';
                        borderWrap.style.backgroundColor = '#10213D';
                        if (borderWrap.parentElement) {{
                            borderWrap.parentElement.style.position = 'sticky';
                            borderWrap.parentElement.style.top = '0px';
                            borderWrap.parentElement.style.zIndex = '999990';
                            borderWrap.parentElement.style.backgroundColor = '#10213D';
                        }}
                    }}
                }}
                const sb = pDoc.querySelector('section[data-testid="stSidebar"]');
                if (sb) {{
                    sb.style.marginLeft = '0px';
                    if (sbOpen && sb.getAttribute('aria-expanded') === 'false') {{
                        const natExp = pDoc.querySelector('button[data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"] button, [data-testid="stSidebarCollapsedControl"] button');
                        if (natExp) natExp.click();
                    }}
                }}
            }})();
            </script>
            """,
            height=0,
        )




def render_responsive_header(*args: Any, **kwargs: Any) -> None:
    """Renders the responsive solid navy top header across Desktop, Tablet, and Mobile views."""
    render_global_topbar(*args, **kwargs)


def render_user_profile_card(
    display_name: str,
    role: str,
    assigned_scope: str,
    logo_b64: str = "",
    avatar_data_uri: str = "",
    is_online: bool = True,
) -> None:
    """Renders Sidebar Section A: Compact User Profile Card with CTG logo/avatar, role, parish, and online status."""
    t = DESIGN_TOKENS
    initials = "".join(w[0] for w in (display_name or role or "CTG").split()[:2] if w).upper() or "CT"
    if avatar_data_uri and avatar_data_uri.startswith("data:image"):
        avatar_html = (
            f"<img src='{avatar_data_uri}' style='width:40px;height:40px;border-radius:50%;"
            f"object-fit:cover;border:2px solid {t['accent_gold']};flex-shrink:0;'>"
        )
    elif logo_b64:
        avatar_html = (
            f"<img src='data:image/png;base64,{logo_b64}' style='width:42px;height:42px;border-radius:50%;"
            f"object-fit:contain;background-color:#0B1730;padding:2px;border:1.5px solid #334155;flex-shrink:0;'>"
        )
    else:
        avatar_html = (
            f"<div style='width:40px;height:40px;border-radius:50%;background-color:{t['secondary']};"
            f"border:2px solid {t['accent_gold']};display:flex;align-items:center;justify-content:center;"
            f"font-weight:800;color:{t['soft_gold']};font-size:0.88rem;flex-shrink:0;'>{_esc(initials)}</div>"
        )
    status_badge = render_status_badge("Online" if is_online else "Offline", "success" if is_online else "danger")
    st.markdown(
        f"<div style='background-color:{t['topbar_navy']};border:1px solid {t['accent_gold']};border-radius:10px;"
        f"padding:8px 10px;margin-bottom:8px;'>"
        f"<div style='display:flex;align-items:center;gap:8px;'>"
        f"{avatar_html}"
        f"<div style='min-width:0;flex:1;'>"
        f"<div style='font-size:0.82rem;font-weight:800;color:{t['text']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
        f"{_esc(display_name)}</div>"
        f"<div style='font-size:0.70rem;color:{t['soft_gold']};font-weight:700;'>{_esc(role)}</div>"
        f"<div style='font-size:0.67rem;color:{t['muted_text']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
        f"{_esc(assigned_scope)}</div>"
        f"</div>"
        f"{status_badge}"
        f"</div></div>",
        unsafe_allow_html=True,
    )


def get_role_navigation_groups(user_role: str, login_role: str = "") -> List[Dict[str, Any]]:
    """
    Returns the 5 clean expandable sidebar navigation groups strictly scoped by user_role and login_role.
    - VISITOR ATTENDANCE appears as a dedicated navigation option independent of Parish Census.
    - SECURITY ACCESS appears ONLY for verified Master Admin.
    - DATA MANAGEMENT appears as a dedicated navigation option.
    - PARISH CENSUS — FAMILY STATUS & REGISTRATION CENTER is restricted to authorized admin users.
    """
    is_master = (user_role in ("Master Admin", "Super Admin")) and (
        not login_role or login_role in ("Master Admin", "Super Admin")
    )
    is_authorized_admin = is_master or (
        user_role in ("Parish Leader", "Parish Leader Admin", "Diocese Admin", "Encoder")
    )
    groups: List[Dict[str, Any]] = [
        {
            "group_id": "group_parish_operations",
            "title": "📁 1. PARISH OPERATIONS & REPORTS",
            "dashboard_page_id": "weekly_report",
            "items": [
                {"page_id": "weekly_report", "label": "Weekly Report & Monitoring"},
                {"page_id": "outreach_visitation", "label": "Visitation, Mission & Remarks"},
                {"page_id": "visitor_attendance", "label": "Visitor & Inactive Attendance"},
            ] + (
                []
                if (not is_master and "HONG" in str(_get_state_dict().get("assigned_parish", "")).upper())
                else [{"page_id": "devotional_dashboard", "label": "Devotional Dashboard"}]
            ),
        },
        {
            "group_id": "group_census_directory",
            "title": "📁 2. CENSUS & MEMBER DIRECTORY",
            "dashboard_page_id": "census_manager",
            "items": (
                [{"page_id": "census_manager", "label": "Parish Census & Family Search"}]
                + (
                    [
                        {"page_id": "add_member", "label": "PARISH CENSUS — FAMILY STATUS & REGISTRATION CENTER"},
                        {"page_id": "additional_census_tools", "label": "ADDITIONAL CENSUS TOOLS & DATA MANAGEMENT"},
                    ]
                    if is_authorized_admin
                    else []
                )
            ),
        },
        {
            "group_id": "group_sacramental_certs",
            "title": "📁 3. SACRAMENTAL CERTIFICATES",
            "dashboard_page_id": "baptismal_portal",
            "items": [
                {"page_id": "baptismal_portal", "label": "Certificate of Baptism"},
            ] + ([{"page_id": "marriage_portal", "label": "Certificate of Marriage"}] if is_master else []),
        },
        {
            "group_id": "group_admin_control",
            "title": "📁 4. ADMIN CONTROL & QUEUE" if is_master else "📁 4. PARISH CRM & INBOX",
            "dashboard_page_id": "master_approval_queue" if is_master else "parish_inbox",
            "items": (
                [
                    {"page_id": "notion_crm", "label": "Church CRM: Visitors & Members"},
                    {"page_id": "parish_inbox", "label": "Parish Inbox & Action Hub"},
                    {"page_id": "security_access", "label": "SECURITY ACCESS"},
                    {"page_id": "data_management", "label": "DATA MANAGEMENT"},
                    {"page_id": "live_activity", "label": "Live Activity & Update Monitor"},
                    {"page_id": "master_approval_queue", "label": "Master Admin Approval Queue"},
                    {"page_id": "announcement_broadcaster", "label": "Announcement Broadcaster"},
                ]
                if is_master
                else [
                    {"page_id": "notion_crm", "label": "Church CRM: Visitors & Members"},
                    {"page_id": "parish_inbox", "label": "Parish Inbox & Action Hub"},
                ]
            ),
        },
        {
            "group_id": "group_community_system",
            "title": "📁 5. COMMUNITY & SYSTEM",
            "dashboard_page_id": "ministry_messenger",
            "items": [
                {"page_id": "event_calendar", "label": "Event Calendar & Birthdays"},
                {"page_id": "ministry_messenger", "label": "Ministry Messenger"},
                {"page_id": "ai_assistant", "label": "CTG Gabay AI"},
                {"page_id": "app_settings", "label": "App Settings & Security"},
            ],
        },
    ]
    return groups


def render_grouped_sidebar_navigation(
    user_role: str,
    login_role: str,
    current_app_mode: str,
    render_parish_report_drive_sync_fn: Optional[Callable[[], None]] = None,
    render_census_directory_tools_fn: Optional[Callable[[], None]] = None,
) -> str:
    """
    Renders the 5 clean expandable navigation groups directly displaying the actual modules.
    - Includes '☁️ Google Drive Sync & Data Controls' inside '📁 1. PARISH OPERATIONS & REPORTS'.
    - Includes '⚙️ ADDITIONAL CENSUS TOOLS & DATA MANAGEMENT' (and Drive/Backup/Download controls)
      inside '📁 2. CENSUS & MEMBER DIRECTORY'.
    Automatically closes the mobile drawer after selecting a module in Mobile Phone Preview.
    """
    groups = get_role_navigation_groups(user_role=user_role, login_role=login_role)
    active_page_id = APP_MODE_TO_PAGE_ID.get(current_app_mode, "home_overview")
    dev_mode = get_active_device_view_mode()

    for grp in groups:
        grp_page_ids = {it["page_id"] for it in grp["items"]}
        is_grp_active = active_page_id in grp_page_ids
        with st.expander(grp["title"], expanded=is_grp_active):
            for it in grp["items"]:
                pid = it["page_id"]
                is_cur = (pid == active_page_id)
                lbl = f"▸ {it['label']}" if is_cur else it["label"]
                if st.button(
                    lbl,
                    key=f"sb_nav_item_{grp['group_id']}_{pid}",
                    use_container_width=True,
                    type="primary" if is_cur else "secondary",
                ):
                    target_mode = PAGE_ID_TO_APP_MODE[pid]
                    if dev_mode == "Mobile Phone Preview":
                        st.session_state["ctg_sidebar_expanded"] = False
                    if target_mode != st.session_state.get("current_nav_page"):
                        st.session_state["current_nav_page"] = target_mode
                        st.rerun()
            _is_master_nav_sb = (user_role in ("Master Admin", "Super Admin")) and (not login_role or login_role in ("Master Admin", "Super Admin"))
            if _is_master_nav_sb and grp["group_id"] == "group_parish_operations" and render_parish_report_drive_sync_fn is not None:
                with st.expander("☁️ Google Drive Sync & Data Controls", expanded=False):
                    render_parish_report_drive_sync_fn()
            if grp["group_id"] == "group_census_directory" and render_census_directory_tools_fn is not None:
                render_census_directory_tools_fn()

    return st.session_state.get("current_nav_page", PAGE_ID_TO_APP_MODE["home_overview"])


def render_sidebar_system_tools(
    is_master: bool,
    is_true_master: bool,
    unread_notif_count: int,
    on_sync_live_data: Callable[[], None],
    render_live_activity_fn: Callable[[], None],
    render_cloud_backup_fn: Callable[[], None],
    render_role_switcher_fn: Callable[[], None],
    render_notifications_fn: Optional[Callable[[], None]] = None,
) -> None:
    """Renders compact grouped System Tools below the 5 main sidebar navigation groups."""
    if st.button("🔄 Sync Live Data", use_container_width=True, key="sb_tool_sync_btn"):
        on_sync_live_data()
        st.rerun()

    if is_master:
        with st.expander("📈 Live Activity Monitor", expanded=False):
            render_live_activity_fn()
        with st.expander("☁️ Cloud Backup", expanded=False):
            render_cloud_backup_fn()

    if is_true_master:
        with st.expander("👥 Admin/Parish Switcher", expanded=False):
            render_role_switcher_fn()


def render_module_dashboard(
    title: str,
    subtitle: str,
    breadcrumbs: List[str],
    scope_label: str,
    ph_datetime_str: str,
    metrics: List[Tuple[str, Any, str, str]],
    actions: List[Dict[str, str]],
    recent_items: Optional[List[Dict[str, Any]]] = None,
    future_modules: Optional[List[str]] = None,
) -> None:
    """Fallback direct module launcher."""
    render_breadcrumbs(breadcrumbs)
    render_dashboard_header(
        title=title,
        subtitle=subtitle,
        scope_label=scope_label,
        ph_datetime_str=ph_datetime_str,
    )
    if actions:
        a_cols = st.columns(min(3, len(actions)))
        for idx, act in enumerate(actions):
            with a_cols[idx % len(a_cols)]:
                render_quick_action_card(
                    title=act["title"],
                    description=act["description"],
                    button_label=act["button_label"],
                    key=f"mod_dash_act_{act['target_page_id']}_{idx}",
                    on_click_page=PAGE_ID_TO_APP_MODE.get(act["target_page_id"]),
                    badge_text=act.get("badge", ""),
                )


def _render_responsive_metrics_grid(metrics_list: List[Tuple[str, Any, str, str]], dev_mode: str) -> None:
    """Renders KPI metric cards using a column count adapted to Desktop (6), Tablet (2), or Mobile Phone (1)."""
    if dev_mode == "Mobile Phone Preview":
        for lbl, val, sub, tone in metrics_list:
            render_metric_card(lbl, val, sub, tone)
    elif dev_mode == "Tablet Preview":
        for i in range(0, len(metrics_list), 2):
            cols = st.columns(2)
            for j, (lbl, val, sub, tone) in enumerate(metrics_list[i:i + 2]):
                with cols[j]:
                    render_metric_card(lbl, val, sub, tone)
    else:
        cols = st.columns(len(metrics_list))
        for j, (lbl, val, sub, tone) in enumerate(metrics_list):
            with cols[j]:
                render_metric_card(lbl, val, sub, tone)


def _render_responsive_quick_actions_grid(cards_list: List[Tuple[str, str, str, str, str]], dev_mode: str, key_prefix: str) -> None:
    """Renders Quick Access cards adapted to Desktop (multi-column), Tablet (2-column), or Mobile Phone (1-column)."""
    if dev_mode == "Mobile Phone Preview":
        for q_t, q_d, q_btn, q_pid, q_b in cards_list:
            render_quick_action_card(
                title=q_t,
                description=q_d,
                button_label=q_btn,
                key=f"{key_prefix}_{q_pid}",
                on_click_page=PAGE_ID_TO_APP_MODE[q_pid],
                badge_text=q_b,
            )
    elif dev_mode == "Tablet Preview":
        for i in range(0, len(cards_list), 2):
            cols = st.columns(2)
            for j, (q_t, q_d, q_btn, q_pid, q_b) in enumerate(cards_list[i:i + 2]):
                with cols[j]:
                    render_quick_action_card(
                        title=q_t,
                        description=q_d,
                        button_label=q_btn,
                        key=f"{key_prefix}_{q_pid}",
                        on_click_page=PAGE_ID_TO_APP_MODE[q_pid],
                        badge_text=q_b,
                    )
    else:
        row_size = 5 if len(cards_list) == 5 else 4
        for i in range(0, len(cards_list), row_size):
            chunk = cards_list[i:i + row_size]
            cols = st.columns(len(chunk))
            for j, (q_t, q_d, q_btn, q_pid, q_b) in enumerate(chunk):
                with cols[j]:
                    render_quick_action_card(
                        title=q_t,
                        description=q_d,
                        button_label=q_btn,
                        key=f"{key_prefix}_{q_pid}",
                        on_click_page=PAGE_ID_TO_APP_MODE[q_pid],
                        badge_text=q_b,
                    )


def render_master_admin_dashboard(
    dashboard_data: Dict[str, Any],
    ph_datetime_str: str,
    logo_b64: str,
    selected_ai_model: str,
    messenger_count: int,
    render_leadership_and_parishes_fn: Callable[[], None],
    backup_csv_bytes: Optional[bytes] = None,
) -> None:
    """
    Comprehensive Executive Master Admin Dashboard (All 10 Parishes Global Oversight).
    Adapts the entire page layout dynamically to Desktop Preview, Tablet Preview, or Mobile Phone Preview.
    """
    t = DESIGN_TOKENS
    d = dashboard_data
    dev_mode = get_active_device_view_mode()
    render_breadcrumbs(["CTG Ministries Database", "Master Admin Dashboard — All 10 Parishes (Global)"])

    logo_html = (
        f"<img src='data:image/png;base64,{logo_b64}' alt='CTG Logo' "
        f"style='width:58px;height:58px;border-radius:50%;object-fit:contain;background-color:#0B1730;padding:3px;border:1.5px solid #334155;box-shadow:0 3px 10px rgba(0,0,0,0.35);flex-shrink:0;' />"
        if logo_b64
        else f"<div style='width:54px;height:54px;border-radius:50%;background-color:{t['primary']};"
             f"border:2.5px solid {t['accent_gold']};display:flex;align-items:center;justify-content:center;"
             f"font-weight:900;color:{t['soft_gold']};font-size:1.0rem;flex-shrink:0;'>CTG</div>"
    )

    # 1. Executive Welcome Banner
    st.markdown(
        f"<div style='background-color:{t['topbar_navy']};border:1.5px solid {t['accent_gold']};"
        f"border-radius:12px;padding:14px 16px;margin-bottom:12px;"
        f"display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;'>"
        f"<div style='display:flex;align-items:center;gap:12px;min-width:210px;flex:1;'>"
        f"{logo_html}"
        f"<div>"
        f"<div style='font-size:0.72rem;font-weight:800;color:{t['soft_gold']};text-transform:uppercase;letter-spacing:0.06em;'>"
        f"Church of the Temple of God &bull; Executive Administration</div>"
        f"<div style='font-size:1.10rem;font-weight:800;color:{t['text']};line-height:1.2;'>"
        f"CTG Ministries Database — Master Admin Dashboard</div>"
        f"<div style='font-size:0.79rem;color:{t['muted_text']};margin-top:3px;'>"
        f"Building a Stronger Church Community &bull; Full Global Oversight Across All 10 Parishes</div>"
        f"</div></div>"
        f"<div style='text-align:right;'>"
        f"{render_status_badge('Master Admin • All 10 Parishes', 'gold')}"
        f"<div style='font-size:0.74rem;color:#34D399;font-weight:700;margin-top:4px;'>"
        f"● {d.get('online_leaders_count', 1)} Administrator(s) Online</div>"
        f"<div style='font-size:0.69rem;color:{t['muted_text']};margin-top:2px;'>{_esc(ph_datetime_str)}</div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )

    # 2–7. Six Executive KPI Cards (Responsive to Desktop / Tablet / Mobile Phone)
    kpi_items = [
        ("Total Members", f"{d.get('tot_members', 0):,}", f"Active: {d.get('active_members', 0):,}", "info"),
        ("Total Families", f"{d.get('tot_families', 0):,}", "Unique Family IDs", "gold"),
        ("Total Parishes", len(d.get("allowed_parishes", [])), f"{d.get('online_leaders_count', 1)} Online in System", "gold"),
        ("Weekly Reports", d.get("weekly_completed", 0), "Verified Submissions", "success"),
        ("Pending Approvals", d.get("pending_approvals", 0), "Master Approval Queue", "warning"),
        ("Unread Notifications", d.get("unread_notifs", 0), "Live System Alerts", "info"),
    ]
    _render_responsive_metrics_grid(kpi_items, dev_mode)

    # 9. Leadership and Administrator Monitoring
    st.markdown("#### 👑 CTG Executive Leadership & Our 10 Parishes — Parish Leader Admins")
    render_leadership_and_parishes_fn()

    # 12. Quick Access Cards for the Five Major Application Groups
    st.markdown("#### ⚡ Quick Access — Six Ministry Module Groups")
    group_cards = [
        ("1. Parish Operations & Reports", "Weekly reports, Sabbath attendance, visitation & mission.", "Open Module", "weekly_report", "Operations"),
        ("2. Visitor & Inactive Attendance (All 10 Parishes)", "Summary Records for Visitors Attendance and Inactive Attendance across all parishes.", "Open Visitor & Inactive Attendance", "visitor_attendance", "Visitors & Inactive"),
        ("2c. Devotional Dashboard (9 PH Parishes)", "7-slot Devotional & Prayer Meeting Log, Standard Template & Image/Excel Upload.", "Open Devotional Dashboard", "devotional_dashboard", "Devotional"),
        ("3. Parish Census & Family Status", "10-parish family directory & Family Status Registration Center.", "Open Family Status Center", "add_member", "Census"),
        ("4. Sacramental Certificates", "Baptismal & Master Marriage certificate registries.", "Open Sacraments", "baptismal_portal", "Sacraments"),
        ("5. Security Access (Master Admin)", "Manage Parish Leader Admin accounts, permissions & audit logs.", "Open Security Access", "security_access", "Security"),
        ("6. Data Management Center", "Panels A–E: Census, Sacramental, Visitors, Reports & Backups.", "Open Data Management", "data_management", "Data Center"),
        ("7. Event Calendar & Birthdays", "Monthly church events & live member birthdays across all 10 parishes.", "Open Calendar & Birthdays", "event_calendar", "Calendar"),
    ]
    _render_responsive_quick_actions_grid(group_cards, dev_mode, "master_dash_grp")

    # 8, 10, 11. Parish Activity Overview, System Health & Backup Status, and Recent Administrative Activities
    if dev_mode == "Mobile Phone Preview":
        st.markdown("#### 📊 Parish Activity Overview (All 10 Parishes)")
        parish_rows = d.get("parish_breakdown_rows", [])
        if parish_rows:
            st.dataframe(parish_rows, use_container_width=True, hide_index=True)
        st.markdown("#### 🛡️ System Health & Backup Status")
        st.markdown(
            f"<div class='ctg-ui-card' style='margin-bottom:10px;'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>"
            f"<strong style='color:{t['text']};font-size:0.86rem;'>Enterprise Security &amp; Cloud Sync</strong>"
            f"{render_status_badge('Healthy', 'success')}</div>"
            f"<div style='font-size:0.76rem;color:{t['muted_text']};line-height:1.5;'>"
            f"&bull; <b>RBAC &amp; Vault:</b> PBKDF2-SHA256 + AES-CTR-256<br>"
            f"&bull; <b>AI Engine:</b> <code>{_esc(selected_ai_model)}</code> &bull; <b>Messenger:</b> <b>{messenger_count}</b> msgs"
            f"</div></div>",
            unsafe_allow_html=True,
        )
        if backup_csv_bytes:
            st.download_button(
                label="📥 Download Master CSV Backup",
                data=backup_csv_bytes,
                file_name="CTG_Master_Admin_Backup.csv",
                mime="text/csv",
                use_container_width=True,
                key="master_dash_csv_backup_btn",
            )
        st.markdown("#### 🕒 Recent Administrative Activities")
        render_activity_feed(d.get("recent_feed", []), empty_text="No recent administrative activities.")
    else:
        col_ov, col_sys = st.columns([1.35, 1])
        with col_ov:
            st.markdown("#### 📊 Parish Activity Overview (All 10 Parishes)")
            parish_rows = d.get("parish_breakdown_rows", [])
            if parish_rows:
                st.dataframe(parish_rows, use_container_width=True, hide_index=True)
            else:
                st.info("No parish census rows loaded yet.")
        with col_sys:
            st.markdown("#### 🛡️ System Health & Backup Status")
            st.markdown(
                f"<div class='ctg-ui-card' style='margin-bottom:10px;'>"
                f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>"
                f"<strong style='color:{t['text']};font-size:0.88rem;'>Enterprise Security &amp; Cloud Sync</strong>"
                f"{render_status_badge('Healthy', 'success')}"
                f"</div>"
                f"<div style='font-size:0.78rem;color:{t['muted_text']};line-height:1.5;'>"
                f"&bull; <b>Authentication &amp; RBAC:</b> 5-Tier Server-Side Enforcement Active<br>"
                f"&bull; <b>Vault Cryptography:</b> PBKDF2-HMAC-SHA256 + AES-CTR-256<br>"
                f"&bull; <b>Active AI Engine:</b> <code>{_esc(selected_ai_model)}</code><br>"
                f"&bull; <b>Ministry Messenger Inbox:</b> <b>{messenger_count}</b> visible messages"
                f"</div></div>",
                unsafe_allow_html=True,
            )
            if backup_csv_bytes:
                st.download_button(
                    label="📥 Download Master CSV Backup",
                    data=backup_csv_bytes,
                    file_name="CTG_Master_Admin_Backup.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="master_dash_csv_backup_btn",
                )
            st.markdown("#### 🕒 Recent Administrative Activities")
            render_activity_feed(d.get("recent_feed", []), empty_text="No recent administrative activities.")


def render_leaders_admin_dashboard(
    dashboard_data: Dict[str, Any],
    leader_name: str,
    leader_title: str,
    diocese_head_name: str,
    diocese_scope_title: str,
    ph_datetime_str: str,
    logo_b64: str,
    announcements: List[Dict[str, Any]],
) -> None:
    """
    Dedicated Leaders Admin Dashboard for the 9 Parish Leader Admins, Hongkong Leader,
    and Diocese Head Admins. Adapts cleanly across Desktop, Tablet, and Mobile Phone views.
    """
    t = DESIGN_TOKENS
    d = dashboard_data
    dev_mode = get_active_device_view_mode()
    scope_lbl = d.get("scope_label", "Assigned Parish")
    render_breadcrumbs(["CTG Ministries Database", f"Leaders Admin Dashboard — {scope_lbl}"])

    logo_html = (
        f"<img src='data:image/png;base64,{logo_b64}' alt='CTG Logo' "
        f"style='width:56px;height:56px;border-radius:50%;object-fit:contain;background-color:#0B1730;padding:3px;border:1.5px solid #334155;box-shadow:0 3px 10px rgba(0,0,0,0.35);flex-shrink:0;' />"
        if logo_b64
        else f"<div style='width:52px;height:52px;border-radius:50%;background-color:{t['primary']};"
             f"border:2px solid {t['accent_gold']};display:flex;align-items:center;justify-content:center;"
             f"font-weight:900;color:{t['soft_gold']};font-size:0.95rem;flex-shrink:0;'>CTG</div>"
    )

    # 1, 2, 3. Welcome Message + Assigned Parish / Region Coverage Hero Card
    st.markdown(
        f"<div style='background-color:{t['topbar_navy']};border:1.5px solid {t['accent_gold']};"
        f"border-radius:12px;padding:14px 16px;margin-bottom:12px;"
        f"display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;'>"
        f"<div style='display:flex;align-items:center;gap:12px;min-width:210px;flex:1;'>"
        f"{logo_html}"
        f"<div>"
        f"<div style='font-size:0.72rem;font-weight:800;color:{t['soft_gold']};text-transform:uppercase;letter-spacing:0.06em;'>"
        f"Church of the Temple of God &bull; Parish Leadership Workspace</div>"
        f"<div style='font-size:1.04rem;font-weight:800;color:{t['text']};line-height:1.2;'>"
        f"Welcome, {_esc(leader_name)}</div>"
        f"<div style='font-size:0.79rem;color:{t['muted_text']};margin-top:3px;'>"
        f"Role: <strong style='color:{t['soft_gold']};'>{_esc(leader_title)}</strong> &bull; "
        f"Coverage: <strong style='color:{t['text']};'>{_esc(scope_lbl)}</strong> &bull; "
        f"Oversight: {_esc(diocese_head_name)} ({_esc(diocese_scope_title)})</div>"
        f"</div></div>"
        f"<div style='text-align:right;'>"
        f"{render_status_badge(scope_lbl, 'gold')}"
        f"<div style='font-size:0.73rem;color:#34D399;font-weight:700;margin-top:4px;'>"
        f"● Sabbath Worship Day: Saturday</div>"
        f"<div style='font-size:0.69rem;color:{t['muted_text']};margin-top:2px;'>{_esc(ph_datetime_str)}</div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )

    # 4, 5, 6, 9. Six Parish-Scoped KPI Cards
    kpi_items = [
        ("Parish Families", f"{d.get('tot_families', 0):,}", "Registered Family Heads", "gold"),
        ("Parish Members", f"{d.get('tot_members', 0):,}", f"Active: {d.get('active_members', 0):,}", "info"),
        ("Adults & Seniors", f"{d.get('active_adults_seniors', 0):,}", "Active Adult/Senior Base", "success"),
        ("Youth & Kids", f"{d.get('active_youth_kids', 0):,}", "Active Youth/Children", "success"),
        ("Weekly Reports", d.get("weekly_completed", 0), "Completed Parish Reports", "gold"),
        ("Pending Tasks", d.get("pending_approvals", 0), f"Notifications: {d.get('scoped_notif_count', 0)}", "warning"),
    ]
    _render_responsive_metrics_grid(kpi_items, dev_mode)

    # 8. Quick Access to Permitted Leader Modules
    st.markdown("#### ⚡ Quick Access — Permitted Parish Modules")
    permitted_cards = [
        ("Weekly Report & Monitoring", "Submit or verify your parish Sabado attendance and passing ministry areas.", "Open Weekly Reports", "weekly_report", "Operations"),
        ("Visitation, Mission & Remarks", "Record 10-family House Visitation, Missionary Work, and Indoctrination.", "Open Outreach & Remarks", "outreach_visitation", "Outreach"),
        ("Visitor & Inactive Attendance (Assigned Parish)", "Summary Records for Visitors Attendance and Inactive Attendance in your parish.", "Open Visitor & Inactive Attendance", "visitor_attendance", "Visitors & Inactive"),
        ("Devotional Dashboard (9 PH Parishes)", "Submit 7-slot Devotional & Prayer Meeting Log via Standard Template or Image/Excel Upload.", "Open Devotional Dashboard", "devotional_dashboard", "Devotional"),
        ("Parish Census & Family Search", "View and manage families, member statuses, and age categories in your parish.", "Open Parish Census", "census_manager", "Census"),
        ("Family Status & Registration Center", "Encode new parish families/members via form OCR, grouped family insert, or manual entry.", "Open Registration Center", "add_member", "Registration"),
        ("Church CRM: Visitors & Members", "Manage parish visitors, inquiries, and member follow-ups via Google Drive / Google Forms.", "Open Church CRM", "notion_crm", "CRM"),
        ("Certificate of Baptism", "Submit new parish baptisms and request or print certified baptismal copies.", "Open Baptismal Portal", "baptismal_portal", "Sacraments"),
        ("Parish Inbox & Action Hub", "Respond to prayer requests, church inquiries, and counselling assigned to your parish.", "Open Parish Inbox", "parish_inbox", "Tasks"),
        ("Event Calendar & Birthdays", "View church-wide & parish events plus member birthdays with greetings.", "Open Calendar & Birthdays", "event_calendar", "Calendar"),
    ]
    _render_responsive_quick_actions_grid(permitted_cards, dev_mode, "ldr_dash_qa")

    # 3, 7, 9, 10. Assigned Parish Summary, Important Announcements & Recent Parish Activities
    if dev_mode == "Mobile Phone Preview":
        st.markdown(f"#### 🏛️ Assigned Parish Summary ({_esc(scope_lbl)})")
        parish_rows = d.get("parish_breakdown_rows", [])
        if parish_rows:
            st.dataframe(parish_rows, use_container_width=True, hide_index=True)
        st.markdown("#### 📢 Important Church Announcements")
        if announcements:
            for ann in announcements[:4]:
                st.markdown(
                    f"<div class='ctg-ui-card' style='border-left:4px solid {t['accent_gold']};margin-bottom:8px;'>"
                    f"<strong style='color:{t['soft_gold']};font-size:0.82rem;'>{_esc(ann.get('sender', 'MASTER ADMIN'))}</strong> "
                    f"<span style='color:{t['muted_text']};font-size:0.69rem;'>({_esc(ann.get('timestamp', ''))})</span>"
                    f"<div style='color:{t['text']};font-size:0.80rem;margin-top:3px;'>{_esc(ann.get('text', ''))}</div></div>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("No new church-wide broadcast announcements at this time.")
        st.markdown("#### 🕒 Recent Parish Activities & Notifications")
        render_activity_feed(d.get("recent_feed", []), empty_text="No recent activities or notifications for your assigned parish scope.")
    else:
        c_left, c_right = st.columns([1.2, 1.0])
        with c_left:
            st.markdown(f"#### 🏛️ Assigned Parish Summary ({_esc(scope_lbl)})")
            parish_rows = d.get("parish_breakdown_rows", [])
            if parish_rows:
                st.dataframe(parish_rows, use_container_width=True, hide_index=True)
            st.markdown("#### 📢 Important Church Announcements")
            if announcements:
                for ann in announcements[:4]:
                    st.markdown(
                        f"<div class='ctg-ui-card' style='border-left:4px solid {t['accent_gold']};margin-bottom:8px;'>"
                        f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                        f"<strong style='color:{t['soft_gold']};font-size:0.84rem;'>{_esc(ann.get('sender', 'MASTER ADMIN'))}</strong>"
                        f"<span style='color:{t['muted_text']};font-size:0.71rem;'>{_esc(ann.get('timestamp', ''))}</span>"
                        f"</div>"
                        f"<div style='color:{t['text']};font-size:0.82rem;margin-top:4px;'>{_esc(ann.get('text', ''))}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.info("No new church-wide broadcast announcements at this time.")
        with c_right:
            st.markdown("#### 🕒 Recent Parish Activities & Notifications")
            render_activity_feed(
                d.get("recent_feed", []),
                empty_text="No recent activities or notifications for your assigned parish scope.",
            )

# ==============================================================================
# WEEKLY REPORT & MONITORING — MOBILE-FIRST RESPONSIVE UI HELPERS (fix39)
# ==============================================================================
class _ResponsiveTabSlot:
    """Context manager for a single section in Mobile dropdown mode (only executes active section body)."""

    def __init__(self, active: bool):
        self.active = bool(active)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


def build_responsive_weekly_tab_router(
    desktop_labels: List[str],
    mobile_short_labels: List[str],
    dev_mode: str,
    key_prefix: str = "pwr_mob_section_nav",
) -> Tuple[List[Any], Optional[int]]:
    """
    Returns (tab_containers, active_mobile_index):
    - Desktop Preview: returns native `st.tabs(desktop_labels)` and `None` (all tabs rendered normally).
    - Mobile Phone Preview: renders a compact dropdown selectbox with short labels and returns
      `(slots, active_idx)` so only the selected section is rendered without horizontal tab overflow.
    - Tablet Preview: uses native `st.tabs(mobile_short_labels)` for compact, clean tablet tabs.
    """
    if st is None:
        return ([_ResponsiveTabSlot(i == 0) for i in range(len(desktop_labels))], 0)

    if dev_mode == "Mobile Phone Preview":
        short_opts = list(mobile_short_labels) if len(mobile_short_labels) == len(desktop_labels) else list(desktop_labels)
        state = _get_state_dict()
        w_key = f"{key_prefix}_select"
        if state.get(w_key) not in short_opts:
            state[w_key] = short_opts[0]
        picked_lbl = st.selectbox(
            "📌 Pumili ng Weekly Report Section:",
            short_opts,
            key=w_key,
        )
        active_idx = short_opts.index(picked_lbl) if picked_lbl in short_opts else 0
        slots = [_ResponsiveTabSlot(i == active_idx) for i in range(len(desktop_labels))]
        return slots, active_idx

    if dev_mode == "Tablet Preview":
        tab_lbls = list(mobile_short_labels) if len(mobile_short_labels) == len(desktop_labels) else list(desktop_labels)
        return list(st.tabs(tab_lbls)), None

    return list(st.tabs(desktop_labels)), None


def compute_weekly_monitoring_kpi_stats(
    db_records: Dict[str, Any],
    parishes: List[str],
    month_name: str,
    active_weeks: List[str],
    is_completed_fn: Callable[[Any], bool],
    is_no_report_fn: Callable[[Any], bool],
    is_church_event_fn: Callable[[Any], bool],
) -> Dict[str, int]:
    """
    Computes live Weekly Monitoring KPI counts strictly from real database records (zero hardcoded values):
    - submitted: completed weekly report records
    - pending: open/unsubmitted parish-week slots (excluding Church Events & No Report)
    - verified: submitted reports that passed manual verification or have synced/verified status
    - requiring_correction: reports marked No Report, needing correction, or flagged
    """
    submitted = 0
    pending = 0
    verified = 0
    requiring_correction = 0
    total_slots = 0

    m_up = str(month_name or "").upper().strip()
    for p in (parishes or []):
        p_up = str(p or "").upper().strip()
        for wk in (active_weeks or []):
            rec = (db_records or {}).get(f"{p_up}__{m_up}__{wk}", {})
            if is_church_event_fn(rec):
                continue
            total_slots += 1
            if is_no_report_fn(rec):
                requiring_correction += 1
                continue
            if is_completed_fn(rec):
                submitted += 1
                v_stat = str(rec.get("verification_status", "") or "").strip().lower()
                is_ver = bool(rec.get("is_verified")) or bool(rec.get("verified_by")) or ("verif" in v_stat) or ("approv" in v_stat) or bool(rec.get("drive_synced")) or bool(rec.get("saved_by"))
                needs_fix = ("correct" in v_stat) or ("reject" in v_stat) or ("flag" in v_stat) or bool(rec.get("needs_correction"))
                if needs_fix:
                    requiring_correction += 1
                elif is_ver:
                    verified += 1
            else:
                pending += 1

    return {
        "total_slots": total_slots,
        "submitted": submitted,
        "pending": pending,
        "verified": verified,
        "requiring_correction": requiring_correction,
    }


def render_weekly_monitoring_summary_cards(
    stats: Dict[str, int],
    dev_mode: str,
    scope_label: str = "",
) -> None:
    """Renders responsive Weekly Monitoring KPI summary cards (1-col Mobile, 2x2 Tablet, 4-col Desktop)."""
    if st is None:
        return
    tot = max(1, int(stats.get("total_slots", 0)))
    sub = int(stats.get("submitted", 0))
    pend = int(stats.get("pending", 0))
    ver = int(stats.get("verified", 0))
    corr = int(stats.get("requiring_correction", 0))

    cards = [
        ("Reports Submitted", f"{sub} / {tot}", f"{int(round((sub / tot) * 100))}% completion", "info"),
        ("Pending Reports", f"{pend}", "Awaiting submission", "warning" if pend > 0 else "success"),
        ("Reports Verified", f"{ver}", "Verified & synced", "success"),
        ("Requiring Correction", f"{corr}", "No Report / flagged", "danger" if corr > 0 else "success"),
    ]
    if scope_label:
        st.caption(f"📊 **Live Weekly Monitoring Summary** — `{scope_label}`")
    if dev_mode == "Mobile Phone Preview":
        for lbl, val, sub_t, tone in cards:
            render_metric_card(lbl, val, sub_t, tone)
    elif dev_mode == "Tablet Preview":
        for i in range(0, len(cards), 2):
            cols = st.columns(2)
            for j, (lbl, val, sub_t, tone) in enumerate(cards[i:i + 2]):
                with cols[j]:
                    render_metric_card(lbl, val, sub_t, tone)
    else:
        cols = st.columns(4)
        for j, (lbl, val, sub_t, tone) in enumerate(cards):
            with cols[j]:
                render_metric_card(lbl, val, sub_t, tone)


def render_attendance_summary_cards(
    adults_count: int,
    youths_count: int,
    kids_count: int,
    visitors_count: int,
    dev_mode: str,
    is_hongkong: bool = False,
) -> None:
    """Renders responsive attendance breakdown cards (Adults, Youths, Kids, Visitors, Total Attendance)."""
    if st is None:
        return
    a_v = max(0, int(adults_count or 0))
    y_v = 0 if is_hongkong else max(0, int(youths_count or 0))
    k_v = 0 if is_hongkong else max(0, int(kids_count or 0))
    v_v = max(0, int(visitors_count or 0))
    tot_v = a_v + y_v + k_v + v_v

    items = (
        [
            ("🧑 Adults / OFW", a_v, "Active Mass Attendance", "info"),
            ("👋 Visitors", v_v, "Guests & First-Timers", "warning"),
            ("📊 Total Attendance", tot_v, "Combined Total", "success"),
        ]
        if is_hongkong
        else [
            ("🧑 Adults", a_v, "Mass Adults (A)", "info"),
            ("👦 Youths", y_v, "Mass Youth (Y)", "info"),
            ("🧒 Kids", k_v, "Kids Fellowship (K)", "info"),
            ("👋 Visitors", v_v, "Guests / Visitors", "warning"),
            ("📊 Total Attendance", tot_v, "Adults+Youth+Kids+Vis", "success"),
        ]
    )
    if dev_mode == "Mobile Phone Preview":
        for lbl, val, sub_t, tone in items:
            render_metric_card(lbl, val, sub_t, tone)
    elif dev_mode == "Tablet Preview":
        for i in range(0, len(items), 2):
            chunk = items[i:i + 2]
            cols = st.columns(len(chunk))
            for j, (lbl, val, sub_t, tone) in enumerate(chunk):
                with cols[j]:
                    render_metric_card(lbl, val, sub_t, tone)
    else:
        cols = st.columns(len(items))
        for j, (lbl, val, sub_t, tone) in enumerate(items):
            with cols[j]:
                render_metric_card(lbl, val, sub_t, tone)


def render_weekly_report_mobile_cards(
    rows: List[Dict[str, Any]],
    primary_key: str = "Parokya",
    status_key: str = "Status",
    empty_text: str = "Wala pang naitalang report para sa napiling filter.",
) -> None:
    """Renders tabular weekly monitoring/history rows as clean, overflow-free mobile cards."""
    if st is None:
        return
    if not rows:
        st.info(empty_text)
        return
    t = DESIGN_TOKENS
    for row in rows:
        if not isinstance(row, dict):
            continue
        title_val = str(row.get(primary_key) or row.get("Parish") or row.get("Ministry Area") or "Record").strip()
        status_val = str(row.get(status_key) or "").strip()
        st_low = status_val.lower()
        tone = "success" if any(k in st_low for k in ("done", "complete", "verif", "pass", "✅", "🟢")) else (
            "danger" if any(k in st_low for k in ("no report", "fail", "miss", "❌", "🔴")) else (
                "warning" if any(k in st_low for k in ("pending", "⏳", "correct")) else "info"
            )
        )
        badge_html = render_status_badge(status_val, tone) if status_val else ""
        details_html = ""
        for k, v in row.items():
            if k in (primary_key, status_key):
                continue
            v_str = str(v if v is not None else "").strip()
            if not v_str:
                continue
            details_html += (
                f"<div style='display:flex;justify-content:space-between;gap:8px;padding:3px 0;"
                f"border-bottom:1px solid rgba(51,65,85,0.45);font-size:0.80rem;'>"
                f"<span style='color:{t['muted_text']};font-weight:600;'>{_esc(k)}</span>"
                f"<span style='color:{t['text']};font-weight:700;text-align:right;'>{_esc(v_str)}</span>"
                f"</div>"
            )
        st.markdown(
            f"<div class='ctg-ui-card' style='margin-bottom:8px;border-left:3px solid #3B82F6;'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;'>"
            f"<strong style='color:{t['text']};font-size:0.90rem;'>{_esc(title_val)}</strong>"
            f"{badge_html}"
            f"</div>"
            f"{details_html}"
            f"</div>",
            unsafe_allow_html=True,
        )
