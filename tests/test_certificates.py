# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
import os
import re
import tempfile
import unittest
from baptismal.authentication import AuthService
from baptismal.authorization import AuthorizationService
from baptismal.certificates import CertificateService
from baptismal.config import HISTORICAL_27_COLUMNS
from baptismal.database import DatabaseManager
from baptismal.migrations import run_migrations
from baptismal.registration import RegistrationService
from baptismal.temporary_access import TemporaryAccessService
from templates.baptismal_certificate import (
    OFFICIAL_2027_TEMPLATE_DRIVE_LINKS,
    render_baptismal_certificate_image_bytes,
)


class TestCertificates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = DatabaseManager(f"sqlite:///{self.tmp.name}")
        run_migrations(self.db)
        self.auth = AuthService(self.db)
        self.authz = AuthorizationService(self.db)
        self.admin_id = self.auth.create_account("admin_c", "Admin Cert", "Master Admin", plain_password="AdminPass!2026")
        self.caba_leader_id = self.auth.create_account(
            "caba_leader", "Caba Leader", "Parish Leader Admin", assigned_parish="Caba Parish", plain_password="ParishPass!2026"
        )
        self.lipay_leader_id = self.auth.create_account(
            "lipay_leader", "Lipay Leader", "Parish Leader Admin", assigned_parish="Lipay Norte Parish", plain_password="ParishPass!2026"
        )
        self.reg = RegistrationService(self.db, self.authz)
        self.certs = CertificateService(self.db, self.authz)
        self.reqs = TemporaryAccessService(self.db, self.authz)

    def tearDown(self):
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    def test_generate_portrait_and_landscape_and_cob_id_sequence(self):
        payload = {c: "" for c in HISTORICAL_27_COLUMNS}
        payload.update({
            "Parish": "Caba Parish",
            "Name of the Child": "Maila Ayanggod Balisong",
            "Date of Baptism": "November 13, 1974",
            "Year of Baptism": "1974",
        })
        reg_res = self.reg.register_new_baptism(self.admin_id, payload, sync_to_drive_excel=False)
        rec_id = reg_res["record_id"]

        res_1 = self.certs.generate_certificate(
            self.admin_id,
            rec_id,
            orientation="landscape",
            template_key="TEMPLATE_2027_CERTIFICATION_LANDSCAPE",
            upload_to_drive=False,
        )
        self.assertTrue(res_1["pdf_bytes"].startswith(b"%PDF-"))
        self.assertEqual(res_1["issuance_status"], "ORIGINAL")
        self.assertRegex(res_1["certificate_id"], r"^COB-\d{8}-0001$")
        self.assertEqual(res_1["certified_issued_by"], "Certified Issued by GAA")
        self.assertEqual(res_1["template_key"], "TEMPLATE_2027_CERTIFICATION_LANDSCAPE")

        res_2 = self.certs.generate_certificate(
            self.admin_id,
            rec_id,
            orientation="portrait",
            template_key="TEMPLATE_2027_OFFICIAL_REGISTRY_PORTRAIT",
            is_reissue=True,
            reissue_reason="Damaged copy",
            upload_to_drive=False,
        )
        self.assertTrue(res_2["pdf_bytes"].startswith(b"%PDF-"))
        self.assertEqual(res_2["issuance_status"], "REISSUED")
        self.assertRegex(res_2["certificate_id"], r"^COB-\d{8}-0002$")

        archived = self.certs.list_certificates(rec_id)
        self.assertEqual(len(archived), 2)

        # Verify landscape template link & print image generation
        self.assertIn("1w2fLwqiFdAhemmaUBbATTfli_Bb6MIoV", OFFICIAL_2027_TEMPLATE_DRIVE_LINKS["TEMPLATE_2027_CERTIFICATION_LANDSCAPE"])
        jpg_b = render_baptismal_certificate_image_bytes(
            payload, res_1["certificate_id"], res_1["issuance_date"], orientation="landscape", template_key="TEMPLATE_2027_CERTIFICATION_LANDSCAPE"
        )
        self.assertTrue(jpg_b.startswith(b"\xff\xd8\xff"))

    def test_simple_request_to_release_and_issuance_record_and_parish_routing(self):
        payload = {c: "" for c in HISTORICAL_27_COLUMNS}
        payload.update({
            "Parish": "Caba Parish",
            "Name of the Child": "Maila Ayanggod Balisong",
            "Date of Baptism": "November 13, 1974",
            "Year of Baptism": "1974",
        })
        reg_res = self.reg.register_new_baptism(self.admin_id, payload, sync_to_drive_excel=False)
        rec_id = reg_res["record_id"]

        # 1. Caba Parish Leader submits request to Master Admin
        req_id = self.reqs.submit_request(
            requester_account_id=self.caba_leader_id,
            requester_username="caba_leader",
            requested_person_name="Maila Ayanggod Balisong",
            purpose="Employment / School Requirement",
            parish="Caba Parish",
        )

        # 2. Master Admin approves & releases directly to Lipay Norte Parish (selected target parish) using auto Landscape template
        cert_out = self.certs.approve_and_release_certificate_for_request(
            admin_account_id=self.admin_id,
            request_id=req_id,
            record_id=rec_id,
            target_parish_override="Lipay Norte Parish",
            review_notes="Verified and passed to Lipay Norte Parish",
        )
        self.assertRegex(cert_out["certificate_id"], r"^COB-\d{8}-0001$")
        self.assertEqual(cert_out["certified_issued_by"], "Certified Issued by GAA")
        self.assertEqual(cert_out["template_key"], "TEMPLATE_2027_CERTIFICATION_LANDSCAPE")
        self.assertEqual(cert_out["released_to_parish"], "Lipay Norte Parish")

        # 3. Lipay Norte Parish Leader now sees and can download the released certificate
        lipay_certs = self.certs.list_certificates(actor_account_id=self.lipay_leader_id)
        self.assertEqual(len(lipay_certs), 1)
        self.assertEqual(lipay_certs[0]["certificate_id"], cert_out["certificate_id"])
        dl_pdf = self.certs.download_released_certificate(self.lipay_leader_id, cert_out["certificate_id"])
        self.assertTrue(dl_pdf.startswith(b"%PDF-"))

        # 4. Complete Issuance Record log contains requester, requesting parish, released parish, dates, COB ID & GAA
        log_rows = self.certs.list_issuance_records()
        self.assertEqual(len(log_rows), 1)
        row0 = log_rows[0]
        self.assertEqual(row0["Certificate ID"], cert_out["certificate_id"])
        self.assertEqual(row0["Certified Issued By"], "Certified Issued by GAA")
        self.assertEqual(row0["Name of Child"], "Maila Ayanggod Balisong")
        self.assertEqual(row0["Requested By"], "caba_leader")
        self.assertEqual(row0["Requesting Parish"], "Caba Parish")
        self.assertEqual(row0["Released To Parish"], "Lipay Norte Parish")
        self.assertIn("Employment / School Requirement", row0["Request Details"])
        self.assertTrue(bool(row0["Date of Request"]))
        self.assertTrue(bool(row0["Date of Release"]))


if __name__ == "__main__":
    unittest.main()
