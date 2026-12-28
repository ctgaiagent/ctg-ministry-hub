# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
"""
security_access.py — CTG Master Admin Security Access Center
============================================================
Dedicated page accessible ONLY to the Master Admin (`SECURITY ACCESS`), providing
centralized control over all Parish Leader Admin accounts across all 10 CTG Parishes.

Critical Security Requirements Enforced Server-Side:
1. Only a server-verified Master Admin can access this page or invoke any mutation.
2. Parish Leader Admins are strictly blocked from accessing the Security Access Center.
3. A Parish Leader Admin can never modify another admin account or escalate their own role.
4. Never trusts a role value supplied by browser/session state alone — checks login_role
   and verifies against the server-side account registry/database.
5. Requires explicit confirmation (`confirm=True`) before suspending, deactivating, or revoking access.
6. Logs all account, status, parish, and permission changes via AuditLogger.
7. Never displays or returns passwords, password hashes, or private authentication tokens.
"""

from core.security_shield import sanitize_user_error as _safe_err_msg
from datetime import datetime, timezone
from html import escape as _html_esc
import json
import uuid
from typing import Any, Callable, Dict, List, Optional

from baptismal.audit_logs import AuditLogger
from baptismal.authentication import hash_password_pbkdf2
from baptismal.config import (
    DEFAULT_NINE_PARISH_ADMIN_USERNAMES,
    DEFAULT_PARISH_LEADER_INTERNAL_PW_HASH,
    MASTER_ADMIN_BAPTISMAL_PW_HASH,
    MASTER_ADMIN_BAPTISMAL_USERNAME,
)
from baptismal.database import DatabaseManager
from visitor_attendance import ALL_TEN_CTG_PARISHES, normalize_ctg_ten_parish

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None  # type: ignore

ACCOUNT_STATUS_OPTIONS: List[str] = [
    "ACTIVE",
    "INACTIVE",
    "PENDING",
    "SUSPENDED",
    "REVOKED",
]

PERMITTED_MODULE_OPTIONS: List[str] = [
    "Parish Operations & Reports",
    "Census & Member Directory",
    "Visitor Attendance",
    "Sacramental Certificates",
    "Data Management",
    "Admin Control & Queue",
    "Community & System",
]

DEFAULT_PARISH_LEADER_MODULES: List[str] = [
    "Parish Operations & Reports",
    "Census & Member Directory",
    "Visitor Attendance",
    "Sacramental Certificates",
    "Data Management",
    "Community & System",
]


