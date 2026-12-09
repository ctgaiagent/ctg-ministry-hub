# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
import os
import tempfile
import unittest

from baptismal.database import DatabaseManager
from baptismal.migrations import run_migrations
from data_management import DATA_MANAGEMENT_PANELS, DataManagementService
from security_access import PERMITTED_MODULE_OPTIONS, SecurityAccessService
from ui_components import (
    PAGE_ID_TO_APP_MODE,
    get_role_navigation_groups,
)
from visitor_attendance import (
    ALL_TEN_CTG_PARISHES,
    VisitorAttendanceService,
)


class TestVisitorSecurityAndDataManagement(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_ctg_redesign.sqlite3")
        self.db = DatabaseManager(self.db_path)
        run_migrations(self.db)
        self.vis_svc = VisitorAttendanceService(db=self.db)
        self.sec_svc = SecurityAccessService(db=self.db)
        self.dm_svc = DataManagementService(db=self.db)

        self.master_actor = {
            "username": "ctg.baptismal.admin",
            "role": "Master Admin",
            "login_role": "Master Admin",
            "assigned_parish": "ALL_TEN_PARISHES",
        }
        self.caba_leader_actor = {
            "username": "caba.admin",
            "role": "Parish Leader Admin",
            "login_role": "Parish Leader Admin",
            "assigned_parish": "Caba Parish",
        }
        self.hk_leader_actor = {
            "username": "hongkong.admin",
            "role": "Parish Leader Admin",
            "login_role": "Parish Leader Admin",
            "assigned_parish": "Hong Kong Parish",
        }

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_navigation_roles_and_admin_only_restrictions(self):
        # 1. Master Admin sees VISITOR ATTENDANCE, PARISH CENSUS — FAMILY STATUS & REGISTRATION CENTER,
        #    SECURITY ACCESS, and DATA MANAGEMENT across the 5 groups without duplicates
        master_groups = get_role_navigation_groups(user_role="Master Admin", login_role="Master Admin")
        self.assertEqual(len(master_groups), 5)
        master_pids = [it["page_id"] for g in master_groups for it in g["items"]]
        self.assertEqual(len(master_pids), len(set(master_pids)), "Duplicate navigation page_ids found for Master Admin")
        self.assertIn("visitor_attendance", master_pids)
        self.assertIn("add_member", master_pids)
        self.assertIn("security_access", master_pids)
        self.assertIn("data_management", master_pids)

        # 2. Parish Leader Admin sees VISITOR ATTENDANCE, PARISH CENSUS — FAMILY STATUS & REGISTRATION CENTER,
        #    and Visitors & Members CRM, while DATA MANAGEMENT and SECURITY ACCESS are Master Admin ONLY
        leader_groups = get_role_navigation_groups(user_role="Parish Leader", login_role="Parish Leader")
        leader_pids = [it["page_id"] for g in leader_groups for it in g["items"]]
        self.assertEqual(len(leader_pids), len(set(leader_pids)), "Duplicate navigation page_ids found for Parish Leader")
        self.assertIn("visitor_attendance", leader_pids)
        self.assertIn("add_member", leader_pids)
        self.assertIn("notion_crm", leader_pids)
        self.assertNotIn("data_management", leader_pids)
        self.assertNotIn("security_access", leader_pids)
        self.assertNotIn("marriage_portal", leader_pids)  # Master Admin ONLY (removed from all Parish Leaders Admin)

        # 3. Ordinary/Viewer user cannot see PARISH CENSUS — FAMILY STATUS & REGISTRATION CENTER or SECURITY ACCESS
        viewer_groups = get_role_navigation_groups(user_role="Viewer", login_role="Viewer")
        viewer_pids = [it["page_id"] for g in viewer_groups for it in g["items"]]
        self.assertNotIn("add_member", viewer_pids)
        self.assertNotIn("security_access", viewer_pids)

        # 4. Page ID mappings exist
        self.assertEqual(PAGE_ID_TO_APP_MODE["visitor_attendance"], "🧑‍🤝‍🧑 Visitor Attendance")
        self.assertEqual(PAGE_ID_TO_APP_MODE["security_access"], "🔐 Security Access")
        self.assertEqual(PAGE_ID_TO_APP_MODE["data_management"], "🗄️ Data Management")

    def test_visitor_attendance_ten_parishes_and_strict_backend_rbac(self):
        self.assertEqual(len(ALL_TEN_CTG_PARISHES), 10)
        self.assertIn("Hong Kong Parish", ALL_TEN_CTG_PARISHES)
        self.assertIn("Lipay Norte Parish", ALL_TEN_CTG_PARISHES)

        # Caba Parish Leader records visitor in Caba Parish -> succeeds
        rec_caba = self.vis_svc.record_visitor_attendance(
            actor=self.caba_leader_actor,
            payload={
                "visitor_name": "Maria Clara Santos",
                "date_of_visit": "2026-12-05",
                "parish": "Caba Parish",
                "church_activity": "Saturday Worship Service",
                "contact_number": "09171234567",
                "address": "Poblacion, Caba, La Union",
                "visitor_type": "First-Time Visitor",
                "number_of_visitors": 3,
                "remarks": "Invited by Sister Elena",
            },
        )
        self.assertEqual(rec_caba["parish"], "Caba Parish")
        self.assertEqual(rec_caba["number_of_visitors"], 3)

        # Hong Kong Parish Leader records visitor in Hong Kong Parish -> succeeds
        rec_hk = self.vis_svc.record_visitor_attendance(
            actor=self.hk_leader_actor,
            payload={
                "visitor_name": "Grace Mendoza",
                "date_of_visit": "2026-12-05",
                "parish": "Hong Kong Parish",
                "church_activity": "Bible Study & Prayer Meeting",
                "visitor_type": "Returning Visitor",
                "number_of_visitors": 2,
                "remarks": "Central Fellowship",
            },
        )
        self.assertEqual(rec_hk["parish"], "Hong Kong Parish")

        # Caba Parish Leader tries to record, view, query, or modify Hong Kong Parish visitor -> DENIED on backend
        with self.assertRaises(PermissionError):
            self.vis_svc.record_visitor_attendance(
                actor=self.caba_leader_actor,
                payload={
                    "visitor_name": "Unauthorized Cross Parish",
                    "date_of_visit": "2026-12-05",
                    "parish": "Manila Parish",
                },
            )
        with self.assertRaises(PermissionError):
            self.vis_svc.get_visitor_record(self.caba_leader_actor, rec_hk["visitor_id"])
        with self.assertRaises(PermissionError):
            self.vis_svc.list_visitor_records(self.caba_leader_actor, parish_filter="Hong Kong Parish")
        with self.assertRaises(PermissionError):
            self.vis_svc.update_visitor_record(self.caba_leader_actor, rec_hk["visitor_id"], {"remarks": "Tamper"})

        # Caba Parish Leader listing with "ALL" only returns Caba Parish records
        caba_list = self.vis_svc.list_visitor_records(self.caba_leader_actor, parish_filter="ALL")
        self.assertEqual(len(caba_list), 1)
        self.assertEqual(caba_list[0]["parish"], "Caba Parish")

        # Master Admin sees all parishes, summaries, Excel export, and Printable HTML report
        all_list = self.vis_svc.list_visitor_records(self.master_actor, parish_filter="ALL")
        self.assertEqual(len(all_list), 2)
        sums = self.vis_svc.get_summaries(self.master_actor, parish_filter="ALL")
        self.assertEqual(sums["total_entries"], 2)
        self.assertEqual(sums["total_visitors"], 5)
        self.assertEqual(sums["first_time_visitors"], 3)
        self.assertEqual(sums["returning_visitors"], 2)

        xlsx_bytes = self.vis_svc.export_to_excel_bytes(self.master_actor, parish_filter="ALL")
        self.assertTrue(xlsx_bytes.startswith(b"PK\x03\x04"))
        html_bytes = self.vis_svc.build_printable_attendance_report_html(self.master_actor, parish_filter="ALL")
        self.assertIn(b"Maria Clara Santos", html_bytes)
        self.assertIn(b"Grace Mendoza", html_bytes)

    def test_security_access_master_admin_only_and_credential_redaction(self):
        # 1. Parish Leader Admin cannot access Security Access, even if they spoof role="Master Admin" in session state
        spoofed_leader = {
            "username": "caba.admin",
            "role": "Master Admin",
            "login_role": "Parish Leader Admin",
        }
        with self.assertRaises(PermissionError):
            self.sec_svc.get_security_dashboard_metrics(self.caba_leader_actor)
        with self.assertRaises(PermissionError):
            self.sec_svc.get_security_dashboard_metrics(spoofed_leader)
        with self.assertRaises(PermissionError):
            self.sec_svc.update_account_status(self.caba_leader_actor, "malanas.admin", "SUSPENDED", confirm=True)

        # 2. Master Admin can view metrics, create account, change parish, update modules, and suspend with confirmation
        metrics = self.sec_svc.get_security_dashboard_metrics(self.master_actor)
        self.assertGreaterEqual(metrics["total_admin_users"], 11)
        for acc in metrics["accounts"]:
            self.assertNotIn("password_hash", acc)
            self.assertNotIn("password", acc)

        created = self.sec_svc.create_parish_leader_account(
            actor=self.master_actor,
            username="duplas.assistant",
            full_name="Bro. Pedro Penduko",
            assigned_parish="Duplas Parish",
            initial_password="StrongPassword#2026",
            permitted_modules=["Parish Operations & Reports", "Visitor Attendance", "Security Access"],
        )
        self.assertEqual(created["assigned_parish"], "Duplas Parish")
        # Security Access must be automatically stripped from a Parish Leader Admin's permitted modules
        self.assertNotIn("Security Access", created["permitted_modules"])
        self.assertNotIn("password_hash", created)

        # Suspending without confirm=True must raise ValueError
        with self.assertRaises(ValueError):
            self.sec_svc.update_account_status(
                self.master_actor, "duplas.assistant", "SUSPENDED", confirm=False
            )

        suspended = self.sec_svc.update_account_status(
            self.master_actor, "duplas.assistant", "SUSPENDED", confirm=True, reason="Audit review"
        )
        self.assertEqual(suspended["account_status"], "SUSPENDED")

        # Suspended account is immediately rejected by VisitorAttendanceService on the backend
        suspended_actor = {
            "username": "duplas.assistant",
            "role": "Parish Leader Admin",
            "login_role": "Parish Leader Admin",
            "assigned_parish": "Duplas Parish",
        }
        with self.assertRaises(PermissionError):
            self.vis_svc.list_visitor_records(suspended_actor)

        # Restore account and change parish
        restored = self.sec_svc.update_account_status(
            self.master_actor, "duplas.assistant", "ACTIVE", confirm=True
        )
        self.assertEqual(restored["account_status"], "ACTIVE")
        reassigned = self.sec_svc.change_admin_parish(self.master_actor, "duplas.assistant", "Santiago Parish")
        self.assertEqual(reassigned["assigned_parish"], "Santiago Parish")

    def test_data_management_five_panels_and_rbac_enforcement(self):
        self.assertEqual(len(DATA_MANAGEMENT_PANELS), 5)

        sample_census = [
            {"Parish": "Caba Parish", "Family ID": "CTG-CB-FAM-0001", "Full Name": "Juan Dela Cruz", "Category": "ADULT", "Birthdate": "1985-01-10"},
            {"Parish": "Caba Parish", "Family ID": "CTG-CB-FAM-0001", "Full Name": "Juan Dela Cruz", "Category": "ADULT", "Birthdate": "1985-01-10"},
            {"Parish": "Manila Parish", "Family ID": "CTG-MN-FAM-0002", "Full Name": "Pedro Santos", "Category": "", "Birthdate": "1990-05-12"},
        ]

        # Panel A: Caba Leader sees only Caba Parish census validation/duplicates and is denied Manila Parish
        caba_audit = self.dm_svc.validate_and_detect_census_duplicates(
            self.caba_leader_actor, sample_census, parish_filter="Caba Parish"
        )
        self.assertEqual(caba_audit["total_scoped_members"], 2)
        self.assertEqual(len(caba_audit["duplicates"]), 1)
        with self.assertRaises(PermissionError):
            self.dm_svc.validate_and_detect_census_duplicates(
                self.caba_leader_actor, sample_census, parish_filter="Manila Parish"
            )

        # Panel B: Sacramental Data enforces BOOK 1-9 and Marriage restrictions for Parish Leader
        leader_sac = self.dm_svc.get_sacramental_data_summary(self.caba_leader_actor)
        self.assertFalse(leader_sac["historical_book_1_to_9_accessible"])
        self.assertFalse(leader_sac["marriage_system_accessible"])
        master_sac = self.dm_svc.get_sacramental_data_summary(self.master_actor)
        self.assertTrue(master_sac["historical_book_1_to_9_accessible"])
        self.assertTrue(master_sac["marriage_system_accessible"])

        # Panel D & E: Export History & Database Health without exposing credentials
        self.dm_svc.record_data_export(self.caba_leader_actor, "Caba Parish", "Visitor Attendance", "XLSX", 10)
        hist = self.dm_svc.list_export_history(self.caba_leader_actor)
        self.assertEqual(len(hist), 1)
        health = self.dm_svc.get_database_health_and_integrity(self.master_actor)
        self.assertEqual(health["database_integrity"], "HEALTHY (OK)")
        self.assertFalse(health["credentials_exposed"])


    def test_weekly_report_visitors_sync_and_control_panel_next_to_attendance_history(self):
        from visitor_attendance import extract_visitor_names_from_weekly_report_record

        sample_weekly_db = {
            "POBLACION PARISH__JANUARY__1ST WEEK": {
                "has_data": True,
                "parish": "POBLACION PARISH",
                "month": "January",
                "week": "1st Week",
                "report_date": "01/02/27",
                "remarks": (
                    "Mass;Pampamilya;ADal ti Evangelio: Romel S; Crystal Joy C.\n"
                    "Online Mass: Myrna C; Mary Grace B; erickson A. Visitors; Nomer l; Angel Bea Y; Abianna Prielle Y.\n"
                    "Mission diay balay da Wagayen Family"
                ),
            },
            "CABA PARISH__JANUARY__2ND WEEK": {
                "has_data": True,
                "parish": "CABA PARISH",
                "month": "January",
                "week": "2nd Week",
                "report_date": "01/09/27",
                "mass_remarks": "Visitors: Brother Carlo M; Sister Anna R.",
            },
        }
        names_pob = extract_visitor_names_from_weekly_report_record(sample_weekly_db["POBLACION PARISH__JANUARY__1ST WEEK"])
        self.assertEqual(names_pob, ["Nomer L.", "Angel Bea Y.", "Abianna Prielle Y."])

        synced_cnt = self.vis_svc.sync_visitors_from_weekly_reports(weekly_records_dict=sample_weekly_db)
        self.assertEqual(synced_cnt, 5)
        # Re-running sync is idempotent (no duplicate rows created)
        self.vis_svc.sync_visitors_from_weekly_reports(weekly_records_dict=sample_weekly_db)
        all_vis = self.vis_svc.list_visitor_records(self.master_actor, parish_filter="ALL")
        self.assertEqual(len(all_vis), 5)
        caba_vis = self.vis_svc.list_visitor_records(self.caba_leader_actor, parish_filter="ALL")
        self.assertEqual(len(caba_vis), 2)

        with open("visitor_attendance.py", "r", encoding="utf-8") as vf:
            vis_code = vf.read()
        self.assertIn('"🔍 3. Attendance History"', vis_code)
        self.assertIn('"🎛️ 4. Control Panel (Export & Printable)"', vis_code)
        self.assertNotIn("📥 Export Filtered Attendance (.xlsx)", vis_code)
        self.assertIn("📥 Export Filtered Attendance to Excel (.xlsx)", vis_code)
        self.assertIn("🖨️ Printable Filtered Attendance Report (.html)", vis_code)

    def test_inactive_attendance_dashboard_and_weekly_report_sync(self):
        from visitor_attendance import InactiveAttendanceService, render_inactive_attendance_portal

        self.assertTrue(callable(render_inactive_attendance_portal))
        self.assertEqual(PAGE_ID_TO_APP_MODE["inactive_attendance"], "🟡 Inactive Attendance")

        inact_svc = InactiveAttendanceService(db=self.db)
        sample_weekly = {
            "CABA PARISH__JANUARY__1ST WEEK": {
                "has_data": True,
                "parish": "CABA PARISH",
                "month": "January",
                "week": "1st Week",
                "report_date": "01/02/27",
                "inactive_adults_records": [
                    {"name": "Roberto Santos", "family_id": "CTG-CB-FAM-0004", "mass": 1, "pampamilya": 1, "online": 0, "adal": 1},
                ],
                "inactive_youths_records": [
                    {"name": "Kevin Santos", "family_id": "CTG-CB-FAM-0004", "mass": 1, "youth": 1},
                ],
                "inactive_kids_records": [],
            },
            "HONGKONG PARISH__JANUARY__1ST WEEK": {
                "has_data": True,
                "parish": "HONGKONG PARISH",
                "month": "January",
                "week": "1st Week",
                "report_date": "01/02/27",
                "inactive_adults_records": [
                    {"name": "Elena Dizon", "mass": 1, "online": 1},
                ],
                "inactive_youths_records": [
                    {"name": "Should Be Ignored In HK", "youth": 1},
                ],
            },
        }
        synced_n = inact_svc.sync_inactive_from_weekly_reports(weekly_records_dict=sample_weekly)
        self.assertEqual(synced_n, 3)

        # Idempotent re-sync
        inact_svc.sync_inactive_from_weekly_reports(weekly_records_dict=sample_weekly)
        all_inact = inact_svc.list_inactive_records(self.master_actor, parish_filter="ALL")
        self.assertEqual(len(all_inact), 3)

        # Parish Leader RBAC isolation: Caba leader only sees Caba's 2 records
        caba_inact = inact_svc.list_inactive_records(self.caba_leader_actor, parish_filter="ALL")
        self.assertEqual(len(caba_inact), 2)
        with self.assertRaises(PermissionError):
            inact_svc.list_inactive_records(self.caba_leader_actor, parish_filter="Hong Kong Parish")

        # Summaries, Excel export, and Printable HTML report
        sums = inact_svc.get_summaries(self.master_actor, parish_filter="ALL")
        self.assertEqual(sums["total_entries"], 3)
        self.assertEqual(sums["adults_seniors_attended"], 2)
        self.assertEqual(sums["youths_kids_attended"], 1)
        xlsx_b = inact_svc.export_to_excel_bytes(self.master_actor, parish_filter="ALL")
        self.assertTrue(xlsx_b.startswith(b"PK\x03\x04"))
        html_b = inact_svc.build_printable_attendance_report_html(self.master_actor, parish_filter="ALL")
        self.assertIn(b"Roberto Santos", html_b)
        self.assertIn(b"Elena Dizon", html_b)


if __name__ == "__main__":
    unittest.main()
