import re
import unittest
import pandas as pd


class TestAIAuthorizationFailClosed(unittest.TestCase):
    def _load_filter_fn(self):
        app_src = open("app.py", encoding="utf-8").read()
        m = re.search(
            r"(    def filter_dataframe_by_authorized_parishes\(cls,.*?)(?=\n\nclass FreeQuotaManager:)",
            app_src,
            flags=re.S,
        )
        self.assertIsNotNone(m, "filter_dataframe_by_authorized_parishes not found")
        fn_src = "class _Guard:\n    @classmethod\n" + m.group(1)

        def _norm_match(p1: str, p2: str) -> bool:
            c1 = str(p1 or "").upper().replace("PARISH", "").replace("CHAPTER", "").replace("NORTE", "").strip()
            c2 = str(p2 or "").upper().replace("PARISH", "").replace("CHAPTER", "").replace("NORTE", "").strip()
            return bool(c1 and c2 and (c1 == c2 or c1 in c2 or c2 in c1))

        ns = {"pd": pd, "normalize_parish_match": _norm_match}
        exec(fn_src, ns)
        return ns["_Guard"].filter_dataframe_by_authorized_parishes

    def test_parish_leader_and_diocese_and_master_filtering(self) -> None:
        flt = self._load_filter_fn()
        df = pd.DataFrame([
            {"Parish": "LIPAY NORTE PARISH", "Name": "Juan", "Request": "Prayer"},
            {"Parish": "MALANAS PARISH", "Name": "Maria", "Request": "Question"},
            {"Parish": "ANDABUEN PARISH", "Name": "Pedro", "Request": "Counselling"},
        ])

        df_ln = flt(df, ["LIPAY NORTE PARISH"], "Parish")
        self.assertEqual(len(df_ln), 1)
        self.assertEqual(df_ln.iloc[0]["Name"], "Juan")

        df_dio = flt(df, ["LIPAY NORTE PARISH", "MALANAS PARISH"], "Parish")
        self.assertEqual(set(df_dio["Name"].tolist()), {"Juan", "Maria"})

        df_all = flt(df, ["LIPAY NORTE PARISH", "MALANAS PARISH", "ANDABUEN PARISH"], "Parish")
        self.assertEqual(len(df_all), 3)

    def test_missing_parish_column_or_malformed_scope_fails_closed(self) -> None:
        flt = self._load_filter_fn()
        df_no_parish = pd.DataFrame([
            {"Full Name": "Secret User", "Message": "Private prayer request"},
        ])
        res_missing = flt(df_no_parish, ["LIPAY NORTE PARISH"], "Parish")
        self.assertTrue(res_missing.empty)

        df_valid = pd.DataFrame([
            {"Parish": "LIPAY NORTE PARISH", "Full Name": "Member A"},
        ])
        self.assertTrue(flt(df_valid, [], "Parish").empty)
        self.assertTrue(flt(df_valid, ["", "   "], "Parish").empty)
        self.assertTrue(flt(df_valid, None, "Parish").empty)  # type: ignore

    def test_query_authorized_ministry_inbox_fail_closed_and_zero_notion_refs(self) -> None:
        app_src = open("app.py", encoding="utf-8").read()
        self.assertIn("def query_authorized_ministry_inbox(", app_src)
        self.assertIn("Hindi ligtas ipakita ang mga rekord:", app_src)
        self.assertIn("walang Parish field para ma-verify ang access scope.", app_src)
        self.assertIn("def save_gdrive_workflow_status_update(", app_src)
        self.assertIn("def _ensure_ministry_records_loaded(", app_src)
        self.assertIn("def sync_outreach_tasks_from_google_drive_to_excel_and_db(", app_src)
        self.assertIsNone(re.search(r"notion", app_src, flags=re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
