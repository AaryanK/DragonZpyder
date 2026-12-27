"""Owner-scoped interface to Hatchet 1.x native cron triggers.

Hatchet calculates all fire times and supplies a run identity. PostgreSQL
stores only application grants and a dispatch fence. Each occurrence invokes
the existing finite workflow path and its independent metered parent budget.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hmac
import json
import os
import re
from uuid import UUID, uuid5

import httpx
from service_trace_hooks import traced_operation,outbound_trace_headers
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from . import native_workflows as native

router = APIRouter(tags=["native-cron"])
_ready = False


def enabled():
    return native.enabled() and os.getenv("DRAGONZPYDER_NATIVE_CRON_ENABLED") == "1"


def ready():
    return enabled() and _ready


async def prepare():
    global _ready
    _ready = False
    if not enabled():
        return
    try:
        async with asyncio.timeout(10):
            async with native._conversation_db() as db:
                async with db.transaction():
                    await db.execute("SET LOCAL lock_timeout = '3s'")
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))", "dz-native-cron-v1")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_native_crons (
                        id uuid PRIMARY KEY, owner_id text NOT NULL, session_hash text NOT NULL,
                        request_id uuid NOT NULL, plan jsonb NOT NULL, expression text NOT NULL,
                        provider_id text, state text NOT NULL, expires_at timestamptz NOT NULL,
                        max_runs integer NOT NULL, claimed_runs integer NOT NULL DEFAULT 0,
                        last_goal_id uuid, created_at timestamptz NOT NULL DEFAULT now(),
                        UNIQUE(owner_id,request_id))""")
                    await db.execute("ALTER TABLE dz_native_crons ALTER COLUMN expires_at DROP NOT NULL, ALTER COLUMN max_runs DROP NOT NULL")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_native_cron_runs (
                        cron_id uuid NOT NULL REFERENCES dz_native_crons(id), run_id uuid NOT NULL,
                        state text NOT NULL, goal_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
                        PRIMARY KEY(cron_id,run_id))""")
                    await db.execute("CREATE INDEX IF NOT EXISTS dz_native_cron_runs_goal ON dz_native_cron_runs(goal_id)")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_native_cron_observations (
                        cron_id uuid NOT NULL REFERENCES dz_native_crons(id) ON DELETE CASCADE,
                        key_digest text NOT NULL, goal_id uuid NOT NULL, PRIMARY KEY(cron_id,key_digest))""")
        _ready = True
    except Exception:
        pass


def require_ready():
    if not ready():
        raise HTTPException(503, "Native cron unavailable")
    native.require_gate()


def validate_limits(max_runs,days):
    """None is an explicit unbounded lifetime/count; finite values fit storage."""
    if max_runs is not None and (type(max_runs) is not int or not 1<=max_runs<=2147483647):
        raise ValueError("Invalid run limit")
    if days is not None and (type(days) is not int or not 1<=days<=36500):
        raise ValueError("Invalid schedule duration")


def expression_envelope(expression):
    # This is an input/cost envelope, not a cron parser or a scheduler.
    # Hatchet performs semantic cron validation and calculates all due times.
    fields = expression.strip().split()
    if len(expression)>128 or len(fields) != 5 or not re.fullmatch(r"[0-9*/,-]+(?: [0-9*/,-]+){4}", " ".join(fields)):
        raise ValueError("Use a five-field numeric UTC cron expression")
    return " ".join(fields)


class CronInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cron_id: UUID


class CronWake(CronInput):
    run_id: UUID


def occurrence_request_id(cron_id, run_id):
    return uuid5(cron_id, "hatchet-run:" + str(run_id))


def make_cron_task(hatchet):
    @hatchet.task(name="dragonzpyder-native-cron", input_validator=CronInput,
                  concurrency=2, retries=2, execution_timeout=timedelta(minutes=2))
    @traced_operation("worker.cron.wake")
    async def run(input: CronInput, ctx):
        endpoint, token = native._worker_endpoint()
        endpoint = endpoint.removesuffix("/native-workflow/wake") + "/native-cron/wake"
        run_id = UUID(str(ctx.workflow_run_id))
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as http:
            response = await http.post(endpoint, json={"cron_id":str(input.cron_id), "run_id":str(run_id)},
                headers={"Authorization":"Bearer "+token,**outbound_trace_headers()}, timeout=90)
            if response.status_code != 200 or len(response.content)>8000:
                raise RuntimeError("Cron occurrence outcome unavailable")
            return response.json()
    return run


@asynccontextmanager
async def cron_lock(db, cron_id):
    key = "dz-native-cron:" + str(cron_id)
    if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))", key):
        raise HTTPException(409, "Cron operation already in progress")
    try:
        yield
    finally:
        await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))", key)


