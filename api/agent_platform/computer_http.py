"""Explicit authenticated Personal Computer console and offline browser preview.

Run admission, execution and cleanup use one bounded single-operation path.
The request supplies neither scope nor runtime IDs; browser previews retain
their stronger namespace-only, digest and artifact readback requirements.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import os
from uuid import UUID, uuid5

import asyncpg
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .personal_dependencies import _owner, _conversation_db
from .personal_status import status

router = APIRouter(prefix="/v2/personal", tags=["first-party-personal"])


def _prepare_explicit_run(request, owner, command_id, *, deadline_seconds, unavailable, namespace_only=False):
    """Construct an owner-bound run with a single trusted dispatch grant."""
    from .computer import ComputerScope, ScopedComputerTransport
    from .computer_admission import ComputerAdmission, ComputerAdmissionPolicy
    from .computer_run import ComputerRun, ComputerRunGrant

    async def authorize():
        if await _owner(request, changing=True) != owner:
            raise PermissionError("Computer authority revoked")

    try:
        scope = ComputerScope("personal", owner, str(command_id))
        transport = ScopedComputerTransport.from_environment()
        if namespace_only and not transport.backend.startswith("namespace:"):
            raise ValueError("Isolated namespace required")
        admission = ComputerAdmission(_conversation_db, scope=scope, run_id=command_id,
                                      policy=ComputerAdmissionPolicy.from_environment())
        run = ComputerRun(transport, ComputerRunGrant(scope,max_calls=1,deadline_seconds=deadline_seconds),
                          admission=admission, authorize=authorize,
                          direct_process=transport.personal_files is True)
    except (ValueError, RuntimeError, KeyError):
        raise HTTPException(503, unavailable) from None
    return run, transport, authorize


async def _execute_explicit_run(run, operation, args):
    """Exactly one dispatch; report unconfirmed settlement without retry."""
    from .computer_run import ComputerAdmissionDenied

    output, failure = None, None
    try:
        output = await run.execute(operation, args)
    except ComputerAdmissionDenied:
        failure = "duplicate_or_capacity_rejected"
    except Exception:
        failure = "execution_unconfirmed"
    finally:
        try:
            cleanup = await run.close()
        except Exception:
            cleanup = False
    return output, failure, cleanup


@router.get("/computer/allocations")
async def computer_allocations(request: Request):
    """Owner-only accounting projection, not a runner health or live session probe."""
    owner = await _owner(request, changing=False)
    try:
        async with _conversation_db() as db:
            row = await db.fetchrow(
                """SELECT COUNT(*) FILTER (WHERE state='reserved') AS reserved,
                          COUNT(*) FILTER (WHERE state='active') AS active,
                          COUNT(*) FILTER (WHERE state='uncertain') AS uncertain,
                          COUNT(*) FILTER (WHERE state='active' AND warm_until>now()
                              AND warm_hard_expires_at>now()) AS retained,
                          now() AS observed_at
                   FROM dz_computer_allocations
                   WHERE owner_id=$1 AND state IN ('reserved','active','uncertain')""",
                owner, timeout=5)
    except (asyncpg.PostgresError, TimeoutError, OSError):
        raise HTTPException(503, "Computer allocation ledger unavailable") from None
    if row is None:
        raise HTTPException(503, "Computer allocation ledger unavailable")
    return {
        "source": "owner_allocation_ledger",
        "reserved": int(row["reserved"]),
        "active": int(row["active"]),
        "uncertain": int(row["uncertain"]),
        "retained": int(row["retained"]),
        "observed_at": row["observed_at"].isoformat(),
        "live_runtime_verified": False,
    }


@router.get("/computer/sessions")
async def computer_sessions(request: Request):
    """Bounded, on-demand signed status probes for the caller's recorded allocations."""
    owner = await _owner(request, changing=False)
    from .computer import ComputerScope, ScopedComputerTransport, namespace_allocation_id
    async with _conversation_db() as db:
        rows = await db.fetch(
            """SELECT run_id, owner_id, client_session_id, sandbox_id, runtime_backend,
                      state, warm_until,
                      EXISTS(SELECT 1 FROM dz_first_party_chat_requests r
                        WHERE r.owner_id=dz_computer_allocations.owner_id
                          AND r.request_id=dz_computer_allocations.run_id
                          AND r.status='accepted' AND NOT r.cancel_requested) AS can_request_stop
               FROM dz_computer_allocations
               WHERE owner_id=$1 AND state IN ('reserved','active','uncertain')
                 AND (sandbox_id IS NOT NULL OR (dispatch_started IS TRUE AND runtime_backend LIKE 'namespace:%'))
               ORDER BY updated_at DESC LIMIT 5""", owner, timeout=5)
    async def probe(row):
        result = {"run_id": str(row["run_id"]), "recorded_state": row["state"],
                  "idle_record": row["warm_until"] is not None,
                  "can_request_stop": row.get("can_request_stop",False) is True,
                  "live_verified": False, "live_state": None, "expires_at": None}
        try:
            scope = ComputerScope("personal", owner, row["client_session_id"])
            transport = ScopedComputerTransport.from_backend(row["runtime_backend"])
            # Direct-process dispatch has a deterministic signed scope ID but
            # may not yet have returned an allocated runtime ID to the ledger.
            # Probe the exact derived ID; absence/error remains unconfirmed.
            sandbox_id = row["sandbox_id"] or namespace_allocation_id(scope,row["runtime_backend"])
            async with asyncio.timeout(8):
                status = await transport.status(sandbox_id, scope=scope)
            if (status.get("id") != sandbox_id
                    or status.get("state") not in ("active", "expired", "stopped", "pending", "running", "failed", "terminated", "destroyed", "creating", "ready", "busy")):
                return result
            result.update(live_verified=True, live_state=status["state"])
            expires = status.get("expires_at")
            if isinstance(expires, str):
                try:
                    parsed = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                    if parsed.tzinfo is not None:
                        result["expires_at"] = parsed.isoformat()
                except ValueError:
                    pass
        except Exception:
            # Failure does not prove absence, and raw runner data is never forwarded.
            pass
        return result
    sessions = await asyncio.gather(*(probe(row) for row in rows[:4]))
    return {"sessions": sessions, "truncated": len(rows) > 4,
            "observed_at": datetime.now(timezone.utc).isoformat()}


