"""Generic typed native Hatchet events; formerly the Library-only adapter.
Hatchet owns delivery and wake execution; the API owns event provenance, grants,
filter evaluation and the existing metered native workflow executor.
"""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
import os
import re
from typing import Literal
from uuid import UUID, uuid5, NAMESPACE_URL

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from . import native_workflows as native
from .event_registry import discover, validate_data, validate_filters, matches, EventFilter, supports_api_context

router=APIRouter(tags=["native-events"])
EVENT_KEY="dragonzpyder.native.event.v1"
_ready=False
log=logging.getLogger(__name__)
current_event_lineage=ContextVar("event_lineage",default=())
MAX_EVENT_CHAIN=16  # Bound causal chains, not subscription lifetime.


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
                    await db.execute("ALTER TABLE dz_event_subscriptions ADD COLUMN IF NOT EXISTS max_runs integer NOT NULL DEFAULT 1")
                    await db.execute("ALTER TABLE dz_event_subscriptions ADD COLUMN IF NOT EXISTS claimed_runs integer NOT NULL DEFAULT 0")
                    await db.execute("ALTER TABLE dz_event_subscriptions ADD COLUMN IF NOT EXISTS duration_days integer DEFAULT 30")
                    await db.execute("ALTER TABLE dz_event_subscriptions ALTER COLUMN expires_at DROP NOT NULL, ALTER COLUMN max_runs DROP NOT NULL")
                    await db.execute("UPDATE dz_event_subscriptions SET claimed_runs=1 WHERE event_id IS NOT NULL AND claimed_runs=0")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_deliveries (
                        subscription_id uuid NOT NULL REFERENCES dz_event_subscriptions(id) ON DELETE CASCADE,
                        event_id uuid NOT NULL, goal_id uuid NOT NULL, state text NOT NULL,
                        PRIMARY KEY(subscription_id,event_id))""")
                    await db.execute("CREATE INDEX IF NOT EXISTS dz_event_deliveries_goal ON dz_event_deliveries(goal_id)")
                    await db.execute("""CREATE INDEX IF NOT EXISTS dz_event_sub_owner_type
                        ON dz_event_subscriptions(owner_id,event_type,activated_at) WHERE state='active'""")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_outbox (
                        event_id uuid PRIMARY KEY, owner_id text NOT NULL, event_type text NOT NULL,
                        subject uuid NOT NULL, data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                        sent_at timestamptz, retry_at timestamptz NOT NULL DEFAULT now(), attempts integer NOT NULL DEFAULT 0)""")
                    await db.execute("ALTER TABLE dz_event_outbox ADD COLUMN IF NOT EXISTS event_lineage uuid[] NOT NULL DEFAULT '{}'::uuid[]")
                    await db.execute("ALTER TABLE dz_event_outbox ADD COLUMN IF NOT EXISTS dispatch_done boolean")
                    await db.execute("UPDATE dz_event_outbox SET dispatch_done=(sent_at IS NOT NULL) WHERE dispatch_done IS NULL")
                    await db.execute("ALTER TABLE dz_event_outbox ALTER COLUMN dispatch_done SET DEFAULT FALSE, ALTER COLUMN dispatch_done SET NOT NULL")
                    await db.execute("""CREATE INDEX IF NOT EXISTS dz_event_outbox_pending
                        ON dz_event_outbox(retry_at) WHERE NOT dispatch_done""")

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
    return await db.fetchval("""INSERT INTO dz_event_outbox(event_id,owner_id,event_type,subject,data,event_lineage)
        SELECT $1,$2,$3,$4,$5::jsonb,$6 WHERE EXISTS (
          SELECT 1 FROM dz_event_subscriptions WHERE owner_id=$2 AND event_type=$3
          AND state='active' AND (expires_at IS NULL OR expires_at>clock_timestamp()))
        ON CONFLICT DO NOTHING RETURNING event_id""",eid,owner,event_type,subject,json.dumps(data),list(current_event_lineage.get()))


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
    """Submit opaque outbox IDs to the existing durable Hatchet wake task.

    Use the same typed named-task transport as native workflow dispatch. The
    outbox remains the event source of truth; the worker still accepts the
    historical event key for already-submitted events. A lost acknowledgment
    leaves the row eligible for the existing retry/atomic claim path.
    """
    if not ready():
        return 0
    async with native._conversation_db() as db:
        rows=await db.fetch("""WITH due AS (
            SELECT event_id FROM dz_event_outbox WHERE NOT dispatch_done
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
                task=make_event_task(Hatchet())
                await task.aio_run_no_wait(input=EventWake(event_id=row["event_id"]))
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_event_outbox SET sent_at=now() WHERE event_id=$1",row["event_id"])
            sent+=1
        except Exception as exc:
            # Do not log SDK exception text, which can contain credentials,
            # connection strings, request data or untrusted provider content.
            log.warning("Native event wake submission unconfirmed event_id=%s error_type=%s",
                        row["event_id"],type(exc).__name__)
    return sent

class EventWake(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:UUID


class EventReceipt(BaseModel):
    """Bound the worker result to the native event dispatch contract."""
    model_config = ConfigDict(extra="forbid", strict=True)
    state: Literal["processed", "unknown_event"]
    scheduled: int = Field(default=0, ge=0)


def make_event_task(hatchet):
    @hatchet.task(name="dragonzpyder-native-event",on_events=[EVENT_KEY],
                  input_validator=EventWake,concurrency=2,retries=2,execution_timeout=timedelta(minutes=3))
    async def run(input:EventWake,ctx) -> EventReceipt:
        endpoint,token=native._worker_endpoint()
        endpoint=endpoint.removesuffix("/native-workflow/wake")+"/native-event/wake"
        async with httpx.AsyncClient(trust_env=False,follow_redirects=False) as http:
            response=await http.post(endpoint,json={"event_id":str(input.event_id)},
                headers={"Authorization":"Bearer "+token},timeout=120)
            if response.status_code!=200 or len(response.content)>8000:
                log.warning("Native event wake response unconfirmed event_id=%s status=%d",
                            input.event_id,response.status_code)
                raise RuntimeError("Native event wake unconfirmed")
            try:
                return EventReceipt.model_validate_json(response.content)
            except ValueError:
                raise RuntimeError("Invalid native event receipt") from None
    return run


def public(row):
    plan=native.as_json(row["plan"])
    return {"subscription_id":str(row["id"]),"state":row["state"],"event_type":row["event_type"],
        "filters":native.as_json(row["filters"]),"objective":plan["objective"],"phases":plan["phases"],
        "include_event_file":row["include_event_file"],"include_event_context":plan.get("include_event_context",False),
        "delay_seconds":plan.get("start_after_seconds"),
        "expires_at":row["expires_at"].isoformat() if row["expires_at"] is not None else None,"goal_id":str(row["goal_id"]) if row["goal_id"] else None,
        "max_runs":row["max_runs"],"claimed_runs":row["claimed_runs"],
        "duration_days":row["duration_days"],
        "authorization":"persistent_trigger_grant" if row["duration_days"] is None else "one_run_original_session" if row["max_runs"]==1 else "bounded_runs_original_session"}


async def status(owner,subscription_id):
    async with native._conversation_db() as db:
        row=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND id=$2",owner,subscription_id)
        if row is None:
            raise HTTPException(404,"Event subscription not found")
        result=public(row)
        deliveries=await db.fetch("""SELECT d.event_id,d.goal_id,d.state FROM dz_event_deliveries d
            JOIN dz_event_subscriptions s ON s.id=d.subscription_id
            WHERE s.owner_id=$1 AND s.id=$2 LIMIT 10""",owner,subscription_id)
        return {**result,"deliveries":[{"event_id":str(d["event_id"]),"goal_id":str(d["goal_id"]),
            "state":d["state"]} for d in deliveries]}


async def create_draft(*,owner,session_hash,plan,event_type,filters,include_event_file=False,max_runs=1,days=None):
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    native.require_gate()
    await native.verify_authority(owner,session_hash)
    if plan.start_at is not None:
        raise ValueError("Event owns start timing")
    native.trigger_scope(plan)
    if plan.include_event_context and not supports_api_context(event_type):
        raise ValueError("This event does not expose classified HTTP context")
    if any(p.tool_chain and p.tool_chain.monitor_key for p in plan.phases):
        raise ValueError("Event delivery already has a unique identity; monitor_key requires cron")
    from .hatchet_cron import validate_limits
    validate_limits(max_runs,days)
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
            existing=await db.fetchrow("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND id=$2",owner,sid)
            if existing:
                if native.as_json(existing["plan"])!=frozen or existing["event_type"]!=event_type or native.as_json(existing["filters"])!=filters or existing["include_event_file"]!=include_event_file or existing["max_runs"]!=max_runs or existing["duration_days"]!=days:
                    raise HTTPException(409,"Event draft request identity conflict")
                return public(existing)
            row=await db.fetchrow("""INSERT INTO dz_event_subscriptions
                (id,owner_id,request_id,plan,event_type,filters,include_event_file,max_runs,duration_days,state,expires_at)
                VALUES($1,$2,$3,$4::jsonb,$5,$6::jsonb,$7,$8,$9,'draft',now()+interval '1 hour') RETURNING *""",
                sid,owner,plan.request_id,json.dumps(frozen),event_type,json.dumps(filters),include_event_file,max_runs,days)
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
            row=await db.fetchrow("""UPDATE dz_event_subscriptions SET state='active',session_hash=$3,
                activated_at=clock_timestamp(),expires_at=CASE WHEN duration_days IS NULL THEN NULL ELSE clock_timestamp()+make_interval(days=>duration_days) END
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
        if event.get("dispatch_done"):
            return {"state":"processed","scheduled":0}
        lineage=tuple(event.get("event_lineage") or ())
        data=validate_data(event["event_type"],native.as_json(event["data"]),delivery=True)
        rows=await db.fetch("""SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 AND event_type=$2
            AND state='active' AND activated_at<=$3 AND (expires_at IS NULL OR expires_at>now())
            ORDER BY activated_at""",
            event["owner_id"],event["event_type"],event["created_at"])
    scheduled=0
    for row in rows:
        if row["id"] in lineage or len(lineage)>=MAX_EVENT_CHAIN:
            continue
        if not matches(event["event_type"],data,native.as_json(row["filters"])):
            continue
        owner=row["owner_id"]
        try:
            if row["expires_at"] is None:
                await native.verify_authority(owner,row["session_hash"],allow_expired=True)
            else:
                await native.verify_authority(owner,row["session_hash"])
        except PermissionError:
            async with native._conversation_db() as db:
                await db.execute("UPDATE dz_event_subscriptions SET state='revoked' WHERE id=$1 AND state='active'",row["id"])
            continue
        rid=uuid5(row["id"],"native-event:"+str(event_id))
        goal=native.objective_id(owner,rid)
        async with native._conversation_db() as db:
            # Lock and reserve one occurrence in the same statement. Replayed
            # events cannot consume another slot or dispatch a duplicate goal.
            claimed=await db.fetchval("""WITH eligible AS (
                SELECT id FROM dz_event_subscriptions WHERE id=$1 AND owner_id=$4
                AND state='active' AND (expires_at IS NULL OR expires_at>now())
                AND (max_runs IS NULL OR claimed_runs<max_runs) FOR UPDATE
            ), delivery AS (
                INSERT INTO dz_event_deliveries(subscription_id,event_id,goal_id,state)
                SELECT id,$2,$3,'claimed' FROM eligible ON CONFLICT DO NOTHING RETURNING subscription_id
            )
            UPDATE dz_event_subscriptions s SET claimed_runs=claimed_runs+1,
                state=CASE WHEN max_runs IS NOT NULL AND claimed_runs+1>=max_runs THEN 'claimed' ELSE 'active' END,
                event_id=$2,goal_id=$3 FROM delivery
                WHERE s.id=delivery.subscription_id RETURNING s.id""",row["id"],event_id,goal,owner)
        if claimed is None:
            continue
        try:
            plan=native.WorkflowPlan.model_validate(native.as_json(row["plan"])).model_copy(update={"request_id":rid})
            if plan.include_event_context:
                plan=plan.model_copy(update={"event_context":{"event_type":event["event_type"],"data":data}})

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
                plan=plan.model_copy(update={"attachment_ids":[event["subject"]],"phases":[first,*plan.phases[1:]],"event_file_inspection":True})
            receipt=await native.schedule(owner=owner,session_hash=row["session_hash"],plan=plan,http=http,trigger_fired=True,event_lineage=(*lineage,row["id"]),trigger_occurred_at=event["created_at"],
                **({"trigger_grant_kind":"event"} if row["expires_at"] is None else {}))
            state="scheduled" if receipt.get("state") in ("scheduled","active","inflight","completed") else "uncertain"
        except Exception as exc:
            log.warning("Native event workflow scheduling unconfirmed event_id=%s error_type=%s",
                        event_id,type(exc).__name__)
            state="uncertain"
        async with native._conversation_db() as db:
            async with db.transaction():
                await db.execute("""UPDATE dz_event_deliveries SET state=$3
                    WHERE subscription_id=$1 AND event_id=$2 AND state='claimed'""",row["id"],event_id,state)
                # Pause on ambiguity; never reset a cancelled/revoked subscription.
                await db.execute("""UPDATE dz_event_subscriptions SET state=$2
                    WHERE id=$1 AND owner_id=$3 AND (state='claimed' AND goal_id=$4
                    OR $2='uncertain' AND state IN ('active','claimed','scheduled'))""",
                    row["id"],state,owner,goal)
                await db.execute("UPDATE dz_event_outbox SET attempts=0 WHERE event_id=$1",event_id)
        scheduled+=state=="scheduled"
    async with native._conversation_db() as db:
        await db.execute("UPDATE dz_event_outbox SET dispatch_done=TRUE,data=data-'context' WHERE event_id=$1",event_id)
    return {"state":"processed","scheduled":scheduled}

@router.post("/internal/agents/native-event/wake")
async def wake(payload:EventWake,request:Request):
    token=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
    if len(token)<40 or not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+token):
        raise HTTPException(403,"Dedicated workflow worker required")
    return await dispatch(payload.event_id,request.app.state.http)


