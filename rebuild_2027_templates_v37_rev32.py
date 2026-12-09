import copy
import datetime
import io
import lzma
import os
import shutil
import tarfile
import zipfile
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

PARISH_SPECS = [
    # (num, full_name, short_name, archive_key, blank_rows, sfp_tot_mem_row, pmr_row, canon_y_off, canon_k_off)
    (1, "LIPAY NORTE PARISH", "LIPAY NORTE", "LIPAY", 150, 7, 8, 61, 87),
    (2, "MALANAS PARISH", "MALANAS", "MALANAS", 50, 12, 10, 11, 23),
    (3, "POBLACION PARISH", "POBLACION", "POBLACION", 50, 17, 12, 28, 33),
    (4, "DUPLAS PARISH", "DUPLAS", "DUPLAS", 50, 22, 14, 7, 11),
    (5, "SANTIAGO PARISH", "SANTIAGO", "SANTIAGO", 50, 27, 16, 8, 15),
    (6, "CABA PARISH", "CABA", "CABA", 50, 32, 18, 21, 28),
    (7, "MANILA PARISH", "MANILA", "MANILA", 50, 37, 20, 18, 25),
    (8, "ANDABUEN PARISH", "ANDABUEN", "ANDABUEN", 150, 42, 22, 35, 42),
    (9, "APAYAO PARISH", "APAYAO", "APAYAO", 50, 47, 24, 9, 14),
    (10, "HONGKONG PARISH", "HONGKONG CHAPTER", "HONGKONG", 20, 52, 26, None, None),
]

PH_OFFICER_LABELS = [
    "PRIEST:",
    "SAKRISTAN:",
    "EPISTULA:",
    "EVANGELIO:",
    "CASASAAD:",
    "CANDLE HOLDER:",
    "USHER:",
    "MARSHAL:",
    "ADAL TI EVANGELIO:",
    "Preacher/s:",
    "TEMA TI MISA:",
    "Preacher:",
    "TEMA TI PAMPAMILYA:",
    "Preacher:",
]

HK_OFFICER_LABELS = [
    "Moderator:",
    "Opening Prayer:",
    "Songs:",
    "Kapitulo:",
    "Tema:",
    "Preacher:",
    "Evangecube:",
    "Daton:",
    "Nangidaton:",
    "Closing Prayer:",
]

