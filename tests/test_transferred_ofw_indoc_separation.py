import pickle
import re
import unittest
import zipfile


class TestTransferredMembersOfwAndIndocSeparation(unittest.TestCase):
    def setUp(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            self.app_src = fh.read()

    def test_app_separates_active_ofw_inactive_ofw_and_indoc_into_transferred_members(self) -> None:
        self.assertIn("def classify_transferred_area_group(", self.app_src)
        self.assertIn('return "ACTIVE OFW"', self.app_src)
        self.assertIn('return "INACTIVE OFW"', self.app_src)
        self.assertIn('return "ON GOING INDOC"', self.app_src)
        self.assertIn('("ACTIVE IN OTHER PARISH", "ACTIVE OFW", "INACTIVE OFW", "ON GOING INDOC")', self.app_src)
        self.assertIn("📍 Active in Other Parish", self.app_src)
        self.assertIn("✈️ Active OFW", self.app_src)
        self.assertIn("✈️ Inactive OFW", self.app_src)
        self.assertIn("📖 On Going Indoc", self.app_src)

    def test_excel_formulas_exclude_ofw_indoc_from_active_and_include_in_transferred(self) -> None:
        with zipfile.ZipFile("CTG_HEADS_FINAL_MASTER_DATABASE_For System.xlsx", "r") as xzf:
            for s_idx in (2, 4, 11):
                xml_s = xzf.read(f"xl/worksheets/sheet{s_idx}.xml").decode("utf-8")
                m_bg = re.search(r'<c r="BG5"[^>]*><f[^>]*>(.*?)</f>', xml_s)
                m_bk = re.search(r'<c r="BK5"[^>]*><f[^>]*>(.*?)</f>', xml_s)
                self.assertIsNotNone(m_bg)
                self.assertIsNotNone(m_bk)
                self.assertIn('NOT(ISNUMBER(SEARCH("ofw",LOWER($N5))))', m_bg.group(1))
                self.assertIn('NOT(ISNUMBER(SEARCH("ofw",LOWER($I5))))', m_bg.group(1))
                self.assertIn('NOT(ISNUMBER(SEARCH("indoc",LOWER($N5))))', m_bg.group(1))
                self.assertIn('ISNUMBER(SEARCH("ofw",LOWER($N5)))', m_bk.group(1))
                self.assertIn('ISNUMBER(SEARCH("ofw",LOWER($I5)))', m_bk.group(1))
                self.assertIn('ISNUMBER(SEARCH("indoc",LOWER($N5)))', m_bk.group(1))

    def test_cache_transferred_df_includes_on_going_indoc_and_keeps_hk_active_intact(self) -> None:
        with open(".ctg_fast_census_df_cache.pkl", "rb") as pf:
            pdata = pickle.load(pf)
        tr_df = pdata["transferred_df"]
        names_tr = set(tr_df["Full Name"].astype(str).tolist())
        # Existing Active in Manila / Hong Kong / Caba remain in Transferred
        self.assertIn("Jerald F. Claro", names_tr)
        # On Going Indoc members are now inside Transferred Members
        self.assertIn("Dexter C. Laquidan", names_tr)
        self.assertIn("Felix C. Laquidan", names_tr)
        # Hongkong Parish local ACTIVE members (Category=ADULT, Status=ACTIVE) remain untouched in Active
        df_hk = pdata["df"][pdata["df"]["Parish"] == "HONGKONG PARISH"]
        self.assertEqual(len(df_hk), 10)
        self.assertNotIn("Maryjane V. Claro", names_tr)


if __name__ == "__main__":
    unittest.main()