@router.post("/computer/reclaim")
async def computer_reclaim(request: Request):
    """Reconcile at most one owner-scoped idle or stale allocation; never stop active work."""
    owner = await _owner(request, changing=True)
    from .computer import ScopedComputerTransport
    from .computer_admission import reconcile_stale_allocations
    try:
        transport = ScopedComputerTransport.from_environment()
        return await reconcile_stale_allocations(_conversation_db, transport,
                                                  owner_id=owner, reclaim_idle=True)
    except (ValueError, KeyError, OSError, RuntimeError, asyncpg.PostgresError, TimeoutError):
        raise HTTPException(503, "Computer cleanup not confirmed") from None


class ComputerCommandInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command_id: UUID
    command: str = Field(min_length=1, max_length=16000)
    timeout_seconds: int = Field(default=30, ge=1, le=30, strict=True)


@router.post("/computer/command")
async def computer_command(payload: ComputerCommandInput, request: Request):
    """One explicitly requested, admitted isolated command; no host shell or hidden retry."""
    owner = await _owner(request, changing=True)
    if not (await status()).get("computer_enabled"):
        raise HTTPException(503, "Authorized isolated computer unavailable")
    if not payload.command.strip() or "\\x00" in payload.command:
        raise HTTPException(422, "Invalid computer command")
    run, transport, _ = _prepare_explicit_run(
        request, owner, payload.command_id, deadline_seconds=90,
        unavailable="Computer admission unavailable")
    output, failure, cleanup = await _execute_explicit_run(
        run, "terminal.exec", {"command":payload.command,"cwd":".",
            "timeout_seconds":payload.timeout_seconds,
            **({"shell_id":str(payload.command_id)} if transport.personal_files is True and
                os.getenv("DRAGONZPYDER_COMPUTER_PARALLEL_SHELLS_ENABLED")=="1" else {})})
    result = {"command_id":str(payload.command_id), "cleanup_confirmed":cleanup is True,
              "outcome":failure or "returned"}
    if isinstance(output,dict):
        # Only user-visible command output, never transport IDs or raw control-plane metadata.
        for key in ("stdout","stderr","output"):
            value = output.get(key)
            if isinstance(value,str):
                result[key] = value[:48000]
        for key in ("exit_code",):
            if type(output.get(key)) is int:
                result[key] = output[key]
        for key in ("ok","timed_out","truncated","cancelled","output_limit_exceeded"):
            if type(output.get(key)) is bool:
                result[key] = output[key]
    return result


class ComputerCommandCancelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command_id: UUID


