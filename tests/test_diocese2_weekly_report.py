import re
import unittest


class TestDiocese2WeeklyReportAndScope(unittest.TestCase):
    def setUp(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            self.app_src = fh.read()

    def test_diocese_2_parishes_are_exactly_santiago_and_andabuen(self) -> None:
        m = re.search(r"DIOCESE_2_PARISHES\s*=\s*\[([^\]]+)\]", self.app_src)
        self.assertIsNotNone(m, "DIOCESE_2_PARISHES definition missing")
        items = re.findall(r'"([^"]+)"', m.group(1))
        self.assertEqual(items, ["SANTIAGO PARISH", "ANDABUEN PARISH"])

    def test_diocese_2_uses_direct_encode_without_upload(self) -> None:
        self.assertIn("def is_current_user_direct_encode_only_weekly(", self.app_src)
        self.assertIn("get_current_diocese_scope_key() == DIOCESE_2_KEY", self.app_src)
        self.assertIn("if not is_master and is_current_user_direct_encode_only_weekly(focused_parish_for_sheets):", self.app_src)

    def test_diocese_admin_has_master_style_parish_selector_not_pinned(self) -> None:
        self.assertIn('"🏛️ Parokya (Diocese Scope):"', self.app_src)
        self.assertIn("dio_parish_opts", self.app_src)
        self.assertIn("Lahat ng Parokya ({cur_diocese_key} Full View)", self.app_src)
        self.assertIn("allowed_parishes=parishes_to_show_d", self.app_src)
        self.assertIn("target_parishes_pass = list(parishes_for_badge)", self.app_src)


if __name__ == "__main__":
    unittest.main()