MONTH_CALENDAR_2027 = [
    ("01. JANUARY 2027", "January", "JANUARY", [
        ("1st Week", 1, datetime.datetime(2027, 1, 2), "01-02-27"),
        ("2nd Week", 2, datetime.datetime(2027, 1, 9), "01-09-27"),
        ("3rd Week", 3, datetime.datetime(2027, 1, 16), "01-16-27"),
        ("4th Week", 4, datetime.datetime(2027, 1, 23), "01-23-27"),
        ("5th Week", 5, datetime.datetime(2027, 1, 30), "01-30-27"),
    ]),
    ("02. FEBRUARY 2027", "February", "FEBRUARY", [
        ("1st Week", 1, datetime.datetime(2027, 2, 6), "02-06-27"),
        ("2nd Week", 2, datetime.datetime(2027, 2, 13), "02-13-27"),
        ("3rd Week", 3, datetime.datetime(2027, 2, 20), "02-20-27"),
        ("4th Week", 4, datetime.datetime(2027, 2, 27), "02-27-27"),
    ]),
    ("03. MARCH 2027", "March", "MARCH", [
        ("1st Week", 1, datetime.datetime(2027, 3, 6), "03-06-27"),
        ("2nd Week", 2, datetime.datetime(2027, 3, 13), "03-13-27"),
        ("3rd Week", 3, datetime.datetime(2027, 3, 20), "03-20-27"),
        ("4th Week", 4, datetime.datetime(2027, 3, 27), "03-27-27"),
    ]),
    ("04. APRIL 2027", "April", "APRIL", [
        ("1st Week", 1, datetime.datetime(2027, 4, 3), "04-03-27"),
        ("2nd Week", 2, datetime.datetime(2027, 4, 10), "04-10-27"),
        ("3rd Week", 3, datetime.datetime(2027, 4, 17), "04-17-27"),
        ("4th Week", 4, datetime.datetime(2027, 4, 24), "04-24-27"),
    ]),
    ("05. MAY 2027", "May", "MAY", [
        ("1st Week", 1, datetime.datetime(2027, 5, 1), "05-01-27"),
        ("2nd Week", 2, datetime.datetime(2027, 5, 8), "05-08-27"),
        ("3rd Week", 3, datetime.datetime(2027, 5, 15), "05-15-27"),
        ("4th Week", 4, datetime.datetime(2027, 5, 22), "05-22-27"),
        ("5th Week", 5, datetime.datetime(2027, 5, 29), "05-29-27"),
    ]),
    ("06. JUNE 2027", "June", "JUNE", [
        ("1st Week", 1, datetime.datetime(2027, 6, 5), "06-05-27"),
        ("2nd Week", 2, datetime.datetime(2027, 6, 12), "06-12-27"),
        ("3rd Week", 3, datetime.datetime(2027, 6, 19), "06-19-27"),
        ("4th Week", 4, datetime.datetime(2027, 6, 26), "06-26-27"),
    ]),
    ("07. JULY 2027", "July", "JULY", [
        ("1st Week", 1, datetime.datetime(2027, 7, 3), "07-03-27"),
        ("2nd Week", 2, datetime.datetime(2027, 7, 10), "07-10-27"),
        ("3rd Week", 3, datetime.datetime(2027, 7, 17), "07-17-27"),
        ("4th Week", 4, datetime.datetime(2027, 7, 24), "07-24-27"),
        ("5th Week", 5, datetime.datetime(2027, 7, 31), "07-31-27"),
    ]),
    ("08. AUGUST 2027", "August", "AUGUST", [
        ("1st Week", 1, datetime.datetime(2027, 8, 7), "08-07-27"),
        ("2nd Week", 2, datetime.datetime(2027, 8, 14), "08-14-27"),
        ("3rd Week", 3, datetime.datetime(2027, 8, 21), "08-21-27"),
        ("4th Week", 4, datetime.datetime(2027, 8, 28), "08-28-27"),
    ]),
    ("09. SEPTEMBER 2027", "September", "SEPTEMBER", [
        ("1st Week", 1, datetime.datetime(2027, 9, 4), "09-04-27"),
        ("2nd Week", 2, datetime.datetime(2027, 9, 11), "09-11-27"),
        ("3rd Week", 3, datetime.datetime(2027, 9, 18), "09-18-27"),
        ("4th Week", 4, datetime.datetime(2027, 9, 25), "09-25-27"),
    ]),
    ("10. OCTOBER 2027", "October", "OCTOBER", [
        ("1st Week", 1, datetime.datetime(2027, 10, 2), "10-02-27"),
        ("2nd Week", 2, datetime.datetime(2027, 10, 9), "10-09-27"),
        ("3rd Week", 3, datetime.datetime(2027, 10, 16), "10-16-27"),
        ("4th Week", 4, datetime.datetime(2027, 10, 23), "10-23-27"),
        ("5th Week", 5, datetime.datetime(2027, 10, 30), "10-30-27"),
    ]),
    ("11. NOVEMBER 2027", "November", "NOVEMBER", [
        ("1st Week", 1, datetime.datetime(2027, 11, 6), "11-06-27"),
        ("2nd Week", 2, datetime.datetime(2027, 11, 13), "11-13-27"),
        ("3rd Week", 3, datetime.datetime(2027, 11, 20), "11-20-27"),
        ("4th Week", 4, datetime.datetime(2027, 11, 27), "11-27-27"),
    ]),
    ("12. DECEMBER 2027", "December", "DECEMBER", [
        ("1st Week", 1, datetime.datetime(2027, 12, 4), "12-04-27"),
        ("2nd Week", 2, datetime.datetime(2027, 12, 11), "12-11-27"),
        ("3rd Week", 3, datetime.datetime(2027, 12, 18), "12-18-27"),
        ("4th Week", 4, datetime.datetime(2027, 12, 25), "12-25-27"),
    ]),
]

# Standard Styling Primitives matching PWR. 2027 MASTER TEMPLATE
FILL_DARK_BANNER = PatternFill(start_color="14532D", end_color="14532D", fill_type="solid")
FILL_GREEN_HDR = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
FILL_MINT_SUB = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
FILL_PALE_SEC = PatternFill(start_color="F0FDF4", end_color="F0FDF4", fill_type="solid")
FILL_WHITE = PatternFill(fill_type=None)

FONT_BANNER = Font(name="Calibri", size=40, bold=True, color="FFFFFF")
FONT_WK_TITLE = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
FONT_MASS_GRP = Font(name="Calibri", size=18, bold=True, color="FFFFFF")
FONT_ACT_HDR = Font(name="Calibri", size=19, bold=True, color="FFFFFF")
FONT_REM_HDR = Font(name="Calibri", size=24, bold=True, color="FFFFFF")
FONT_DATE = Font(name="Calibri", size=16, bold=True, color="000000")
FONT_PARISH_LBL = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
FONT_PARISH_NAME = Font(name="Calibri", size=22, bold=True, color="FFFFFF")
FONT_PARISH_SUB = Font(name="Calibri", size=18, bold=True, color="FFFFFF")
FONT_OFFICER = Font(name="Calibri", size=14, bold=False, color="000000")
FONT_SUM_HDR = Font(name="Calibri", size=14, bold=True, color="000000")
FONT_SUM_TOT = Font(name="Calibri", size=15, bold=True, color="14532D")
FONT_ATT_BANNER = Font(name="Calibri", size=15, bold=True, color="000000")
FONT_SEC_BANNER = Font(name="Calibri", size=15, bold=True, color="14532D")
FONT_DATA = Font(name="Calibri", size=14, bold=False, color="000000")

THIN_SIDE = Side(style="thin", color="BFBFBF")
MED_GREEN_SIDE = Side(style="medium", color="14532D")
BORDER_GRID = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
BORDER_TOTAL = Border(left=THIN_SIDE, right=THIN_SIDE, top=MED_GREEN_SIDE, bottom=THIN_SIDE)
BORDER_AVG = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=MED_GREEN_SIDE)

ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_TOP_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)

