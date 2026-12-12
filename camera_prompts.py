"""Centralized UI microcopy and camera/document position adjustment prompts for CTG Ministry Hub."""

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
