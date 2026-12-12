"""
CTG Ministry Hub - All-in-One UI Alignment, Layout & Taglish Camera Prompt Patcher
Run once in your project root: python apply_ctg_ui_fixes.py
"""

from pathlib import Path
import re
import shutil

# 1. Write camera_prompts.py (Taglish camera & document position prompts)
CAMERA_PROMPTS_CODE = '''"""Centralized UI microcopy and camera/document position adjustment prompts for CTG Ministry Hub."""

from typing import Dict, Tuple

CAMERA_PROMPTS: Dict[str, str] = {
    "face_ready": "Igitna nang maayos ang mukha sa frame bago kumuha ng larawan.",
    "face_ready_short": "Igitna ang mukha sa frame.",
    "doc_ready": "Itapat nang buo ang dokumento sa loob ng box at panatilihing steady.",
    "crop_ready": "I-drag o i-adjust ang frame hanggang sakop nang pantay ang buong dokumento.",
    "id_ready": "Itapat nang maayos ang ID sa loob ng box at panatilihing steady ang camera.",
    "not_centered": "Hindi pantay sa gitna. I-adjust nang kaunti ang posisyon sa frame.",
    "too_close": "Masyadong malapit. Ilayo nang bahagya ang camera.",
    "too_far": "Masyadong malayo. Ilapit nang kaunti para malinaw ang kuha.",
    "tilted": "Bahagyang nakatagilid. Itapat nang tuwid ang camera.",
    "doc_cutoff": "Putol ang gilid ng dokumento. I-adjust ang posisyon para makita nang buo.",
    "doc_skewed": "Tabingi ang kuha. I-align nang pantay ang mga gilid sa frame.",
    "doc_glare": "May silaw sa papel. I-adjust nang kaunti ang anggulo para mabasa ang teksto.",
    "too_dark": "Masyadong madilim. Lumipat sa mas maliwanag na pwesto.",
    "blurry": "Malabo ang kuha. Panatilihing steady ang camera at subukan ulit.",
    "obstructed": "May takip sa mukha. Pakitanggal muna ang face mask, sumbrero, o dark glasses.",
    "doc_unreadable": "Hindi mabasa ang detalye. Kumuha ulit nang mas malinaw at steady.",
    "capturing": "Huwag munang gumalaw... Kinukunan na.",
    "face_success": "Ayos! Malinaw at nasa tamang posisyon ang larawan.",
    "doc_success": "Maayos ang kuha! Handa na para i-save o i-verify.",
    "verified_success": "Tapos na! Na-verify na ang iyong kuha.",
}


def get_prompt(key: str, default: str = "") -> str:
    return CAMERA_PROMPTS.get(key, default)


def evaluate_capture_feedback(
    *,
    mode: str = "face",
    is_centered: bool = True,
    distance_status: str = "ok",
    is_tilted: bool = False,
    is_dark: bool = False,
    is_blurry: bool = False,
    is_obstructed: bool = False,
    has_glare: bool = False,
    is_cutoff: bool = False,
) -> Tuple[str, str]:
    if is_dark:
        return "error", CAMERA_PROMPTS["too_dark"]
    if is_blurry:
        key = "doc_unreadable" if mode == "document" else "blurry"
        return "error", CAMERA_PROMPTS[key]
    if mode == "face" and is_obstructed:
        return "error", CAMERA_PROMPTS["obstructed"]

    if mode == "document":
        if is_cutoff:
            return "warning", CAMERA_PROMPTS["doc_cutoff"]
        if has_glare:
            return "warning", CAMERA_PROMPTS["doc_glare"]
        if is_tilted:
            return "warning", CAMERA_PROMPTS["doc_skewed"]
    else:
        if distance_status == "too_close":
            return "warning", CAMERA_PROMPTS["too_close"]
        if distance_status == "too_far":
            return "warning", CAMERA_PROMPTS["too_far"]
        if not is_centered:
            return "warning", CAMERA_PROMPTS["not_centered"]
        if is_tilted:
            return "warning", CAMERA_PROMPTS["tilted"]

    success_key = "doc_success" if mode == "document" else "face_success"
    return "success", CAMERA_PROMPTS[success_key]


def render_capture_status(st_module, level: str, message: str) -> None:
    if level == "success":
        st_module.success(message)
    elif level == "warning":
        st_module.warning(message)
    elif level == "error":
        st_module.error(message)
    else:
        st_module.info(message)
'''