COL_WIDTHS_27 = {
    "A": 33.0, "B": 6.0, "C": 40.0,
    "D": 11.43, "E": 16.43, "F": 15.57, "G": 16.43, "H": 16.0, "I": 19.57,
    "J": 6.0, "K": 13.0, "L": 40.0,
    "M": 11.43, "N": 16.43, "O": 15.57, "P": 16.43, "Q": 16.0, "R": 19.57,
    "S": 6.0, "T": 40.0,
    "U": 11.43, "V": 16.43, "W": 15.57, "X": 16.43, "Y": 16.0, "Z": 19.57,
    "AA": 50.0,
}


def apply_range_style(ws, r1, c1, r2, c2, font=None, fill=None, border=None, alignment=None, num_format=None):
    for rr in range(r1, r2 + 1):
        for cc in range(c1, c2 + 1):
            cell = ws.cell(rr, cc)
            if font is not None:
                cell.font = font
            if fill is not None:
                cell.fill = fill
            if border is not None:
                cell.border = border
            if alignment is not None:
                cell.alignment = alignment
            if num_format is not None:
                cell.number_format = num_format


def write_top_church_banner(ws):
    ws.merge_cells("A1:AA2")
    ws.cell(1, 1, "CHURCH OF THE TEMPLE OF GOD")
    apply_range_style(ws, 1, 1, 2, 27, font=FONT_BANNER, fill=FILL_DARK_BANNER, border=BORDER_GRID, alignment=ALIGN_CENTER)
    ws.row_dimensions[1].height = 34.5
    ws.row_dimensions[2].height = 54.75
    for col_let, w_val in COL_WIDTHS_27.items():
        ws.column_dimensions[col_let].width = w_val


