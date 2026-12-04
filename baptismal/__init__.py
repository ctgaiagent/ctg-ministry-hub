# pyright: reportUnusedVariable=false, reportUnusedImport=false, reportUnusedFunction=false, reportUnusedClass=false, reportUnreachable=false, reportGeneralTypeIssues=false, reportOptionalMemberAccess=false, reportOptionalSubscript=false, reportOptionalCall=false, reportOptionalIterable=false, reportOptionalContextManager=false, reportOptionalOperand=false, reportArgumentType=false, reportAssignmentType=false, reportReturnType=false, reportIndexIssue=false, reportOperatorIssue=false, reportCallIssue=false, reportAttributeAccessIssue=false, reportMissingImports=false, reportMissingModuleSource=false
import logging as _st_logging
for _st_lg in (
    "streamlit",
    "streamlit.runtime",
    "streamlit.runtime.scriptrunner_utils",
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state",
    "streamlit.runtime.state.session_state_proxy",
):
    _st_logging.getLogger(_st_lg).setLevel(_st_logging.ERROR)

"""
CTG Baptismal Records & Certification System (`baptismal` package)
==================================================================
Modular, server-authorized, PostgreSQL-backed baptismal records,
BOOK 1-9 visual archive, Google Drive private storage, Excel yearly
worksheet sync, temporary record-specific access, and PDF certificate
generation system for the Church of the Temple of God (CTG).
"""

__version__ = "1.0.0"
