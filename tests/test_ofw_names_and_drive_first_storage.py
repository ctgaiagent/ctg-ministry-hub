import os
import tempfile
import unittest
import openpyxl

from core.drive_storage_guard import (
    get_local_ephemeral_storage_mb,
    prune_local_ephemeral_storage,
)


class TestOfwNamesIsolatedEditsAndDriveFirstStorage(unittest.TestCase):
    def setUp(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            self.app_src = fh.read()

    def test_active_and_inactive_ofw_and_isolated_edits_present(self) -> None:
        self.assertIn("ALL_MEMBER_CATEGORY_OPTIONS", self.app_src)
        self.assertIn('"ACTIVE OFW"', self.app_src)
        self.assertIn('"INACTIVE OFW"', self.app_src)
        self.assertIn('return "Active OFW"', self.app_src)
        self.assertIn('return "Inactive OFW"', self.app_src)
        self.assertIn("preserve_explicit_category: bool = False", self.app_src)
        self.assertIn("_changed_fields", self.app_src)
        self.assertIn("_ctg_prune_local_storage", self.app_src)

    def test_excel_member_names_cleaned_and_formulas_intact(self) -> None:
        wb = openpyxl.load_workbook("CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx", read_only=True, data_only=False)
        try:
            def _cell(sheet: str, r: int, c: int):
                for row in wb[sheet].iter_rows(min_row=r, max_row=r, min_col=c, max_col=c, values_only=True):
                    return row[0]
                return None

            self.assertEqual(_cell("CABA PARISH", 18, 4), "Zenaida Tobias Claro")
            self.assertEqual(_cell("CABA PARISH", 32, 4), "Zion Claro")
            self.assertEqual(_cell("MANILA PARISH", 8, 4), "Joseph Tanael")
            self.assertEqual(_cell("MANILA PARISH", 15, 4), "Marlou E. Sanidad")
            self.assertEqual(_cell("POBLACION PARISH", 11, 4), "John Nygel Benabice")
            self.assertEqual(_cell("POBLACION PARISH", 21, 4), "Jinefer B. Benabice")
            self.assertEqual(_cell("POBLACION PARISH", 23, 4), "Jenny Joy B. Benabice")
            self.assertEqual(_cell("POBLACION PARISH", 50, 4), "Kasandra Astive")
            self.assertEqual(_cell("MALANAS PARISH", 5, 4), "Rey Jesus B. Macafe")
            self.assertEqual(_cell("MALANAS PARISH", 10, 4), "Celdon Xyllyx Jay Macafe")
            self.assertEqual(_cell("SANTIAGO PARISH", 9, 4), "Salvacion G. Emboltorio")
            self.assertEqual(_cell("SANTIAGO PARISH", 19, 4), "Ralph M. Riofrio")
            self.assertEqual(_cell("ANDABUEN PARISH", 19, 4), "Christian C. Caalim")
            self.assertEqual(_cell("ANDABUEN PARISH", 31, 4), "Flordiliza G. Cervera")
            self.assertEqual(_cell("HONGKONG PARISH", 12, 4), "Rowena A. Claro")

            # Formulas preserved 100%
            self.assertTrue(str(_cell("LIPAY NORTE PARISH", 5, 2)).startswith("="))
            self.assertTrue(str(_cell("LIPAY NORTE PARISH", 5, 8)).startswith("="))
            self.assertTrue(str(_cell("LIPAY NORTE PARISH", 5, 9)).startswith("="))
            self.assertTrue(str(_cell("HEAD OF FAMILY MASTER", 4, 7)).startswith("="))

            # DROPDOWN LISTS includes ACTIVE OFW & INACTIVE OFW
            self.assertEqual(_cell("DROPDOWN LISTS", 6, 3), "ACTIVE OFW")
            self.assertEqual(_cell("DROPDOWN LISTS", 7, 3), "INACTIVE OFW")
            self.assertEqual(_cell("DROPDOWN LISTS", 17, 7), "ACTIVE OFW")
            self.assertEqual(_cell("DROPDOWN LISTS", 18, 7), "INACTIVE OFW")
        finally:
            wb.close()

    def test_drive_first_ephemeral_pruner_keeps_core_files_and_trims_temp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bkp_dir = os.path.join(td, "ctg_secure_backups")
            os.makedirs(bkp_dir, exist_ok=True)
            for i in range(4):
                p = os.path.join(bkp_dir, f"CTG_MASTER_BACKUP_20261229_00000{i}.ctgenc")
                with open(p, "wb") as f:
                    f.write(b"x" * 2048)
                os.utime(p, (1000 + i, 1000 + i))
            for i in range(5):
                p = os.path.join(td, f"PWR_January_{i}st_Week.xlsx")
                with open(p, "wb") as f:
                    f.write(b"y" * 2048)
                os.utime(p, (1000 + i, 1000 + i))
            core_xl = os.path.join(td, "CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx")
            with open(core_xl, "wb") as f:
                f.write(b"KEEP_ME")

            stats = prune_local_ephemeral_storage(base_dir=td, keep_backups=1, keep_weekly_cache=2)
            self.assertEqual(stats["backups_removed"], 3)
            self.assertEqual(stats["weekly_cache_removed"], 3)
            self.assertTrue(os.path.exists(core_xl))
            self.assertGreaterEqual(get_local_ephemeral_storage_mb(td), 0.0)


if __name__ == "__main__":
    unittest.main()
