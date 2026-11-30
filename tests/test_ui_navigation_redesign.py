"""
tests/test_ui_navigation_redesign.py — Unit Tests for CTG Mobile/Tablet Refinement & Sidebar Cleanup
====================================================================================================
Verifies:
1. Solid non-transparent navy design tokens (#10213D, #D4A640 gold accent, zero backdrop blur or glass).
2. Mobile-first (@media (max-width: 640px)) slide-out drawer and Tablet (@media (max-width: 1024px)) 2-column CSS.
3. Master Admin Device Preview Dropdown options ('Desktop Preview', 'Tablet Preview', 'Mobile Phone Preview')
   and `render_parish_online_device_preview`.
4. Removal of all redundant 'Overview' items from the 5 sidebar navigation groups.
5. Group 1 '☁️ Google Drive Sync & Data Controls' expander in Weekly Reports.
6. Group 2 '⚙️ Census Tools & Data Management' expander (Family Search, Data Privacy, Excel Sync, Downloads)
   and removal of duplicate 'Add New Member' button from Census Directory.
7. Group 3 '⚙️ Baptismal System Information & Storage' expander in baptismal_app.py, dynamic record count,
   and removal of 'Switch to Certificate of Marriage' from Baptismal Records.
8. Certificate Interface Cleanup ('⚙️ Marriage System Information & Storage' in marriage_app.py).
"""

import inspect
import unittest

import ui_components
from ui_components import (
    APP_MODE_TO_PAGE_ID,
    DESIGN_TOKENS,
    DEVICE_PREVIEW_OPTIONS,
    PAGE_ID_TO_APP_MODE,
    get_role_navigation_groups,
    is_sidebar_expanded,
    render_leaders_admin_dashboard,
    render_master_admin_dashboard,
    render_module_page_header,
    render_parish_online_device_preview,
    render_status_badge,
    toggle_sidebar_state,
)


