"""Native Hatchet event adapter for the next PDF uploaded to an owner's Library.

Hatchet owns event routing and execution. PostgreSQL stores scoped one-shot
grants, the upload-event outbox, and a dispatch fence; no library polling or
separate workflow engine. Only opaque file IDs cross the Hatchet boundary.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
import os
from uuid import UUID, uuid5

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from . import native_workflows as native

router=APIRouter(tags=["native-library-events"])
EVENT_KEY="dragonzpyder.library.pdf.uploaded"
MAX_ACTIVE=5
_ready=False
log=logging.getLogger(__name__)


def ready():
    return _ready and native.enabled() and os.getenv("DRAGONZPYDER_NATIVE_LIBRARY_EVENTS_ENABLED")=="1"


async def prepare():
    global _ready
    _ready=False
    if not native.enabled() or os.getenv("DRAGONZPYDER_NATIVE_LIBRARY_EVENTS_ENABLED")!="1":
        return
    try:
        async with asyncio.timeout(10):
            async with native._conversation_db() as db:
                async with db.transaction():
                    await db.execute("SET LOCAL lock_timeout = '3s'")
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-library-events-v1")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_library_event_watches (
                        id uuid PRIMARY KEY, owner_id text NOT NULL, session_hash text NOT NULL,
                        request_id uuid NOT NULL, plan jsonb NOT NULL, state text NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
                        event_file_id uuid, goal_id uuid, UNIQUE(owner_id,request_id))""")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_library_event_outbox (
                        file_id uuid PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
                        sent_at timestamptz, retry_at timestamptz NOT NULL DEFAULT now(),
                        attempts integer NOT NULL DEFAULT 0)""")
        _ready=True
    except Exception:
        log.warning("Native library event storage unavailable")


def is_pdf_upload(info,data):
    return (info.get("direction")=="upload" and info.get("filename","").lower().endswith(".pdf")
            and info.get("content_type")=="application/pdf" and data.startswith(b"%PDF-"))


async def record_upload(db,info,data):
    """Called within the same transaction that changes upload storage to ready."""
    if not ready() or not is_pdf_upload(info,data):
        return
    # Record only for an existing matching owner-scoped watch. Caller supplies
    # a persisted artifact ID, never a user-controlled event owner or key.
    await db.execute("""INSERT INTO dz_library_event_outbox(file_id)
        SELECT a.id FROM dz_agent_artifacts a WHERE a.id=$1 AND a.storage_state='ready'
        AND a.direction='upload' AND EXISTS (
          SELECT 1 FROM dz_library_event_watches w WHERE w.owner_id=a.owner_id
          AND w.state='active' AND w.created_at<=a.created_at AND w.expires_at>now())
        ON CONFLICT DO NOTHING""",UUID(info["id"]))


async def flush_outbox(file_id=None):
    """Push committed outbox rows to native Hatchet events; retries may duplicate
    transport, but the watch's atomic claim prevents duplicate workflow work."""
    if not ready():
        return 0
    async with native._conversation_db() as db:
        rows=await db.fetch("""WITH due AS (
            SELECT file_id FROM dz_library_event_outbox WHERE sent_at IS NULL
            AND retry_at<=now() AND attempts<20 AND created_at>now()-interval '30 days'
            AND ($1::uuid IS NULL OR file_id=$1)
            ORDER BY created_at LIMIT 8 FOR UPDATE SKIP LOCKED)
            UPDATE dz_library_event_outbox o SET retry_at=now()+interval '2 minutes',attempts=attempts+1
            FROM due WHERE o.file_id=due.file_id RETURNING o.file_id""",file_id)
    if not rows:
        return 0
    from hatchet_sdk import Hatchet
    sent=0
    for row in rows:
        try:
            async with asyncio.timeout(5):
                await Hatchet().events.aio_push(EVENT_KEY,{"file_id":str(row["file_id"])})
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_library_event_outbox SET sent_at=now() WHERE file_id=$1",row["file_id"])
            sent+=1
        except Exception:
            log.warning("Native library event push unconfirmed")
    return sent