def write_parish_or_week_block(
    ws,
    block_start: int,
    short_parish: str,
    blank_rows: int,
    is_hk: bool,
    wk_title_val: str,
    date_cell_val: str,
    sfp_tot_mem_row: int = None,
) -> dict:
    """Writes one complete Parish Weekly Report block starting at `block_start` with `blank_rows` (150, 50, or 20)
    completely blank rows below ADULTS | ADULTS | VISITORS, followed by TOTAL: and AVERAGE:."""
    bs = block_start
    officers = HK_OFFICER_LABELS if is_hk else PH_OFFICER_LABELS
    num_off = len(officers)  # 14 for PH, 10 for HK

    att_hdr_r = bs + 3 + num_off       # bs + 17 for PH, bs + 13 for HK
    adults_hdr_r = att_hdr_r + 1       # bs + 18 for PH, bs + 14 for HK
    first_blank_r = adults_hdr_r + 1   # bs + 19 for PH, bs + 15 for HK
    last_blank_r = first_blank_r + blank_rows - 1
    tot_r = last_blank_r + 1
    avg_r = tot_r + 1

    # 1. Row bs: Table Headers
    ws.row_dimensions[bs].height = 84.75
    ws.cell(bs, 1, wk_title_val)
    ws.merge_cells(start_row=bs, start_column=2, end_row=bs, end_column=3)
    ws.cell(bs, 2, "A.M & P.M Mass\n(ACTIVE)")
    ws.merge_cells(start_row=bs, start_column=10, end_row=bs, end_column=12)
    ws.cell(bs, 10, "A.M & P.M Mass\n(INACTIVE)")
    ws.merge_cells(start_row=bs, start_column=19, end_row=bs, end_column=20)
    ws.cell(bs, 19, "A.M & P.M Mass\n(VISITORS)")
    ws.cell(bs, 27, "REMARKS")

    act_headers = [
        "Mass",
        "Pampamilya",
        "Online\nMinistry",
        "N/A" if is_hk else "Youth\nFellowship",
        "N/A" if is_hk else "Kids\nFellowship",
        "Adal ti\nEvangelio",
    ]
    for idx_h, h_txt in enumerate(act_headers):
        ws.cell(bs, 4 + idx_h, h_txt)
        ws.cell(bs, 13 + idx_h, h_txt)
        ws.cell(bs, 21 + idx_h, h_txt)

    apply_range_style(ws, bs, 1, bs, 27, font=FONT_ACT_HDR, fill=FILL_GREEN_HDR, border=BORDER_GRID, alignment=ALIGN_CENTER)
    ws.cell(bs, 1).font = FONT_WK_TITLE
    for c_mg in (2, 3, 10, 11, 12, 19, 20):
        ws.cell(bs, c_mg).font = FONT_MASS_GRP
    ws.cell(bs, 27).font = FONT_REM_HDR

    # 2. Row bs+1: DATE row & REMARKS box merge
    ws.row_dimensions[bs + 1].height = 33.75
    ws.merge_cells(start_row=bs + 1, start_column=1, end_row=bs + 1, end_column=9)
    ws.merge_cells(start_row=bs + 1, start_column=10, end_row=bs + 1, end_column=18)
    ws.merge_cells(start_row=bs + 1, start_column=19, end_row=bs + 1, end_column=26)
    ws.cell(bs + 1, 1, date_cell_val)
    ws.cell(bs + 1, 10, date_cell_val)
    ws.cell(bs + 1, 19, date_cell_val)
    apply_range_style(ws, bs + 1, 1, bs + 1, 26, font=FONT_DATE, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_LEFT)

    # Merge REMARKS column AA from bs+1 down to last_blank_r
    ws.merge_cells(start_row=bs + 1, start_column=27, end_row=last_blank_r, end_column=27)
    apply_range_style(ws, bs + 1, 27, last_blank_r, 27, font=FONT_DATA, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_TOP_LEFT)

    # 3. Row bs+2: PARISH Banner
    ws.row_dimensions[bs + 2].height = 43.5
    ws.cell(bs + 2, 1, "PARISH:")
    ws.merge_cells(start_row=bs + 2, start_column=2, end_row=bs + 2, end_column=9)
    ws.cell(bs + 2, 2, short_parish)
    ws.merge_cells(start_row=bs + 2, start_column=10, end_row=bs + 2, end_column=18)
    ws.cell(bs + 2, 10, f"{short_parish} — INACTIVE MEMBERS")
    ws.merge_cells(start_row=bs + 2, start_column=19, end_row=bs + 2, end_column=26)
    ws.cell(bs + 2, 19, f"{short_parish} — VISITORS")
    apply_range_style(ws, bs + 2, 1, bs + 2, 26, font=FONT_PARISH_SUB, fill=FILL_GREEN_HDR, border=BORDER_GRID, alignment=ALIGN_CENTER)
    ws.cell(bs + 2, 1).font = FONT_PARISH_LBL
    ws.cell(bs + 2, 1).alignment = ALIGN_LEFT
    for cc_p in range(2, 10):
        ws.cell(bs + 2, cc_p).font = FONT_PARISH_NAME

    # 4. Rows bs+3 .. bs+2+num_off: Liturgical Officers & WEEKLY ATTENDANCE SUMMARY (AUTO-CALCULATED)
    for idx_o, off_lbl in enumerate(officers):
        r_o = bs + 3 + idx_o
        ws.row_dimensions[r_o].height = 22.5
        ws.cell(r_o, 1, off_lbl)
        ws.merge_cells(start_row=r_o, start_column=2, end_row=r_o, end_column=9)
        ws.merge_cells(start_row=r_o, start_column=19, end_row=r_o, end_column=26)
        apply_range_style(ws, r_o, 1, r_o, 9, font=FONT_OFFICER, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_LEFT)
        apply_range_style(ws, r_o, 19, r_o, 26, font=FONT_OFFICER, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_LEFT)

        if idx_o == 0:
            ws.merge_cells(start_row=r_o, start_column=10, end_row=r_o, end_column=18)
            ws.cell(r_o, 10, "WEEKLY ATTENDANCE SUMMARY (AUTO-CALCULATED)")
            apply_range_style(ws, r_o, 10, r_o, 18, font=FONT_SUM_HDR, fill=FILL_MINT_SUB, border=BORDER_GRID, alignment=ALIGN_CENTER)
        elif idx_o in (1, 2, 3):
            ws.merge_cells(start_row=r_o, start_column=10, end_row=r_o, end_column=12)
            lbl_s, src_cols = (
                ("Active Attendance", ["D", "E", "F", "G", "H", "I"]) if idx_o == 1 else
                ("Inactive Attendance", ["M", "N", "O", "P", "Q", "R"]) if idx_o == 2 else
                ("Visitors Attendance", ["U", "V", "W", "X", "Y", "Z"])
            )
            ws.cell(r_o, 10, lbl_s)
            apply_range_style(ws, r_o, 10, r_o, 12, font=FONT_OFFICER, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_LEFT)
            for c_off_i, col_let_src in enumerate(src_cols):
                c_sum_cell = ws.cell(r_o, 13 + c_off_i, f"={col_let_src}{tot_r}")
                c_sum_cell.font = FONT_OFFICER
                c_sum_cell.fill = FILL_WHITE
                c_sum_cell.border = BORDER_GRID
                c_sum_cell.alignment = ALIGN_CENTER
        elif idx_o == 4:
            ws.merge_cells(start_row=r_o, start_column=10, end_row=r_o, end_column=12)
            ws.cell(r_o, 10, "OVERALL TOTAL:")
            apply_range_style(ws, r_o, 10, r_o, 12, font=FONT_SUM_TOT, fill=FILL_MINT_SUB, border=BORDER_GRID, alignment=ALIGN_LEFT)
            r_act_s = bs + 4
            r_vis_s = bs + 6
            for c_off_i, col_let_m in enumerate(["M", "N", "O", "P", "Q", "R"]):
                c_ov = ws.cell(r_o, 13 + c_off_i, f"=SUM({col_let_m}{r_act_s}:{col_let_m}{r_vis_s})")
                c_ov.font = FONT_SUM_TOT
                c_ov.fill = FILL_MINT_SUB
                c_ov.border = BORDER_GRID
                c_ov.alignment = ALIGN_CENTER
        else:
            ws.merge_cells(start_row=r_o, start_column=10, end_row=r_o, end_column=18)
            apply_range_style(ws, r_o, 10, r_o, 18, font=FONT_OFFICER, fill=FILL_WHITE, border=BORDER_GRID, alignment=ALIGN_LEFT)

    # 5. Row att_hdr_r: Attendance: (ACTIVE MEMBERS) | (INACTIVE MEMBERS) | (VISITORS)
    ws.row_dimensions[att_hdr_r].height = 24.0
    ws.merge_cells(start_row=att_hdr_r, start_column=2, end_row=att_hdr_r, end_column=9)
    ws.cell(att_hdr_r, 2, "Attendance: (ACTIVE MEMBERS)")
    ws.merge_cells(start_row=att_hdr_r, start_column=11, end_row=att_hdr_r, end_column=18)
    ws.cell(att_hdr_r, 11, "Attendance: (INACTIVE MEMBERS)")
    ws.merge_cells(start_row=att_hdr_r, start_column=20, end_row=att_hdr_r, end_column=26)
    ws.cell(att_hdr_r, 20, "Attendance: (VISITORS)")
    apply_range_style(ws, att_hdr_r, 1, att_hdr_r, 26, font=FONT_ATT_BANNER, fill=FILL_MINT_SUB, border=BORDER_GRID, alignment=ALIGN_LEFT)

    # 6. Row adults_hdr_r: ADULTS | ADULTS | VISITORS
    ws.row_dimensions[adults_hdr_r].height = 22.5
    ws.merge_cells(start_row=adults_hdr_r, start_column=2, end_row=adults_hdr_r, end_column=9)
    ws.cell(adults_hdr_r, 2, "ADULTS")
    ws.merge_cells(start_row=adults_hdr_r, start_column=11, end_row=adults_hdr_r, end_column=18)
    ws.cell(adults_hdr_r, 11, "ADULTS")
    ws.merge_cells(start_row=adults_hdr_r, start_column=20, end_row=adults_hdr_r, end_column=26)
    ws.cell(adults_hdr_r, 20, "VISITORS")
    apply_range_style(ws, adults_hdr_r, 1, adults_hdr_r, 26, font=FONT_SEC_BANNER, fill=FILL_PALE_SEC, border=BORDER_GRID, alignment=ALIGN_LEFT)

    # 7. Rows first_blank_r .. last_blank_r: Exact requested 150 / 50 / 20 completely blank rows!
    for r_blk in range(first_blank_r, last_blank_r + 1):
        ws.row_dimensions[r_blk].height = 22.5
        for c_blk in range(1, 27):
            cell_b = ws.cell(r_blk, c_blk, None)
            cell_b.font = FONT_DATA
            cell_b.fill = FILL_WHITE
            cell_b.border = BORDER_GRID
            cell_b.alignment = ALIGN_LEFT if c_blk in (3, 12, 20) else ALIGN_CENTER

    # 8. Row tot_r: TOTAL:
    ws.row_dimensions[tot_r].height = 22.5
    ws.merge_cells(start_row=tot_r, start_column=1, end_row=tot_r, end_column=3)
    ws.cell(tot_r, 1, "TOTAL:")
    ws.merge_cells(start_row=tot_r, start_column=10, end_row=tot_r, end_column=12)
    ws.cell(tot_r, 10, "TOTAL:")
    ws.merge_cells(start_row=tot_r, start_column=19, end_row=tot_r, end_column=20)
    ws.cell(tot_r, 19, "TOTAL:")
    apply_range_style(ws, tot_r, 1, tot_r, 27, font=FONT_SUM_TOT, fill=FILL_MINT_SUB, border=BORDER_TOTAL, alignment=ALIGN_CENTER)
    for c_lbl_t in (1, 10, 19):
        ws.cell(tot_r, c_lbl_t).alignment = ALIGN_LEFT

    for idx_c, col_let in enumerate(["D", "E", "F", "G", "H", "I"]):
        ws.cell(tot_r, 4 + idx_c, f"=SUM({col_let}{first_blank_r}:{col_let}{last_blank_r})")
    for idx_c, col_let in enumerate(["M", "N", "O", "P", "Q", "R"]):
        ws.cell(tot_r, 13 + idx_c, f"=SUM({col_let}{first_blank_r}:{col_let}{last_blank_r})")
    for idx_c, col_let in enumerate(["U", "V", "W", "X", "Y", "Z"]):
        ws.cell(tot_r, 21 + idx_c, f"=SUM({col_let}{first_blank_r}:{col_let}{last_blank_r})")

    # 9. Row avg_r: AVERAGE:
    ws.row_dimensions[avg_r].height = 22.5
    ws.merge_cells(start_row=avg_r, start_column=1, end_row=avg_r, end_column=3)
    ws.cell(avg_r, 1, "AVERAGE:")
    ws.merge_cells(start_row=avg_r, start_column=10, end_row=avg_r, end_column=12)
    ws.cell(avg_r, 10, "INACTIVE TOTAL:")
    ws.merge_cells(start_row=avg_r, start_column=19, end_row=avg_r, end_column=20)
    ws.cell(avg_r, 19, "VISITORS TOTAL:")
    apply_range_style(ws, avg_r, 1, avg_r, 27, font=FONT_SUM_TOT, fill=FILL_PALE_SEC, border=BORDER_AVG, alignment=ALIGN_CENTER, num_format="0%")
    for c_lbl_a in (1, 10, 19):
        ws.cell(avg_r, c_lbl_a).alignment = ALIGN_LEFT

    sfp_cols = ["B", "C", "D", "E", "F", "G"]
    for idx_c, col_let in enumerate(["D", "E", "F", "G", "H", "I"]):
        if sfp_tot_mem_row is not None:
            ws.cell(avg_r, 4 + idx_c, f"=IFERROR({col_let}{tot_r}/'SUMMARY FOR POSTING'!{sfp_cols[idx_c]}{sfp_tot_mem_row},0)")
        else:
            ws.cell(avg_r, 4 + idx_c, f"=IFERROR({col_let}{tot_r}/0,0)")
        ws.cell(avg_r, 4 + idx_c).number_format = "0%"

    for idx_c, col_let in enumerate(["M", "N", "O", "P", "Q", "R"]):
        c_in_t = ws.cell(avg_r, 13 + idx_c, f"={col_let}{tot_r}")
        c_in_t.number_format = "#,##0"
    for idx_c, col_let in enumerate(["U", "V", "W", "X", "Y", "Z"]):
        c_v_t = ws.cell(avg_r, 21 + idx_c, f"={col_let}{tot_r}")
        c_v_t.number_format = "#,##0"

    return {
        "block_start": bs,
        "rem_row": bs + 1,
        "parish_row": bs + 2,
        "att_hdr_row": att_hdr_r,
        "adults_hdr_row": adults_hdr_r,
        "first_blank_row": first_blank_r,
        "last_blank_row": last_blank_r,
        "total_row": tot_r,
        "avg_row": avg_r,
    }


