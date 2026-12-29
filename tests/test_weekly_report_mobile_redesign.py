import unittest

from ui_components import (
    build_responsive_weekly_tab_router,
    compute_weekly_monitoring_kpi_stats,
)


class TestWeeklyReportMobileResponsiveRedesign(unittest.TestCase):
    def test_live_weekly_monitoring_kpi_stats_no_hardcoding(self) -> None:
        db_records = {
            "LIPAY NORTE PARISH__JANUARY__1st Week": {"completed": True, "is_verified": True, "mass_a": 50},
            "MALANAS PARISH__JANUARY__1st Week": {"completed": True, "needs_correction": True, "mass_a": 10},
            "POBLACION PARISH__JANUARY__1st Week": {"no_report": True},
            "DUPLAS PARISH__JANUARY__1st Week": {"church_event": True, "church_event_title": "Thanksgiving"},
        }
        parishes = [
            "LIPAY NORTE PARISH",
            "MALANAS PARISH",
            "POBLACION PARISH",
            "DUPLAS PARISH",
            "SANTIAGO PARISH",
        ]
        stats = compute_weekly_monitoring_kpi_stats(
            db_records=db_records,
            parishes=parishes,
            month_name="January",
            active_weeks=["1st Week"],
            is_completed_fn=lambda r: bool((r or {}).get("completed")),
            is_no_report_fn=lambda r: bool((r or {}).get("no_report")),
            is_church_event_fn=lambda r: bool((r or {}).get("church_event")),
        )
        self.assertEqual(stats["total_slots"], 4)
        self.assertEqual(stats["submitted"], 2)
        self.assertEqual(stats["verified"], 1)
        self.assertEqual(stats["requiring_correction"], 2)
        self.assertEqual(stats["pending"], 1)

    def test_responsive_weekly_tab_router_preserves_role_isolation(self) -> None:
        parish_desktop = ["Upload & Verify", "Liturgical", "Remarks", "Attendance", "Monthly", "Passing"]
        parish_mobile = ["📤 Upload & Verify", "⛪ Liturgical", "📝 Remarks", "📊 Attendance", "📅 Monthly", "🏅 Passing"]
        slots_p, idx_p = build_responsive_weekly_tab_router(parish_desktop, parish_mobile, "Mobile Phone Preview", key_prefix="test_p")
        self.assertEqual(len(slots_p), 6)
        self.assertEqual(idx_p, 0)

        master_desktop = parish_desktop + ["Yearly Consolidation", "Performance Report"]
        master_mobile = parish_mobile + ["📊 Consolidation", "🏆 Performance"]
        slots_m, idx_m = build_responsive_weekly_tab_router(master_desktop, master_mobile, "Mobile Phone Preview", key_prefix="test_m")
        self.assertEqual(len(slots_m), 8)
        self.assertEqual(idx_m, 0)

    def test_app_py_contains_mobile_tablet_desktop_weekly_redesign_and_preserves_keys(self) -> None:
        with open("app.py", encoding="utf-8") as _fh:
            app_src = _fh.read()
        for required_token in (
            "build_responsive_weekly_tab_router",
            "compute_weekly_monitoring_kpi_stats",
            "render_weekly_monitoring_summary_cards",
            "render_attendance_summary_cards",
            "render_weekly_report_mobile_cards",
            'key="mon_view_month"',
            'key="mon_view_year"',
            'key="mon_view_week"',
            'key="mon_view_parish"',
            'if _pwr_mob_active_idx is None or _pwr_mob_active_idx == 0:',
            'if _pwr_mob_active_idx is None or _pwr_mob_active_idx == 7:',
            "Direct Auto-Encode — Parish Weekly Report",
            "v37_FINAL_2027_fix48",
        ):
            self.assertIn(required_token, app_src)


if __name__ == "__main__":
    unittest.main()