class TestUINavigationRedesign(unittest.TestCase):
    def test_design_tokens_and_solid_non_transparent_topbar(self) -> None:
        self.assertEqual(DESIGN_TOKENS["topbar_navy"], "#10213D")
        self.assertEqual(DESIGN_TOKENS["primary"], "#0B1730")
        self.assertEqual(DESIGN_TOKENS["secondary"], "#142747")
        self.assertEqual(DESIGN_TOKENS["accent_gold"], "#D4A640")
        self.assertEqual(DESIGN_TOKENS["background"], "#0B101B")
        badge = render_status_badge("<script>alert(1)</script>", "success")
        self.assertNotIn("<script>", badge)
        self.assertIn("&lt;script&gt;", badge)
        self.assertNotIn("rgba(", badge)

        ui_src = inspect.getsource(ui_components)
        self.assertNotIn("☰", ui_src, "Three-line hamburger icon must not be used")
        self.assertNotIn("backdrop-filter: blur", ui_src, "Top bar must not use glass backdrop blur")
        self.assertIn("top_navbar_sidebar_panel_toggle_btn", ui_src)
        self.assertIn("Church of the Temple of God", ui_src)
        self.assertIn("One Church &bull; One Faith &bull; One Family", ui_src)
        self.assertIn("top_navbar_global_refresh_btn", ui_src)

    def test_mobile_tablet_responsive_css_and_device_preview_dropdown(self) -> None:
        self.assertEqual(
            DEVICE_PREVIEW_OPTIONS,
            ["Desktop Preview", "Tablet Preview", "Mobile Phone Preview"],
        )
        self.assertTrue(callable(render_parish_online_device_preview))
        prev_src = inspect.getsource(render_parish_online_device_preview)
        self.assertIn("Mobile Phone Preview", prev_src)
        self.assertIn("Tablet Preview", prev_src)
        self.assertIn("Desktop Preview", prev_src)

        css_src = inspect.getsource(ui_components.inject_enterprise_theme_css)
        self.assertIn("@media (max-width: 1024px)", css_src)
        self.assertIn("@media (max-width: 640px)", css_src)
        self.assertIn("overflow-x: hidden", css_src)
        self.assertIn("position: fixed !important", css_src)

    def test_overview_items_removed_from_five_sidebar_groups(self) -> None:
        overview_page_ids = {
            "home_overview",
            "group_parish_operations",
            "group_census_directory",
            "group_sacramental_certs",
            "group_admin_control",
            "group_community_system",
        }
        for role in ("Master Admin", "Diocese Admin", "Parish Leader"):
            groups = get_role_navigation_groups(user_role=role, login_role=role)
            self.assertEqual(len(groups), 5)
            all_ids = [it["page_id"] for g in groups for it in g["items"]]
            all_labels = [it["label"] for g in groups for it in g["items"]]
            for ov_id in overview_page_ids:
                self.assertNotIn(ov_id, all_ids, f"Redundant overview page_id '{ov_id}' must be removed from sidebar")
            for lbl in all_labels:
                self.assertNotIn("Overview", lbl, f"Redundant Overview label '{lbl}' must not appear in sidebar groups")
            self.assertNotIn("Home", all_labels)
            self.assertNotIn("Home & Leadership Portal", all_labels)

    def test_baptismal_and_marriage_certificate_interface_cleanup(self) -> None:
        with open("baptismal_app.py", "r", encoding="utf-8") as f:
            bap_src = f.read()
        self.assertNotIn("Switch to Certificate of Marriage", bap_src)
        self.assertNotIn("bap_switch_to_marriage_btn", bap_src)
        self.assertIn("⚙️ Baptismal System Information & Storage", bap_src)
        self.assertIn("A. Account Information", bap_src)
        self.assertIn("B. Google Drive", bap_src)
        self.assertIn("C. Master Baptismal Excel", bap_src)
        self.assertIn("D. Record Synchronization", bap_src)
        self.assertIn("E. Account Actions", bap_src)

        with open("marriage_app.py", "r", encoding="utf-8") as f:
            mar_src = f.read()
        self.assertNotIn("Switch to Certificate of Baptismal", mar_src)
        self.assertIn("⚙️ Marriage System Information & Storage", mar_src)

    def test_app_py_group1_and_group2_collapsible_dropdowns(self) -> None:
        with open("app.py", "r", encoding="utf-8") as f:
            app_text = f.read()
        self.assertIn("☁️ Google Drive Sync & Data Controls", app_text)
        self.assertIn("⚙️ Census Tools & Data Management", app_text)
        self.assertIn("A. Family Search Options", app_text)
        self.assertIn("B. Data Privacy", app_text)
        self.assertIn("C. Excel Synchronization", app_text)
        self.assertIn("D. Download & Print Options", app_text)
        self.assertNotIn('st.button("➕ Add New Member"', app_text)

    def test_master_admin_and_leaders_admin_rbac_navigation(self) -> None:
        master_groups = get_role_navigation_groups(user_role="Master Admin", login_role="Master Admin")
        master_ids = {it["page_id"] for g in master_groups for it in g["items"]}
        self.assertIn("marriage_portal", master_ids)
        self.assertIn("baptismal_portal", master_ids)
        self.assertIn("master_approval_queue", master_ids)
        self.assertIn("live_activity", master_ids)
        for pid in master_ids:
            self.assertIn(pid, PAGE_ID_TO_APP_MODE)
            mode = PAGE_ID_TO_APP_MODE[pid]
            self.assertEqual(APP_MODE_TO_PAGE_ID[mode], pid)

        for role in ("Parish Leader", "Diocese Admin"):
            groups = get_role_navigation_groups(user_role=role, login_role=role)
            all_ids = {it["page_id"] for g in groups for it in g["items"]}
            self.assertNotIn("marriage_portal", all_ids)
            self.assertNotIn("master_approval_queue", all_ids)
            self.assertNotIn("live_activity", all_ids)
            self.assertNotIn("notion_crm", all_ids)
            self.assertIn("baptismal_portal", all_ids)
            self.assertIn("parish_inbox", all_ids)
            self.assertIn("weekly_report", all_ids)

    def test_sidebar_toggle_helpers(self) -> None:
        self.assertIsInstance(is_sidebar_expanded(), bool)
        self.assertIsInstance(toggle_sidebar_state(), bool)
        self.assertTrue(callable(render_master_admin_dashboard))
        self.assertTrue(callable(render_leaders_admin_dashboard))
        self.assertTrue(callable(render_module_page_header))



    def test_mobile_tablet_week_dropdown_and_sidebar_popover(self):
        with open("ui_components.py", "r", encoding="utf-8") as f:
            ui_src = f.read()
        self.assertIn("_render_sidebar_navigation_dropdown_popover_body", ui_src)
        self.assertNotIn("exit_device_preview_top_btn", ui_src)
        with open("app.py", "r", encoding="utf-8") as f:
            app_src = f.read()
        self.assertIn("mob_lit_officers_wk_sel_", app_src)
        self.assertIn("mob_qwk_dropdown_", app_src)
        self.assertIn("off_cols = st.columns(len(m_disp_weeks))", app_src)


if __name__ == "__main__":
    unittest.main()
