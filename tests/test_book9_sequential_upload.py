import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock
import openpyxl
from PIL import Image

from baptismal.authentication import AuthService
from baptismal.authorization import AuthorizationService
from baptismal.config import (
    BOOK9_SCAN_FILENAME_PREFIX,
    DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
    HISTORICAL_27_COLUMNS,
    get_google_drive_config,
)
from baptismal.database import DatabaseManager
from baptismal.excel_manager import (
    YEARLY_NEW_BAPTISM_HEADERS,
    ensure_yearly_baptism_sheets_in_workbook_bytes,
)
from baptismal.google_drive import GoogleDriveManager
from baptismal.image_matching import extract_page_hint_from_filename
from baptismal.migrations import run_migrations
from baptismal.registration import (
    RegistrationService,
    format_book9_scan_filename,
    get_next_book9_scan_sequence_start,
)


def _make_sample_jpg_bytes() -> bytes:
    im = Image.new("RGB", (60, 40), (20, 48, 86))
    buf = io.BytesIO()
    im.save(buf, format="JPEG")
    return buf.getvalue()


def _make_base_overall_workbook_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(HISTORICAL_27_COLUMNS)
    ws.append([f"Hist_{i}" for i in range(1, 28)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestBook9SequentialBaptismalUpload(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(f"sqlite:///{os.path.join(self.tmp_dir.name, 'b9_test.db')}")
        run_migrations(self.db)
        self.auth = AuthService(self.db)
        self.authz = AuthorizationService(self.db)
        self.master_id = self.auth.create_account("master_b9", "Master Admin", "Master Admin", plain_password="MasterPass!2027")
        self.parish_id = self.auth.create_account(
            "lipay_b9",
            "Lipay Leader",
            "Parish Leader Admin",
            assigned_parish="Lipay Norte Parish",
            plain_password="ParishPass!2027",
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_default_upload_folder_is_book9_and_2026_2027_headers_with_datetime(self) -> None:
        cfg = get_google_drive_config()
        self.assertEqual(cfg["book9_folder_id"], DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID)
        self.assertEqual(format_book9_scan_filename(20), f"{BOOK9_SCAN_FILENAME_PREFIX}0020.JPG")
        self.assertEqual(extract_page_hint_from_filename("BC_120261123_174501_0019.JPG"), "4164")
        self.assertEqual(extract_page_hint_from_filename("BC_120261123_174501_0020.JPG"), "4165")

        base_wb = _make_base_overall_workbook_bytes()
        prepped_b, sheets = ensure_yearly_baptism_sheets_in_workbook_bytes(base_wb)
        self.assertEqual(sheets, ["NEW BAPTISMS - 2026", "NEW BAPTISMS - 2027"])
        wb_chk = openpyxl.load_workbook(io.BytesIO(prepped_b))
        self.assertIn("NEW BAPTISMS - 2026", wb_chk.sheetnames)
        self.assertIn("NEW BAPTISMS - 2027", wb_chk.sheetnames)
        for s_nm in ("NEW BAPTISMS - 2026", "NEW BAPTISMS - 2027"):
            row1 = [wb_chk[s_nm].cell(1, ci).value for ci in range(1, len(YEARLY_NEW_BAPTISM_HEADERS) + 1)]
            self.assertEqual(row1, YEARLY_NEW_BAPTISM_HEADERS)
            self.assertIn("Date & Time Encoded", row1)
            self.assertIn("Approved By", row1)
            self.assertIn("BOOK 9 Image Filename", row1)
            self.assertIn("Approval Status", row1)

    def test_parish_leader_stages_only_then_master_approval_pushes_book9_and_2026_2027_excel(self) -> None:
        mock_svc = MagicMock()
        mock_svc.files().list().execute.return_value = {
            "files": [{"id": "drv_19", "name": "BC_120261123_174501_0019.JPG"}]
        }
        uploaded_bodies = []
        workbook_store = {"bytes": _make_base_overall_workbook_bytes()}

        drive_mgr = GoogleDriveManager(
            drive_service=mock_svc,
            config={
                "root_folder_id": "root_bap",
                "book9_folder_id": DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
                "upload_folder_id": DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
                "workbook_file_id": "wb_overall_123",
            },
        )
        drive_mgr.ensure_baptismal_folder_tree = lambda: {
            "BOOK 9": DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
            "BACKUPS": "bk_folder_1",
        }
        drive_mgr.verify_workbook_write_access = lambda fid: {"id": fid, "headRevisionId": "rev_1"}
        drive_mgr.download_file_bytes = lambda fid: workbook_store["bytes"]

        def _fake_update_wb(fid, new_bytes, mime, expected_revision_id=""):
            workbook_store["bytes"] = new_bytes
            return {"id": fid, "headRevisionId": "rev_2"}

        def _fake_upload_private(file_bytes, filename, mime_type, folder_id):
            uploaded_bodies.append({"name": filename, "parents": [folder_id], "mime_type": mime_type})
            return {"id": f"drv_new_{len(uploaded_bodies)}", "name": filename}

        drive_mgr.update_existing_file_bytes = _fake_update_wb
        drive_mgr.upload_private_file = _fake_upload_private

        reg = RegistrationService(self.db, self.authz, drive=drive_mgr)

        # 1. Parish Leader submits record + 2 images -> ZERO Google Drive uploads allowed!
        payload = {c: "" for c in HISTORICAL_27_COLUMNS}
        payload.update({
            "Parish": "Lipay Norte Parish",
            "Name of the Child": "Baby Approved 2027",
            "Date of Baptism": "January 10, 2027",
            "Year of Baptism": "2027",
        })
        jpg_b = _make_sample_jpg_bytes()
        res_sub = reg.register_new_baptism(
            self.parish_id,
            payload,
            uploaded_images=[
                {"bytes": jpg_b, "filename": "phone_img_1.jpg", "mime_type": "image/jpeg"},
                {"bytes": jpg_b, "filename": "phone_img_2.jpg", "mime_type": "image/jpeg"},
            ],
            sync_to_drive_excel=True,
            upload_images_immediately_to_drive=True,
        )
        self.assertEqual(res_sub["verification_status"], "Pending Verification")
        self.assertEqual(res_sub["workbook_update_status"], "AWAITING_ADMIN_CONFIRMATION")
        self.assertEqual(res_sub["uploaded_drive_file_ids"], [])
        self.assertEqual(len(uploaded_bodies), 0, "Parish Leader submit MUST NOT touch Google Drive!")

        # 2. Master Admin approves -> NOW images upload to BOOK 9 (0020 & 0021) AND record encodes into NEW BAPTISMS - 2027 with Date & Time!
        conf_res = reg.confirm_and_sync_submission_to_drive(self.master_id, res_sub["record_id"], sync_to_drive=True)
        self.assertEqual(conf_res["verification_status"], "Approved")
        self.assertEqual(conf_res["workbook_update_status"], "SYNCED")
        self.assertEqual(
            conf_res["assigned_image_filenames"],
            ["BC_120261123_174501_0020.JPG", "BC_120261123_174501_0021.JPG"],
        )

        b9_uploads = [u for u in uploaded_bodies if u["parents"] == [DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID]]
        self.assertEqual([u["name"] for u in b9_uploads], ["BC_120261123_174501_0020.JPG", "BC_120261123_174501_0021.JPG"])

        wb_out = openpyxl.load_workbook(io.BytesIO(workbook_store["bytes"]))
        self.assertEqual(wb_out["Sheet1"].max_row, 2)
        self.assertIn("NEW BAPTISMS - 2026", wb_out.sheetnames)
        self.assertIn("NEW BAPTISMS - 2027", wb_out.sheetnames)
        ws_2027 = wb_out["NEW BAPTISMS - 2027"]
        self.assertEqual(ws_2027.max_row, 2)
        headers_2027 = [ws_2027.cell(1, ci).value for ci in range(1, ws_2027.max_column + 1)]
        row2_map = {headers_2027[ci - 1]: ws_2027.cell(2, ci).value for ci in range(1, ws_2027.max_column + 1)}
        self.assertEqual(row2_map["Record ID"], res_sub["record_id"])
        self.assertEqual(row2_map["Name of the Child"], "Baby Approved 2027")
        self.assertIn("PHT", str(row2_map["Date & Time Encoded"]))
        self.assertEqual(row2_map["Approved By"], "Master Admin")
        self.assertEqual(row2_map["BOOK 9 Image Filename"], "BC_120261123_174501_0020.JPG, BC_120261123_174501_0021.JPG")
        self.assertEqual(row2_map["Approval Status"], "Approved")

        prep_out = reg.prepare_2026_2027_workbook_headers_on_drive(self.master_id)
        self.assertEqual(prep_out["status"], "SYNCED")
        self.assertEqual(prep_out["ensured_sheets"], ["NEW BAPTISMS - 2026", "NEW BAPTISMS - 2027"])
        with self.assertRaises(PermissionError):
            reg.prepare_2026_2027_workbook_headers_on_drive(self.parish_id)

        self.assertEqual(get_next_book9_scan_sequence_start(db=self.db, drive=drive_mgr), 22)


if __name__ == "__main__":
    unittest.main()
