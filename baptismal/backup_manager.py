# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
baptismal/backup_manager.py — Encrypted Workbook & Metadata Backup and Recovery
===============================================================================
Creates encrypted, owner-only (chmod 0600) timestamped local backups before workbook updates
so sensitive sacramental records never leak in plaintext on disk.
"""

from datetime import datetime, timezone
import json
import os
from typing import Any, Dict, Optional

from .audit_logs import AuditLogger
from .database import DatabaseManager
from .security_crypto import (
    decrypt_sensitive_token_to_bytes,
    encrypt_sensitive_bytes_to_token,
    harden_directory_permissions,
    harden_file_permissions,
)


class BackupManager:
    """Manages encrypted pre-update Excel backups and encrypted database JSON snapshots."""

    def __init__(self, db: DatabaseManager, backup_dir: str = "baptismal_backups", audit: Optional[AuditLogger] = None):
        self.db = db
        self.backup_dir = backup_dir
        self.audit = audit or AuditLogger(db)

    def save_local_workbook_backup(self, workbook_bytes: bytes, label: str = "pre_update", actor_id: str = "system") -> str:
        os.makedirs(self.backup_dir, exist_ok=True)
        harden_directory_permissions(self.backup_dir)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.backup_dir, f"baptismal_workbook_{label}_{ts}.enc.xlsx")
        enc_token = encrypt_sensitive_bytes_to_token(workbook_bytes)
        with open(path, "w", encoding="utf-8") as f:
            f.write(enc_token)
        harden_file_permissions(path)
        self._prune_old_local_backups(keep_latest=1)
        self.audit.log_event(actor_id, "ENCRYPTED_BACKUP_CREATED", "SUCCESS", metadata={"backup_path": os.path.basename(path)})
        return path

    def _prune_old_local_backups(self, keep_latest: int = 1) -> int:
        """Removes older local backup files so app storage never fills up."""
        removed = 0
        if not os.path.exists(self.backup_dir):
            return removed
        try:
            files = sorted(
                [os.path.join(self.backup_dir, fn) for fn in os.listdir(self.backup_dir) if fn.endswith((".enc.xlsx", ".enc.json", ".pdf"))],
                key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0,
                reverse=True,
            )
            for old_p in files[max(0, keep_latest):]:
                try:
                    os.remove(old_p)
                    removed += 1
                except Exception:
                    pass
        except Exception:
            pass
        return removed

    def cleanup_local_sacramental_storage(self, clear_all_backups: bool = False) -> Dict[str, int]:
        """Purges already-pushed staged file blobs from SQLite and removes temporary local certificate PDFs/backups."""
        pruned_backups = self._prune_old_local_backups(keep_latest=0 if clear_all_backups else 1)
        removed_pdfs = 0
        for d_cand in ("downloads", "generated_certificates", "marriage_certificates"):
            if os.path.exists(d_cand):
                try:
                    for fn in os.listdir(d_cand):
                        if fn.lower().endswith((".pdf", ".jpg", ".jpeg", ".png")):
                            try:
                                os.remove(os.path.join(d_cand, fn))
                                removed_pdfs += 1
                            except Exception:
                                pass
                except Exception:
                    pass
        try:
            self.db.execute("UPDATE staged_registration_files SET file_b64 = '' WHERE is_pushed_to_drive = 1")
        except Exception:
            pass
        return {"pruned_backups": pruned_backups, "removed_local_files": removed_pdfs}

    @staticmethod
    def read_local_workbook_backup(path: str) -> bytes:
        with open(path, "rb") as f:
            raw = f.read()
        if raw.startswith(b"CTG_ENC_V1:"):
            return decrypt_sensitive_token_to_bytes(raw.decode("ascii"))
        return raw

    def export_metadata_snapshot(self, actor_id: str = "system") -> Dict[str, Any]:
        snapshot = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "new_baptism_registrations": self.db.fetch_all("SELECT * FROM new_baptism_registrations"),
            "historical_image_associations": self.db.fetch_all("SELECT * FROM historical_image_associations"),
            "generated_certificates": self.db.fetch_all("SELECT * FROM generated_certificates"),
            "certificate_requests": self.db.fetch_all("SELECT * FROM certificate_requests"),
        }
        os.makedirs(self.backup_dir, exist_ok=True)
        harden_directory_permissions(self.backup_dir)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        snap_path = os.path.join(self.backup_dir, f"baptismal_metadata_snapshot_{ts}.enc.json")
        raw_json_bytes = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")
        enc_token = encrypt_sensitive_bytes_to_token(raw_json_bytes)
        with open(snap_path, "w", encoding="utf-8") as f:
            f.write(enc_token)
        harden_file_permissions(snap_path)
        self.audit.log_event(actor_id, "ENCRYPTED_METADATA_SNAPSHOT_EXPORTED", "SUCCESS", metadata={"snapshot": os.path.basename(snap_path)})
        return snapshot
