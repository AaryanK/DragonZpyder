"""Generic typed native Hatchet events; formerly the Library-only adapter.
Hatchet owns delivery and wake execution; the API owns event provenance, grants,
filter evaluation and the existing metered native workflow executor.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
import os
import re
from uuid import UUID, uuid5, NAMESPACE_URL

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from . import native_workflows as native
from .event_registry import discover, describe, validate_data, validate_filters, matches, EventFilter

router=APIRouter(tags=["native-events"])
EVENT_KEY="dragonzpyder.native.event.v1"
MAX_ACTIVE=5
_ready=False
log=logging.getLogger(__name__)


def enabled_flag():
    return os.getenv("DRAGONZPYDER_NATIVE_EVENTS_ENABLED")=="1" or os.getenv("DRAGONZPYDER_NATIVE_LIBRARY_EVENTS_ENABLED")=="1"


def ready():
    return _ready and native.enabled() and enabled_flag()


async def prepare():
    global _ready
    _ready=False
    if not native.enabled() or not enabled_flag():
        return
    try:
        async with asyncio.timeout(10):
            async with native._conversation_db() as db:
                async with db.transaction():
                    await db.execute("SET LOCAL lock_timeout = '3s'")
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-native-events-v1")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_subscriptions (
                        id uuid PRIMARY KEY, owner_id text NOT NULL, session_hash text,
                        request_id uuid NOT NULL, plan jsonb NOT NULL, event_type text NOT NULL, filters jsonb NOT NULL, include_event_file boolean NOT NULL DEFAULT FALSE,
                        state text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), activated_at timestamptz,
                        expires_at timestamptz NOT NULL, event_id uuid, goal_id uuid, UNIQUE(owner_id,request_id))""")
                    await db.execute("ALTER TABLE dz_event_subscriptions ADD COLUMN IF NOT EXISTS include_event_file boolean NOT NULL DEFAULT FALSE")
                    await db.execute("""CREATE INDEX IF NOT EXISTS dz_event_sub_owner_type
                        ON dz_event_subscriptions(owner_id,event_type,activated_at) WHERE state='active'""")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_outbox (
                        event_id uuid PRIMARY KEY, owner_id text NOT NULL, event_type text NOT NULL,
                        subject uuid NOT NULL, data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                        sent_at timestamptz, retry_at timestamptz NOT NULL DEFAULT now(), attempts integer NOT NULL DEFAULT 0)""")
                    await db.execute("""CREATE INDEX IF NOT EXISTS dz_event_outbox_due
                        ON dz_event_outbox(retry_at) WHERE sent_at IS NULL""")

        _ready=True
    except Exception:
        log.warning("Native event storage unavailable")


def event_identity(owner,event_type,subject,occurrence=None):
    parts=["dragonzpyder.event.v1",owner,event_type,str(subject)]
    if occurrence is not None:
        parts.append(str(occurrence))
    return uuid5(NAMESPACE_URL,json.dumps(parts,separators=(",",":")))


async def publish(db,*,owner,event_type,subject,data,occurrence=None):
    """Trusted service publisher, called within the authoritative transaction.
    No model or public endpoint can supply the owner or publish arbitrary events.
    Hatchet receives only an opaque outbox ID.
    """
    if not ready():
        return None
    validate_data(event_type,data)
    if not isinstance(subject,UUID) or not isinstance(owner,str) or not owner:
        raise ValueError("Invalid event provenance")
    if occurrence is not None and not isinstance(occurrence,UUID):
        raise ValueError("Invalid event occurrence identity")
    eid=event_identity(owner,event_type,subject,occurrence)
    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
    return await db.fetchval("""INSERT INTO dz_event_outbox(event_id,owner_id,event_type,subject,data)
        SELECT $1,$2,$3,$4,$5::jsonb WHERE EXISTS (
          SELECT 1 FROM dz_event_subscriptions WHERE owner_id=$2 AND event_type=$3
          AND state='active' AND expires_at>clock_timestamp())
        ON CONFLICT DO NOTHING RETURNING event_id""",eid,owner,event_type,subject,json.dumps(data))


async def record_appearance_change(db,*,owner,revision):
    """Emit only the committed appearance revision, never preference values.

    The stable subject is the owner-scoped appearance record. Each revision is
    a separate occurrence; replays of the same revision have the same event ID.
    The caller must be inside the authoritative appearance transaction.
    """
    if not ready():
        return None
    if type(revision) is not int or not 1<=revision<=2147483647:
        raise ValueError("Invalid appearance revision")
    subject=uuid5(NAMESPACE_URL,json.dumps(["dragonzpyder.appearance.v1",owner],separators=(",",":")))
    occurrence=uuid5(subject,"revision:"+str(revision))
    return await publish(db,owner=owner,event_type="user.session.surface.ui.changed",
                         subject=subject,data={"revision":revision},occurrence=occurrence)


async def record_upload(db,info,data,*,owner):
    if info["direction"]=="upload":
        return await publish(db,owner=owner,event_type="library.file.uploaded",subject=UUID(info["id"]),
            data={"content_type":info["content_type"],"size":info["size"],"pdf_header":data.startswith(b"%PDF-")})


async def record_generated(db,info,*,owner):
    if info["direction"]=="generated":
        return await publish(db,owner=owner,event_type="library.file.generated",subject=UUID(info["id"]),
            data={"content_type":info["content_type"],"size":info["size"]})

async def flush_outbox(event_id=None):
    if not ready():
        return 0
    async with native._conversation_db() as db:
        rows=await db.fetch("""WITH due AS (
            SELECT event_id FROM dz_event_outbox WHERE sent_at IS NULL
            AND retry_at<=now() AND attempts<20 AND created_at>now()-interval '30 days'
            AND ($1::uuid IS NULL OR event_id=$1)
            ORDER BY created_at LIMIT 8 FOR UPDATE SKIP LOCKED)
            UPDATE dz_event_outbox o SET retry_at=now()+interval '2 minutes',attempts=attempts+1
            FROM due WHERE o.event_id=due.event_id RETURNING o.event_id""",event_id)
    if not rows:
        return 0
    from hatchet_sdk import Hatchet
    sent=0
    for row in rows:
        try:
            async with asyncio.timeout(5):
                await Hatchet().events.aio_push(EVENT_KEY,{"event_id":str(row["event_id"])})
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_event_outbox SET sent_at=now() WHERE event_id=$1",row["event_id"])
            sent+=1
        except Exception:
            log.warning("Native event push unconfirmed")
    return sent

class EventWake(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:UUID


def make_event_task(hatchet):
    @hatchet.task(name="dragonzpyder-native-event",on_events=[EVENT_KEY],
                  input_validator=EventWake,concurrency=2,retries=2,execution_timeout=timedelta(minutes=3))
    async def run(input:EventWake,ctx):
        endpoint,token=native._worker_endpoint()
        endpoint=endpoint.removesuffix("/native-workflow/wake")+"/native-event/wake"
        async with httpx.AsyncClient(trust_env=False,follow_redirects=False) as http:
            response=await http.post(endpoint,json={"event_id":str(input.event_id)},
                headers={"Authorization":"Bearer "+token},timeout=120)
            if response.status_code!=200 or len(response.content)>8000:
                raise RuntimeError("Library event wake unconfirmed")
            return response.json()
    return run


def public(row):
    plan=native.as_json(row["plan"])
    return {"subscription_id":str(row["id"]),"state":row["state"],"event_type":row["event_type"],
        "filters":native.as_json(row["filters"]),"objective":plan["objective"],"phases":plan["phases"],
        "include_event_file":row["include_event_file"],
        "expires_at":row["expires_at"].isoformat(),"goal_id":str(row["goal_id"]) if row["goal_id"] else None,
        "authorization":"one_run_original_session"}


async def status(owner,subscription_id):
    async with native._conversation_db() as db:
        row=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND id=$2",owner,subscription_id)
        if row is None:
            raise HTTPException(404,"Event subscription not found")
        return public(row)


async def create_draft(*,owner,session_hash,plan,event_type,filters,include_event_file=False):
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    native.require_gate()
    await native.verify_authority(owner,session_hash)
    if plan.attachment_ids or plan.mcp_connection_ids or plan.allow_computer or plan.workspace_snapshot or plan.start_at or plan.origin_artifacts:
        raise ValueError("Initial event scope excludes attachments, private connectors and computer")
    if type(include_event_file) is not bool or (include_event_file and event_type not in ("library.file.uploaded","library.file.generated")):
        raise ValueError("This event does not provide a readable file")
    if plan.phases[0].required_input_artifact_names or plan.phases[0].required_workspace_paths:
        raise ValueError("Do not guess an event file name or initial workspace path")
    native.require_acceptance(plan)
    frozen=native.validate_plan(plan)
    filters=validate_filters(event_type,filters)
    sid=native.objective_id(owner,plan.request_id)
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            await native._require_conversation(db,user=owner,conversation_id=plan.conversation_id)
            if event_type=="external.webhook.received":
                from .external_event_ingress import validate_source
                await validate_source(db,owner,filters)
            elif event_type=="mcp.resource.changed":
                from .mcp_resource_watches import validate_watch
                await validate_watch(db,owner,filters)
            existing=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND id=$2",owner,sid)
            if existing:
                if native.as_json(existing["plan"])!=frozen or existing["event_type"]!=event_type or native.as_json(existing["filters"])!=filters or existing["include_event_file"]!=include_event_file:
                    raise HTTPException(409,"Event draft request identity conflict")
                return public(existing)
            count=await db.fetchval("""SELECT count(*) FROM dz_event_subscriptions
                WHERE owner_id=$1 AND state IN ('draft','active') AND expires_at>now()""",owner)
            if count>=MAX_ACTIVE:
                raise HTTPException(429,"Event subscription limit reached")
            row=await db.fetchrow("""INSERT INTO dz_event_subscriptions
                (id,owner_id,request_id,plan,event_type,filters,include_event_file,state,expires_at)
                VALUES($1,$2,$3,$4::jsonb,$5,$6::jsonb,$7,'draft',now()+interval '1 hour') RETURNING *""",
                sid,owner,plan.request_id,json.dumps(frozen),event_type,json.dumps(filters),include_event_file)
    return public(row)


def confirmation_id(message):
    m=re.fullmatch(r"\s*confirm event workflow ([0-9a-fA-F-]{36})\s*",message)
    if not m:
        return None
    try:
        return UUID(m[1])
    except ValueError:
        return None


async def confirm(*,owner,session_hash,subscription_id):
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    native.require_gate()
    await native.verify_authority(owner,session_hash)
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            candidate=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE id=$1 AND owner_id=$2",subscription_id,owner)
            if candidate and candidate["event_type"]=="external.webhook.received" and candidate["state"]=="draft":
                from .external_event_ingress import validate_source
                await validate_source(db,owner,native.as_json(candidate["filters"]))
            elif candidate and candidate["event_type"]=="mcp.resource.changed" and candidate["state"]=="draft":
                from .mcp_resource_watches import validate_watch
                await validate_watch(db,owner,native.as_json(candidate["filters"]))
            row=await db.fetchrow("""UPDATE dz_event_subscriptions SET state='active',session_hash=$3,
                activated_at=clock_timestamp(),expires_at=clock_timestamp()+interval '30 days'
                WHERE id=$1 AND owner_id=$2 AND state='draft' AND expires_at>now() RETURNING *""",
                subscription_id,owner,session_hash)
            if row is None:
                row=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE id=$1 AND owner_id=$2",subscription_id,owner)
                if row is None or row["state"] not in ("active","claimed","scheduled"):
                    raise HTTPException(409,"No unexpired event draft to confirm")
    return public(row)

async def dispatch(event_id,http):
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    async with native._conversation_db() as db:
        event=await db.fetchrow("SELECT * FROM dz_event_outbox WHERE event_id=$1",event_id)
        if event is None:
            return {"state":"unknown_event"}
        data=validate_data(event["event_type"],native.as_json(event["data"]))
        rows=await db.fetch("""SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND event_type=$2
            AND state='active' AND activated_at<=$3 AND expires_at>now() ORDER BY activated_at LIMIT 5""",
            event["owner_id"],event["event_type"],event["created_at"])
    scheduled=0
    for row in rows:
        if not matches(event["event_type"],data,native.as_json(row["filters"])):
            continue
        owner=row["owner_id"]
        try:
            await native.verify_authority(owner,row["session_hash"])
        except PermissionError:
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_event_subscriptions SET state='revoked' WHERE id=$1 AND state='active'",row["id"])
            continue
        rid=uuid5(row["id"],"native-event:"+str(event_id))
        goal=native.objective_id(owner,rid)
        async with native._conversation_db() as db:
            claim_sql="""UPDATE dz_event_subscriptions SET state='claimed',event_id=$2,goal_id=$3
                WHERE id=$1 AND owner_id=$4 AND state='active' AND expires_at>now() RETURNING id"""
            if event["event_type"]=="external.webhook.received":
                from .external_event_ingress import validate_source
                async with db.transaction():
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
                    try:
                        sid=await validate_source(db,owner,native.as_json(row["filters"]))
                        if sid!=event["subject"] or str(sid)!=data["source_id"]:
                            continue
                    except (ValueError,HTTPException):
                        continue
                    claimed=await db.fetchval(claim_sql,row["id"],event_id,goal,owner)
            elif event["event_type"]=="mcp.resource.changed":
                from .mcp_resource_watches import validate_watch
                async with db.transaction():
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
                    try:
                        sid=await validate_watch(db,owner,native.as_json(row["filters"]))
                        if sid!=event["subject"] or str(sid)!=data["watch_id"]:
                            continue
                    except (ValueError,HTTPException):
                        continue
                    claimed=await db.fetchval(claim_sql,row["id"],event_id,goal,owner)
            else:
                claimed=await db.fetchval(claim_sql,row["id"],event_id,goal,owner)
        if claimed is None:
            continue
        try:
            plan=native.WorkflowPlan.model_validate(native.as_json(row["plan"])).model_copy(update={"request_id":rid})
            if row["include_event_file"]:
                if event["event_type"] not in ("library.file.uploaded","library.file.generated"):
                    raise ValueError("Event file grant mismatch")
                from . import artifacts
                async with native._conversation_db() as db:
                    meta,_=await artifacts.get(db,owner=owner,file_id=event["subject"])
                direction="upload" if event["event_type"]=="library.file.uploaded" else "generated"
                if meta["direction"]!=direction:
                    raise ValueError("Event file provenance mismatch")
                # The confirmed grant is limited to this single actual event file.
                # Require an observed inspection; no file name or ID is model supplied.
                first=plan.phases[0].model_copy(update={"required_input_artifact_names":[meta["filename"]]})
                plan=plan.model_copy(update={"attachment_ids":[event["subject"]],"phases":[first,*plan.phases[1:]]})
            receipt=await native.schedule(owner=owner,session_hash=row["session_hash"],plan=plan,http=http,trigger_fired=True)
            state="scheduled" if receipt.get("state") in ("scheduled","active","inflight","completed") else "uncertain"
        except Exception:
            state="uncertain"
        async with native._conversation_db() as db:
            await db.execute("UPDATE dz_event_subscriptions SET state=$2 WHERE id=$1 AND state='claimed'",row["id"],state)
        scheduled+=state=="scheduled"
    return {"state":"processed","scheduled":scheduled}

@router.post("/internal/agents/native-event/wake")
async def wake(payload:EventWake,request:Request):
    token=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
    if len(token)<40 or not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+token):
        raise HTTPException(403,"Dedicated workflow worker required")
    return await dispatch(payload.event_id,request.app.state.http)


async def discover_owned(owner,query=""):
    result=discover(query)
    from .external_event_ingress import ready as source_ready,list_sources
    if source_ready():
        try:
            sources=await list_sources(owner)
            terms=query.lower().split()[:8]
            for source in sources:
                if source["state"]!="active":
                    continue
                if not terms or any(t in ("external webhook "+source["event_name"]+" "+source["label"]).lower() for t in terms):
                    result.append({**describe("external.webhook.received"),
                        "source_id":source["source_id"],"label":source["label"],
                        "event_name":source["event_name"],"required_filter":source["required_filter"]})
        except Exception:
            log.warning("External event discovery unavailable")
    from .mcp_resource_watches import ready as watch_ready,list_watches
    if watch_ready():
        try:
            for watch in await list_watches(owner):
                if watch["state"]!="active":continue
                terms=query.lower().split()[:8]
                if not terms or any(t in ("mcp resource changed "+watch["resource_uri"]).lower() for t in terms):
                    result.append({**describe("mcp.resource.changed"),"watch_id":watch["watch_id"],
                        "connection_id":watch["connection_id"],"resource_uri":watch["resource_uri"],
                        "mode":watch["mode"],"required_filter":watch["required_filter"],
                        "observation_delivery":watch["delivery"]})
        except Exception:
            log.warning("MCP watch discovery unavailable")
    return result


@router.get("/v2/personal/events")
async def list_events(request:Request,query:str=""):
    owner=await native._owner(request,changing=False)
    return {"events":await discover_owned(owner,query) if ready() else []}


@router.get("/v2/personal/event-subscriptions")
async def list_subscriptions(request:Request):
    owner=await native._owner(request,changing=False)
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    async with native._conversation_db() as db:
        rows=await db.fetch("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 ORDER BY created_at DESC LIMIT 100",owner)
    return {"subscriptions":[public(row) for row in rows]}


@router.get("/v2/personal/event-subscriptions/{subscription_id}")
async def read_subscription(subscription_id:UUID,request:Request):
    return await status(await native._owner(request,changing=False),subscription_id)


@router.post("/v2/personal/event-subscriptions/{subscription_id}/confirm")
async def confirm_subscription(subscription_id:UUID,request:Request):
    owner=await native._owner(request,changing=True)
    return await confirm(owner=owner,session_hash=native.session_reference(request),subscription_id=subscription_id)


@router.post("/v2/personal/event-subscriptions/{subscription_id}/cancel")
async def cancel_subscription(subscription_id:UUID,request:Request):
    owner=await native._owner(request,changing=True)
    async with native._conversation_db() as db:
        row=await db.fetchrow("""UPDATE dz_event_subscriptions SET state='cancelled'
            WHERE owner_id=$1 AND id=$2 AND state IN ('draft','active') RETURNING *""",owner,subscription_id)
    return public(row) if row else {"state":"not_cancellable"}


def tools(*,owner,session_hash,conversation_id,request_id,message,claim=None):
    from langchain_core.tools import tool,ToolException

    @tool
    async def discover_events(query:str="")->dict:
        """Discover registered user-scoped events, descriptions and typed filter fields."""
        return {"events":await discover_owned(owner,query)}

    @tool
    async def prepare_event_workflow(event_type:str,filters:list[EventFilter],objective:str,phases:list[native.DispatchPhase],include_event_file:bool=False)->dict:
        """Prepare an inert one-shot workflow draft on a discovered event. Use typed filters only.
        For external.webhook.received or mcp.resource.changed use the exact required equality filter returned by discovery; never invent a source or watch. MCP changes are observed snapshots, not a complete event history.
        Specify required artifact names or exact answers. Set include_event_file only if the user
        explicitly requests reading the triggering upload/generated file; it becomes the sole origin
        attachment and the first phase must inspect it. Do not guess a filename or ID. For deterministic
        inspection use an origin.artifacts[0].id binding. Never claim activation until the user explicitly confirms the exact draft ID.
        Drafts expire in one hour.
        """
        try:
            if claim is not None:
                claim("event")
            plan=native.WorkflowPlan(objective=objective,phases=phases,conversation_id=conversation_id,request_id=request_id)
            return await create_draft(owner=owner,session_hash=session_hash,plan=plan,event_type=event_type,
                                      filters=[f.model_dump() for f in filters],include_event_file=include_event_file)
        except Exception:
            raise ToolException("Event draft unavailable or unsupported; no subscription activated") from None

    prepare_event_workflow.handle_tool_error=True
    result=[discover_events,prepare_event_workflow]
    cid=confirmation_id(message)
    if cid:
        @tool
        async def confirm_event_workflow()->dict:
            """Activate only the specific persisted event draft explicitly confirmed in this user turn."""
            try:
                if claim is not None:
                    claim("event")
                return await confirm(owner=owner,session_hash=session_hash,subscription_id=cid)
            except Exception:
                raise ToolException("Event confirmation unavailable; inspect persisted state") from None
        confirm_event_workflow.handle_tool_error=True
        result=[discover_events,confirm_event_workflow]
    return result