def public(row):
    plan=native.as_json(row["plan"])
    return {"cron_id":str(row["id"]), "hatchet_cron_id":row["provider_id"],"objective":plan["objective"],"phases":plan["phases"],
        "state":row["state"], "expression_utc":row["expression"], "max_runs":row["max_runs"],
        "claimed_runs":row["claimed_runs"], "expires_at":row["expires_at"].isoformat() if row["expires_at"] is not None else None,
        "last_goal_id":str(row["last_goal_id"]) if row["last_goal_id"] else None}


async def status(owner, cron_id):
    async with native._conversation_db() as db:
        row = await db.fetchrow("SELECT * FROM dz_native_crons WHERE owner_id=$1 AND id=$2",owner,cron_id)
        if row is None:
            raise HTTPException(404,"Cron not found")
        return public(row)


async def create(*,owner,session_hash,plan,expression,max_runs,days):
    require_ready()
    expression = expression_envelope(expression)
    validate_limits(max_runs,days)
    native.trigger_scope(plan)
    if plan.include_event_context or plan.event_context is not None or plan.event_file_inspection:
        raise ValueError("Native event context requires an event subscription")
    if plan.start_at is not None:
        raise ValueError("Hatchet owns cron timing")
    native.require_acceptance(plan)
    frozen = native.validate_plan(plan)
    await native.verify_authority(owner,session_hash)
    cid = native.objective_id(owner,plan.request_id)
    async with native._conversation_db() as db:
        async with cron_lock(db,cid):
            async with db.transaction():
                await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-cron-owner:"+owner)
                await native._require_conversation(db,user=owner,conversation_id=plan.conversation_id)
                existing = await db.fetchrow("SELECT * FROM dz_native_crons WHERE id=$1 AND owner_id=$2",cid,owner)
                if existing is not None:
                    # Never repeat an ambiguous provider create.
                    return public(existing)
                await db.execute("""INSERT INTO dz_native_crons
                    (id,owner_id,session_hash,request_id,plan,expression,state,expires_at,max_runs)
                    VALUES($1,$2,$3,$4,$5::jsonb,$6,'preparing',$7,$8)""",
                    cid,owner,session_hash,plan.request_id,json.dumps(frozen),expression,
                    datetime.now(timezone.utc)+timedelta(days=days) if days is not None else None,max_runs)
            try:
                from hatchet_sdk import Hatchet
                cron = await make_cron_task(Hatchet()).aio_create_cron(
                    cron_name="dz-"+str(cid),expression=expression,input=CronInput(cron_id=cid))
                provider_id = str(UUID(str(cron.metadata.id)))
                row = await db.fetchrow("""UPDATE dz_native_crons SET provider_id=$2,state='active'
                    WHERE id=$1 AND state='preparing' RETURNING *""",cid,provider_id)
                if row is None:
                    raise RuntimeError("Cron registration not committed")
            except Exception:
                row = await db.fetchrow("""UPDATE dz_native_crons SET state='uncertain'
                    WHERE id=$1 AND state='preparing' RETURNING *""",cid)
                if row is None:
                    raise
            return public(row)


async def claim_observation(db, *, owner, goal_id, key):
    """Claim one stable observed identity before an effect, across cron runs.

    Same-goal recovery can resume its durable chain; other occurrences skip it.
    A claimed key is never released on an ambiguous effect.
    """
    from hashlib import sha256
    cid=await db.fetchval("""SELECT c.id FROM dz_native_crons c JOIN dz_native_cron_runs r ON r.cron_id=c.id
        WHERE c.owner_id=$1 AND r.goal_id=$2""",owner,goal_id)
    if cid is None:
        raise PermissionError("Cron observation has no authorized occurrence")
    digest=sha256(json.dumps([str(cid),key],separators=(",",":")).encode()).hexdigest()
    return bool(await db.fetchval("""INSERT INTO dz_native_cron_observations(cron_id,key_digest,goal_id)
        SELECT id,$3,$4 FROM dz_native_crons WHERE id=$1 AND owner_id=$2
        ON CONFLICT (cron_id,key_digest) DO UPDATE SET goal_id=EXCLUDED.goal_id
        WHERE dz_native_cron_observations.goal_id=EXCLUDED.goal_id
        RETURNING TRUE""",cid,owner,digest,goal_id))


async def delete_provider(row):
    # A stopped local grant remains stopped even if remote deletion is uncertain.
    if not row["provider_id"]:
        return False
    try:
        from hatchet_sdk import Hatchet
        await Hatchet().cron.aio_delete(cron_id=row["provider_id"])
        return True
    except Exception:
        return False