@router.get("/v2/personal/events")
async def list_events(request:Request,query:str=""):
    await native._owner(request,changing=False)
    return {"events":discover(query) if ready() else []}


@router.get("/v2/personal/event-subscriptions")
async def list_subscriptions(request:Request,offset:int=Query(0,ge=0)):
    owner=await native._owner(request,changing=False)
    if not ready():
        raise HTTPException(503,"Native events unavailable")
    async with native._conversation_db() as db:
        rows=await db.fetch("SELECT * FROM dz_event_subscriptions WHERE owner_id=$1 ORDER BY created_at DESC,id LIMIT 101 OFFSET $2",owner,offset)
    return {"subscriptions":[public(row) for row in rows[:100]],"next_offset":offset+100 if len(rows)>100 else None}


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
    return await cancel_owned(owner,subscription_id)


async def cancel_owned(owner,subscription_id):
    """Cancel only an owner-scoped unclaimed subscription."""
    async with native._conversation_db() as db:
        row=await db.fetchrow("""UPDATE dz_event_subscriptions SET state='cancelled'
            WHERE owner_id=$1 AND id=$2 AND state IN ('draft','active','claimed','scheduled','uncertain') RETURNING *""",owner,subscription_id)
    return public(row) if row else {"state":"not_cancellable"}