class UploadEvent(BaseModel):
    model_config=ConfigDict(extra="forbid")
    file_id:UUID


def make_event_task(hatchet):
    @hatchet.task(name="dragonzpyder-library-pdf-uploaded",on_events=[EVENT_KEY],
                  input_validator=UploadEvent,concurrency=2,retries=2,execution_timeout=timedelta(minutes=3))
    async def run(input:UploadEvent,ctx):
        endpoint,token=native._worker_endpoint()
        endpoint=endpoint.removesuffix("/native-workflow/wake")+"/library-event/wake"
        async with httpx.AsyncClient(trust_env=False,follow_redirects=False) as http:
            response=await http.post(endpoint,json={"file_id":str(input.file_id)},
                headers={"Authorization":"Bearer "+token},timeout=120)
            if response.status_code!=200 or len(response.content)>8000:
                raise RuntimeError("Library event wake unconfirmed")
            return response.json()
    return run


def public(row):
    return {"watch_id":str(row["id"]),"state":row["state"],"event":"next_uploaded_pdf",
        "expires_at":row["expires_at"].isoformat(),
        "goal_id":str(row["goal_id"]) if row["goal_id"] else None}


async def status(owner,watch_id):
    async with native._conversation_db() as db:
        row=await db.fetchrow("SELECT * FROM dz_library_event_watches WHERE owner_id=$1 AND id=$2",owner,watch_id)
        if row is None:
            raise HTTPException(404,"Watch not found")
        return public(row)


async def create(*,owner,session_hash,plan):
    if not ready():
        raise HTTPException(503,"Library event capability unavailable")
    native.require_gate()
    await native.verify_authority(owner,session_hash)
    if plan.attachment_ids or plan.mcp_connection_ids or plan.allow_computer or plan.workspace_snapshot or plan.start_at:
        raise ValueError("Initial library event scope is native read-only work without attachments or computer")
    native.require_acceptance(plan)
    frozen=native.validate_plan(plan)
    wid=native.objective_id(owner,plan.request_id)
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-library-watch:"+owner)
            await native._require_conversation(db,user=owner,conversation_id=plan.conversation_id)
            existing=await db.fetchrow("SELECT * FROM dz_library_event_watches WHERE owner_id=$1 AND id=$2",owner,wid)
            if existing:
                return public(existing)
            count=await db.fetchval("""SELECT count(*) FROM dz_library_event_watches
                WHERE owner_id=$1 AND state='active' AND expires_at>now()""",owner)
            if count>=MAX_ACTIVE:
                raise HTTPException(429,"Library event watch limit reached")
            row=await db.fetchrow("""INSERT INTO dz_library_event_watches
                (id,owner_id,session_hash,request_id,plan,state,expires_at)
                VALUES($1,$2,$3,$4,$5::jsonb,'active',now()+interval '30 days') RETURNING *""",
                wid,owner,session_hash,plan.request_id,json.dumps(frozen))
    return public(row)