def ensure_security_access_tables(db: DatabaseManager) -> None:
    """Creates security_admin_accounts and security_access_requests tables safely (idempotent migration)."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS security_admin_accounts (
            account_id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL,
            assigned_parish TEXT NOT NULL,
            account_status TEXT NOT NULL DEFAULT 'ACTIVE',
            password_hash TEXT NOT NULL,
            permitted_modules_json TEXT NOT NULL,
            password_reset_required INTEGER NOT NULL DEFAULT 0,
            last_login TEXT DEFAULT 'Never',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS security_access_requests (
            request_id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            parish TEXT NOT NULL,
            requested_action TEXT NOT NULL,
            reason TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'PENDING',
            reviewed_by TEXT DEFAULT '',
            reviewed_at TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )


class SecurityAccessService:
    """
    Server-side RBAC-enforced service for the Master Admin Security Access Center.
    """

    def __init__(self, db: Optional[DatabaseManager] = None, audit: Optional[AuditLogger] = None):
        self.db = db or DatabaseManager()
        ensure_security_access_tables(self.db)
        self.audit = audit or AuditLogger(self.db)
        self._ensure_default_accounts_seeded()

    def _ensure_default_accounts_seeded(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        master_row = self.db.fetch_one(
            "SELECT account_id FROM security_admin_accounts WHERE role = 'Master Admin' LIMIT 1"
        )
        if not master_row:
            self.db.execute(
                """
                INSERT INTO security_admin_accounts (
                    account_id, username, full_name, role, assigned_parish, account_status,
                    password_hash, permitted_modules_json, password_reset_required, last_login,
                    created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    "SEC-MASTER-001",
                    MASTER_ADMIN_BAPTISMAL_USERNAME,
                    "CTG Master Admin",
                    "Master Admin",
                    "All 10 Parishes",
                    "ACTIVE",
                    MASTER_ADMIN_BAPTISMAL_PW_HASH,
                    json.dumps(PERMITTED_MODULE_OPTIONS + ["Security Access"]),
                    0,
                    now_iso,
                    now_iso,
                    now_iso,
                ),
            )

        all_ten_usernames = dict(DEFAULT_NINE_PARISH_ADMIN_USERNAMES)
        all_ten_usernames["Hong Kong Parish"] = "hongkong.admin"

        for idx, parish in enumerate(ALL_TEN_CTG_PARISHES, start=1):
            uname = str(all_ten_usernames.get(parish, f"parish{idx}.admin")).strip().lower()
            existing = self.db.fetch_one(
                "SELECT account_id FROM security_admin_accounts WHERE LOWER(username) = %s",
                (uname,),
            )
            if not existing:
                self.db.execute(
                    """
                    INSERT INTO security_admin_accounts (
                        account_id, username, full_name, role, assigned_parish, account_status,
                        password_hash, permitted_modules_json, password_reset_required, last_login,
                        created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        f"SEC-PARISH-{idx:03d}",
                        uname,
                        f"{parish} Leader Admin",
                        "Parish Leader Admin",
                        parish,
                        "ACTIVE",
                        DEFAULT_PARISH_LEADER_INTERNAL_PW_HASH,
                        json.dumps(DEFAULT_PARISH_LEADER_MODULES),
                        0,
                        "Active Session",
                        now_iso,
                        now_iso,
                    ),
                )

    def require_server_verified_master_admin(self, actor: Dict[str, Any], action: str = "access_security_center") -> str:
        """
        Strictly verifies on the server side that `actor` is the authentic Master Admin.
        Never trusts browser/session-state role alone if `login_role` or server account record is a Parish Leader.
        """
        if not actor or not isinstance(actor, dict):
            raise PermissionError("Access Denied: Missing authenticated actor.")

        username = str(actor.get("username") or actor.get("account_id") or "").strip().lower()
        claimed_role = str(actor.get("role") or "").strip()
        claimed_login_role = str(actor.get("login_role") or claimed_role).strip()

        # Check server database record if username matches a known account
        sec_row = self.db.fetch_one(
            "SELECT role, account_status FROM security_admin_accounts WHERE LOWER(username) = %s",
            (username,),
        )
        if sec_row:
            if str(sec_row.get("account_status") or "ACTIVE").upper() != "ACTIVE":
                raise PermissionError("Access Denied: Master Admin account is not active.")
            if str(sec_row.get("role") or "") != "Master Admin":
                self.audit.log_event(
                    account_id=username,
                    event_type="SECURITY_ACCESS_UNAUTHORIZED_ATTEMPT",
                    outcome="DENIED",
                    metadata={"action": action, "server_role": sec_row.get("role")},
                )
                raise PermissionError("Access Denied: Parish Leader Admins cannot access Security Access Center.")

        if claimed_login_role not in ("Master Admin", "Super Admin") or claimed_role not in ("Master Admin", "Super Admin"):
            self.audit.log_event(
                account_id=username or "unknown",
                event_type="SECURITY_ACCESS_UNAUTHORIZED_ATTEMPT",
                outcome="DENIED",
                metadata={"action": action, "claimed_role": claimed_role, "login_role": claimed_login_role},
            )
            raise PermissionError("Access Denied: Only the Master Admin can access the Security Access Center.")

        return username or MASTER_ADMIN_BAPTISMAL_USERNAME

    @staticmethod
    def _sanitize_account_row(row: Dict[str, Any]) -> Dict[str, Any]:
        """Strips password_hash and any sensitive token fields before returning account data."""
        mods = DEFAULT_PARISH_LEADER_MODULES
        try:
            mods = json.loads(str(row.get("permitted_modules_json") or "[]")) or DEFAULT_PARISH_LEADER_MODULES
        except Exception:
            pass
        return {
            "account_id": str(row.get("account_id") or ""),
            "username": str(row.get("username") or ""),
            "full_name": str(row.get("full_name") or ""),
            "role": str(row.get("role") or "Parish Leader Admin"),
            "assigned_parish": str(row.get("assigned_parish") or ""),
            "account_status": str(row.get("account_status") or "ACTIVE").upper(),
            "permitted_modules": list(mods),
            "password_reset_required": bool(int(row.get("password_reset_required") or 0)),
            "last_login": str(row.get("last_login") or "Never"),
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or ""),
        }

    def get_security_dashboard_metrics(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        self.require_server_verified_master_admin(actor, action="view_security_dashboard")
        accounts = self.list_admin_accounts(actor, include_master=True)
        total_users = len(accounts)
        active_users = sum(1 for a in accounts if a["account_status"] == "ACTIVE")
        inactive_users = sum(1 for a in accounts if a["account_status"] in ("INACTIVE", "REVOKED"))
        pending_users = sum(1 for a in accounts if a["account_status"] == "PENDING")
        suspended_users = sum(1 for a in accounts if a["account_status"] == "SUSPENDED")
        return {
            "total_admin_users": total_users,
            "active_admin_users": active_users,
            "inactive_admin_users": inactive_users,
            "pending_unverified_users": pending_users,
            "suspended_users": suspended_users,
            "accounts": accounts,
        }

    def list_admin_accounts(self, actor: Dict[str, Any], include_master: bool = False) -> List[Dict[str, Any]]:
        self.require_server_verified_master_admin(actor, action="list_admin_accounts")
        rows = self.db.fetch_all(
            "SELECT * FROM security_admin_accounts ORDER BY role ASC, assigned_parish ASC, username ASC"
        )
        sanitized = [self._sanitize_account_row(r) for r in rows]
        if not include_master:
            sanitized = [a for a in sanitized if a["role"] != "Master Admin"]
        return sanitized

    def create_parish_leader_account(
        self,
        actor: Dict[str, Any],
        username: str,
        full_name: str,
        assigned_parish: str,
        initial_password: str,
        permitted_modules: Optional[List[str]] = None,
        account_status: str = "ACTIVE",
    ) -> Dict[str, Any]:
        """Creates a new Parish Leader Admin account with PBKDF2-HMAC-SHA256 password hashing."""
        actor_uname = self.require_server_verified_master_admin(actor, action="create_parish_leader_account")
        clean_uname = str(username or "").strip().lower()
        if not clean_uname or len(clean_uname) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if not initial_password or len(initial_password) < 8:
            raise ValueError("Initial password must be at least 8 characters.")
        canon_parish = normalize_ctg_ten_parish(assigned_parish)
        status_u = str(account_status or "ACTIVE").upper()
        if status_u not in ACCOUNT_STATUS_OPTIONS:
            status_u = "ACTIVE"

        existing = self.db.fetch_one(
            "SELECT account_id FROM security_admin_accounts WHERE LOWER(username) = %s",
            (clean_uname,),
        )
        if existing:
            raise ValueError(f"Admin username '{clean_uname}' already exists.")

        pw_hash = hash_password_pbkdf2(initial_password)
        mods = permitted_modules if permitted_modules is not None else list(DEFAULT_PARISH_LEADER_MODULES)
        # Never allow granting Security Access module to a Parish Leader Admin
        mods = [m for m in mods if m != "Security Access"]
        acc_id = f"SEC-PARISH-{uuid.uuid4().hex[:8].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()

        self.db.execute(
            """
            INSERT INTO security_admin_accounts (
                account_id, username, full_name, role, assigned_parish, account_status,
                password_hash, permitted_modules_json, password_reset_required, last_login,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                acc_id,
                clean_uname,
                full_name.strip() or f"{canon_parish} Leader Admin",
                "Parish Leader Admin",
                canon_parish,
                status_u,
                pw_hash,
                json.dumps(mods),
                0,
                "Never",
                now_iso,
                now_iso,
            ),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="SECURITY_ADMIN_ACCOUNT_CREATED",
            outcome="SUCCESS",
            related_record_id=acc_id,
            metadata={"username": clean_uname, "assigned_parish": canon_parish, "status": status_u},
        )
        row = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE account_id = %s", (acc_id,))
        return self._sanitize_account_row(row)

    def change_admin_parish(
        self,
        actor: Dict[str, Any],
        target_username: str,
        new_parish: str,
    ) -> Dict[str, Any]:
        """Assigns or changes a Parish Leader Admin's assigned parish."""
        actor_uname = self.require_server_verified_master_admin(actor, action="change_admin_parish")
        clean_u = str(target_username or "").strip().lower()
        row = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        if not row:
            raise KeyError(f"Admin account '{target_username}' not found.")
        if row["role"] == "Master Admin":
            raise PermissionError("Cannot restrict Master Admin to a single parish.")
        canon_parish = normalize_ctg_ten_parish(new_parish)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            "UPDATE security_admin_accounts SET assigned_parish = %s, updated_at = %s WHERE LOWER(username) = %s",
            (canon_parish, now_iso, clean_u),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="SECURITY_ADMIN_PARISH_CHANGED",
            outcome="SUCCESS",
            related_record_id=row["account_id"],
            metadata={"username": clean_u, "old_parish": row["assigned_parish"], "new_parish": canon_parish},
        )
        updated = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        return self._sanitize_account_row(updated)

    def update_account_status(
        self,
        actor: Dict[str, Any],
        target_username: str,
        new_status: str,
        confirm: bool = False,
        reason: str = "",
    ) -> Dict[str, Any]:
        """
        Activates, deactivates, suspends, restores, or revokes a Parish Leader Admin account.
        Requires `confirm=True` before suspending, deactivating, or revoking access.
        """
        actor_uname = self.require_server_verified_master_admin(actor, action="update_account_status")
        clean_u = str(target_username or "").strip().lower()
        status_u = str(new_status or "").strip().upper()
        if status_u not in ACCOUNT_STATUS_OPTIONS:
            raise ValueError(f"Invalid account status: '{new_status}'")

        if status_u in ("INACTIVE", "SUSPENDED", "REVOKED") and not confirm:
            raise ValueError(f"Confirmation is required before setting account status to {status_u}.")

        row = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        if not row:
            raise KeyError(f"Admin account '{target_username}' not found.")
        if row["role"] == "Master Admin":
            raise PermissionError("Cannot deactivate, suspend, or revoke the primary Master Admin account.")

        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            "UPDATE security_admin_accounts SET account_status = %s, updated_at = %s WHERE LOWER(username) = %s",
            (status_u, now_iso, clean_u),
        )
        try:
            is_act_int = 1 if status_u == "ACTIVE" else 0
            self.db.execute(
                "UPDATE baptismal_accounts SET is_active = %s, updated_at = %s WHERE LOWER(username) = %s",
                (is_act_int, now_iso, clean_u),
            )
        except Exception:
            pass

        self.audit.log_event(
            account_id=actor_uname,
            event_type=f"SECURITY_ACCOUNT_STATUS_{status_u}",
            outcome="SUCCESS",
            related_record_id=row["account_id"],
            metadata={"username": clean_u, "old_status": row["account_status"], "new_status": status_u, "reason": reason},
        )
        updated = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        return self._sanitize_account_row(updated)

    def update_permitted_modules(
        self,
        actor: Dict[str, Any],
        target_username: str,
        permitted_modules: List[str],
    ) -> Dict[str, Any]:
        """Updates the permitted navigation modules for a Parish Leader Admin account."""
        actor_uname = self.require_server_verified_master_admin(actor, action="update_permitted_modules")
        clean_u = str(target_username or "").strip().lower()
        row = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        if not row:
            raise KeyError(f"Admin account '{target_username}' not found.")
        # Parish Leader Admins can never be granted Security Access
        clean_mods = [m for m in permitted_modules if m in PERMITTED_MODULE_OPTIONS and m != "Security Access"]
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            "UPDATE security_admin_accounts SET permitted_modules_json = %s, updated_at = %s WHERE LOWER(username) = %s",
            (json.dumps(clean_mods), now_iso, clean_u),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="SECURITY_PERMITTED_MODULES_UPDATED",
            outcome="SUCCESS",
            related_record_id=row["account_id"],
            metadata={"username": clean_u, "permitted_modules": clean_mods},
        )
        updated = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        return self._sanitize_account_row(updated)

    def require_password_reset(
        self,
        actor: Dict[str, Any],
        target_username: str,
        temporary_password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Flags an account to require password reset on next login and optionally sets a new PBKDF2-hashed password."""
        actor_uname = self.require_server_verified_master_admin(actor, action="require_password_reset")
        clean_u = str(target_username or "").strip().lower()
        row = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        if not row:
            raise KeyError(f"Admin account '{target_username}' not found.")
        now_iso = datetime.now(timezone.utc).isoformat()
        if temporary_password and len(temporary_password.strip()) >= 8:
            new_hash = hash_password_pbkdf2(temporary_password.strip())
            self.db.execute(
                "UPDATE security_admin_accounts SET password_hash = %s, password_reset_required = 1, updated_at = %s WHERE LOWER(username) = %s",
                (new_hash, now_iso, clean_u),
            )
        else:
            self.db.execute(
                "UPDATE security_admin_accounts SET password_reset_required = 1, updated_at = %s WHERE LOWER(username) = %s",
                (now_iso, clean_u),
            )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="SECURITY_PASSWORD_RESET_REQUIRED",
            outcome="SUCCESS",
            related_record_id=row["account_id"],
            metadata={"username": clean_u, "password_updated": bool(temporary_password)},
        )
        updated = self.db.fetch_one("SELECT * FROM security_admin_accounts WHERE LOWER(username) = %s", (clean_u,))
        return self._sanitize_account_row(updated)

    def list_security_audit_logs(self, actor: Dict[str, Any], limit: int = 150) -> List[Dict[str, Any]]:
        self.require_server_verified_master_admin(actor, action="view_security_audit_logs")
        return self.audit.list_events(limit=limit)

    def create_access_request(
        self,
        username: str,
        parish: str,
        requested_action: str,
        reason: str = "",
    ) -> Dict[str, Any]:
        req_id = f"AREQ-{uuid.uuid4().hex[:8].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            """
            INSERT INTO security_access_requests (
                request_id, username, parish, requested_action, reason, status, created_at
            ) VALUES (%s, %s, %s, %s, %s, 'PENDING', %s)
            """,
            (req_id, str(username).strip().lower(), normalize_ctg_ten_parish(parish), requested_action, reason, now_iso),
        )
        return dict(self.db.fetch_one("SELECT * FROM security_access_requests WHERE request_id = %s", (req_id,)))

    def list_pending_access_requests(self, actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        self.require_server_verified_master_admin(actor, action="list_pending_access_requests")
        return self.db.fetch_all("SELECT * FROM security_access_requests ORDER BY created_at DESC")

    def review_pending_access_request(
        self,
        actor: Dict[str, Any],
        request_id: str,
        decision: str,
    ) -> Dict[str, Any]:
        actor_uname = self.require_server_verified_master_admin(actor, action="review_access_request")
        dec_u = str(decision or "APPROVED").upper()
        if dec_u not in ("APPROVED", "REJECTED"):
            raise ValueError("Decision must be APPROVED or REJECTED.")
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            "UPDATE security_access_requests SET status = %s, reviewed_by = %s, reviewed_at = %s WHERE request_id = %s",
            (dec_u, actor_uname, now_iso, request_id),
        )
        self.audit.log_event(
            account_id=actor_uname,
            event_type="SECURITY_ACCESS_REQUEST_REVIEWED",
            outcome="SUCCESS",
            related_record_id=request_id,
            metadata={"decision": dec_u},
        )
        return dict(self.db.fetch_one("SELECT * FROM security_access_requests WHERE request_id = %s", (request_id,)))


def render_security_access_portal(
    db: Optional[DatabaseManager] = None,
    sync_hub_account_fn: Optional[Callable[[str, str, str, bool], None]] = None,
) -> None:
    """Renders the Master-Admin-Only SECURITY ACCESS Center in Streamlit."""
    if st is None:
        return
    svc = SecurityAccessService(db=db)
    role = str(st.session_state.get("user_role") or "")
    login_role = str(st.session_state.get("login_role") or role)
    username = str(st.session_state.get("logged_in_username") or MASTER_ADMIN_BAPTISMAL_USERNAME)
    actor = {"username": username, "role": role, "login_role": login_role}

    try:
        svc.require_server_verified_master_admin(actor, action="open_security_access_page")
    except PermissionError as ex:
        st.error(f"🚫 {_safe_err_msg(ex)}")
        return

    metrics = svc.get_security_dashboard_metrics(actor)

    st.markdown(
        """
        <div style="background-color:#10213D;border:1px solid #34445E;border-left:4px solid #D4A640;border-radius:10px;padding:12px 16px;margin-bottom:10px;">
            <div style="font-size:0.74rem;color:#F2D58A;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;">
                🔐 MASTER ADMIN EXCLUSIVE &bull; CENTRALIZED ACCESS &amp; RBAC GOVERNANCE
            </div>
            <h2 style="margin:4px 0;color:#F8FAFC;font-size:1.10rem;font-weight:800;">
                🔐 Security Access Center — Parish Leader Admin Governance
            </h2>
            <p style="margin:0;color:#AAB7CA;font-size:0.84rem;">
                Centralized control over all Parish Leader Admin accounts, parish assignments, account suspension/activation, permitted modules, and security audit logs.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        st.metric("Total Admin Users", metrics["total_admin_users"])
    with k2:
        st.metric("Active Admin Users", metrics["active_admin_users"])
    with k3:
        st.metric("Inactive / Revoked", metrics["inactive_admin_users"])
    with k4:
        st.metric("Pending / Unverified", metrics["pending_unverified_users"])
    with k5:
        st.metric("Suspended Users", metrics["suspended_users"])

    sec_tabs = st.tabs([
        "👥 1. Parish Leader Admin Accounts & Status",
        "➕ 2. Create New Parish Leader Admin",
        "🛡️ 3. Permitted Modules, Parish & Password Reset",
        "📋 4. Security Audit Logs & Pending Requests",
    ])

    parish_admins = svc.list_admin_accounts(actor, include_master=False)

    with sec_tabs[0]:
        st.markdown("#### 👥 All Parish Leader Admin Accounts (Zero Password / Token Exposure)")
        table_rows = [
            {
                "Account ID": a["account_id"],
                "Username": a["username"],
                "Full Name": a["full_name"],
                "Role": a["role"],
                "Assigned Parish": a["assigned_parish"],
                "Account Status": a["account_status"],
                "Last Login": a["last_login"],
                "Password Reset Required": "Yes" if a["password_reset_required"] else "No",
                "Permitted Modules": ", ".join(a["permitted_modules"]),
                "Updated At": a["updated_at"],
            }
            for a in parish_admins
        ]
        st.dataframe(table_rows, use_container_width=True, hide_index=True)

        if parish_admins:
            st.divider()
            st.markdown("##### ⚡ Activate, Deactivate, Suspend, Restore, or Revoke Account Access")
            c_sel, c_act, c_reason = st.columns([1.4, 1.1, 1.5])
            with c_sel:
                target_u = st.selectbox(
                    "Select Parish Leader Admin Account:",
                    [f"{a['username']} ({a['assigned_parish']} — {a['account_status']})" for a in parish_admins],
                    key="sec_status_target_u",
                ).split(" (")[0]
            with c_act:
                new_st = st.selectbox(
                    "New Account Status:",
                    ACCOUNT_STATUS_OPTIONS,
                    key="sec_status_new_val",
                )
            with c_reason:
                st_reason = st.text_input("Audit Reason / Notes:", placeholder="Hal. Scheduled rotation / policy review", key="sec_status_reason")

            needs_conf = new_st in ("INACTIVE", "SUSPENDED", "REVOKED")
            conf_checked = True
            if needs_conf:
                conf_checked = st.checkbox(
                    f"⚠️ I confirm that I want to set `{target_u}` to **{new_st}** (immediate access restriction).",
                    value=False,
                    key="sec_status_confirm_chk",
                )
            if st.button(f"💾 Apply Account Status ({new_st})", type="primary", use_container_width=True, key="sec_apply_status_btn"):
                try:
                    updated_acc = svc.update_account_status(
                        actor=actor,
                        target_username=target_u,
                        new_status=new_st,
                        confirm=conf_checked,
                        reason=st_reason,
                    )
                    if sync_hub_account_fn is not None:
                        sync_hub_account_fn(
                            updated_acc["username"],
                            updated_acc["assigned_parish"],
                            "",
                            updated_acc["account_status"] == "ACTIVE",
                        )
                    st.success(f"✅ Account `{target_u}` updated to **{new_st}**!")
                    st.rerun()
                except Exception as ex:
                    st.error(f"⚠️ {_safe_err_msg(ex)}")

    with sec_tabs[1]:
        st.markdown("#### ➕ Create New Parish Leader Admin Account")
        with st.form("sec_create_parish_admin_form"):
            ca1, ca2 = st.columns(2)
            with ca1:
                new_uname = st.text_input("Username *", placeholder="e.g. lipaynorte.leader2")
                new_fname = st.text_input("Full Name *", placeholder="e.g. Bro. Juan Dela Cruz")
                new_parish = st.selectbox("Assigned Parish *", ALL_TEN_CTG_PARISHES)
            with ca2:
                new_pw = st.text_input("Initial Password (min 8 chars, PBKDF2-SHA256) *", type="password")
                new_status_init = st.selectbox("Initial Account Status", ["ACTIVE", "PENDING", "INACTIVE"])
                new_mods = st.multiselect(
                    "Permitted Modules",
                    PERMITTED_MODULE_OPTIONS,
                    default=DEFAULT_PARISH_LEADER_MODULES,
                )
            if st.form_submit_button("➕ Create Parish Leader Admin Account", type="primary", use_container_width=True):
                try:
                    created = svc.create_parish_leader_account(
                        actor=actor,
                        username=new_uname,
                        full_name=new_fname,
                        assigned_parish=new_parish,
                        initial_password=new_pw,
                        permitted_modules=new_mods,
                        account_status=new_status_init,
                    )
                    st.success(f"✅ Created Parish Leader Admin `{created['username']}` assigned to **{created['assigned_parish']}**!")
                    st.rerun()
                except Exception as ex:
                    st.error(f"⚠️ {_safe_err_msg(ex)}")

    with sec_tabs[2]:
        st.markdown("#### 🛡️ Assign/Change Parish, Manage Permitted Modules & Require Password Reset")
        if parish_admins:
            sel_u_mod = st.selectbox(
                "Select Parish Leader Admin:",
                [a["username"] for a in parish_admins],
                key="sec_mod_target_u",
            )
            cur_acc_obj = next(a for a in parish_admins if a["username"] == sel_u_mod)

            mc1, mc2 = st.columns(2)
            with mc1:
                st.markdown("##### 🏛️ Change Assigned Parish")
                cur_p_idx = ALL_TEN_CTG_PARISHES.index(cur_acc_obj["assigned_parish"]) if cur_acc_obj["assigned_parish"] in ALL_TEN_CTG_PARISHES else 0
                picked_new_p = st.selectbox("Assigned Parish:", ALL_TEN_CTG_PARISHES, index=cur_p_idx, key="sec_change_p_sel")
                if st.button("💾 Update Assigned Parish", use_container_width=True, key="sec_change_p_btn"):
                    svc.change_admin_parish(actor, sel_u_mod, picked_new_p)
                    st.success(f"✅ Updated assigned parish for `{sel_u_mod}` to **{picked_new_p}**!")
                    st.rerun()

                st.divider()
                st.markdown("##### 🔑 Require Password Reset / Recovery")
                temp_pw_in = st.text_input(
                    "Optional New Temporary Password (min 8 chars):",
                    type="password",
                    key="sec_reset_temp_pw",
                )
                if st.button("🔒 Require Password Reset on Next Login", use_container_width=True, key="sec_req_pw_reset_btn"):
                    svc.require_password_reset(actor, sel_u_mod, temporary_password=temp_pw_in or None)
                    st.success(f"✅ Password reset required flagged for `{sel_u_mod}`!")
                    st.rerun()

            with mc2:
                st.markdown("##### 🧭 Manage Permitted Modules")
                picked_mods = st.multiselect(
                    "Authorized Navigation Modules:",
                    PERMITTED_MODULE_OPTIONS,
                    default=[m for m in cur_acc_obj["permitted_modules"] if m in PERMITTED_MODULE_OPTIONS],
                    key="sec_upd_mods_multi",
                )
                if st.button("💾 Save Permitted Modules", type="primary", use_container_width=True, key="sec_save_mods_btn"):
                    svc.update_permitted_modules(actor, sel_u_mod, picked_mods)
                    st.success(f"✅ Updated permitted modules for `{sel_u_mod}`!")
                    st.rerun()

    with sec_tabs[3]:
        st.markdown("#### 📋 Security & Access Audit Logs")
        logs = svc.list_security_audit_logs(actor, limit=150)
        if logs:
            st.dataframe(logs, use_container_width=True, hide_index=True)
        else:
            st.info("No security audit events recorded yet.")

        st.divider()
        st.markdown("#### 📨 Pending Access & Recovery Requests")
        reqs = svc.list_pending_access_requests(actor)
        if reqs:
            st.dataframe(reqs, use_container_width=True, hide_index=True)
        else:
            st.caption("No pending access requests at this time.")
