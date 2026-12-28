import unittest

from core.security_shield import (
    escape_html_safe,
    redact_confidential_pii_in_log,
    sanitize_excel_formula_cell,
    sanitize_safe_filename,
    sanitize_user_error,
    validate_uploaded_file_security,
)


class TestSecurityShieldAndZeroLag(unittest.TestCase):
    def test_sanitize_user_error_redacts_secrets_paths_and_sql(self) -> None:
        leaky = (
            "Failed at /Users/jeraldclaro/secret/app.py with key AIzaSyD1234567890ABCDEFGHIJKLMNOPQRST "
            "and token 1//0gABCDEF12345678901234567890 and sqlite3.OperationalError: no such table: users"
        )
        cleaned = sanitize_user_error(leaky)
        self.assertNotIn("AIzaSyD", cleaned)
        self.assertNotIn("1//0gABCDEF", cleaned)
        self.assertNotIn("/Users/jeraldclaro", cleaned)
        self.assertNotIn("no such table: users", cleaned)

    def test_redact_pii_in_log(self) -> None:
        msg = "Member 09171234567 emailed user@example.com with GOCSPX-abc1234567890XYZ123"
        out = redact_confidential_pii_in_log(msg)
        self.assertNotIn("09171234567", out)
        self.assertNotIn("user@example.com", out)
        self.assertNotIn("GOCSPX-", out)

    def test_excel_formula_injection_neutralized(self) -> None:
        payload = '=HYPERLINK("http://evil")'
        self.assertEqual(sanitize_excel_formula_cell(payload), "'" + payload)
        self.assertEqual(sanitize_excel_formula_cell("@SUM(A1:A9)"), "'@SUM(A1:A9)")
        cmd_payload = "+cmd|' /C calc'!A0"
        self.assertEqual(sanitize_excel_formula_cell(cmd_payload), "'" + cmd_payload)
        self.assertEqual(sanitize_excel_formula_cell("+639171234567"), "+639171234567")
        self.assertEqual(sanitize_excel_formula_cell("-12"), "-12")
        self.assertEqual(sanitize_excel_formula_cell("Juan Dela Cruz"), "Juan Dela Cruz")

    def test_safe_filename_blocks_path_traversal(self) -> None:
        self.assertEqual(sanitize_safe_filename("../../etc/passwd"), "passwd")
        self.assertNotIn("..", sanitize_safe_filename("..\\..\\evil.xlsx"))
        self.assertEqual(sanitize_safe_filename("", fallback="safe.png"), "safe.png")

    def test_validate_uploaded_file_blocks_spoofed_scripts(self) -> None:
        ok_bad, _ = validate_uploaded_file_security(b"<?php system($_GET['c']); ?>", "photo.jpg", ("jpg", "png", "xlsx"))
        self.assertFalse(ok_bad)
        ok_good_png, msg_p = validate_uploaded_file_security(b"\x89PNG\r\n\x1a\nFAKEIMGDATA", "report.png", ("jpg", "png", "xlsx"))
        self.assertTrue(ok_good_png, msg_p)
        ok_good_xlsx, msg_x = validate_uploaded_file_security(b"PK\x03\x04XLSXDATA", "report.xlsx", ("jpg", "png", "xlsx"))
        self.assertTrue(ok_good_xlsx, msg_x)

    def test_html_escape_blocks_xss(self) -> None:
        self.assertNotIn("<script>", escape_html_safe("<script>alert(1)</script>"))

    def test_streamlit_config_is_cloud_safe_and_fast(self) -> None:
        with open(".streamlit/config.toml", encoding="utf-8") as fh:
            cfg = fh.read()
        self.assertIn("headless = true", cfg)
        self.assertIn('fileWatcherType = "none"', cfg)
        self.assertIn("enableXsrfProtection = true", cfg)
        self.assertIn("fastReruns = true", cfg)
        # Never set enableCORS = true on Streamlit Community Cloud (causes proxy/iframe blank screen)
        self.assertNotIn("enableCORS = true", cfg)
        self.assertNotIn('showErrorDetails = "none"', cfg)

    def test_network_resilience_circuit_breaker_and_css_minifier(self) -> None:
        from core.network_resilience import (
            is_network_circuit_open,
            mark_network_degraded,
            minify_css_cached,
            reset_network_circuit,
        )

        reset_network_circuit()
        self.assertFalse(is_network_circuit_open())
        mark_network_degraded(cooldown_sec=10.0)
        self.assertTrue(is_network_circuit_open())
        reset_network_circuit()
        self.assertFalse(is_network_circuit_open())

        sample_css = "/* big comment */\n.card {\n    padding: 12px;\n    margin: 0px;\n}\n"
        mini = minify_css_cached(sample_css, cache_key="unit_test_sample")
        self.assertNotIn("/*", mini)
        self.assertLess(len(mini), len(sample_css))
        self.assertIn(".card{padding:12px;margin:0px}", mini)

    def test_app_has_zero_lag_caches_and_anti_enumeration(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("_GLOBAL_DENOM_MEMO", src)
        self.assertIn("_GLOBAL_ATTENDANCE_ROSTER_MEMO", src)
        self.assertIn("_ctg_validate_uploaded_file", src)
        self.assertIn("_ctg_sanitize_user_error", src)
        self.assertNotIn("Hindi nahanap ang Username na", src)


if __name__ == "__main__":
    unittest.main()
