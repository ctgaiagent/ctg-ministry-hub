# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
baptismal/excel_manager.py — Safe, Non-Destructive Yearly Excel Workbook Sync
=============================================================================
Enforces all workbook safety rules for `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`:
1. NEVER modifies the original historical worksheet (`Historical Records` or `Sheet1`).
2. NEVER deletes historical rows.
3. NEVER overwrites the workbook with a blank replacement.
4. Always ensures formatted yearly headers exist for `NEW BAPTISMS - 2026` and
   `NEW BAPTISMS - 2027` (plus any target baptism year), including `Date & Time Encoded`
   (Philippine Time), `Approved By`, `BOOK 9 Image Filename`, and `Approval Status`.
5. Appends Master-Admin-approved records into the matching `NEW BAPTISMS - YYYY` sheet.
6. Prevents duplicate submissions via Record ID checks.
"""

from datetime import datetime, timedelta, timezone
import io
from typing import Any, Dict, List, Tuple
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import HISTORICAL_27_COLUMNS, YEARLY_WORKSHEET_PREFIX
from .validation import sanitize_excel_cell

PH_TZ = timezone(timedelta(hours=8))

DEFAULT_READY_BAPTISM_YEARS: Tuple[str, ...] = ("2026", "2027")

YEARLY_NEW_BAPTISM_EXTRA_COLUMNS: List[str] = [
    "Date & Time Encoded",
    "Approved By",
    "BOOK 9 Image Filename",
    "Approval Status",
]

YEARLY_NEW_BAPTISM_HEADERS: List[str] = (
    ["Record ID"] + list(HISTORICAL_27_COLUMNS) + YEARLY_NEW_BAPTISM_EXTRA_COLUMNS
)


class ExcelSafetyError(RuntimeError):
    """Raised when a workbook update could risk corrupting or overwriting historical Sheet1/Historical Records data."""


def format_philippine_encoded_timestamp(dt: Any = None) -> str:
    """Returns a clean Philippine Standard Time stamp (e.g., '2026-12-12 06:55:00 PM PHT')."""
    if isinstance(dt, datetime):
        dt_ph = dt.astimezone(PH_TZ) if dt.tzinfo else dt.replace(tzinfo=PH_TZ)
    else:
        dt_ph = datetime.now(PH_TZ)
    return dt_ph.strftime("%Y-%m-%d %I:%M:%S %p PHT")


def get_yearly_worksheet_name(baptism_year: str) -> str:
    yr = str(baptism_year or "").strip()
    if not yr.isdigit() or len(yr) != 4:
        raise ValueError(f"Invalid baptism year '{baptism_year}'. Expected 4-digit year (e.g., 2026).")
    return f"{YEARLY_WORKSHEET_PREFIX}{yr}"


def _find_historical_sheet_name(wb: openpyxl.Workbook) -> str:
    for cand in ("Sheet1", "Historical Records"):
        if cand in wb.sheetnames:
            return cand
    return ""


def _apply_yearly_header_styling(ws: Any, headers: List[str]) -> None:
    """Ensures Row 1 of a `NEW BAPTISMS - YYYY` sheet has all expected headers cleanly formatted,
    without touching or shifting any existing data rows."""
    hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="0F2C59")
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="CBD5E1")
    hdr_border = Border(left=thin, right=thin, top=thin, bottom=thin)

    is_blank_sheet = (ws.max_row == 0) or (ws.max_row == 1 and ws.cell(1, 1).value is None)
    if is_blank_sheet:
        for col_idx, h_text in enumerate(headers, 1):
            c = ws.cell(1, col_idx, h_text)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = hdr_align
            c.border = hdr_border
    else:
        existing_hdrs: List[str] = []
        max_c = max(1, ws.max_column)
        for ci in range(1, max_c + 1):
            existing_hdrs.append(str(ws.cell(1, ci).value or "").strip())
        existing_lower = {h.lower() for h in existing_hdrs if h}
        next_col = len(existing_hdrs) + 1
        for h_text in headers:
            if h_text.lower() not in existing_lower:
                c = ws.cell(1, next_col, h_text)
                c.font = hdr_font
                c.fill = hdr_fill
                c.alignment = hdr_align
                c.border = hdr_border
                existing_lower.add(h_text.lower())
                next_col += 1
        for ci in range(1, max(ws.max_column, len(headers)) + 1):
            c = ws.cell(1, ci)
            if str(c.value or "").strip():
                c.font = hdr_font
                c.fill = hdr_fill
                c.alignment = hdr_align
                c.border = hdr_border

    ws.row_dimensions[1].height = 26
    ws.freeze_panes = "A2"
    for ci in range(1, max(ws.max_column, len(headers)) + 1):
        h_name = str(ws.cell(1, ci).value or "")
        col_letter = get_column_letter(ci)
        if h_name in ("Date & Time Encoded", "BOOK 9 Image Filename", "Sponsors", "Place of Birth", "Residence", "Residences", "Address"):
            ws.column_dimensions[col_letter].width = 28
        elif h_name in ("Name of the Child", "Name of the Father", "Name of the Mother", "Officiating Priest", "Parish"):
            ws.column_dimensions[col_letter].width = 24
        else:
            ws.column_dimensions[col_letter].width = 18


def ensure_yearly_baptism_sheets_in_workbook_bytes(
    existing_workbook_bytes: bytes,
    years: Tuple[str, ...] = DEFAULT_READY_BAPTISM_YEARS,
) -> Tuple[bytes, List[str]]:
    """Ensures `NEW BAPTISMS - 2026` and `NEW BAPTISMS - 2027` (or specified years) exist with
    complete formatted headers including `Date & Time Encoded` inside `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx`.
    Strictly leaves `Sheet1` / `Historical Records` 100% untouched."""
    if not existing_workbook_bytes:
        raise ExcelSafetyError("Cannot update an empty workbook. Aborting to prevent blank replacement.")

    wb = openpyxl.load_workbook(io.BytesIO(existing_workbook_bytes))
    hist_sheet_name = _find_historical_sheet_name(wb)
    if not hist_sheet_name:
        raise ExcelSafetyError("Expected historical worksheet ('Sheet1' or 'Historical Records') is missing. Aborting workbook update.")

    sheet1_before_rows = wb[hist_sheet_name].max_row
    ensured_sheets: List[str] = []
    for yr in years:
        ws_name = get_yearly_worksheet_name(yr)
        if ws_name not in wb.sheetnames:
            ws = wb.create_sheet(title=ws_name)
        else:
            ws = wb[ws_name]
        _apply_yearly_header_styling(ws, YEARLY_NEW_BAPTISM_HEADERS)
        ensured_sheets.append(ws_name)

    if wb[hist_sheet_name].max_row != sheet1_before_rows:
        raise ExcelSafetyError(f"Safety check failed: '{hist_sheet_name}' row count changed unexpectedly. Aborting.")

    out_buf = io.BytesIO()
    wb.save(out_buf)
    return out_buf.getvalue(), ensured_sheets


def append_new_baptism_to_workbook_bytes(
    existing_workbook_bytes: bytes,
    record_data: Dict[str, Any],
    record_id: str,
    baptism_year: str,
    encoded_datetime_str: str = "",
    approved_by: str = "",
    drive_image_filename: str = "",
    approval_status: str = "Approved",
    ensure_years: Tuple[str, ...] = DEFAULT_READY_BAPTISM_YEARS,
) -> Tuple[bytes, str]:
    """Safely appends a Master-Admin-approved baptismal record to `NEW BAPTISMS - YYYY` inside the existing
    `OVERALL BAPTISMAL CERTIFICATE LIST.xlsx` bytes, ensuring `NEW BAPTISMS - 2026` and `NEW BAPTISMS - 2027`
    headers (with `Date & Time Encoded`) are ready and `Sheet1` / `Historical Records` is untouched."""
    if not existing_workbook_bytes:
        raise ExcelSafetyError("Cannot update an empty workbook. Aborting to prevent blank replacement.")

    wb = openpyxl.load_workbook(io.BytesIO(existing_workbook_bytes))
    hist_sheet_name = _find_historical_sheet_name(wb)
    if not hist_sheet_name:
        raise ExcelSafetyError("Expected historical worksheet ('Sheet1' or 'Historical Records') is missing. Aborting workbook update.")

    sheet1_before_rows = wb[hist_sheet_name].max_row
    target_ws_name = get_yearly_worksheet_name(baptism_year)

    years_to_prepare: List[str] = list(ensure_years)
    if str(baptism_year).strip() not in years_to_prepare:
        years_to_prepare.append(str(baptism_year).strip())
    for yr_item in years_to_prepare:
        yr_ws_name = get_yearly_worksheet_name(yr_item)
        if yr_ws_name not in wb.sheetnames:
            yr_ws = wb.create_sheet(title=yr_ws_name)
        else:
            yr_ws = wb[yr_ws_name]
        _apply_yearly_header_styling(yr_ws, YEARLY_NEW_BAPTISM_HEADERS)

    ws = wb[target_ws_name]
    existing_rids = set()
    for r_idx in range(2, ws.max_row + 1):
        val = str(ws.cell(r_idx, 1).value or "").strip()
        if val:
            existing_rids.add(val)
    if record_id in existing_rids:
        raise ExcelSafetyError(f"Duplicate prevention: Record ID '{record_id}' already exists in '{target_ws_name}'.")

    enc_ts = str(encoded_datetime_str or "").strip() or format_philippine_encoded_timestamp()
    value_lookup: Dict[str, str] = {
        "Record ID": sanitize_excel_cell(record_id),
        "Date & Time Encoded": sanitize_excel_cell(enc_ts),
        "Approved By": sanitize_excel_cell(approved_by or "Master Admin"),
        "BOOK 9 Image Filename": sanitize_excel_cell(drive_image_filename),
        "Approval Status": sanitize_excel_cell(approval_status or "Approved"),
    }
    for col_name in HISTORICAL_27_COLUMNS:
        value_lookup[col_name] = sanitize_excel_cell(record_data.get(col_name, ""))

    row_headers = [str(ws.cell(1, ci).value or "").strip() for ci in range(1, ws.max_column + 1)]
    row_values: List[str] = [value_lookup.get(h, "") for h in row_headers]
    ws.append(row_values)

    new_row_idx = ws.max_row
    thin = Side(style="thin", color="E2E8F0")
    row_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    row_align = Alignment(vertical="center", wrap_text=True)
    for ci in range(1, len(row_headers) + 1):
        cell = ws.cell(new_row_idx, ci)
        cell.font = Font(name="Calibri", size=10)
        cell.border = row_border
        cell.alignment = row_align

    if wb[hist_sheet_name].max_row != sheet1_before_rows:
        raise ExcelSafetyError(f"Safety check failed: '{hist_sheet_name}' row count changed unexpectedly. Aborting.")

    out_buf = io.BytesIO()
    wb.save(out_buf)
    return out_buf.getvalue(), target_ws_name