# 2. Write layout_fixes.css (All Sidebar, Header, Card & Table Alignment Rules)
LAYOUT_CSS_CODE = '''/* CTG MINISTRY HUB - UNIFIED POSITION & ALIGNMENT OVERRIDES */

/* 1. Sidebar Uniform Title Case, Single Border, Icon Alignment */
[data-testid="stSidebar"] .stButton > button {
    text-transform: capitalize !important;
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    text-align: left !important;
    line-height: 1.35 !important;
    padding: 0.55rem 0.85rem !important;
    width: 100% !important;
    min-height: 42px !important;
    box-shadow: none !important;
}

[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpander"] {
    border: none !important;
    background: transparent !important;
    padding: 0 !important;
    margin-top: 0.25rem !important;
}

[data-testid="stSidebar"] [data-testid="stExpander"] summary {
    display: flex !important;
    align-items: center !important;
    line-height: 1.3 !important;
    padding: 0.55rem 0.75rem !important;
}

/* 2. Top Header Single-Line Vertical Centering */
[data-testid="stAppViewContainer"] > section > div.block-container {
    padding-top: 1.25rem !important;
    max-width: 100% !important;
}

div[data-testid="stHorizontalBlock"]:first-of-type {
    align-items: center !important;
    gap: 0.75rem !important;
}

/* 3. Quick Access Module Cards: Equal Height & Bottom-Pinned Buttons */
div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
    display: flex !important;
    flex-direction: column !important;
}

div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div[data-testid="stVerticalBlock"] {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: space-between !important;
    height: 100% !important;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    display: flex !important;
    flex-direction: column !important;
    justify-content: space-between !important;
    height: 100% !important;
    min-height: 168px !important;
}

div[data-testid="stVerticalBlockBorderWrapper"] .stButton {
    margin-top: auto !important;
    padding-top: 0.65rem !important;
}

div[data-testid="stVerticalBlockBorderWrapper"] .stButton > button {
    width: 100% !important;
    justify-content: center !important;
}

/* 4. Parish Leader Cards Spacing */
div[data-testid="stHorizontalBlock"]:nth-of-type(2) div[data-testid="stVerticalBlockBorderWrapper"] {
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    justify-content: center !important;
    text-align: center !important;
    gap: 6px !important;
    padding: 0.85rem 0.65rem !important;
    min-height: 132px !important;
}

/* 5. Parish Activity Table Number Alignment */
[data-testid="stDataFrame"] td:nth-child(n+3),
[data-testid="stTable"] td:nth-child(n+3),
[data-testid="stTable"] th:nth-child(n+3) {
    text-align: right !important;
    font-variant-numeric: tabular-nums !important;
}

@media (max-width: 1440px) {
    div[data-testid="stVerticalBlockBorderWrapper"] {
        min-height: 185px !important;
    }
    [data-testid="stSidebar"] {
        min-width: 265px !important;
        max-width: 285px !important;
    }
}
'''

def backup_file(path: Path) -> None:
    bak = path.with_suffix(path.suffix + ".bak")
    if not bak.exists():
        shutil.copy2(path, bak)

def patch_ui_and_app() -> None:
    Path("camera_prompts.py").write_text(CAMERA_PROMPTS_CODE, encoding="utf-8")
    Path("layout_fixes.css").write_text(LAYOUT_CSS_CODE, encoding="utf-8")
    print("[OK] Created camera_prompts.py & layout_fixes.css")

    # Patch sidebar ALL-CAPS labels and Quick Access heading in app.py / ui_components.py
    replacements = [
        ("VISITOR & INACTIVE ATTENDANCE", "Visitor & Inactive Attendance"),
        ("DEVOTIONAL DASHBOARD", "Devotional Dashboard"),
        ("Quick Access — Five Ministry Module Groups", "Quick Access — Six Ministry Module Groups"),
        ("Quick Access - Five Ministry Module Groups", "Quick Access - Six Ministry Module Groups"),
    ]

    for fname in ["ui_components.py", "app.py"]:
        fpath = Path(fname)
        if not fpath.exists():
            continue
        backup_file(fpath)
        text = fpath.read_text(encoding="utf-8")
        for old, new in replacements:
            text = text.replace(old, new)

        # Balance bottom section columns from [2, 1] or [1.6, 1] to [1.35, 1] if present
        text = re.sub(
            r"st\.columns\(\s*\[\s*(?:2|1\.8|1\.7|1\.6|3)\s*,\s*(?:1|2)\s*\]\s*\)",
            "st.columns([1.35, 1])",
            text,
        )
        fpath.write_text(text, encoding="utf-8")
        print(f"[OK] Patched text labels & column ratios in {fname}")

    # Inject CSS loader into app.py right after st.set_page_config(...)
    app_path = Path("app.py")
    if app_path.exists():
        app_text = app_path.read_text(encoding="utf-8")
        inject_snippet = (
            "\n# --- CTG Unified Layout & Position Fixes ---\n"
            "from pathlib import Path as _LayoutPath\n"
            "if _LayoutPath(\'layout_fixes.css\').exists():\n"
            "    st.markdown(f\"<style>{_LayoutPath(\'layout_fixes.css\').read_text(encoding=\'utf-8\')}</style>\", unsafe_allow_html=True)\n"
        )
        if "layout_fixes.css" not in app_text:
            match = re.search(r"st\.set_page_config\([^)]*\)", app_text, flags=re.DOTALL)
            if match:
                idx = match.end()
                app_text = app_text[:idx] + inject_snippet + app_text[idx:]
                app_path.write_text(app_text, encoding="utf-8")
                print("[OK] Injected layout_fixes.css loader into app.py")

if __name__ == "__main__":
    patch_ui_and_app()
    print("\nTapos na! I-restart ang Streamlit app para makita ang lahat ng pagbabago.")