def rebuild_master_template_and_52_weekly_files():
    master_path = "PWR. 2027 MASTER TEMPLATE (JAN. TO DEC. 2027) - UPDATED.xlsx"
    wb = openpyxl.load_workbook(master_path, data_only=False)

    # Preserve embedded images on PARISH WEEKLY REPORT before rebuilding sheet
    old_pwr = wb["PARISH WEEKLY REPORT"]
    saved_pwr_images = list(getattr(old_pwr, "_images", []))
    idx_pwr = wb.sheetnames.index("PARISH WEEKLY REPORT")
    wb.remove(old_pwr)
    ws_pwr = wb.create_sheet(title="PARISH WEEKLY REPORT", index=idx_pwr)
    ws_pwr.views.sheetView[0].showGridLines = True
    for img in saved_pwr_images:
        ws_pwr.add_image(copy.deepcopy(img))

    write_top_church_banner(ws_pwr)

    cur_r = 3
    block_meta_by_parish = {}
    for p_num, p_full, p_short, p_key, n_blank, sfp_r, pmr_r, y_off, k_off in PARISH_SPECS:
        is_hk = (p_key == "HONGKONG")
        meta = write_parish_or_week_block(
            ws_pwr,
            block_start=cur_r,
            short_parish=p_short,
            blank_rows=n_blank,
            is_hk=is_hk,
            wk_title_val="=SETTINGS!B4",
            date_cell_val='="DATE: "&TEXT(SETTINGS!$B$2,"mm-dd-yy")',
            sfp_tot_mem_row=sfp_r,
        )
        block_meta_by_parish[p_full] = meta
        cur_r = meta["avg_row"] + 2  # 1 blank separator row between parish blocks

    # Update PARISH MONITORING REPORT formulas:
    # - Mass (Col 3), Pampamilya (Col 4), Online Ministry (Col 5), Adal ti Evangelio (Col 8)
    #   combine ONLY Seniors/Adults (A) and Youths (Y) -> "A-0\nY-0" (NEVER K-0!)
    # - Youth Fellowship (Col 6) -> "Y-0"
    # - Kids Fellowship (Col 7) -> "K-0"
    ws_pmr = wb["PARISH MONITORING REPORT"]
    for p_num, p_full, p_short, p_key, n_blank, sfp_r, pmr_r, y_off, k_off in PARISH_SPECS:
        meta = block_meta_by_parish[p_full]
        fb = meta["first_blank_row"]
        lb = meta["last_blank_row"]
        rem_r = meta["rem_row"]
        adults_hdr = meta["adults_hdr_row"]
        if p_key == "HONGKONG":
            for c_pmr, col_let in [(3, "D"), (4, "E"), (5, "F"), (8, "I")]:
                ws_pmr.cell(pmr_r, c_pmr, f'="A-"&(SUM(\'PARISH WEEKLY REPORT\'!{col_let}{fb}:{col_let}{lb}))')
            ws_pmr.cell(pmr_r, 6, "N/A")
            ws_pmr.cell(pmr_r, 7, "N/A")
            ws_pmr.cell(pmr_r, 12, f'=IF(\'PARISH WEEKLY REPORT\'!AA{rem_r}="","",\'PARISH WEEKLY REPORT\'!AA{rem_r})')
        else:
            # Split range at canonical YOUTHS & KIDS offsets so A- sums Adults/Seniors and Y- sums Youths (no K-!)
            y_hdr_r = adults_hdr + y_off
            k_hdr_r = adults_hdr + k_off
            a_start, a_end = fb, y_hdr_r - 1
            y_start, y_end = y_hdr_r + 1, k_hdr_r - 1
            k_start, k_end = k_hdr_r + 1, lb
            for c_pmr, col_let in [(3, "D"), (4, "E"), (5, "F"), (8, "I")]:
                ws_pmr.cell(
                    pmr_r,
                    c_pmr,
                    f'="A-"&(SUM(\'PARISH WEEKLY REPORT\'!{col_let}{a_start}:{col_let}{a_end}))'
                    f'&CHAR(10)&"Y-"&(SUM(\'PARISH WEEKLY REPORT\'!{col_let}{y_start}:{col_let}{y_end}))'
                )
            ws_pmr.cell(pmr_r, 6, f'="Y-"&(SUM(\'PARISH WEEKLY REPORT\'!G{y_start}:G{y_end}))')
            ws_pmr.cell(pmr_r, 7, f'="K-"&(SUM(\'PARISH WEEKLY REPORT\'!H{k_start}:H{k_end}))')
            hv_idx = p_num + 6  # rows 7..15 in HOUSE VISITATION / Missionary Work / Indoctrination / DEVOTION
            ws_pmr.cell(
                pmr_r,
                12,
                f"='PARISH WEEKLY REPORT'!AA{rem_r}"
                f'&IF(\'HOUSE VISITATION\'!I{hv_idx}="",""," [HV: "&\'HOUSE VISITATION\'!I{hv_idx}&"]")'
                f'&IF(\'Missionary Work   Outreach\'!I{hv_idx}="",""," [MW: "&\'Missionary Work   Outreach\'!I{hv_idx}&"]")'
                f'&IF(\'Indoctrination   Discipleship\'!I{hv_idx}="",""," [IND: "&\'Indoctrination   Discipleship\'!I{hv_idx}&"]")'
                f'&IF(DEVOTION!Q{hv_idx}="",""," [DEV: "&DEVOTION!Q{hv_idx}&"]")'
            )

    # Update SUMMARY FOR POSTING TOTAL OF ATTENDEES row references
    ws_sfp = wb["SUMMARY FOR POSTING"]
    ws_sfp.row_dimensions[5].height = 34.0
    for r_hdr_sfp in (6, 11, 16, 21, 26, 31, 36, 41, 46, 51):
        ws_sfp.row_dimensions[r_hdr_sfp].height = 34.0
    for p_num, p_full, p_short, p_key, n_blank, sfp_r, pmr_r, y_off, k_off in PARISH_SPECS:
        meta = block_meta_by_parish[p_full]
        tot_r = meta["total_row"]
        att_r_sfp = sfp_r + 1
        for idx_c, col_let in enumerate(["D", "E", "F", "G", "H", "I"]):
            ws_sfp.cell(att_r_sfp, 2 + idx_c, f"='PARISH WEEKLY REPORT'!{col_let}{tot_r}")

    # Default SETTINGS to January 1st Week (2027-01-02, week 1)
    ws_set = wb["SETTINGS"]
    ws_set.cell(2, 2, datetime.datetime(2027, 1, 2))
    ws_set.cell(3, 2, 1)

    wb.save(master_path)
    print(f"Rebuilt Master Template: {master_path} (PARISH WEEKLY REPORT max_row={ws_pwr.max_row})")

    # Now generate all 52 weekly files across 12 monthly folders in '2. CTG Ministry Hub (Weekly Report January-December 2027)'
    out_root = "2027_blank_folders_build"
    if os.path.exists(out_root):
        shutil.rmtree(out_root)
    weekly_root = os.path.join(out_root, "2. CTG Ministry Hub (Weekly Report January-December 2027)")
    os.makedirs(weekly_root, exist_ok=True)
    shutil.copy2(master_path, os.path.join(weekly_root, master_path))
    if os.path.exists("CTG_PWR_2027_CONSOLIDATION.xlsx"):
        shutil.copy2("CTG_PWR_2027_CONSOLIDATION.xlsx", os.path.join(out_root, "CTG_PWR_2027_CONSOLIDATION.xlsx"))
        shutil.copy2("CTG_PWR_2027_CONSOLIDATION.xlsx", os.path.join(weekly_root, "CTG_PWR_2027_CONSOLIDATION.xlsx"))

    # Use zipfile XML replacement on SETTINGS sheet for ultra-fast, image-safe generation of all 52 weekly files!
    for m_folder, m_title, m_up, weeks_list in MONTH_CALENDAR_2027:
        m_dir = os.path.join(weekly_root, m_folder)
        os.makedirs(m_dir, exist_ok=True)
        for wk_lbl, wk_num, sat_dt, _ in weeks_list:
            wb_w = openpyxl.load_workbook(master_path, data_only=False)
            wb_w["SETTINGS"].cell(2, 2, sat_dt)
            wb_w["SETTINGS"].cell(3, 2, wk_num)
            wk_fname = f"PWR. {m_title} {wk_lbl}.xlsx"
            wb_w.save(os.path.join(m_dir, wk_fname))

    print("Generated all 52 weekly files across 12 monthly folders.")
    return out_root, block_meta_by_parish


