import io
import os
import tempfile
import unittest
import openpyxl
import pandas as pd

from core.low_ram_excel import (
    embed_vault_cells_xml_fast,
    load_fast_census_json_gz,
    patch_member_edits_xml_fast,
    save_fast_census_json_gz,
)


class TestLowRamExcelAndZeroOhNo(unittest.TestCase):
    def test_embed_vault_cells_xml_fast_preserves_workbook_and_writes_vault(self) -> None:
        with open("CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx", "rb") as fh:
            raw = fh.read()
        out = embed_vault_cells_xml_fast(raw, {(1, 1): "CTG_VAULT_TEST_RT", (2, 1): "CTG_VAULT_TEST_G1"})
        wb = openpyxl.load_workbook(io.BytesIO(out), read_only=True, data_only=False)
        try:
            rows = list(wb["_CTG_SYSTEM_VAULT"].iter_rows(min_row=1, max_row=2, max_col=1, values_only=True))
            self.assertEqual(rows[0][0], "CTG_VAULT_TEST_RT")
            self.assertEqual(rows[1][0], "CTG_VAULT_TEST_G1")
        finally:
            wb.close()

    def test_patch_member_edits_xml_fast_updates_only_target_row_and_keeps_formulas(self) -> None:
        with open("CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx", "rb") as fh:
            raw = fh.read()
        patched, cnt, msg = patch_member_edits_xml_fast(
            raw,
            [{
                "parish_name": "LIPAY NORTE PARISH",
                "family_id": "CTG-LN-FAM-0001",
                "orig_full_name": "Abel A. Claro",
                "payload": {
                    "_changed_fields": ["Category", "Remarks"],
                    "Category": "ACTIVE OFW",
                    "Remarks": "Unit Test Safe Edit",
                },
            }],
        )
        self.assertIsNotNone(patched, msg)
        self.assertEqual(cnt, 1)
        wb = openpyxl.load_workbook(io.BytesIO(patched), read_only=True, data_only=False)
        try:
            r5 = list(wb["LIPAY NORTE PARISH"].iter_rows(min_row=5, max_row=5, max_col=18, values_only=True))[0]
            r6 = list(wb["LIPAY NORTE PARISH"].iter_rows(min_row=6, max_row=6, max_col=18, values_only=True))[0]
            self.assertEqual(r5[8], "ACTIVE OFW")
            self.assertEqual(r5[17], "Unit Test Safe Edit")
            self.assertTrue(str(r5[1]).startswith("="))
            self.assertTrue(str(r5[7]).startswith("="))
            self.assertTrue(str(r6[8]).startswith("="))
            self.assertEqual(r6[3], "May-Ann D. Claro")
        finally:
            wb.close()

    def test_cross_version_json_gz_census_cache_exists_and_roundtrips(self) -> None:
        self.assertTrue(os.path.exists(".ctg_fast_census_df_cache.json.gz"))
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "c.json.gz")
            df = pd.DataFrame([{"Parish": "DUPLAS PARISH", "Full Name": "Espirita L. Ammang", "Status": "ACTIVE"}])
            self.assertTrue(save_fast_census_json_gz(p, "sig123", "test.xlsx", df))
            loaded = load_fast_census_json_gz(p, "sig123")
            self.assertIsNotNone(loaded)
            self.assertEqual(len(loaded["df"]), 1)
            self.assertIsNone(load_fast_census_json_gz(p, "wrong_sig"))

    def test_app_uses_zero_oom_xml_patchers(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("_ctg_embed_vault_xml_fast", src)
        self.assertIn("_ctg_patch_members_xml_fast", src)
        self.assertIn("_ctg_load_census_json_gz", src)


if __name__ == "__main__":
    unittest.main()
