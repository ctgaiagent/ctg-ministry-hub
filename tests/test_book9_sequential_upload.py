import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock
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

    def test_default_upload_folder_is_book9_and_sequence_starts_after_0019(self) -> None:
        cfg = get_google_drive_config()
        self.assertEqual(cfg["book9_folder_id"], DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID)
        self.assertEqual(format_book9_scan_filename(20), f"{BOOK9_SCAN_FILENAME_PREFIX}0020.JPG")
        self.assertEqual(extract_page_hint_from_filename("BC_120261123_174501_0019.JPG"), "4164")
        self.assertEqual(extract_page_hint_from_filename("BC_120261123_174501_0020.JPG"), "4165")
        self.assertEqual(extract_page_hint_from_filename("BC_120261123_174501_0025.JPG"), "4170")

        next_s = get_next_book9_scan_sequence_start(db=self.db, drive=None)
        self.assertEqual(next_s, 20)

    def test_direct_upload_to_book9_drive_and_sequential_increment(self) -> None:
        mock_svc = MagicMock()
        mock_svc.files().list().execute.return_value = {
            "files": [
                {"id": "drv_19", "name": "BC_120261123_174501_0019.JPG"},
            ]
        }
        uploaded_bodies = []

        drive_mgr = GoogleDriveManager(
            drive_service=mock_svc,
            config={
                "root_folder_id": "root_bap",
                "book9_folder_id": DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
                "upload_folder_id": DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID,
                "workbook_file_id": "",
            },
        )

        def _fake_upload_private(file_bytes, filename, mime_type, folder_id):
            uploaded_bodies.append({"name": filename, "parents": [folder_id], "mime_type": mime_type, "size": len(file_bytes)})
            return {"id": f"drv_new_{len(uploaded_bodies)}", "name": filename}

        drive_mgr.upload_private_file = _fake_upload_private
        reg = RegistrationService(self.db, self.authz, drive=drive_mgr)

        payload = {c: "" for c in HISTORICAL_27_COLUMNS}
        payload.update({
            "Parish": "Lipay Norte Parish",
            "Name of the Child": "Baby Sequential One",
            "Date of Baptism": "January 10, 2027",
            "Year of Baptism": "2027",
        })
        jpg_b = _make_sample_jpg_bytes()
        res = reg.register_new_baptism(
            self.parish_id,
            payload,
            uploaded_images=[
                {"bytes": jpg_b, "filename": "photo_from_phone_1.jpg", "mime_type": "image/jpeg"},
                {"bytes": jpg_b, "filename": "photo_from_phone_2.jpg", "mime_type": "image/jpeg"},
            ],
            sync_to_drive_excel=False,
            upload_images_immediately_to_drive=True,
        )

        # Images renamed sequentially to 0020 and 0021 and uploaded directly to BOOK 9!
        self.assertEqual(
            res["assigned_image_filenames"],
            ["BC_120261123_174501_0020.JPG", "BC_120261123_174501_0021.JPG"],
        )
        self.assertEqual(len(res["uploaded_drive_file_ids"]), 2)
        self.assertEqual(uploaded_bodies[0]["name"], "BC_120261123_174501_0020.JPG")
        self.assertEqual(uploaded_bodies[0]["parents"], [DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID])
        self.assertEqual(uploaded_bodies[1]["name"], "BC_120261123_174501_0021.JPG")
        self.assertEqual(uploaded_bodies[1]["parents"], [DEFAULT_BAPTISMAL_BOOK9_FOLDER_ID])

        # Record itself remains Pending Verification until Master Admin approves & encodes to Excel
        self.assertEqual(res["verification_status"], "Pending Verification")
        self.assertEqual(res["workbook_update_status"], "AWAITING_ADMIN_CONFIRMATION")

        # Next registration continues cleanly at 0022!
        self.assertEqual(get_next_book9_scan_sequence_start(db=self.db, drive=drive_mgr), 22)

        # Confirmed association created in BOOK 9
        assocs = self.db.fetch_all(
            "SELECT book_folder, image_filename, match_status FROM historical_image_associations WHERE record_id = %s ORDER BY image_filename ASC",
            (res["record_id"],),
        )
        self.assertEqual(len(assocs), 2)
        self.assertEqual(assocs[0]["book_folder"], "BOOK 9")
        self.assertEqual(assocs[0]["image_filename"], "BC_120261123_174501_0020.JPG")
        self.assertEqual(assocs[0]["match_status"], "CONFIRMED")


if __name__ == "__main__":
    unittest.main()