async def dispatch(file_id,http):
    if not ready():
        raise HTTPException(503,"Library event capability unavailable")
    async with native._conversation_db() as db:
        # The outbox and actual ready artifact establish event provenance.
        # No tenant owner, file content or tool permission comes from Hatchet.
        file=await db.fetchrow("""SELECT a.owner_id,a.created_at FROM dz_agent_artifacts a
            JOIN dz_library_event_outbox o ON o.file_id=a.id
            WHERE a.id=$1 AND a.storage_state='ready' AND a.direction='upload'
            AND a.content_type='application/pdf' AND lower(a.filename) LIKE '%.pdf'""",file_id)
        if file is None:
            return {"state":"no_matching_upload"}
        rows=await db.fetch("""SELECT * FROM dz_library_event_watches WHERE owner_id=$1
            AND state='active' AND created_at<=$2 AND expires_at>now() ORDER BY created_at LIMIT 5""",
            file["owner_id"],file["created_at"])
    scheduled=0
    for row in rows:
        owner=row["owner_id"]
        try:
            await native.verify_authority(owner,row["session_hash"])
        except PermissionError:
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_library_event_watches SET state='revoked' WHERE id=$1 AND state='active'",row["id"])
            continue
        rid=uuid5(row["id"],"library-pdf:"+str(file_id))
        goal=native.objective_id(owner,rid)
        async with native._conversation_db() as db:
            claimed=await db.fetchval("""UPDATE dz_library_event_watches
                SET state='claimed',event_file_id=$2,goal_id=$3 WHERE id=$1
                AND state='active' AND expires_at>now() RETURNING id""",row["id"],file_id,goal)
        if claimed is None:
            continue
        # Do not attach or read the triggering PDF by default. The trusted
        # event establishes its arrival; the plan is an authorized response.
        try:
            plan=native.WorkflowPlan.model_validate(native.as_json(row["plan"])).model_copy(update={"request_id":rid})
            receipt=await native.schedule(owner=owner,session_hash=row["session_hash"],plan=plan,http=http)
            state="scheduled" if receipt.get("state") in ("scheduled","active","inflight","completed") else "uncertain"
        except Exception:
            state="uncertain"
        async with native._conversation_db() as db:
            await db.execute("UPDATE dz_library_event_watches SET state=$2 WHERE id=$1 AND state='claimed'",row["id"],state)
        scheduled+=state=="scheduled"
    return {"state":"processed","scheduled":scheduled}


@router.post("/internal/agents/library-event/wake")
async def wake(payload:UploadEvent,request:Request):
    token=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
    if len(token)<40 or not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+token):
        raise HTTPException(403,"Dedicated workflow worker required")
    return await dispatch(payload.file_id,request.app.state.http)


@router.get("/v2/personal/library-event-watches")
async def list_watches(request:Request):
    owner=await native._owner(request,changing=False)
    async with native._conversation_db() as db:
        rows=await db.fetch("SELECT * FROM dz_library_event_watches WHERE owner_id=$1 ORDER BY created_at DESC LIMIT 100",owner)
    return {"watches":[public(row) for row in rows]}


@router.get("/v2/personal/library-event-watches/{watch_id}")
async def read_watch(watch_id:UUID,request:Request):
    return await status(await native._owner(request,changing=False),watch_id)


@router.post("/v2/personal/library-event-watches/{watch_id}/cancel")
async def cancel_watch(watch_id:UUID,request:Request):
    owner=await native._owner(request,changing=True)
    async with native._conversation_db() as db:
        row=await db.fetchrow("""UPDATE dz_library_event_watches SET state='cancelled'
            WHERE owner_id=$1 AND id=$2 AND state='active' RETURNING *""",owner,watch_id)
    if row is None:
        return {"state":"not_cancellable"}
    return public(row)


def tools(*,owner,session_hash,conversation_id,request_id):
    from langchain_core.tools import tool,ToolException

    @tool
    async def watch_next_library_pdf(objective:str,phases:list[native.DispatchPhase])->dict:
        """Register a one-shot trigger for the next uploaded PDF in the current user's Library.
        Expires after 30 days or original session revocation. Never use for repeated
        monitoring or existing files. The PDF contents are not read or attached.
        Specify each response phase and exact required artifact filename or answer.
        Results will be published through the existing workflow Library and notifications.
        """
        try:
            plan=native.WorkflowPlan(objective=objective,phases=phases,conversation_id=conversation_id,request_id=request_id)
            return await create(owner=owner,session_hash=session_hash,plan=plan)
        except Exception:
            raise ToolException("Library watch registration unavailable; inspect persisted state before retrying") from None
    watch_next_library_pdf.handle_tool_error=True
    return [watch_next_library_pdf]