async def cancel(owner,cron_id):
    async with native._conversation_db() as db:
        async with cron_lock(db,cron_id):
            row=await db.fetchrow("""UPDATE dz_native_crons SET state='cancelled'
                WHERE owner_id=$1 AND id=$2 RETURNING *""",owner,cron_id)
            if row is None:
                raise HTTPException(404,"Cron not found")
            removed=await delete_provider(row)
            return {**public(row),"hatchet_delete_confirmed":removed,"inflight_work_may_continue":True}


async def dispatch(cron_id,run_id,http,*,owner=None):
    require_ready()
    async with native._conversation_db() as db:
        async with cron_lock(db,cron_id):
            row=await db.fetchrow("SELECT * FROM dz_native_crons WHERE id=$1",cron_id)
            if row is None or (owner is not None and row["owner_id"]!=owner):
                return {"state":"not_found"}
            prior=await db.fetchrow("SELECT state,goal_id FROM dz_native_cron_runs WHERE cron_id=$1 AND run_id=$2",cron_id,run_id)
            if prior:
                return {"state":prior["state"],"goal_id":str(prior["goal_id"])}
            if row["state"]!="active":
                if row["state"] in ("cancelled","expired","exhausted","revoked","uncertain"):
                    await delete_provider(row)
                return {"state":row["state"]}
            expired=row["expires_at"] is not None and row["expires_at"]<=datetime.now(timezone.utc)
            exhausted=row["max_runs"] is not None and row["claimed_runs"]>=row["max_runs"]
            if expired or exhausted:
                state="expired" if expired else "exhausted"
                await db.execute("UPDATE dz_native_crons SET state=$2 WHERE id=$1",cron_id,state)
                await delete_provider(row)
                return {"state":state}
            try:
                if row["expires_at"] is None:
                    await native.verify_authority(row["owner_id"],row["session_hash"],allow_expired=True)
                else:
                    await native.verify_authority(row["owner_id"],row["session_hash"])
            except PermissionError:
                await db.execute("UPDATE dz_native_crons SET state='revoked' WHERE id=$1",cron_id)
                await delete_provider(row)
                return {"state":"revoked"}
            if row["last_goal_id"]:
                previous=await db.fetchval("SELECT state FROM dz_native_workflows WHERE goal_id=$1 AND owner_id=$2",row["last_goal_id"],row["owner_id"])
                if previous in ("preparing","active","inflight","uncertain") or previous is None:
                    return {"state":"previous_occurrence_unresolved"}
            rid=occurrence_request_id(cron_id,run_id)
            goal=native.objective_id(row["owner_id"],rid)
            plan=native.WorkflowPlan.model_validate(native.as_json(row["plan"])).model_copy(update={"request_id":rid})
            async with db.transaction():
                await db.execute("""INSERT INTO dz_native_cron_runs(cron_id,run_id,state,goal_id)
                    VALUES($1,$2,'claimed',$3)""",cron_id,run_id,goal)
                await db.execute("""UPDATE dz_native_crons SET claimed_runs=claimed_runs+1,last_goal_id=$2
                    WHERE id=$1""",cron_id,goal)
            try:
                receipt=await native.schedule(owner=row["owner_id"],session_hash=row["session_hash"],plan=plan,http=http,trigger_fired=True,
                    **({"trigger_grant_kind":"cron"} if row["expires_at"] is None else {}))
                state="scheduled" if receipt.get("state") in ("scheduled","active","inflight","completed") else "uncertain"
            except Exception:
                state="uncertain"
            await db.execute("UPDATE dz_native_cron_runs SET state=$3 WHERE cron_id=$1 AND run_id=$2",cron_id,run_id,state)
            if state=="uncertain":
                await db.execute("UPDATE dz_native_crons SET state='uncertain' WHERE id=$1",cron_id)
                await delete_provider(row)
            elif row["max_runs"] is not None and row["claimed_runs"]+1>=row["max_runs"]:
                await db.execute("UPDATE dz_native_crons SET state='exhausted' WHERE id=$1",cron_id)
                await delete_provider(row)
            return {"state":state,"goal_id":str(goal)}


@router.post("/internal/agents/native-cron/wake")
async def wake(payload:CronWake,request:Request):
    token=os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
    if len(token)<40 or not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+token):
        raise HTTPException(403,"Dedicated workflow worker required")
    return await dispatch(payload.cron_id,payload.run_id,request.app.state.http)


@router.get("/v2/personal/crons")
async def list_crons(request:Request,offset:int=Query(0,ge=0)):
    owner=await native._owner(request,changing=False)
    async with native._conversation_db() as db:
        rows=await db.fetch("SELECT * FROM dz_native_crons WHERE owner_id=$1 ORDER BY created_at DESC,id LIMIT 101 OFFSET $2",owner,offset)
    return {"crons":[public(row) for row in rows[:100]],"next_offset":offset+100 if len(rows)>100 else None}