def build_all_10_per_parish_12month_workbooks(out_root: str):
    """Builds all 10 Per-Parish 12-Month Weekly Report Workbooks ('1. LIPAY NORTE PARISH WEEKLY REPORTS (JAN. TO DEC. 2027).xlsx'
    .. '10. HONGKONG PARISH WEEKLY REPORTS (JAN. TO DEC. 2027).xlsx') with 12 sheets (JANUARY..DECEMBER),
    stacking all weeks of each month vertically with 150 / 50 / 20 blank rows per week + TOTAL: and AVERAGE:,
    and packs them into parish_templates_2027/pwr_2027_parish_templates.tar.xz and the downloadable folder bundle."""
    os.makedirs("parish_templates_2027", exist_ok=True)
    per_parish_out_dir = os.path.join(
        out_root,
        "2. CTG Ministry Hub (Weekly Report January-December 2027)",
        "Per-Parish 12-Month Weekly Report Templates (2027)",
    )
    upload_here_root = os.path.join(out_root, "Upload the Image_Excel File here!")
    os.makedirs(per_parish_out_dir, exist_ok=True)
    os.makedirs(upload_here_root, exist_ok=True)

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        for p_num, p_full, p_short, p_key, n_blank, _, _, _, _ in PARISH_SPECS:
            is_hk = (p_key == "HONGKONG")
            p_display_short = "HONGKONG" if is_hk else p_short
            wb_p = openpyxl.Workbook()
            default_ws = wb_p.active

            for _, _, m_up, weeks_list in MONTH_CALENDAR_2027:
                ws_m = wb_p.create_sheet(title=m_up)
                ws_m.views.sheetView[0].showGridLines = True
                write_top_church_banner(ws_m)
                cur_r = 3
                for wk_lbl, _, _, date_mm_dd_yy in weeks_list:
                    meta_w = write_parish_or_week_block(
                        ws_m,
                        block_start=cur_r,
                        short_parish=p_display_short,
                        blank_rows=n_blank,
                        is_hk=is_hk,
                        wk_title_val=f"(Weekly Report-{wk_lbl} of {m_up} 2027)",
                        date_cell_val=f"DATE: {date_mm_dd_yy}",
                        sfp_tot_mem_row=None,
                    )
                    cur_r = meta_w["avg_row"] + 2

            wb_p.remove(default_ws)
            wb_bytes_io = io.BytesIO()
            wb_p.save(wb_bytes_io)
            wb_bytes = wb_bytes_io.getvalue()

            # Save local cached copy in parish_templates_2027/PARISH_WORKBOOK_{KEY}.xlsx
            local_pp_cache = os.path.join("parish_templates_2027", f"PARISH_WORKBOOK_{p_key}.xlsx")
            with open(local_pp_cache, "wb") as f_lc:
                f_lc.write(wb_bytes)

            # Save numbered Per-Parish 12-Month Workbook in downloadable bundle
            numbered_fname = f"{p_num}. {p_full} WEEKLY REPORTS (JAN. TO DEC. 2027).xlsx"
            with open(os.path.join(per_parish_out_dir, numbered_fname), "wb") as f_pp:
                f_pp.write(wb_bytes)

            p_upload_sub = os.path.join(upload_here_root, p_full)
            os.makedirs(p_upload_sub, exist_ok=True)
            with open(os.path.join(p_upload_sub, numbered_fname), "wb") as f_up:
                f_up.write(wb_bytes)

            # Pack inner zip members under "{p_key}/..." into pwr_2027_parish_templates.tar.xz
            with zipfile.ZipFile(io.BytesIO(wb_bytes), "r") as zf_in:
                for zinfo in zf_in.infolist():
                    data_z = zf_in.read(zinfo.filename)
                    tinfo = tarfile.TarInfo(name=f"{p_key}/{zinfo.filename}")
                    tinfo.size = len(data_z)
                    tf.addfile(tinfo, io.BytesIO(data_z))

            print(f"Built {numbered_fname}: {n_blank} blank rows/week across 12 months ({len(wb_bytes):,} bytes)")

    compressed_xz = lzma.compress(tar_buf.getvalue(), preset=6)
    archive_out_path = os.path.join("parish_templates_2027", "pwr_2027_parish_templates.tar.xz")
    with open(archive_out_path, "wb") as f_xz:
        f_xz.write(compressed_xz)
    print(f"Updated {archive_out_path} ({len(compressed_xz):,} bytes)")


if __name__ == "__main__":
    out_root_dir, _ = rebuild_master_template_and_52_weekly_files()
    build_all_10_per_parish_12month_workbooks(out_root_dir)
