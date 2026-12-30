"""Shared workspace-path and authenticated runner-receipt interpretation.

These validators neither authorize operations nor open files or allocate a
computer. Callers must retain their existing trusted scope and dispatch rules.
"""
from __future__ import annotations

import json
from pathlib import PurePosixPath


_WORKSPACE_BASE = PurePosixPath("/workspace/work")
_PROCESS_CODES = {
    "deadline": "computer_deadline", "file_size_limit": "computer_file_size_limit",
    "output_limit": "computer_output_limit", "launch_failed": "computer_launch_failed",
    "cpu_limit": "computer_cpu_limit", "process_killed": "computer_process_killed",
    "process_signal": "computer_process_signal", "nonzero_exit": "computer_nonzero_exit",
}
_PROCESS_HINTS = frozenset({
    "browser_binary_missing", "headless_display", "python_module_missing",
    "native_library_error", "workspace_capacity", "offline_network",
    "browser_launch_failed", "permission_or_policy", "memory_allocation",
    "syntax_error", "python_import_error", "path_missing", "command_missing",
    "command_not_executable",
})
_RECEIPT_ERRORS = {
    "FileNotFoundError": "filesystem_not_found",
    "NotADirectoryError": "filesystem_not_found",
    "IsADirectoryError": "invalid_arguments",
    "PermissionError": "permission_denied",
    "ValueError": "invalid_arguments",
    "TimeoutError": "computer_deadline",
    "MemoryError": "resource_exhausted",
    "HelperDeadline": "computer_helper_deadline",
    "HelperCancelled": "computer_shell_cancelled",
    "HelperReceiptUnavailable": "computer_helper_receipt_unavailable",
    "WorkspaceSnapshotRejected": "computer_snapshot_rejected",
    "IsolationError": "policy_denied",
}


def computer_receipt_error_code(receipt, *, operation):
    """Classify authenticated runner envelope fields, not arbitrary output text."""
    if not isinstance(receipt, dict):
        return "missing_receipt"
    if receipt.get("ok") is not True:
        kind = receipt.get("error_type")
        if kind=="HelperCancelled" and (receipt.get("cancelled") is not True or receipt.get("cleanup_confirmed") is not True):
            return "computer_operation_unconfirmed"
        return _RECEIPT_ERRORS.get(kind, "computer_operation_unconfirmed") if isinstance(kind,str) else "computer_operation_unconfirmed"
    if operation in {"python.exec", "terminal.exec"}:
        reason = receipt.get("failure_reason")
        if receipt.get("timed_out") is True:
            return "computer_deadline"
        if reason in {"output_limit", "launch_failed"} and receipt.get("exit_code") is None:
            return _PROCESS_CODES[reason]
        if type(receipt.get("exit_code", 0)) is not int:
            return "missing_receipt"
        if receipt.get("exit_code",0) != 0:
            if reason == "nonzero_exit" and isinstance(receipt.get("failure_category"), str) and receipt["failure_category"] in _PROCESS_HINTS:
                return "computer_" + receipt["failure_category"]
            return _PROCESS_CODES.get(reason, "computer_nonzero_exit") if isinstance(reason,str) else "computer_nonzero_exit"
    return None


class ComputerReceiptFailure(Exception):
    """An export/import operation returned failure, not verified artifact bytes."""
    def __init__(self, code):
        self.code = code
        super().__init__("Computer transfer failed: " + code)


def workspace_path(value: str) -> str:
    """Native runner paths are relative (or the exact physical workspace alias).

    /workspace is a distinct virtual file-tool mount. Its root is accepted by
    command_cwd for compatibility; nested virtual paths are not assumed to be
    physical files. No alternative path search or retry is performed.
    """
    from langchain_core.tools import ToolException
    if not isinstance(value, str) or not value or len(value) > 1024 or "\x00" in value or "\\" in value or value != value.strip():
        raise ToolException(json.dumps({"error_code":"invalid_arguments","message":"Invalid workspace path"}))
    path = PurePosixPath(value)
    if ".." in path.parts:
        raise ToolException(json.dumps({"error_code":"filesystem_namespace_mismatch","message":"Workspace-relative paths only"}))
    if path.is_absolute():
        if not path.is_relative_to(_WORKSPACE_BASE):
            raise ToolException(json.dumps({"error_code":"filesystem_namespace_mismatch","message":"Use a workspace-relative path or /workspace/work/<path>"}))
        path = path.relative_to(_WORKSPACE_BASE)
    return str(path)