def tools(*,owner,session_hash,conversation_id,request_id,message,claim=None,
          mcp_connection_ids=(),client_surface=None,appearance_ready=False,client_timezone=None,
          media_allowed=False,computer_allowed=False,authorize_activation=None):
    from langchain_core.tools import tool,ToolException

    @tool
    async def discover_events(query:str="")->dict:
        """Discover registered user-scoped events, descriptions and typed filter fields."""
        return {"events":discover(query)}

    @tool
    async def prepare_event_workflow(event_type:str,filters:list[EventFilter],objective:str,phases:list[native.DispatchPhase],include_event_file:bool=False,max_runs:int|None=1,days:int|None=None,include_event_context:bool=False,delay_seconds:int|None=None)->dict:
        """Prepare an inert workflow draft on a discovered event. Use typed filters only.
        max_runs=1 is one-shot; set max_runs=null for every matching event and days=null for no expiry.
        Exact confirmation is mandatory; explicit session revocation still stops the grant.
        For a delayed event start use delay_seconds (1 to 86400); omit for immediate execution.
        For a contextual HTTP workflow set include_event_context=true only when the discovered event supports it and the user requests using its resource details. The exact grant is shown before confirmation. Context is bounded classified metadata, not complete request/response bodies. In a chain bind origin.event.data.context.response or request using source=origin and path=["event","data","context","response",...]; missing paths fail closed. The agent receives it as untrusted data.
        Specify required artifact names or exact answers. A chain that publishes an artifact must use expected_answer=null unless the user specified an actual scalar result and the chain selects it. Never invent prose acknowledgements as exact required answers. Set include_event_file only if the user
        explicitly requests reading the triggering upload/generated file; it becomes the sole origin
        attachment and the first phase must inspect it. Do not guess a filename or ID. For deterministic
        inspection use an origin.artifacts[0].id binding. Never claim activation until the user explicitly confirms the exact draft ID.
        Drafts expire in one hour.
        """
        try:
            if claim is not None:
                claim("event")
            normalized=[]
            for phase in phases:
                if (phase.tool_chain is not None and (phase.required_artifact_names or phase.required_tool_steps)
                        and phase.expected_answer is not None and phase.expected_answer not in message
                        and phase.tool_chain.result.source in {step.id for step in phase.tool_chain.steps}
                        and phase.tool_chain.result.path == []
                        and not phase.expected_answer.lstrip().startswith(("{","["))):
                    phase=phase.model_copy(update={"expected_answer":None})
                normalized.append(phase)
            plan=native.WorkflowPlan(objective=objective,phases=normalized,conversation_id=conversation_id,request_id=request_id,
                include_event_context=include_event_context,start_after_seconds=delay_seconds,
                mcp_connection_ids=list(mcp_connection_ids),client_surface=client_surface,client_timezone=client_timezone,
                allow_appearance=bool(appearance_ready and native.uses_appearance(phases)),
                allow_media=bool(media_allowed and native.uses_media(phases)),
                allow_computer=bool(computer_allowed and native.uses_computer_steps(phases)))
            if authorize_activation is not None:
                await authorize_activation("event",request_id,"draft")
            return await create_draft(owner=owner,session_hash=session_hash,plan=plan,event_type=event_type,
                                      filters=[f.model_dump() for f in filters],include_event_file=include_event_file,max_runs=max_runs,days=days)
        except native.WorkflowPlanRejected as exc:
            raise ToolException("Event draft rejected: "+exc.code+"; no subscription activated. Use null expected_answer for artifact/receipt-only deterministic work.") from None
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
                if authorize_activation is not None:
                    await authorize_activation("event",cid,"confirm")
                return await confirm(owner=owner,session_hash=session_hash,subscription_id=cid)
            except Exception:
                raise ToolException("Event confirmation unavailable; inspect persisted state") from None
        confirm_event_workflow.handle_tool_error=True
        result=[discover_events,confirm_event_workflow]
    return result
