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
baptismal/config.py — Configuration, Official 9 Parishes (Hong Kong Excluded) & Theme Palette
=============================================================================================
IMPORTANT RULE:
Only the 9 official Philippine parishes are included in the Baptismal System.
Hong Kong Parish is strictly excluded from all parish dashboards, parish admin
accounts, new registration options, and operational parish reporting.
"""

import json
import os
import re
from typing import Any, Dict, List

# Church-inspired Navy, White, and Gold Theme Palette
THEME_NAVY = "#0F2C59"
THEME_NAVY_DARK = "#091B38"
THEME_GOLD = "#D4AF37"
THEME_GOLD_SOFT = "#F6E7B2"
THEME_WHITE = "#FFFFFF"
THEME_SLATE_BG = "#F8FAFC"

# Verified CTG Baptismal Google Drive Folder & Workbook IDs
DEFAULT_BAPTISMAL_ROOT_FOLDER_ID = "1A_KW6rioDjckR_b9eU5A4eFVJAMx6o7e"
DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID = "1GrO8Vpolg8KiHHWRoU1jlLv1iVtFR5Ic"

KNOWN_BAPTISMAL_SUBFOLDER_IDS: Dict[str, str] = {
    "BOOK 1": "1Y3xyOXC0MOuqtDnN1_Sn0yQIEXGb0KWV",
    "BOOK 2": "1LEwh-KS6JNemDb_uB9t7yC07p9SppKcr",
    "BOOK 3": "127B4WBu7Ul8m1q9VfvnTNupgkq1w6h1U",
    "BOOK 4": "1exIOAHbl7euuFi-09dA1a5jvicRh0AKT",
    "BOOK 5": "1lFo5AoPuahzz2TSiVTZzL8wxBmbzoP-e",
    "BOOK 6": "1My30CY_kza_uxLvOCESNxzdtN7GJi_8j",
    "BOOK 7": "1H6S1K2jBDdJKJHCD0TPfnsR3Hflc5sDH",
    "BOOK 8": "1Ub96sqG36FJh43XKbwzFnu2QgcXZupub",
    "BOOK 9": "1teyYxH4ZHC08u9WEYVzmXjcMw7EGzeSK",
    "NEW BAPTISM IMAGES": "1NF0xcDbN3AFXFqXHgMqMgyVV4WntfLkn",
    "BAPTISMAL CERTIFICATE TEMPLATE": "13OpZIUB40bMRmDOmCSsaosxLF_U1vibM",
    "GENERATED CERTIFICATES": "1IsoSJ4ZCaKcFk_KI3CNfFY5e6hHK24U3",
    "CERTIFICATE REQUESTS": "1hIlmtf8SZEOkK25GcX8ukc-tWeu-oJ_5",
}

# Official 2027 Google Drive Baptismal Certificate Templates (Replaced all legacy templates)
OFFICIAL_2027_BAPTISMAL_DRIVE_TEMPLATES: Dict[str, Dict[str, str]] = {
    "TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT": {
        "label": "1. Official Sacramental Baptismal Registry as of 2027 (A4 Portrait — Default)",
        "drive_file_id": "1RWLqPzY5w3egKmTyC1W2YTr4oDrBQJTt",
        "drive_url": "https://drive.google.com/file/d/1RWLqPzY5w3egKmTyC1W2YTr4oDrBQJTt/view?usp=drive_link",
        "example_drive_file_id": "1UorYZ0-ldHMETq7rx7qyAo_bYaP7Il3A",
        "example_drive_url": "https://drive.google.com/file/d/1UorYZ0-ldHMETq7rx7qyAo_bYaP7Il3A/view?usp=drive_link",
        "folder_id": "13OpZIUB40bMRmDOmCSsaosxLF_U1vibM",
        "orientation": "PORTRAIT",
        "local_bg": "templates/assets/baptismal_2027_registry_portrait_bg.png",
    },
    "TEMPLATE_2027_CERTIFICATION_LANDSCAPE": {
        "label": "2. Certification of Baptismal as of 2027 (A4 Landscape — Bishop Certification)",
        "drive_file_id": "1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV",
        "drive_url": "https://drive.google.com/file/d/1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV/view?usp=drive_link",
        "folder_id": "1IsoSJ4ZCaKcFk_KI3CNfFY5e6hHK24U3",
        "orientation": "LANDSCAPE",
        "local_bg": "templates/assets/baptismal_2027_certification_landscape_bg.png",
    },
}

# Verified 1-to-1 Epson Scan Mapping in BOOK 9 (1teyYxH4ZHC08u9WEYVzmXjcMw7EGzeSK)
# Pre-verified Google Drive Scanned Book Image File IDs for instant 0ms lookup
VERIFIED_RECORD_DRIVE_IMAGE_MAP: Dict[str, Dict[str, str]] = {
    "HIST-00001": {"book_folder": "BOOK 1", "page_number": "1", "filename": "Marlou De Leon BC_001.jpeg", "drive_id": "1_ojB6n5JMToei9Bd5PUtIZXVJUEiSGG0"},
    "HIST-00084": {"book_folder": "BOOK 1", "page_number": "84", "filename": "Marlou De Leon BC_084.jpeg", "drive_id": "141-4YezL0x4BRPCYXnGG55sgjVoChPec"},
    "HIST-00125": {"book_folder": "BOOK 1", "page_number": "125", "filename": "Virginia Cavinta BC_125.jpeg", "drive_id": "1RrxUD_qjITLMpSQXvYw2Pym01HPeLT4z"},
    "HIST-00126": {"book_folder": "BOOK 1", "page_number": "126", "filename": "Violeta Abubo BC_126.jpeg", "drive_id": "1vqscaGs8UIkJVDeU-NssLImEHUYgxi_5"},
    "HIST-00137": {"book_folder": "BOOK 1", "page_number": "137", "filename": "Victor Sobrepena BC_137.jpeg", "drive_id": "1kIR03CgXRR46Mk3m2R1gkgrqTOOgUwmB"},
    "HIST-00165": {"book_folder": "BOOK 1", "page_number": "165", "filename": "Victoriano Manuel Jr BC_165.jpeg", "drive_id": "1qQAvsJpH7p4XkuVkt97TibjXPXSV7DHa"},
    "HIST-00201": {"book_folder": "BOOK 1", "page_number": "201", "filename": "Tita Estalilla BC_201.jpeg", "drive_id": "1tHvKrBUImpLcrKFs9_OylSwoEjVG26k1"},
    "HIST-00217": {"book_folder": "BOOK 1", "page_number": "217", "filename": "Virginia Dulay BC_217.jpeg", "drive_id": "1SRpwZMuGXgx28fjboC4Pd94QA4xyoknK"},
    "HIST-00244": {"book_folder": "BOOK 1", "page_number": "244", "filename": "Viginia Mapili BC_244.jpeg", "drive_id": "1vY-XUTgT7EqDDkF1PdhJ50zsawDFUj4-"},
    "HIST-00305": {"book_folder": "BOOK 1", "page_number": "305", "filename": "Virginia Barrio BC_305.jpeg", "drive_id": "158p4BdJalg8ZcBCxzL4GZlnLKHON8Z2m"},
    "HIST-00315": {"book_folder": "BOOK 1", "page_number": "315", "filename": "Welfred Sudialcal BC_315.jpeg", "drive_id": "1A2Spw8GTkhOjlk4o1vNx0Sa8lGutx0lA"},
    "HIST-00317": {"book_folder": "BOOK 1", "page_number": "317", "filename": "Veronica Estalilla BC_317.jpeg", "drive_id": "1Vqtp718CnA9xyNpxE6cKLzWrfKmfZrMT"},
    "HIST-00330": {"book_folder": "BOOK 1", "page_number": "330", "filename": "Zenaida Sobejana BC_330.jpeg", "drive_id": "1-yiC0fOUJvr3xH8Arc5Ao3GP5h52XJ_k"},
    "HIST-00336": {"book_folder": "BOOK 1", "page_number": "336", "filename": "Welfred Sudiacal BC_336.jpeg", "drive_id": "1x7rBYVfDgBpu3P4ftVA35Jf7lz-X72sK"},
    "HIST-00339": {"book_folder": "BOOK 1", "page_number": "339", "filename": "Zenaida Sobejana BC_339.jpeg", "drive_id": "1Y-2aBGp_dGGWvQFyr2pag8RCAiOUO8XB"},
    "HIST-00378": {"book_folder": "BOOK 1", "page_number": "378", "filename": "Venus Pasive BC_378.jpeg", "drive_id": "1LIpz2luoqxSnNfT84MQ191zu0XPaq8fd"},
    "HIST-00382": {"book_folder": "BOOK 1", "page_number": "382", "filename": "Virginia Balangue BC_382.jpeg", "drive_id": "1MTAR3ifM108BW_yujFdcCsThXpK1Gtvo"},
}

BOOK9_EPSON_SCAN_MAP: Dict[str, Dict[str, str]] = {
    "BC_120261123_174501_0001.JPG": {"record_id": "HIST-04008", "page_number": "4146", "child_name": "Lerry Joy Carolino", "drive_id": "1V2teV50FxItNvCGnQ5FRIiQZaXuRyRCq"},
    "BC_120261123_174501_0002.JPG": {"record_id": "HIST-04009", "page_number": "4147", "child_name": "Hiddecel A. Bongbonga", "drive_id": "1XS5qIO9vzgc3M-uCN4N6jNF2UdRWSsFh"},
    "BC_120261123_174501_0003.JPG": {"record_id": "HIST-04010", "page_number": "4148", "child_name": "Jhazheel A. Bongbonga", "drive_id": "151VFNMSyxuhfdXQ5rVVpJododsJ-URc5"},
    "BC_120261123_174501_0004.JPG": {"record_id": "HIST-04011", "page_number": "4149", "child_name": "Andonie A. Bongbonga", "drive_id": "15k7DM11bA9IZFhWkjX-YYRYMXyuiUExl"},
    "BC_120261123_174501_0005.JPG": {"record_id": "HIST-04012", "page_number": "4150", "child_name": "Jerald F. Claro", "drive_id": "1rPUHCRhesracY_aZbTVI2J_gOw-OCq6G"},
    "BC_120261123_174501_0006.JPG": {"record_id": "HIST-04013", "page_number": "4151", "child_name": "Jerome F. Claro", "drive_id": "15sz5KEclG0RbUaToRZpanDfRF0xu-PVC"},
    "BC_120261123_174501_0007.JPG": {"record_id": "HIST-04014", "page_number": "4152", "child_name": "Jerico F. Claro", "drive_id": "1LLmNYA-Td-skjqX6je_x5MGpdCkzcCOZ"},
    "BC_120261123_174501_0008.JPG": {"record_id": "HIST-04015", "page_number": "4153", "child_name": "Justine F. Claro", "drive_id": "1mS5hc1SyxAGLYwLKkRrB1Rd5qp1Fb9Sd"},
    "BC_120261123_174501_0009.JPG": {"record_id": "HIST-04016", "page_number": "4154", "child_name": "Jun-Jun Demenia Alcantara", "drive_id": "1GN1qM6XSxMglM6KuAMC50WUqNe2rHn5z"},
    "BC_120261123_174501_0010.JPG": {"record_id": "HIST-04017", "page_number": "4155", "child_name": "Albert Jr. Cadiente Tibonsay", "drive_id": "10M2G8xkCH6WYtVsM52bc_zTuVg0pqUxs"},
    "BC_120261123_174501_0011.JPG": {"record_id": "HIST-04018", "page_number": "4156", "child_name": "Johnmike Mello Estrada", "drive_id": "1NEKbcUVkzSovLwMMp_6Ty-LxHo7waUTL"},
    "BC_120261123_174501_0012.JPG": {"record_id": "HIST-04019", "page_number": "4157", "child_name": "Zion Sky Gonzales Gaspar", "drive_id": "1eHf8I_VicSrSBC8SngGieb_phzJd6wCl"},
    "BC_120261123_174501_0013.JPG": {"record_id": "HIST-04020", "page_number": "4158", "child_name": "Ella Kate Panis Makahilig", "drive_id": "1Djfz3eNN07f64D8j8CGbeWGZ7tMiyw6n"},
    "BC_120261123_174501_0014.JPG": {"record_id": "HIST-04021", "page_number": "4159", "child_name": "Rodeo F. Claro", "drive_id": "1VvUwDUBi8mTHdVX5559C7M-bgHdvQIN0"},
    "BC_120261123_174501_0015.JPG": {"record_id": "HIST-04022", "page_number": "4160", "child_name": "Ivan Guzman Opiana", "drive_id": "1ZfnHjsPEfUId1GttqbTMD-CKevyaB4xx"},
    "BC_120261123_174501_0016.JPG": {"record_id": "HIST-04023", "page_number": "4161", "child_name": "Jhon Nygel Pascua Benabice", "drive_id": "1DufuZHHuxs2hMmXInZxmKPSheoByQiH2"},
    "BC_120261123_174501_0017.JPG": {"record_id": "HIST-04024", "page_number": "4162", "child_name": "Zia Pascua Benabice", "drive_id": "1QSF0eoZlM47V__hVbxR1zMw9xLAouNUo"},
    "BC_120261123_174501_0018.JPG": {"record_id": "HIST-04025", "page_number": "4163", "child_name": "Chloe Benabice Fernandez", "drive_id": "1khY6AaX2783J4cvRmSmkO1iivSjrREoU"},
    "BC_120261123_174501_0019.JPG": {"record_id": "HIST-04026", "page_number": "4164", "child_name": "Neon Jerielle J. Caballero", "drive_id": "1Dwq9uGu1VO7EbhfqdxiLZ3TykLyKYGrf"},
    "NOE CABLLERO.JPG": {"record_id": "HIST-04026", "page_number": "4164", "child_name": "Neon Jerielle J. Caballero (Parents Marriage Cert)", "drive_id": "1P2Z9xVKr7W_oblxVqWGwdrevmGjtsfaN"},
    "GPSPY TEMBREZA.JPG": {"record_id": "HIST-04024", "page_number": "4162", "child_name": "Gypsy Claro Tembreza & Marites Bilar Claro (Marriage Cert)", "drive_id": "1meNNODusXyGkPZ5PLcc7ZrJ6i7WOeFvs"},
}

# Master Admin CTG BAPTISMAL RECORDS Dedicated Login (Password stored strictly as PBKDF2-HMAC-SHA256 hash)
MASTER_ADMIN_BAPTISMAL_USERNAME = "ctg.baptismal.admin"
MASTER_ADMIN_BAPTISMAL_DISPLAY_USERNAME = "ctg.Baptismal.admin"
MASTER_ADMIN_BAPTISMAL_PW_HASH = "pbkdf2_sha256$120000$9PidLd1RB0imc/gcKcERUQ==$HfoSPMYJxwKfn56jFQZhSZD8w8vjnZhCphQLa1haz8o="
DEFAULT_PARISH_LEADER_INTERNAL_PW_HASH = "pbkdf2_sha256$120000$0RSOBAt8Z8Gq2Kcvq8PjYQ==$6kL3I0GdIeP9BopgRAgJCq6ue8BYJn0bQlHprmMWE0g="

# OFFICIAL NINE PARISHES (Hong Kong Parish is strictly excluded)
OFFICIAL_NINE_PARISHES: List[str] = [
    "Lipay Norte Parish",
    "Malanas Parish",
    "Poblacion Parish",
    "Duplas Parish",
    "Santiago Parish",
    "Caba Parish",
    "Manila Parish",
    "Andabuen Parish",
    "Apayao Parish",
]

DEFAULT_NINE_PARISH_ADMIN_USERNAMES: Dict[str, str] = {
    "Lipay Norte Parish": "lipay_norte_bap_admin",
    "Malanas Parish": "malanas_bap_admin",
    "Poblacion Parish": "poblacion_bap_admin",
    "Duplas Parish": "duplas_bap_admin",
    "Santiago Parish": "santiago_bap_admin",
    "Caba Parish": "caba_bap_admin",
    "Manila Parish": "manila_bap_admin",
    "Andabuen Parish": "andabuen_bap_admin",
    "Apayao Parish": "apayao_bap_admin",
}

EXCLUDED_PARISH_KEYWORDS = ("HONG KONG", "HONGKONG")


def is_excluded_parish(parish_name: object) -> bool:
    """Returns True if the parish name refers to Hong Kong Parish (which is strictly excluded)."""
    s = str(parish_name or "").strip().upper()
    return any(k in s for k in EXCLUDED_PARISH_KEYWORDS)


def normalize_official_nine_parish(parish_name: object) -> str:
    """Matches a parish string against OFFICIAL_NINE_PARISHES; raises ValueError if Hong Kong or unknown."""
    raw = str(parish_name or "").strip()
    if not raw:
        raise ValueError("Parish is required.")
    if is_excluded_parish(raw):
        raise ValueError("Hong Kong Parish is excluded from the CTG Baptismal System.")
    raw_up = raw.upper().replace("PARISH", "").strip()
    for p in OFFICIAL_NINE_PARISHES:
        p_core = p.upper().replace("PARISH", "").strip()
        if raw.upper() == p.upper() or raw_up == p_core:
            return p
    raise ValueError(f"Parish '{raw}' is not one of the 9 official CTG Baptismal parishes.")


# Exact 27 Historical Columns from OVERALL BAPTISMAL CERTIFICATE LIST.xlsx
HISTORICAL_27_COLUMNS: List[str] = [
    "Parish",
    "Address",
    "Province",
    "Name of the Child",
    "Date of Baptism",
    "Place of Birth",
    "Filiation/Sex",
    "Nationality",
    "Date of Birth",
    "Name of the Father",
    "Father's Residence",
    "Name of the Mother",
    "Mother's Residence",
    "Paternal Grandparents",
    "Maternal Grandparents",
    "Vecindad",
    "Sponsors",
    "Civil Status",
    "Residences",
    "Officiating Priest",
    "Place of Baptism",
    "Day of Baptism",
    "Month of Baptism",
    "Year of Baptism",
    "Book Number",
    "Page Number",
    "Cura Parocco",
]

DRIVE_ROOT_FOLDER_NAME = "CTG BAPTISMAL RECORDS"
DRIVE_SUBFOLDERS_TREE: Dict[str, List[str]] = {
    "HISTORICAL RECORDS": [],
    "NEW BAPTISM IMAGES": ["2026", "2027", "2028"],
    "GENERATED CERTIFICATES": ["2026", "2027", "2028"],
    "BACKUPS": [],
}

HISTORICAL_BOOKS: List[str] = [f"BOOK {i}" for i in range(1, 10)]
YEARLY_WORKSHEET_PREFIX = "NEW BAPTISMS - "
from datetime import datetime as _bap_cfg_dt
_BAP_MAX_AUTO_YEAR = max(2027, _bap_cfg_dt.now().year) + 5
SUPPORTED_NEW_YEARS: List[str] = [str(_y) for _y in range(2000, _BAP_MAX_AUTO_YEAR + 1)]

# Canonical Request Statuses (supports both Title Case and Uppercase lookups)
CANONICAL_REQUEST_STATUSES: List[str] = [
    "Pending",
    "Under Review",
    "Additional Information Required",
    "Approved",
    "Rejected",
    "Completed",
    "Expired",
    "Revoked",
]

REQUEST_STATUSES: List[str] = CANONICAL_REQUEST_STATUSES + [
    "PENDING",
    "UNDER REVIEW",
    "ADDITIONAL INFORMATION REQUIRED",
    "APPROVED",
    "REJECTED",
    "IN PROGRESS",
    "COMPLETED",
    "EXPIRED",
    "REVOKED",
]

REGISTRATION_VERIFICATION_STATUSES: List[str] = [
    "Pending Verification",
    "Additional Information Required",
    "Approved",
    "Rejected",
]

EDITABLE_REGISTRATION_STATUSES = {
    "Pending Verification",
    "Additional Information Required",
    "PENDING_VERIFICATION",
    "ADDITIONAL_INFO_REQUIRED",
    "REGISTERED",
}

TEMP_ACCESS_PERMISSIONS: List[str] = [
    "view_record",
    "view_image",
    "generate_certificate",
    "download_certificate",
    "print_certificate",
]

ALLOWED_UPLOAD_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "tif", "tiff"}
ALLOWED_UPLOAD_DOC_EXTS = {"pdf", "xlsx", "csv"}
MAX_UPLOAD_SIZE_MB = 20

# Security defaults
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION_SECONDS = 900  # 15 minutes
SESSION_TIMEOUT_SECONDS = 3600  # 60 minutes
PBKDF2_ITERATIONS = 310000


def _read_local_hub_config() -> Dict[str, Any]:
    for fn in ("ctg_app_cloud_config.json", ".streamlit/secrets.toml", "secrets.toml"):
        if os.path.exists(fn):
            try:
                if fn.endswith(".json"):
                    with open(fn, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    if isinstance(d, dict):
                        return d
                else:
                    with open(fn, "r", encoding="utf-8", errors="ignore") as f:
                        txt = f.read()
                    parsed: Dict[str, Any] = {}
                    for m in re.finditer(r'^([A-Za-z0-9_]+)\s*=\s*["\']([^"\']+)["\']', txt, flags=re.M):
                        parsed[m.group(1)] = m.group(2)
                    if parsed:
                        return parsed
            except Exception:
                continue
    return {}




def extract_drive_id_from_url_or_id(raw_value: str, fallback: str = "") -> str:
    """Extracts a clean Google Drive File/Folder ID from a full URL or raw ID string."""
    s = str(raw_value or "").strip()
    if not s:
        return fallback
    for pat in (
        r"/folders/([a-zA-Z0-9_-]{15,})",
        r"/d/([a-zA-Z0-9_-]{15,})",
        r"[?&]id=([a-zA-Z0-9_-]{15,})",
    ):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    if re.match(r"^[a-zA-Z0-9_-]{15,}$", s):
        return s
    return fallback


def save_sacramental_drive_links_config(updates: Dict[str, str]) -> Dict[str, str]:
    """
    Persists Baptismal & Marriage Google Drive folder/workbook links into ctg_app_cloud_config.json
    and active Streamlit session_state so uploaded certificate files go straight to Google Drive
    without filling up app storage.
    """
    cfg_path = "ctg_app_cloud_config.json"
    existing: Dict[str, Any] = {}
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                existing = loaded
        except Exception:
            existing = {}

    cleaned_updates: Dict[str, str] = {}
    for k, v in (updates or {}).items():
        val_s = str(v or "").strip()
        if val_s:
            existing[k] = val_s
            cleaned_updates[k] = val_s

    try:
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    try:
        import streamlit as st  # type: ignore
        from streamlit.runtime.scriptrunner import get_script_run_ctx  # type: ignore
        if get_script_run_ctx(suppress_warning=True) is not None:
            if "custom_secrets" not in st.session_state or not isinstance(st.session_state.custom_secrets, dict):
                st.session_state.custom_secrets = {}
            for k, v in cleaned_updates.items():
                st.session_state.custom_secrets[k] = v
    except Exception:
        pass

    return cleaned_updates


def get_config_value(key: str, default: str = "") -> str:
    """Safely reads configuration from os.environ, st.secrets, st.session_state.custom_secrets, or local hub config."""
    env_val = os.environ.get(key)
    if env_val is not None and str(env_val).strip() != "":
        return str(env_val).strip()
    try:
        import streamlit as st  # type: ignore
        from streamlit.runtime.scriptrunner import get_script_run_ctx  # type: ignore
        if get_script_run_ctx(suppress_warning=True) is not None:
            custom_s = st.session_state.get("custom_secrets", {})
            if isinstance(custom_s, dict) and str(custom_s.get(key, "")).strip():
                return str(custom_s[key]).strip()
            if key in st.secrets:
                val = st.secrets[key]
                if val is not None and str(val).strip() != "":
                    return str(val).strip()
    except Exception:
        pass
    local_cfg = _read_local_hub_config()
    if str(local_cfg.get(key, "")).strip():
        return str(local_cfg[key]).strip()
    return default


def get_database_url() -> str:
    """Returns PostgreSQL connection URL from BAPTISMAL_DATABASE_URL or DATABASE_URL, or empty if unconfigured."""
    return (
        get_config_value("BAPTISMAL_DATABASE_URL")
        or get_config_value("DATABASE_URL")
        or ""
    )


def get_google_drive_config() -> Dict[str, Any]:
    """Reads Google Drive OAuth / Service Account configuration and designated file/folder IDs."""
    sa_json: Any = (
        get_config_value("BAPTISMAL_GOOGLE_SERVICE_ACCOUNT_JSON")
        or get_config_value("GOOGLE_SERVICE_ACCOUNT_JSON")
    )
    if not sa_json:
        try:
            import streamlit as st  # type: ignore
            from streamlit.runtime.scriptrunner import get_script_run_ctx  # type: ignore
            if get_script_run_ctx(suppress_warning=True) is not None:
                for sec_k in ("baptismal_service_account", "gcp_service_account", "google_service_account", "service_account"):
                    if sec_k in st.secrets:
                        sa_json = dict(st.secrets[sec_k])
                        break
        except Exception:
            pass

    return {
        "service_account": sa_json,
        "client_id": (
            get_config_value("BAPTISMAL_GOOGLE_CLIENT_ID")
            or get_config_value("GOOGLE_CLIENT_ID")
            or get_config_value("GMAIL_CLIENT_ID")
        ),
        "client_secret": (
            get_config_value("BAPTISMAL_GOOGLE_CLIENT_SECRET")
            or get_config_value("GOOGLE_CLIENT_SECRET")
            or get_config_value("GMAIL_CLIENT_SECRET")
        ),
        "refresh_token": (
            get_config_value("BAPTISMAL_DRIVE_REFRESH_TOKEN")
            or get_config_value("GOOGLE_DRIVE_REFRESH_TOKEN")
            or get_config_value("GMAIL_REFRESH_TOKEN")
        ),
        "root_folder_id": extract_drive_id_from_url_or_id(
            get_config_value("BAPTISMAL_ROOT_FOLDER_ID", DEFAULT_BAPTISMAL_ROOT_FOLDER_ID),
            DEFAULT_BAPTISMAL_ROOT_FOLDER_ID,
        ),
        "source_files_folder_id": extract_drive_id_from_url_or_id(
            get_config_value("BAPTISMAL_SOURCE_FOLDER_ID", DEFAULT_BAPTISMAL_ROOT_FOLDER_ID),
            DEFAULT_BAPTISMAL_ROOT_FOLDER_ID,
        ),
        "workbook_file_id": extract_drive_id_from_url_or_id(
            get_config_value("BAPTISMAL_WORKBOOK_FILE_ID", DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID),
            DEFAULT_BAPTISMAL_WORKBOOK_FILE_ID,
        ),
        "upload_folder_id": extract_drive_id_from_url_or_id(
            get_config_value("BAPTISMAL_UPLOAD_FOLDER_ID", KNOWN_BAPTISMAL_SUBFOLDER_IDS.get("NEW BAPTISM IMAGES", "")),
            KNOWN_BAPTISMAL_SUBFOLDER_IDS.get("NEW BAPTISM IMAGES", ""),
        ),
        "certificates_folder_id": extract_drive_id_from_url_or_id(
            get_config_value("BAPTISMAL_CERTIFICATES_FOLDER_ID", KNOWN_BAPTISMAL_SUBFOLDER_IDS.get("GENERATED CERTIFICATES", "")),
            KNOWN_BAPTISMAL_SUBFOLDER_IDS.get("GENERATED CERTIFICATES", ""),
        ),
    }

# Alias for backwards compatibility
BAPTISMAL_COLUMNS = HISTORICAL_27_COLUMNS
