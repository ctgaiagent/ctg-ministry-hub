import unittest


class TestFix59DirectAutoEncodeAllAndCleanMobile(unittest.TestCase):
    def setUp(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            self.app_src = fh.read()
        with open("ui_components.py", encoding="utf-8") as fh:
            self.ui_src = fh.read()

    def test_weekly_report_upload_removed_and_all_parishes_use_direct_auto_encode(self) -> None:
        self.assertNotIn("weekly_report_upload_form", self.app_src)
        self.assertNotIn("📤 1. Upload the Image / Excel File Here!", self.app_src)
        self.assertIn("✏️ Direct Auto-Encode — Parish Weekly Report", self.app_src)
        self.assertIn("def get_official_per_parish_2027_excel_filename(", self.app_src)
        self.assertIn("def build_complete_2027_parish_excel_bytes(", self.app_src)
        self.assertIn("I-download ang Auto-Generated 2027 Excel File", self.app_src)
        self.assertIn("btn_up_next_week_nav", self.app_src)

    def test_tablet_and_phone_preview_switcher_and_fake_frames_removed(self) -> None:
        self.assertNotIn("📱 Whole-App Device View Mode (Desktop / Tablet / Mobile Phone):", self.ui_src)
        self.assertNotIn("430px Centered Phone Frame", self.ui_src)
        self.assertNotIn("820px Centered Tablet Frame", self.ui_src)
        self.assertIn("Native Full-Width Mobile Phone Layout", self.ui_src)


if __name__ == "__main__":
    unittest.main()