@router.get("/v2/personal/crons/{cron_id}")
async def read_cron(cron_id:UUID,request:Request):
    return await status(await native._owner(request,changing=False),cron_id)


class ManualRun(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id:UUID


async def run_now(owner,cron_id,request_id,http):
    """Real immediate occurrence of an already approved cron, not a dry run.

    Uses the same claim, quota, condition, effect and budget fences as Hatchet.
    The caller must be authenticated and explicitly authorize a real run.
    """
    rid=uuid5(cron_id,"manual-run:"+str(request_id))
    receipt=await dispatch(cron_id,rid,http,owner=owner)
    if receipt["state"]=="not_found":
        raise HTTPException(404,"Cron not found")
    return {"cron_id":str(cron_id),**receipt}


@router.post("/v2/personal/crons/{cron_id}/run-now")
async def manual_run(cron_id:UUID,payload:ManualRun,request:Request):
    return await run_now(await native._owner(request,changing=True),cron_id,payload.request_id,request.app.state.http)


@router.post("/v2/personal/crons/{cron_id}/cancel")
async def stop_cron(cron_id:UUID,request:Request):
    return await cancel(await native._owner(request,changing=True),cron_id)


def tools(*,owner,session_hash,conversation_id,request_id,grant,prepare_draft=None,claim=None,
          mcp_connection_ids=(),client_surface=None,appearance_ready=False,client_timezone=None,
          media_allowed=False,computer_allowed=False,authorize_activation=None):
    from langchain_core.tools import tool,ToolException

    @tool
    async def schedule_cron_workflow(objective:str, phases:list[native.DispatchPhase],
                                     expression_utc:str,max_runs:int|None=None,days:int|None=None)->dict:
        """Propose or create a native Hatchet recurring cron in UTC on explicit user request.
        Use the exact UTC cadence (including DST limitations). Set max_runs=null for no run-count limit and days=null for no expiry, unless the user requests a finite bound. Indefinite grants always require exact confirmation; explicit session revocation still stops them.
        If existing explicit authority is absent, the backend creates an inert draft for
        exact user confirmation. Never convert an indefinite request to a limited one silently.
        Selected private connectors and native mutations require deterministic chains
        and exact user confirmation of the schedule. Computer and media
        require explicit deterministic steps, reviewed resource scope and normal
        per-occurrence admission. No initial attached files in this trigger path.
        Each phase requires artifacts, exact answer, or required deterministic receipts.
        """
        direct=grant is not None and (max_runs,days)==grant
        if not direct and prepare_draft is None:
            raise ToolException("Explicit matching run count and duration required")
        try:
            require_ready()
            await native.verify_authority(owner,session_hash)
            expression=expression_envelope(expression_utc)
            validate_limits(max_runs,days)
            plan=native.WorkflowPlan(objective=objective,phases=phases,conversation_id=conversation_id,request_id=request_id,
                mcp_connection_ids=list(mcp_connection_ids),client_surface=client_surface,client_timezone=client_timezone,
                allow_appearance=bool(appearance_ready and native.uses_appearance(phases)),
                allow_media=bool(media_allowed and native.uses_media(phases)),
                allow_computer=bool(computer_allowed and native.uses_computer_steps(phases)))
            if native.trigger_scope(plan):
                direct=False
                if prepare_draft is None:
                    raise ValueError("Exact recurring mutation or connector confirmation required")
            native.require_acceptance(plan)
            native.validate_plan(plan)
            if claim is not None:
                claim("cron")
            if not direct:
                return await prepare_draft("cron",plan,cron={"expression_utc":expression,"max_runs":max_runs,"days":days})
            if authorize_activation is not None:
                await authorize_activation("cron",request_id,"create")
            return await create(owner=owner,session_hash=session_hash,plan=plan,
                                expression=expression,max_runs=max_runs,days=days)
        except ToolException:
            raise
        except Exception:
            raise ToolException("Cron registration or proposal unavailable; inspect persisted state before retrying") from None

    @tool
    async def inspect_cron_workflow(cron_id:str)->dict:
        """Read persisted status for an owned native Hatchet cron."""
        try:
            return await status(owner,UUID(cron_id))
        except Exception:
            raise ToolException("Cron status unavailable") from None

    for t in (schedule_cron_workflow,inspect_cron_workflow):
        t.handle_tool_error=True
    return [schedule_cron_workflow,inspect_cron_workflow] if grant is not None or prepare_draft is not None else [inspect_cron_workflow]