@router.post("/computer/command/cancel")
async def computer_command_cancel(payload: ComputerCommandCancelInput, request: Request):
    """Explicit stop for the owner's exact already-dispatched console command."""
    owner=await _owner(request,changing=True)
    caps=await status()
    if not caps.get("computer_enabled") or not caps.get("computer_shell_cancellation_enabled"):
        raise HTTPException(503,"Scoped shell cancellation unavailable")
    from .computer import ComputerScope, ScopedComputerTransport
    async with _conversation_db() as db:
        row=await db.fetchrow("""SELECT runtime_backend,client_session_id,state,dispatch_started
            FROM dz_computer_allocations WHERE owner_id=$1 AND run_id=$2""",owner,payload.command_id)
    result={"command_id":str(payload.command_id),"state":"not_active","cancelled":False,"cleanup_confirmed":False}
    # Prevent a random UUID from waking an idle Computer. A stale ledger row
    # is not proof the process remains active or that cancellation succeeded.
    if (row is None or row["client_session_id"]!=str(payload.command_id)
            or row["state"] not in {"reserved","active","uncertain"}
            or row["dispatch_started"] is not True):
        return result
    try:
        transport=ScopedComputerTransport.from_backend(row["runtime_backend"])
        if not transport.personal_files:
            raise ValueError("Personal disk required")
        if await _owner(request,changing=True)!=owner:
            raise PermissionError("Computer authority revoked")
        receipt=await transport.cancel_personal_shell(scope=ComputerScope("personal",owner,str(payload.command_id)),
                                                     shell_id=str(payload.command_id))
    except PermissionError:
        raise HTTPException(403,"Computer authority revoked") from None
    except HTTPException:
        raise
    except Exception:
        return {**result,"state":"unconfirmed"}
    return {**result,**receipt}


class ComputerBrowserPreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command_id: UUID
    artifact_id: UUID
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/computer/browser-preview")
async def computer_browser_preview(payload: ComputerBrowserPreviewInput, request: Request):
    """Explicit offline static rendering of one exact selected owner HTML file."""
    owner = await _owner(request, changing=True)
    if not (await status()).get("computer_enabled"):
        raise HTTPException(503, "Authorized isolated computer unavailable")
    from . import artifacts
    from .computer_browser_preview import MAX_HTML, WIDTH, HEIGHT, preview_program, verified_preview
    async with _conversation_db() as db:
        source, html = await artifacts.get(db, owner=owner, file_id=payload.artifact_id)
    if source["sha256"] != payload.expected_sha256:
        raise HTTPException(409, "Select the current file revision")
    if (source["content_type"] not in ("text/html", "application/xhtml+xml") or
            not source["filename"].lower().endswith((".html", ".htm", ".xhtml")) or
            not 0 < len(html) <= MAX_HTML):
        raise HTTPException(422, "Select a UTF-8 HTML file no larger than 64 KiB")
    try:
        code = preview_program(html)
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid UTF-8 HTML file") from None
    run, _, authorize = _prepare_explicit_run(
        request, owner, payload.command_id, deadline_seconds=120,
        unavailable="Offline Chromium preview unavailable", namespace_only=True)
    output, failure, cleanup = await _execute_explicit_run(
        run, "python.exec", {"code":code,"cwd":".","timeout_seconds":30})
    result = {"command_id":str(payload.command_id), "source_id":str(payload.artifact_id),
              "source_sha256":payload.expected_sha256, "cleanup_confirmed":cleanup is True,
              "outcome":failure or "execution_unconfirmed"}
    if failure or cleanup is not True:
        return result
    try:
        png, digest = verified_preview(output)
    except (ValueError, TypeError):
        return {**result, "outcome":"render_failed"}
    await authorize()
    # Recheck selected source after settlement and before publishing screenshot.
    async with _conversation_db() as db:
        current, _ = await artifacts.get(db, owner=owner, file_id=payload.artifact_id)
        if current["sha256"] != payload.expected_sha256:
            raise HTTPException(409, "Selected source changed during rendering")
        fid = uuid5(payload.command_id, "offline-browser-preview:"+digest)
        await artifacts.put(db, owner=owner, name=f"browser-preview-{payload.command_id.hex[:12]}.png",
                            mime="image/png", data=png, direction="generated",
                            run_id=payload.command_id, artifact_id=fid)
    async with _conversation_db() as db:
        info, readback = await artifacts.get(db, owner=owner, file_id=fid)
    if readback != png or info["sha256"] != digest or info["id"] != str(fid):
        raise HTTPException(503, "Preview publication unconfirmed")
    return {**result, "outcome":"rendered", "artifact":info, "width":WIDTH, "height":HEIGHT,
            "render_mode":"static_offline", "javascript_enabled":False}
