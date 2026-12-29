"""Task-scoped native computer tools using the migrated isolated runner.

This module is deliberately not exposed on public chat until the trusted
capability policy and sandbox spend reservation are wired at the call site.
No host shell, provider tokens, raw runtime IDs or network access are exposed.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime
import json
from pathlib import PurePosixPath
from time import monotonic
from typing import Any
import logging
import random
from uuid import UUID, uuid4

log = logging.getLogger(__name__)

from .computer import AllocationCleanupConfirmed, AllocationCleanupUnconfirmed, ComputerScope, ScopedComputerTransport, SCOPED_TOOLS, COMPUTER_READINESS_MAX_SECONDS


# Wait only for explicitly rejected reservations, never for a provider
# operation whose outcome is unknown. Leave time for bootstrap and execution.
_ADMISSION_WAIT_SECONDS = 30
_ADMISSION_EXECUTION_HEADROOM_SECONDS = 30
# Retain an explicit minimum for authorization, allocation and command dispatch.
_READINESS_EXECUTION_HEADROOM_SECONDS = 15
_ADMISSION_RETRY_INITIAL_SECONDS = 0.5
_ADMISSION_RETRY_MAX_SECONDS = 3.0
_CONCURRENCY_DENIALS = frozenset({"owner_concurrency_exhausted", "global_concurrency_exhausted"})
_EXPOSURE_DENIALS = frozenset({"owner_spend_reservation_exhausted", "global_spend_reservation_exhausted"})


def readiness_progress_reporter(emit):
    """One concise warm-up/ready status per request, not per child operation."""
    announced = set()
    def announce(state):
        if state not in ("checking", "ready") or state in announced:
            return
        announced.add(state)
        emit({"type": "phase", "message":
              "Starting Computer…" if state == "checking" else "Computer ready"})
    return announce


class ComputerAdmissionDenied(PermissionError):
    def __init__(self, code):
        self.code = code
        super().__init__('Sandbox allocation quota exhausted: '+code)


@dataclass(frozen=True)
class ComputerRunGrant:
    """An already-authorized, already-budgeted run from trusted service code."""
    scope: ComputerScope
    max_calls: int = 12
    deadline_seconds: int = 180

    def __post_init__(self):
        if (not isinstance(self.scope, ComputerScope)
                or type(self.max_calls) is not int or not 1 <= self.max_calls <= 256
                or type(self.deadline_seconds) is not int or not 60 <= self.deadline_seconds <= 600):
            raise ValueError("Invalid computer run grant")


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


def _path(value: str) -> str:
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


def _computer_failure_log(operation, args, code, receipt=None):
    """Join API logs to an existing request/tool ID without retaining payloads.

    Relative path names themselves may be sensitive. Retain only the path
    shape and depth, not the path, stdout, commands, or provider error text.
    """
    from .inference_telemetry import current_operation_id, origin_context
    correlation = origin_context.get()
    request_id = None
    try:
        if isinstance(correlation, tuple) and len(correlation) == 3:
            request_id = str(UUID(str(correlation[1])))
    except (ValueError, TypeError, AttributeError):
        pass
    path = args.get("path", args.get("cwd")) if isinstance(args,dict) else None
    parsed = PurePosixPath(path) if isinstance(path,str) and len(path)<=1024 else None
    path_class = ("not_applicable" if parsed is None else
        "outside_relative_contract" if parsed.is_absolute() or ".." in parsed.parts else
        "workspace_root" if str(parsed)=="." else "workspace_relative")
    path_depth = min(len(parsed.parts), 64) if path_class=="workspace_relative" else None
    def bounded_int(key, lo, hi):
        v = receipt.get(key) if isinstance(receipt,dict) else None
        return v if type(v) is int and lo<=v<=hi else None
    log.warning("DZ_COMPUTER_DIAGNOSTIC %s", json.dumps({
        "request_id": request_id, "operation_id": current_operation_id(),
        "operation": operation if operation in SCOPED_TOOLS else "unknown",
        "error_code": code, "path_class": path_class, "path_depth": path_depth,
        "exit_code": bounded_int("exit_code",-255,255),
        "process_returncode": bounded_int("process_returncode",-255,255),
        "termination_signal": bounded_int("termination_signal",1,64),
        "shell_signal_hint": bounded_int("shell_signal_hint",1,64),
    }, separators=(",",":")))


class ComputerRun:
    """Lazy allocation, serialized native operations and explicit cleanup.

    An ambiguous allocation or operation is never automatically replayed.
    A failed allocation can leave an orphan until provider TTL; no cleanup
    claim is made without a signed destroy receipt.
    """
    def __init__(self, transport: ScopedComputerTransport, grant: ComputerRunGrant, *, admission=None, authorize=None, pre_reserved=False, warm_pool=None, operation_admission_factory=None, direct_process=False, parallel_personal_shells=1):
        if warm_pool is not None and (admission is None or not callable(authorize) or pre_reserved):
            raise ValueError("Warm reuse requires fresh trusted Personal admission and authority")
        if operation_admission_factory is not None and (not callable(operation_admission_factory) or not callable(authorize) or pre_reserved or warm_pool is not None or getattr(transport, 'personal_files', False) is not True):
            raise ValueError("Trusted persistent computer operation admission required")
        if direct_process and (getattr(transport,'personal_files',False) is not True or not callable(authorize) or admission is None or warm_pool is not None or pre_reserved):
            raise ValueError("Trusted direct process execution required")
        if (type(parallel_personal_shells) is not int or not 1 <= parallel_personal_shells <= 5
                or parallel_personal_shells > 1 and operation_admission_factory is None):
            raise ValueError("Parallel shells require independent Personal admission")
        self._parallel_personal_shells = parallel_personal_shells
        self._active_shells = {}
        self._active_shell_children = {}
        self._shell_cancel_tasks = {}
        self._direct_process=direct_process
        self._operation_admission_factory = operation_admission_factory
        self._operation_cleanup_confirmed = True
        self._warm_pool = warm_pool
        self._warm_expires_at = None
        self._warm_healthy = True
        self.session_reused = False
        self.session_retained = False
        self._transport = transport
        self._admission = admission
        self._authorize = authorize
        self._grant = grant
        self._deadline = monotonic() + grant.deadline_seconds
        self._remaining = grant.max_calls
        self._lock = asyncio.Lock()
        self._sandbox_id: str | None = None
        if pre_reserved and admission is None:
            raise ValueError("Pre-reserved run requires trusted admission")
        self._reservation_attempted = bool(pre_reserved)
        self._pre_reserved = bool(pre_reserved)
        self._allocation_attempted = False
        self._allocation_cleanup_confirmed = False
        self._blocked = False
        self._closed = False
        self.cleanup_confirmed: bool | None = None
        self.failure_code: str | None = None
        self.bootstrap_exit_code: int | None = None
        self.telemetry = None
        self.readiness_progress = None
        self.readiness_timed_out = False
        self._report_grant_consumption=True

    @property
    def scope(self) -> ComputerScope:
        return self._grant.scope

    @property
    def persistent_files_enabled(self):
        return getattr(self._transport, 'personal_files', False) is True

    @property
    def command_deadline_limit(self):
        # Only a pre-reserved long workflow grant can expose multi-minute commands.
        if self._pre_reserved and self._grant.deadline_seconds == 600:
            return getattr(self._transport, 'durable_command_deadline_limit', 60)
        return getattr(self._transport, 'command_deadline_limit', 60)

    @property
    def warm_reuse_enabled(self):
        return self._warm_pool is not None

    def disable_warm_reuse(self):
        # Trusted first-party binding, before any invocation.
        if self._allocation_attempted:
            raise RuntimeError("Cannot change warm policy after dispatch")
        self._warm_pool = None

    def _notify_readiness(self,state):
        if self.readiness_progress is not None:
            try:
                self.readiness_progress(state)
            except Exception:
                # Streaming observers are optional and cannot change authority.
                pass

    async def _observe(self, stage, operation, *, classify=None, receipt_code=None, failure_log=None):
        start=monotonic()
        outcome="unknown"
        error_code=None
        result=None
        try:
            result=await operation
            outcome=classify(result) if classify is not None else "returned"
            if receipt_code is not None:
                error_code = receipt_code(result)
                if error_code:
                    outcome = "cancelled" if error_code=="computer_shell_cancelled" else "failed"
                    if failure_log is not None:
                        failure_log(error_code, result)
            return result
        except asyncio.CancelledError:
            outcome="cancelled"
            error_code="cancelled"
            raise
        except ComputerAdmissionDenied as error:
            outcome="denied"
            error_code=error.code
            raise
        except Exception as error:
            outcome="failed"
            from .run_telemetry import safe_exception_code
            error_code=safe_exception_code(error)
            if failure_log is not None:
                failure_log(error_code, None)
            raise
        finally:
            if self.telemetry is not None:
                resource=getattr(self._admission,"run_id",None)
                # Only signed child receipts carry numeric execution evidence.
                # The parent aggregate boundary must not duplicate the child.
                receipt = ({"computer_receipt":result} if isinstance(result,dict)
                           and hasattr(self.telemetry,"record_computer_receipt")
                           and (stage=="computer_cancel" or stage=="computer_execute" and self._operation_admission_factory is None) else {})
                self.telemetry.record_boundary(stage,outcome,duration_ms=(monotonic()-start)*1000,resource_id=getattr(resource,"hex",None),**({"error_code":error_code} if error_code else {}),**receipt)

    async def _claim_warm(self):
        if self._warm_pool is None:
            return
        lease = await asyncio.wait_for(self._warm_pool.claim(), timeout=self._time_left())
        if lease is None:
            return
        # Adopt the original signed scope and budget reservation, never a
        # client/model-supplied ID. An ambiguous claim must not allocate again.
        self._admission = lease.admission
        self._grant = replace(self._grant, scope=lease.admission.scope)
        self._sandbox_id = lease.sandbox_id
        self._allocation_attempted = True
        self._reservation_attempted = True
        self._warm_expires_at = lease.expires_at
        self._deadline = min(self._deadline, monotonic() + lease.seconds_left - 2)
        status = await asyncio.wait_for(
            self._transport.status(self._sandbox_id, scope=self.scope),
            timeout=self._time_left())
        if (status.get("id") != self._sandbox_id or status.get("state") != "active"
                or status.get("expired") is not False
                or status.get("private_network") is not False
                or status.get("network_policy") != "off"
                or datetime.fromisoformat(status["expires_at"]) != self._warm_expires_at):
            raise RuntimeError("Warm sandbox scope or lifetime unconfirmed")
        self.session_reused = True
        log.info("DZ_COMPUTER_WARM_REUSED")

    def _time_left(self):
        remaining = self._deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Computer run deadline reached")
        return remaining

    async def _reserve_with_backpressure(self):
        """Retry only definitive pre-dispatch capacity denials within the grant.

        Each reserve attempt uses the existing atomic PostgreSQL admission
        transaction. No VM is created until one attempt succeeds. Daily
        cumulative spend denials are not waitable; outstanding exposure can
        become available when another allocation is verifiably destroyed.
        This bounded in-request wait is not a durable Hatchet queue.
        """
        self._reservation_attempted = True
        # Long foreground grants should wait for real capacity rather than
        # fail at an unrelated 30-second pilot ceiling. Preserve the execution
        # deadline and headroom; this is bounded waiting, not durable queuing.
        wait_budget = (self._grant.deadline_seconds - 60
                       if self._grant.deadline_seconds == 600 else _ADMISSION_WAIT_SECONDS)
        wait_until = monotonic() + max(0, min(
            wait_budget,
            self._time_left() - _ADMISSION_EXECUTION_HEADROOM_SECONDS,
        ))
        delay = _ADMISSION_RETRY_INITIAL_SECONDS
        reconciled = False
        waiting = False
        outstanding_only = getattr(getattr(self._admission, "policy", None), "outstanding_only", False)
        while True:
            try:
                await asyncio.wait_for(self._admission.reserve(), timeout=self._time_left())
                if waiting:
                    log.info("DZ_COMPUTER_CAPACITY_ACQUIRED")
                return
            except ComputerAdmissionDenied as denied:
                if denied.code == "duplicate_allocation":
                    self._reservation_attempted = False
                    raise
                if denied.code not in _CONCURRENCY_DENIALS | _EXPOSURE_DENIALS:
                    raise
                reconcile = getattr(self._admission, "reconcile_known_stale", None)
                if denied.code in {"global_concurrency_exhausted", "global_spend_reservation_exhausted"}:
                    reconcile = getattr(self._admission, "reconcile_global_stale", reconcile)
                if not reconciled and reconcile is not None:
                    reconciled = True
                    try:
                        await asyncio.wait_for(
                            reconcile(self._transport),
                            timeout=min(3, self._time_left()),
                        )
                    except TimeoutError:
                        log.warning("DZ_COMPUTER_RECONCILIATION_DEFERRED")
                    else:
                        continue
                transient = denied.code in _CONCURRENCY_DENIALS or (
                    outstanding_only and denied.code in _EXPOSURE_DENIALS
                )
                remaining = min(wait_until - monotonic(), self._time_left())
                if not transient or remaining <= 0:
                    raise
                if not waiting:
                    log.info("DZ_COMPUTER_CAPACITY_WAIT reason=%s", denied.code)
                    waiting = True
                await asyncio.sleep(min(remaining, random.uniform(delay / 2, delay)))
                if monotonic() >= wait_until:
                    raise
                if self._authorize is not None:
                    await asyncio.wait_for(self._authorize(), timeout=self._time_left())
                delay = min(delay * 2, _ADMISSION_RETRY_MAX_SECONDS)

    async def execute(self, tool_id: str, args: dict) -> dict:
        return await self._observe("computer_execute",self._execute(tool_id,args),
            classify=lambda r: "returned" if isinstance(r,dict) and r.get("ok") is True
            and r.get("timed_out") is not True and r.get("exit_code",0)==0 else "failed",
            receipt_code=lambda r: computer_receipt_error_code(r,operation=tool_id),
            failure_log=(lambda code,r: _computer_failure_log(tool_id,args,code,r))
                         if self._operation_admission_factory is None else None)

    async def _execute_personal_operation(self, tool_id, args):
        # A request is not a computer. Reserve resources for each operation,
        # access its existing owner filesystem, then release the physical slot.
        # No worker slot is held while the model reasons between calls.
        operation_id=uuid4()
        scope=ComputerScope('personal',self.scope.principal_id,str(operation_id))
        admission=self._operation_admission_factory(scope,operation_id)
        if hasattr(admission,"bind_foreground_operation"):
            admission.bind_foreground_operation(tool_id,args)
        async def authorize_operation():
            if self._blocked:
                raise RuntimeError("Personal Computer run stopped after an uncertain operation")
            await self._authorize()
        child=ComputerRun(self._transport,ComputerRunGrant(scope,max_calls=1,
            deadline_seconds=max(60,min(600,int(self._time_left())))),
            admission=admission,authorize=authorize_operation,direct_process=True)
        child._deadline=min(child._deadline,self._deadline)
        child.telemetry=self.telemetry
        child.readiness_progress=self.readiness_progress
        # The parent already consumed this logical operation's grant.
        child._report_grant_consumption=False
        shell_id=args.get("shell_id")
        if shell_id in self._active_shells:
            self._active_shell_children[shell_id]=child
        try:
            output=await asyncio.wait_for(child.execute(tool_id,args),timeout=self._time_left())
            if hasattr(admission,"record_foreground_return"):
                await admission.record_foreground_return(output)
            return output
        except BaseException:
            self.failure_code=child.failure_code or 'computer_operation_unconfirmed'
            self.readiness_timed_out=child.readiness_timed_out
            self._blocked=True
            raise
        finally:
            confirmed=await child.close()
            if shell_id is not None and self._active_shell_children.get(shell_id) is child:
                self._active_shell_children.pop(shell_id,None)
            self._operation_cleanup_confirmed &= confirmed
            if not confirmed:
                self.failure_code=self.failure_code or 'computer_cleanup_unconfirmed'
                self._blocked=True

    def _consume_operation(self, tool_id, args):
        if self._closed or self._blocked or self._remaining <= 0:
            if self.failure_code:
                raise RuntimeError("Computer run stopped: "+self.failure_code)
            raise RuntimeError("Computer run stopped or budget exhausted")
        remaining = self._time_left()
        if tool_id in ('terminal.exec','python.exec'):
            requested = args.get('timeout_seconds',30)
            if type(requested) is not int or not 1 <= requested <= self.command_deadline_limit:
                raise ValueError('Computer command exceeds trusted grant')
            if requested > 120 and remaining < requested + 35:
                raise ValueError('Insufficient remaining workflow time for command and cleanup')
        self._remaining -= 1
        if self._report_grant_consumption and self.telemetry is not None and hasattr(self.telemetry,"record_scoped_consumption"):
            self.telemetry.record_scoped_consumption("computer","computer_calls",self._grant.max_calls-self._remaining)

    @property
    def parallel_personal_shells(self):
        return self._parallel_personal_shells > 1

    async def _execute(self, tool_id: str, args: dict) -> dict:
        shell_id = args.get("shell_id")
        if self._parallel_personal_shells > 1 and tool_id == "terminal.exec" and shell_id is not None:
            # The owner is derived from the authenticated grant. Shell labels
            # are UUIDs, never an authority or an allocation ID. Each command
            # gets a fresh signed, independently admitted execution lease.
            if not isinstance(shell_id, str) or str(UUID(shell_id)) != shell_id:
                raise ValueError("Invalid shell identifier")
            async with self._lock:
                if shell_id in self._active_shells or len(self._active_shells) >= self._parallel_personal_shells:
                    raise RuntimeError("Shell busy or concurrent shell capacity reached")
                self._consume_operation(tool_id, args)
                finished = asyncio.get_running_loop().create_future()
                self._active_shells[shell_id] = finished
            try:
                return await self._execute_personal_operation(tool_id, args)
            finally:
                self._active_shells.pop(shell_id, None)
                self._active_shell_children.pop(shell_id,None)
                self._shell_cancel_tasks.pop(shell_id,None)
                if not finished.done():
                    finished.set_result(None)
        async with self._lock:
            # No native file helper may race a concurrent shell in this run.
            # Other user invocations share the authorized owner disk; do not
            # pretend this is a cross-run filesystem transaction.
            if self._active_shells:
                raise RuntimeError("Wait for concurrent shells before using another Computer operation")
            self._consume_operation(tool_id, args)
            if self._operation_admission_factory is not None:
                return await self._execute_personal_operation(tool_id,args)
            try:
                if self._authorize is not None:
                    await asyncio.wait_for(self._authorize(),timeout=self._time_left())
                if self._sandbox_id is None:
                    if self._warm_pool is not None:
                        await self._observe("computer_warm_claim",self._claim_warm(),
                            classify=lambda _: "returned" if self.session_reused else "unknown")
                if self._sandbox_id is None:
                    if self._admission is not None and not self._pre_reserved:
                        await self._observe("computer_admission",self._reserve_with_backpressure())
                    # A sleeping namespace may need time to listen. Probe before
                    # the dispatch fence; expired/revoked grants never dispatch.
                    readiness = getattr(self._transport, "wait_until_ready", None)
                    if callable(readiness) and getattr(self._transport, "backend", "").startswith("namespace:"):
                        # Never extend the existing grant or spend reservation.
                        # The only longer wait is an unsigned, read-only health
                        # probe, before fresh authorization/dispatch fencing.
                        wait=min(COMPUTER_READINESS_MAX_SECONDS,
                                 self._time_left()-_READINESS_EXECUTION_HEADROOM_SECONDS)
                        self._notify_readiness("checking")
                        async def probe():
                            if wait<=0:
                                raise TimeoutError("Insufficient remaining Computer readiness time")
                            await asyncio.wait_for(readiness(timeout=wait),timeout=wait)
                        try:
                            await self._observe("computer_readiness", probe())
                        except TimeoutError:
                            self.readiness_timed_out=True
                            raise
                        self._notify_readiness("ready")
                    # Waiting for capacity must not carry stale authorization
                    # into a paid provider allocation.
                    if self._authorize is not None:
                        await asyncio.wait_for(self._authorize(), timeout=self._time_left())
                    if self._admission is not None and hasattr(self._admission,"mark_dispatched"):
                        await asyncio.wait_for(self._admission.mark_dispatched(),timeout=self._time_left())
                    remaining = self._time_left()
                    self._allocation_attempted = True
                    if self._direct_process:
                        from .computer import namespace_allocation_id
                        self._sandbox_id=namespace_allocation_id(self.scope,self._transport.backend)
                        output=await asyncio.wait_for(self._transport.run_personal_process(
                            scope=self.scope,tool_id=tool_id,args=args),timeout=remaining)
                        # Only the signed completed-and-destroyed receipt permits
                        # releasing the hold without a second runner round trip.
                        self._allocation_cleanup_confirmed=True
                        self._sandbox_id=None
                        return output
                    allocated = await self._observe("computer_allocate",asyncio.wait_for(
                        self._transport.create(scope=self._grant.scope, profile="coding",
                            ttl_seconds=max(60, min(1800, self._grant.deadline_seconds + 120)),
                            **({"long_commands": True} if self.command_deadline_limit == 480 else {})),
                        timeout=remaining))
                    self._sandbox_id = allocated["id"]
                    if self._warm_pool is not None:
                        try:
                            expiry = datetime.fromisoformat(allocated["expires_at"])
                            if expiry.tzinfo is not None:
                                self._warm_expires_at = expiry
                        except (KeyError, TypeError, ValueError):
                            pass  # No signed lifetime: use ordinary destruction.
                    if self._admission is not None:
                        await asyncio.wait_for(self._admission.allocated(self._sandbox_id),timeout=self._time_left())
                if self._authorize is not None:
                    await asyncio.wait_for(self._authorize(),timeout=self._time_left())
                output = await asyncio.wait_for(self._transport.execute_authorized(
                    sandbox_id=self._sandbox_id, scope=self._grant.scope,
                    tool_id=tool_id, args=args), timeout=self._time_left())
                if (not isinstance(output, dict) or output.get('ok') is not True
                        or output.get('timed_out') is True
                        or ('exit_code' in output and output['exit_code'] != 0)):
                    self._warm_healthy = False
                return output
            except ComputerAdmissionDenied as denied:
                if denied.code == "duplicate_allocation":
                    self._reservation_attempted = False
                self.failure_code = denied.code
                self._blocked = True
                raise
            except AllocationCleanupUnconfirmed as error:
                self._sandbox_id=error.sandbox_id
                self.bootstrap_exit_code=error.exit_code if type(error.exit_code) is int else None
                self.failure_code='bootstrap_cleanup_unconfirmed'
                self._blocked=True
                raise
            except AllocationCleanupConfirmed as error:
                self.bootstrap_exit_code=getattr(error,"exit_code",None) if type(getattr(error,"exit_code",None)) is int else None
                self.failure_code = 'bootstrap_failed_cleanup_confirmed'
                self._allocation_cleanup_confirmed = True
                self._blocked = True
                raise
            except BaseException as error:
                self.failure_code = ('computer_operation_unconfirmed' if self._allocation_attempted else 'computer_preallocation_failed')
                status=getattr(getattr(error,"response",None),"status_code",None)
                log.warning('DZ_COMPUTER_FAILURE code=%s exception_type=%s operation=%s http_status=%s',
                            self.failure_code,type(error).__name__,tool_id if tool_id in (
                                "terminal.exec","python.exec","files.list","files.read","files.write","files.mkdir",
                                "files.search","git.status","git.diff","artifact.import","artifact.export","environment.info"
                            ) else "unknown",status if type(status) is int and 100<=status<=599 else "unknown")
                # Cancellation, network failures and unknown provider outcomes
                # do not authorize another operation or a second allocation.
                self._blocked = True
                raise

    async def cancel_shell(self, shell_id: str) -> dict:
        """Stop a named foreground shell in this run; never remove its files."""
        if not self.parallel_personal_shells or not isinstance(shell_id,str) or str(UUID(shell_id))!=shell_id:
            raise ValueError("Named shell cancellation unavailable")
        await asyncio.wait_for(self._authorize(),timeout=min(5,self._time_left()))
        async with self._lock:
            child=self._active_shell_children.get(shell_id)
            if child is None or child._sandbox_id is None or not child._allocation_attempted:
                return {"state":"not_active","cancelled":False,"cleanup_confirmed":False}
            existing=self._shell_cancel_tasks.get(shell_id)
            if existing is None:
                # Capture the exact operation scope, not the mutable label.
                # An unknown result is never retried with a different target.
                async def request():
                    return await self._transport.cancel_personal_shell(scope=child.scope,shell_id=shell_id)
                async def observed_request():
                    try:
                        return await self._observe("computer_cancel",request(),
                            classify=lambda r:"confirmed" if r.get("cleanup_confirmed") is True else "unconfirmed")
                    except Exception:
                        # No signed response: don't synthesize trusted receipt
                        # metadata in telemetry.
                        return {"state":"unconfirmed","cancelled":False,"cleanup_confirmed":False}
                existing=asyncio.create_task(observed_request())
                self._shell_cancel_tasks[shell_id]=existing
        return await asyncio.shield(existing)

    async def close(self, *, keep_warm=False) -> bool:
        if self._closed:
            return await self._close(keep_warm=keep_warm)
        return await self._observe("computer_cleanup",self._close(keep_warm=keep_warm),
            classify=lambda confirmed: "confirmed" if confirmed else "retained" if self.session_retained else "unconfirmed")

    async def _close(self, *, keep_warm=False) -> bool:
        async with self._lock:
            if self._closed and not self._active_shells:
                return self.cleanup_confirmed is True
            self._closed = True
            if self._operation_admission_factory is not None:
                if self._active_shells:
                    try:
                        await asyncio.gather(*(asyncio.shield(f) for f in tuple(self._active_shells.values())))
                    except BaseException:
                        self.cleanup_confirmed = False
                        raise
                self.cleanup_confirmed=self._operation_cleanup_confirmed
                return self.cleanup_confirmed
            if (keep_warm and self._warm_pool is not None and self._warm_healthy
                    and not self._blocked and self._sandbox_id is not None
                    and self._warm_expires_at is not None):
                try:
                    await asyncio.wait_for(self._authorize(), timeout=5)
                    if await asyncio.wait_for(self._warm_pool.park(
                            self._admission, self._sandbox_id, self._warm_expires_at), timeout=5):
                        self.session_retained = True
                        log.info("DZ_COMPUTER_WARM_RETAINED")
                        # Retained is NOT a confirmed destroy receipt. The
                        # original allocation stays active with its full hold.
                        return False
                except Exception:
                    log.warning("DZ_COMPUTER_WARM_PARK_UNCONFIRMED")
                    # Ordinary scoped cleanup follows; no ambiguous reuse.
            if self._sandbox_id is None:
                confirmed = not self._allocation_attempted or self._allocation_cleanup_confirmed
            else:
                try:
                    result = await asyncio.wait_for(self._transport.destroy_authorized(
                        self._sandbox_id, scope=self._grant.scope), timeout=30)
                    confirmed = result.get("destroyed") is True
                except Exception:
                    confirmed = False
            if self._admission is not None and self._allocation_attempted:
                try:
                    await asyncio.wait_for(self._admission.finish(
                        attempted=True,confirmed=confirmed,sandbox_id=self._sandbox_id),timeout=10)
                except Exception:
                    confirmed=False
            if (self._admission is not None and self._reservation_attempted
                    and not self._allocation_attempted
                    and hasattr(self._admission, "release_undispatched")):
                try:
                    await asyncio.wait_for(self._admission.release_undispatched(),timeout=10)
                except Exception:
                    confirmed=False
            self.cleanup_confirmed=confirmed
            return confirmed


def computer_tools(run: ComputerRun) -> list:
    """Native LangChain tools; scope and VM identifiers are captured server-side."""
    from langchain_core.tools import tool, ToolException
    max_deadline = getattr(run, 'command_deadline_limit', 60)
    if max_deadline not in (60,120,480):
        max_deadline = 60

    capability_reported = False

    async def execute(tool_id: str, args: dict):
        nonlocal capability_reported
        try:
            output = await run.execute(tool_id, args)
        except ComputerAdmissionDenied as denied:
            raise ToolException("Sandbox blocked: "+denied.code+". No execution; stop retrying native computer tools for this request.") from None
        except AllocationCleanupConfirmed:
            raise ToolException("Sandbox bootstrap failed; VM destruction confirmed. No code executed.") from None
        except Exception:
            if run.failure_code:
                raise ToolException("Computer run blocked: "+run.failure_code+". Only the current request is blocked. A subsequent request has a new execution authorization; inspect its workspace and reconcile any unknown effects before resuming.") from None
            raise ToolException("Computer operation unavailable or unconfirmed; do not replay blindly") from None
        # Preserve useful stdout/stderr for repair while bounding model context.
        if not isinstance(output, dict):
            raise ToolException("Invalid computer response") from None
        safe = {k: v for k, v in output.items() if k not in {"id", "session_id", "sandbox_id"}}
        report_capabilities = "capabilities" in safe and not capability_reported
        if "capabilities" in safe:
            if capability_reported:
                safe.pop("capabilities", None)
            else:
                capability_reported = True
        packed = json.dumps(safe, default=str, ensure_ascii=False)
        if len(packed) > 32000:
            safe = {"preview": packed[:26000], "truncated": True,
                    "ok": output.get("ok") is True,
                    **{k: output[k] for k in ("exit_code","process_returncode","termination_signal","shell_signal_hint","failure_reason","failure_category","failure_hint","timed_out","failure_evidence","cancelled","cleanup_confirmed","duration_ms","stdout_bytes","stderr_bytes","stdout_omitted_bytes","stderr_omitted_bytes","stdout_truncated","stderr_truncated","output_limit_exceeded","output_budget_bytes","launch_errno","execution_id","shell_id","diagnostics_complete","diagnostic_files_checked","diagnostic_files_skipped") if k in output}}
            # Large stdout must not hide the error at the end of stderr.
            if isinstance(output.get("stderr_tail"), str) or isinstance(output.get("stderr"), str):
                safe["stderr_tail"] = str(output.get("stderr_tail") or output.get("stderr") or "")[-8000:]
            if report_capabilities:
                safe["capabilities"] = output["capabilities"]
        if (output.get("ok") is not True or output.get("timed_out") is True
                or ("exit_code" in output and output["exit_code"] != 0)):
            safe["error_code"] = computer_receipt_error_code(output, operation=tool_id) or "computer_operation_unconfirmed"
            raise ToolException(json.dumps(safe, default=str)) from None
        return safe

    def command_cwd(value: str) -> str:
        # Absolute aliases refer only to the same isolated workspace root.
        if value in ("/workspace", "/workspace/work"):
            return "."
        return _path(value)

    async def shell_impl(command, cwd, timeout_seconds, shell_id=None):
        if not isinstance(command, str) or not 1 <= len(command) <= 16000:
            raise ToolException("Invalid bounded shell command")
        if not 1 <= timeout_seconds <= max_deadline:
            raise ToolException("Invalid command deadline")
        if shell_id is not None:
            try:
                if str(UUID(shell_id)) != shell_id:
                    raise ValueError("Noncanonical shell identifier")
            except (ValueError, TypeError, AttributeError):
                raise ToolException("Shell ID must be a canonical UUID.") from None
        return await execute("terminal.exec", {"command":command, "cwd":command_cwd(cwd),
                                                "timeout_seconds":timeout_seconds,
                                                **({"shell_id":shell_id} if shell_id is not None else {})})

    if getattr(run, "parallel_personal_shells", False):
        @tool
        async def computer_shell(command: str, cwd: str = ".", timeout_seconds: int = 30, shell_id: str | None = None) -> dict:
            """Run a bounded shell command in the isolated computer, optionally in a named independent foreground shell."""
            return await shell_impl(command,cwd,timeout_seconds,shell_id)
    else:
        @tool
        async def computer_shell(command: str, cwd: str = ".", timeout_seconds: int = 30) -> dict:
            """Run a bounded shell command in the isolated computer. Use workspace-relative cwd (default .), python/python3 from the shared application environment, and installed utilities. External network is off."""
            return await shell_impl(command,cwd,timeout_seconds)

    @tool
    async def computer_python(code: str, cwd: str = ".", timeout_seconds: int = 30) -> dict:
        """Execute Python in the isolated computer using the shared application packages. Use workspace-relative cwd (default .); inspect importlib.metadata for installed versions."""
        if not isinstance(code, str) or not 1 <= len(code) <= 32000 or not 1 <= timeout_seconds <= max_deadline:
            raise ToolException("Invalid bounded Python request")
        return await execute("python.exec", {"code":code, "cwd":command_cwd(cwd),
                                              "timeout_seconds":timeout_seconds})

    @tool
    async def computer_read_file(path: str) -> dict:
        """Read a workspace-relative file in the task VM; output is bounded."""
        return await execute("files.read", {"path":_path(path), "max_bytes":24000})

    @tool
    async def computer_write_file(path: str, content: str) -> dict:
        """Write text into the task VM workspace. This does not publish a user artifact."""
        if not isinstance(content, str) or len(content.encode()) > 200000:
            raise ToolException("Computer text file exceeds bound")
        return await execute("files.write", {"path":_path(path), "content":content})

    @tool
    async def computer_list_files(path: str = ".") -> dict:
        """List files in a workspace-relative directory of the task VM."""
        return await execute("files.list", {"path":_path(path), "max_entries":200})

    @tool
    async def computer_search_files(query: str, path: str = ".") -> dict:
        """Search text inside the task VM workspace, with bounded results."""
        if not isinstance(query, str) or not 1 <= len(query) <= 500:
            raise ToolException("Invalid file search query")
        return await execute("files.search", {"path":_path(path), "query":query,
                                               "max_matches":100})

    bound = [computer_shell, computer_python, computer_read_file, computer_write_file,
             computer_list_files, computer_search_files]
    if getattr(run,"parallel_personal_shells",False):
        @tool
        async def computer_cancel_shell(shell_id: str) -> dict:
            """Cancel an active named shell in this authorized run; never delete its workspace. A cancellation is not a rollback."""
            try:
                receipt=await run.cancel_shell(shell_id)
            except Exception:
                raise ToolException("Shell cancellation unavailable or unconfirmed; do not blindly retry.") from None
            if receipt.get("cleanup_confirmed") is not True:
                raise ToolException(json.dumps({**receipt,"ok":False,"error_code":"computer_operation_unconfirmed",
                    "message":"No verified cancellation receipt. Do not claim the shell stopped or replay the command."}))
            return {**receipt,"ok":True}
        bound.append(computer_cancel_shell)
    from .computer_capabilities import enabled, TOOL_DESCRIPTIONS
    for item in bound:
        if enabled():
            item.description = TOOL_DESCRIPTIONS.get(item.name,item.description)
        if max_deadline > 60 and item.name in ('computer_shell','computer_python'):
            item.description += f' Extended namespace commands: up to {max_deadline} seconds, subject to remaining run budget. No detached background process.'
        if run is not None and run.persistent_files_enabled:
            item.description += " In this configuration files belong to the authenticated user and persist across conversations. Inspect existing files and use distinct paths for unrelated work; each call executes an independent process; background processes are not yet supported."
        if getattr(run, "parallel_personal_shells", False) and item.name == "computer_shell":
            item.description += " Optional canonical UUID shell_id labels independent foreground commands; distinct shell IDs may run concurrently subject to admission. No persistent Bash process or background job."
        item.handle_tool_error = True
        item.handle_validation_error = "Invalid computer arguments; inspect the tool schema."
    return bound
