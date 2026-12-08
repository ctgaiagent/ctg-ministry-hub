# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
marriage/certificates.py — Master-Admin-Only Official Marriage Certificate Generation & Archiving
=================================================================================================
"""

from datetime import datetime, timezone
import json
import os
import uuid
from typing import Any, Dict, List

from baptismal.audit_logs import AuditLogger
from baptismal.database import DatabaseManager
from marriage.config import DEFAULT_MARRIAGE_ROOT_FOLDER_ID
from marriage.records import assert_master_admin_for_marriage, ensure_marriage_tables
from templates.marriage_certificate import render_marriage_certificate_pdf


def generate_and_archive_marriage_certificate(
    db: DatabaseManager,
    actor: Dict[str, Any],
    record: Dict[str, Any],
    orientation: str = "Portrait",
    custom_heading: str = "CERTIFICATE OF MARRIAGE",
    custom_wording: str = "",
    drive_mgr: Any = None,
    output_dir: str = "",
    template_key: str = "TEMPLATE_1_CLASSIC_GOLD_NAVY",
    signature_image_bytes: bytes = b"",
    signature_text: str = "",
) -> Dict[str, Any]:
    """Generates an official CTG Certificate of Marriage PDF, saves locally/Drive, and records in DB."""
    assert_master_admin_for_marriage(actor, db=db)
    ensure_marriage_tables(db)

    now = datetime.now(timezone.utc)
    cert_id = f"CTG-MAR-CERT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    issuance_date = now.strftime("%B %d, %Y")

    kwargs: Dict[str, Any] = {
        "record": record,
        "certificate_id": cert_id,
        "issuance_date": issuance_date,
        "orientation": orientation,
        "custom_heading": custom_heading or "CERTIFICATE OF MARRIAGE",
        "template_key": template_key,
        "signature_image_bytes": signature_image_bytes,
        "signature_text": signature_text,
    }
    if custom_wording and custom_wording.strip():
        kwargs["custom_wording"] = custom_wording.strip()

    pdf_bytes = render_marriage_certificate_pdf(**kwargs)

    husband = str(record.get("Husband Name") or "Groom").strip()
    wife = str(record.get("Wife Name") or "Bride").strip()
    rec_id = str(record.get("Record ID") or "MAR-00000").strip()
    parish = str(record.get("Parish") or "Caba Parish").strip()
    dom = str(record.get("Date of Marriage") or "").strip()

    from marriage.config import get_marriage_drive_config
    mar_drv_cfg = get_marriage_drive_config()
    target_mar_cert_folder = mar_drv_cfg.get("certificates_folder_id") or DEFAULT_MARRIAGE_ROOT_FOLDER_ID

    drive_file_id = ""
    if drive_mgr and hasattr(drive_mgr, "upload_private_file"):
        try:
            up_res = drive_mgr.upload_private_file(
                file_bytes=pdf_bytes,
                filename=f"{cert_id}_{husband}_{wife}.pdf",
                mime_type="application/pdf",
                folder_id=target_mar_cert_folder,
            )
            if isinstance(up_res, dict) and up_res.get("id"):
                drive_file_id = str(up_res["id"])
        except Exception:
            drive_file_id = ""

    local_pdf_path = f"gdrive://{drive_file_id}" if drive_file_id else "in_memory_stream"

    db.execute(
        """
        INSERT INTO generated_marriage_certificates (
            certificate_id, record_id, husband_name, wife_name,
            parish, date_of_marriage, layout_orientation,
            drive_file_id, local_pdf_path, generated_by_username,
            generated_at, metadata_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cert_id,
            rec_id,
            husband,
            wife,
            parish,
            dom,
            orientation,
            drive_file_id,
            local_pdf_path,
            str(actor.get("username") or "ctg.baptismal.admin"),
            now.isoformat(),
            json.dumps({"record_id": rec_id, "mc_number": record.get("MC Number", "")}, ensure_ascii=False),
        ),
    )

    AuditLogger(db).log_event(
        account_id=str(actor.get("account_id") or actor.get("username") or "master_admin"),
        event_type="GENERATE_MARRIAGE_CERTIFICATE",
        outcome="SUCCESS",
        related_record_id=rec_id,
        metadata={"certificate_id": cert_id, "husband": husband, "wife": wife, "orientation": orientation},
    )

    return {
        "ok": True,
        "certificate_id": cert_id,
        "issuance_date": issuance_date,
        "pdf_bytes": pdf_bytes,
        "drive_file_id": drive_file_id,
        "local_pdf_path": local_pdf_path,
    }


def list_generated_marriage_certificates(
    db: DatabaseManager,
    actor: Dict[str, Any],
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Lists generated Marriage Certificates (strictly Master Admin only)."""
    assert_master_admin_for_marriage(actor, db=db)
    ensure_marriage_tables(db)
    return db.fetch_all(
        "SELECT * FROM generated_marriage_certificates ORDER BY generated_at DESC LIMIT ?",
        (int(limit),),
    )
