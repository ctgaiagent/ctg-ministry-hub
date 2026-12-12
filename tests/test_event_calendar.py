from datetime import date
import os
import tempfile
import unittest

from baptismal.database import DatabaseManager
from baptismal.migrations import run_migrations
from event_calendar import (
    ALL_PARISHES_SCOPE,
    EventCalendarService,
    build_birthday_greeting_message,
    export_calendar_and_birthdays_excel_bytes,
    export_calendar_ics_bytes,
    extract_member_birthdays,
    render_monthly_calendar_grid_html,
)
from ui_components import PAGE_ID_TO_APP_MODE, get_role_navigation_groups


class TestEventCalendarAndBirthdays(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(os.path.join(self.tmp_dir.name, "test_cal.sqlite3"))
        run_migrations(self.db)
        self.svc = EventCalendarService(db=self.db)
        self.master = {"username": "master", "role": "Master Admin", "login_role": "Master Admin"}
        self.lipay = {
            "username": "lipay.leader",
            "role": "Parish Leader",
            "login_role": "Parish Leader",
            "assigned_parish": "LIPAY NORTE PARISH",
            "allowed_parishes": ["LIPAY NORTE PARISH"],
        }
        self.viewer = {
            "username": "lipay.viewer",
            "role": "Viewer",
            "login_role": "Viewer",
            "assigned_parish": "LIPAY NORTE PARISH",
            "allowed_parishes": ["LIPAY NORTE PARISH"],
        }

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_birthday_extraction_filtering_leap_year_and_deceased_exclusion(self) -> None:
        ref = date(2026, 12, 12)
        sample_census = [
            {"Parish": "LIPAY NORTE PARISH", "Family ID": "CTG-LN-FAM-0001", "Full Name": "Jerald Claro", "Birthdate": "2001-01-27", "Category": "ADULT", "Status": "ACTIVE", "Remarks": ""},
            {"Parish": "LIPAY NORTE PARISH", "Family ID": "CTG-LN-FAM-0002", "Full Name": "Today Celebrant", "Birthdate": "1996-12-12", "Category": "ADULT", "Status": "ACTIVE", "Remarks": ""},
            {"Parish": "LIPAY NORTE PARISH", "Family ID": "CTG-LN-FAM-0003", "Full Name": "Leap Baby", "Birthdate": "2000-02-29", "Category": "ADULT", "Status": "ACTIVE", "Remarks": ""},
            {"Parish": "LIPAY NORTE PARISH", "Family ID": "CTG-LN-FAM-0004", "Full Name": "Late Member", "Birthdate": "1940-12-12", "Category": "SENIOR CITIZEN", "Status": "DECEASED (PATAY NA)", "Remarks": ""},
            {"Parish": "MALANAS PARISH", "Family ID": "CTG-MLS-FAM-0001", "Full Name": "Malanas Member", "Birthdate": "2010-12-15", "Category": "YOUTH", "Status": "ACTIVE", "Remarks": ""},
        ]
        # Scoped to Lipay Norte only: excludes Deceased and excludes Malanas
        ln_bdays = extract_member_birthdays(sample_census, allowed_parishes=["LIPAY NORTE PARISH"], reference_date=ref)
        self.assertEqual(len(ln_bdays), 3)
        self.assertEqual(ln_bdays[0]["Full Name"], "Today Celebrant")
        self.assertEqual(ln_bdays[0]["Days Until"], 0)
        self.assertEqual(ln_bdays[0]["Turning Age"], 30)
        self.assertEqual(ln_bdays[0]["Countdown"], "🎂 TODAY!")

        # Leap year baby maps safely to 2027-02-28
        leap_rec = next(b for b in ln_bdays if b["Full Name"] == "Leap Baby")
        self.assertEqual(leap_rec["Next Birthday"], "2027-02-28")

        # Greetings in 3 languages
        for lang in ("Tagalog", "Ilokano", "English"):
            msg = build_birthday_greeting_message("Jerald Claro", "LIPAY NORTE PARISH", 26, language=lang)
            self.assertIn("Jerald Claro", msg)

    def test_events_crud_rbac_and_exports(self) -> None:
        # Master creates Church-Wide event & Malanas event
        ev_all = self.svc.create_event(self.master, {
            "title": "CTG Annual Thanksgiving",
            "event_date": "2027-01-02",
            "start_time": "09:00 AM",
            "parish": ALL_PARISHES_SCOPE,
            "category": "Special Thanksgiving / Anniversary",
            "is_recurring_annual": True,
        })
        ev_mal = self.svc.create_event(self.master, {
            "title": "Malanas Youth Fellowship",
            "event_date": "2027-01-16",
            "parish": "MALANAS PARISH",
            "category": "Youth & Kids Fellowship",
        })
        # Lipay Leader creates Lipay event -> OK
        ev_ln = self.svc.create_event(self.lipay, {
            "title": "Lipay Norte Sabbath Worship",
            "event_date": "2027-01-09",
            "parish": "LIPAY NORTE PARISH",
            "category": "Sabbath Worship / Mass",
        })
        # Lipay Leader CANNOT create Church-Wide or Malanas event
        with self.assertRaises(PermissionError):
            self.svc.create_event(self.lipay, {"title": "Spoof All", "event_date": "2027-01-10", "parish": ALL_PARISHES_SCOPE})
        with self.assertRaises(PermissionError):
            self.svc.create_event(self.lipay, {"title": "Spoof Malanas", "event_date": "2027-01-10", "parish": "MALANAS PARISH"})
        # Viewer CANNOT create or delete
        with self.assertRaises(PermissionError):
            self.svc.create_event(self.viewer, {"title": "Viewer Try", "event_date": "2027-01-10", "parish": "LIPAY NORTE PARISH"})
        with self.assertRaises(PermissionError):
            self.svc.delete_event(self.viewer, ev_ln["event_id"])

        # Lipay Leader sees Church-Wide + Lipay Norte (2 events), NOT Malanas
        ln_evs = self.svc.list_events(self.lipay, year_filter=2027, month_filter=1)
        self.assertEqual({e["event_id"] for e in ln_evs}, {ev_all["event_id"], ev_ln["event_id"]})

        # Monthly HTML Grid + Excel + ICS exports
        sample_bdays = extract_member_birthdays(
            [{"Parish": "LIPAY NORTE PARISH", "Full Name": "Jerald Claro", "Birthdate": "2001-01-27", "Category": "ADULT", "Status": "ACTIVE"}],
            reference_date=date(2027, 1, 1),
        )
        grid_html = render_monthly_calendar_grid_html(2027, 1, ln_evs, sample_bdays, today_date=date(2027, 1, 9))
        self.assertIn("CTG Annual Thanksgiving", grid_html)
        self.assertIn("Jerald Claro", grid_html)
        self.assertIn("Sat (Sabbath)", grid_html)

        xlsx_b = export_calendar_and_birthdays_excel_bytes(ln_evs, sample_bdays, scope_label="LIPAY NORTE PARISH", year_val=2027)
        self.assertTrue(xlsx_b.startswith(b"PK\x03\x04"))

        ics_b = export_calendar_ics_bytes(ln_evs, sample_bdays, year_val=2027)
        self.assertIn(b"BEGIN:VCALENDAR", ics_b)
        self.assertIn(b"Jerald Claro", ics_b)
        self.assertIn(b"CTG Annual Thanksgiving", ics_b)

    def test_navigation_integration(self) -> None:
        self.assertEqual(PAGE_ID_TO_APP_MODE["event_calendar"], "📅 Event Calendar & Birthdays")
        for role in ("Master Admin", "Parish Leader", "Viewer"):
            groups = get_role_navigation_groups(user_role=role, login_role=role)
            pids = [it["page_id"] for g in groups for it in g["items"]]
            self.assertIn("event_calendar", pids)


if __name__ == "__main__":
    unittest.main()
