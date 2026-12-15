import os
import tempfile
import unittest
import pandas as pd

from parish_crm_inbox_helpers import (
    OFFICIAL_GOOGLE_FORM_QUICK_LINKS,
    build_module4_summary_metrics_and_table,
    build_parish_forward_email_content,
    get_parish_gmail_address,
    is_valid_email_address,
    load_parish_gmail_directory,
    save_parish_gmail_directory,
)


def _norm_match(p1: str, p2: str) -> bool:
    c1 = str(p1 or "").upper().replace("PARISH", "").replace("CHAPTER", "").replace("NORTE", "").strip()
    c2 = str(p2 or "").upper().replace("PARISH", "").replace("CHAPTER", "").replace("NORTE", "").strip()
    return bool(c1 and c2 and (c1 == c2 or c1 in c2 or c2 in c1))


class TestModule4ParishCrmInboxAndGmailRouting(unittest.TestCase):
    def test_parish_gmail_directory_save_load_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p_file = os.path.join(td, "parish_gmails.json")
            saved, invalid = save_parish_gmail_directory(
                {
                    "Lipay Norte": "lipaynorte.ctg@gmail.com",
                    "MALANAS PARISH": "malanas.ctg@gmail.com, pastor.malanas@gmail.com",
                    "CABA PARISH": "not-an-email",
                    "OTHER PARISH / CUSTOM": "special.parish@gmail.com",
                },
                path=p_file,
            )
            self.assertEqual(len(invalid), 1)
            self.assertIn("CABA PARISH", invalid[0])
            self.assertEqual(saved["LIPAY NORTE PARISH"], "lipaynorte.ctg@gmail.com")

            loaded = load_parish_gmail_directory(path=p_file)
            self.assertEqual(get_parish_gmail_address("Lipay Norte Parish", loaded), "lipaynorte.ctg@gmail.com")
            self.assertEqual(
                get_parish_gmail_address("MALANAS PARISH", loaded),
                "malanas.ctg@gmail.com, pastor.malanas@gmail.com",
            )
            self.assertEqual(get_parish_gmail_address("OTHER PARISH / CUSTOM", loaded), "special.parish@gmail.com")
            self.assertTrue(is_valid_email_address("leader@gmail.com"))
            self.assertFalse(is_valid_email_address("bad@"))

    def test_parish_forward_email_content_contains_details_and_ai_draft(self) -> None:
        subj, body = build_parish_forward_email_content(
            target_parish="CABA PARISH",
            category_label="Church Question",
            sender_name="Juan Dela Cruz",
            sender_email="juan.delacruz@gmail.com",
            contact_no="09171234567",
            address="Poblacion Norte, Caba, La Union",
            church_status="First-Time Visitor",
            sub_date="2026-12-15 10:00 AM",
            pref_contact="Email",
            topic="Oras ng Sabbath Worship sa Sabado",
            details="Anong oras po nagsisimula ang Sabbath worship service sa Caba Parish?",
            ai_draft="[Urgency Analysis: Low] Magandang araw po Kapatid na Juan! Nagsisimula po ang aming Sabbath worship tuwing Sabado ng 9:00 AM.",
            admin_instruction="Paki-edit po ang oras at magdagdag ng contact ng parish coordinator.",
        )
        self.assertIn("CABA PARISH", subj)
        self.assertIn("Juan Dela Cruz", subj)
        self.assertIn("juan.delacruz@gmail.com", body)
        self.assertIn("Paki-edit po ang oras", body)
        self.assertIn("Magandang araw po Kapatid na Juan!", body)
        self.assertNotIn("[Urgency Analysis:", body)

    def test_module4_summary_metrics_and_strict_parish_isolation(self) -> None:
        df_q = pd.DataFrame([
            {
                "Full Name": "Ana Santos",
                "Parish": "LIPAY NORTE PARISH",
                "Email": "ana@gmail.com",
                "Question Topic": "Baptismal Schedule",
                "Question Details": "Kailan po ang susunod na binyag?",
                "Admin Status": "Pending Review",
                "AI Draft Reply": "Draft reply here",
            },
            {
                "Full Name": "Pedro Reyes",
                "Parish": "MALANAS PARISH",
                "Email": "pedro@gmail.com",
                "Question Topic": "Bible Study",
                "Question Details": "Saan po ang Bible Study?",
                "Admin Status": "Approved & Sent",
                "AI Draft Reply": "Sent reply",
            },
        ])
        # Master Admin sees both
        stats_m, tbl_m = build_module4_summary_metrics_and_table(
            [("Church Question", df_q)],
            is_master=True,
            allowed_parishes=["LIPAY NORTE PARISH", "MALANAS PARISH"],
            normalize_match_fn=_norm_match,
        )
        self.assertEqual(stats_m["total"], 2)
        self.assertEqual(stats_m["pending"], 1)
        self.assertEqual(stats_m["approved_sent"], 1)
        self.assertEqual(len(tbl_m), 2)

        # Parish Leader (Lipay Norte) sees ONLY Ana Santos (strict isolation)
        stats_p, tbl_p = build_module4_summary_metrics_and_table(
            [("Church Question", df_q)],
            is_master=False,
            allowed_parishes=["LIPAY NORTE PARISH"],
            normalize_match_fn=_norm_match,
        )
        self.assertEqual(stats_p["total"], 1)
        self.assertEqual(tbl_p.iloc[0]["Pangalan"], "Ana Santos")

        # Fail-closed when non-master has empty allowed_parishes
        stats_empty, tbl_empty = build_module4_summary_metrics_and_table(
            [("Church Question", df_q)],
            is_master=False,
            allowed_parishes=[],
            normalize_match_fn=_norm_match,
        )
        self.assertEqual(stats_empty["total"], 0)
        self.assertTrue(tbl_empty.empty)

        # Verify short links registered
        self.assertEqual(OFFICIAL_GOOGLE_FORM_QUICK_LINKS["form_1_short"], "https://forms.gle/cztotWW7VWLgNgJq5")
        self.assertEqual(OFFICIAL_GOOGLE_FORM_QUICK_LINKS["form_2_short"], "https://forms.gle/8JJDhhpNh9DLzYYG8")


if __name__ == "__main__":
    unittest.main()
