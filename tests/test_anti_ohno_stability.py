import unittest

from core.memory_guard import (
    get_process_rss_mb,
    is_streamlit_control_flow_exception,
    trim_heavy_memory_caches_if_needed,
)


class _FakeRerunException(Exception):
    pass


_FakeRerunException.__name__ = "RerunException"


class _FakeStopException(Exception):
    pass


_FakeStopException.__name__ = "StopException"


class TestAntiOhNoStabilityGuard(unittest.TestCase):
    def test_streamlit_control_flow_exceptions_are_always_preserved(self) -> None:
        self.assertTrue(is_streamlit_control_flow_exception(_FakeRerunException()))
        self.assertTrue(is_streamlit_control_flow_exception(_FakeStopException()))
        self.assertFalse(is_streamlit_control_flow_exception(ValueError("real error")))
        self.assertFalse(is_streamlit_control_flow_exception(KeyError("missing")))

    def test_rss_probe_and_cache_trimmer(self) -> None:
        rss = get_process_rss_mb()
        self.assertGreaterEqual(rss, 0.0)
        dummy_cache = {"big": b"x" * 1024}
        if rss > 0.0:
            trimmed = trim_heavy_memory_caches_if_needed([dummy_cache], rss_threshold_mb=1.0, min_interval_sec=0.0)
            self.assertTrue(trimmed)
            self.assertEqual(len(dummy_cache), 0)

    def test_app_has_crash_boundary_and_no_raw_bytes_hoarding(self) -> None:
        with open("app.py", encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("btn_ctg_crash_recover_reload", src)
        self.assertIn("_ctg_is_st_control_exc(_ctg_page_crash_ex)", src)
        self.assertIn("_ctg_trim_ram_if_needed", src)
        self.assertNotIn('_GLOBAL_PARISH_MEMBERS_MEMO["raw_bytes"] = local_b', src)


if __name__ == "__main__":
    unittest.main()
