"""External caller durable authority adapter for the shared Hatchet task.

The caller's MCP renewal tool is an operator-configured authorization service,
not a model tool. It returns a short-lived token for an exact immutable plan.
The native chain executor supplies the deterministic step semantics; the
separate service-principal ledger prevents access to Personal user storage.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
import hmac
import json
import os
from urllib.parse import urlsplit
from uuid import UUID,uuid5,NAMESPACE_URL

from fastapi import APIRouter,Header,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field

from .external_callers import (authenticate,profiles,database,digest,CallerProfile,
                               delegation_headers,redact_delegation)
from .capability_hub import WorkflowContract,with_workflow_contract
from .workflow_chains import (ToolChain,validate_chain,execute_chain,legacy_workflow_contracts,
                              ChainFailure,ChainRejected,ChainOutcomeUnconfirmed,packed)
from .mcp_broker import (McpGrant,discover_granted_mcp_tools,input_schema,schema_digest,
                         invoke_granted_mcp_tool,tool_alias)

router=APIRouter(tags=["External workflows"])

SCHEMA="""
CREATE TABLE IF NOT EXISTS dz_external_workflows (
 goal_id uuid PRIMARY KEY, caller_id text NOT NULL, request_id uuid NOT NULL,
 plan jsonb NOT NULL, plan_sha256 text NOT NULL, profile_sha256 text NOT NULL,
 state text NOT NULL CHECK(state IN ('active','inflight','completed','blocked','uncertain','cancelled')),
 next_sequence integer NOT NULL DEFAULT 0, receipts jsonb NOT NULL DEFAULT '[]'::jsonb,
 due_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 retry_at timestamptz, updated_at timestamptz NOT NULL DEFAULT now(),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(caller_id,request_id)
);
CREATE INDEX IF NOT EXISTS dz_external_workflow_due ON dz_external_workflows(due_at)
 WHERE state='active';
"""


class ToolSpec(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")
    schema_sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    bindable_arguments:list[str]=Field(default_factory=list,max_length=24)


class ExternalPhase(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:str=Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    depends_on:list[str]=Field(default_factory=list,max_length=5)
    tool_chain:ToolChain
    required_tool_steps:list[str]=Field(min_length=1,max_length=12)
    wait_after_previous_minutes:int=Field(default=0,ge=0,le=10080,strict=True)


class ExternalWorkflow(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id:UUID
    tenant_id:str=Field(min_length=1,max_length=160)
    subject_id:str=Field(min_length=1,max_length=160)
    conversation_id:str=Field(min_length=1,max_length=160)
    grant_id:UUID
    objective:str=Field(min_length=1,max_length=4000)
    tools:list[ToolSpec]=Field(min_length=1,max_length=20)
    phases:list[ExternalPhase]=Field(min_length=1,max_length=6)
    start_after_minutes:int=Field(default=1,ge=1,le=1440,strict=True)
    expiry_hours:int=Field(default=24,ge=1,le=720,strict=True)


def validate_plan(profile,plan):
    names=[s.name for s in plan.tools]
    if len(set(names))!=len(names) or profile.renewal_tool in names:
        raise ValueError("Invalid exact capability selection")
    contracts={n:c for n,c in legacy_workflow_contracts().items() if c.effect=="pure"}
    specs={}
    for spec in plan.tools:
        alias=tool_alias(profile.namespace,spec.name)
        if alias in contracts or len(set(spec.bindable_arguments))!=len(spec.bindable_arguments):
            raise ValueError("Ambiguous capability contract")
        contracts[alias]=WorkflowContract("External provider receipt and result","unknown",
                                          tuple(spec.bindable_arguments))
        specs[alias]=spec
    seen=set()
    if plan.phases[0].wait_after_previous_minutes:
        raise ValueError("First phase cannot wait for prior receipt")
    used=set()
    for phase in plan.phases:
        if (phase.id in seen or len(set(phase.depends_on))!=len(phase.depends_on)
                or not set(phase.depends_on)<=seen):
            raise ValueError("Invalid phase dependencies")
        validate_chain(phase.tool_chain,dependencies=phase.depends_on,allow_computer=False,contracts=contracts)
        ids={s.id for s in phase.tool_chain.steps}
        required=set(phase.required_tool_steps)
        if len(required)!=len(phase.required_tool_steps) or not required<=ids:
            raise ValueError("Invalid required step receipts")
        for step in phase.tool_chain.steps:
            if step.tool in specs:
                used.add(step.tool)
                if step.id not in required:
                    raise ValueError("External call requires an explicit receipt")
        seen.add(phase.id)
    if used!=set(specs):
        raise ValueError("Every delegated capability must be used by the exact plan")
    packed(plan.model_dump(mode="json"))
    return contracts,specs


def profile_fingerprint(profile):
    return digest(asdict(profile))


def renew_context(profile,plan,plan_sha256):
    return {"caller_id":profile.caller_id,"tenant_id":plan.tenant_id,
            "subject_id":plan.subject_id,"conversation_id":plan.conversation_id,
            "grant_id":str(plan.grant_id),"plan_sha256":plan_sha256,
            "tool_names":sorted(s.name for s in plan.tools)}


def renewal_response(value,expected,*,now=None):
    now=now or datetime.now(timezone.utc)
    if not isinstance(value,dict) or set(value)!=set(expected)|{"access_token","expires_at"}:
        raise PermissionError("Invalid exact renewal response")
    if any(value[k]!=v for k,v in expected.items()):
        raise PermissionError("Renewed scope differs from approved plan")
    token=value["access_token"]
    expiry=datetime.fromisoformat(value["expires_at"])
    if (not isinstance(token,str) or not 32<=len(token)<=8192 or "\r" in token or "\n" in token
            or expiry.tzinfo is None or not now<expiry<=now+timedelta(minutes=15)):
        raise PermissionError("Invalid renewed token or expiry")
    return token,expiry


async def renew(profile,plan,plan_sha256):
    from .mcp_host import sdk_auto_ready
    from .mcp_network_boundary import enabled
    secret=os.getenv(profile.renewal_token_env,"")
    inbound=os.getenv(profile.token_env,"")
    if (not profile.renewal_tool or not enabled() or not sdk_auto_ready()
            or len(secret)<40 or len(inbound)<40 or secret==inbound):
        raise PermissionError("Independent renewable caller grant unavailable")
    grant=McpGrant(profile.namespace,profile.endpoint,frozenset({urlsplit(profile.endpoint).hostname}),
        delegation_headers(profile,secret),frozenset({profile.renewal_tool}),"sdk_auto",isolated=True)
    expected=renew_context(profile,plan,plan_sha256)
    tools=await discover_granted_mcp_tools([grant],max_tools=1)
    outcome=await invoke_granted_mcp_tool(tools=tools,provider_id=grant.provider_id,
        capability_id=profile.renewal_tool,approved_ids=grant.capability_ids,arguments=expected,
        expected_schema_sha256=schema_digest(input_schema(tools[0])),timeout_seconds=30)
    value=outcome.result.get("structuredContent") if isinstance(outcome.result,dict) else None
    token,expiry=renewal_response(value,expected)
    if token in (secret,inbound):
        raise PermissionError("Renewed token must be scoped and independent")
    return token,expiry


async def bind(profile,specs,contracts,token,authorize):
    from langchain_core.tools import StructuredTool,ToolException
    from .mcp_managed_catalog import _redact
    names=frozenset(s.name for s in specs.values())
    headers=delegation_headers(profile,token)
    grant=McpGrant(profile.namespace,profile.endpoint,frozenset({urlsplit(profile.endpoint).hostname}),
                   headers,names,"sdk_auto",isolated=True)
    tools=await discover_granted_mcp_tools([grant],max_tools=len(names))
    if set(specs)!={t.name for t in tools}:
        raise PermissionError("Exact provider capabilities unavailable")
    def wrap(remote):
        spec=specs[remote.name]
        schema=input_schema(remote)
        if (schema_digest(schema)!=spec.schema_sha256 or schema.get("type")!="object"
                or not set(spec.bindable_arguments)<=set(schema.get("properties",{}))
                or redact_delegation(json.dumps(schema),headers)!=json.dumps(schema)):
            raise PermissionError("Approved provider schema changed")
        async def execute(**arguments):
            try:
                await authorize()
                outcome=await invoke_granted_mcp_tool(tools=[remote],provider_id=grant.provider_id,
                    capability_id=spec.name,approved_ids=names,arguments=arguments,
                    expected_schema_sha256=spec.schema_sha256,timeout_seconds=30)
                result=redact_delegation(outcome.result,headers)
                packed(result)
                return {"receipt":asdict(outcome.receipt),"result":result,
                        "provider_response_observed":True,"effect_verified":False}
            except Exception:
                raise ToolException("External operation unavailable or outcome unconfirmed") from None
        tool=StructuredTool.from_function(coroutine=execute,name=remote.name,args_schema=schema,
            infer_schema=False,description="Exact delegated workflow capability")
        return with_workflow_contract(tool,contracts[remote.name])
    return [wrap(t) for t in tools]


async def prepare():
    async with database() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-external-workflow-schema',0))")
            await db.execute(SCHEMA)
        if not await db.fetchval("""SELECT has_table_privilege(current_user,'dz_external_workflows','SELECT')
            AND has_table_privilege(current_user,'dz_external_workflows','INSERT')
            AND has_table_privilege(current_user,'dz_external_workflows','UPDATE')"""):
            raise RuntimeError("External workflow storage unavailable")


def public(row):
    return {"goal_id":str(row["goal_id"]),"state":row["state"],"completed_phases":row["next_sequence"],
            "expires_at":row["expires_at"].isoformat(),
            "receipts":json.loads(row["receipts"]) if isinstance(row["receipts"],str) else row["receipts"],
            "objective_verified":False}


def require_ready(request):
    from .native_workflows import require_gate
    if not getattr(request.app.state,"external_workflows_ready",False):
        raise HTTPException(503,"External durable workflow unavailable")
    require_gate()


@router.post("/v2/agents/{caller_id}/workflows")
async def schedule(caller_id:str,plan:ExternalWorkflow,request:Request,authorization:str=Header(default="")):
    profile=authenticate(caller_id,authorization)
    require_ready(request)
    try:
        validate_plan(profile,plan)
        if not profile.renewal_tool:
            raise ValueError("No renewable grant provider")
    except (ValueError,ChainFailure):
        raise HTTPException(422,"Invalid external workflow plan") from None
    from .native_workflows import WorkflowWake,make_native_workflow_task
    frozen=plan.model_dump(mode="json")
    fingerprint=digest(frozen)
    goal_id=uuid5(NAMESPACE_URL,"dz-external-workflow:"+caller_id+":"+str(plan.request_id))
    due=datetime.now(timezone.utc)+timedelta(minutes=plan.start_after_minutes)
    expires=datetime.now(timezone.utc)+timedelta(hours=plan.expiry_hours)
    if due>=expires:
        raise HTTPException(422,"Workflow expires before start")
    # The caller must actually approve the exact plan at admission, not just
    # promise that a future token could be issued. Never store this token.
    try:
        await asyncio.wait_for(renew(profile,plan,fingerprint),timeout=60)
    except Exception:
        raise HTTPException(403,"Exact renewable workflow grant unavailable") from None
    async with database() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-external-caller:"+caller_id)
            old=await db.fetchrow("SELECT * FROM dz_external_workflows WHERE caller_id=$1 AND request_id=$2",caller_id,plan.request_id)
            if old:
                if old["plan_sha256"]!=fingerprint:
                    raise HTTPException(409,"External workflow request identity conflict")
                return public(old)
            count=await db.fetchval("""SELECT count(*) FROM dz_external_workflows WHERE caller_id=$1
                AND (created_at>now()-interval '1 day' OR state IN ('active','inflight'))""",caller_id)
            if count>=profile.max_daily_runs:
                raise HTTPException(429,"External workflow admission limit")
            row=await db.fetchrow("""INSERT INTO dz_external_workflows
                (goal_id,caller_id,request_id,plan,plan_sha256,profile_sha256,state,due_at,expires_at)
                VALUES($1,$2,$3,$4::jsonb,$5,$6,'active',$7,$8) RETURNING *""",
                goal_id,caller_id,plan.request_id,json.dumps(frozen),fingerprint,profile_fingerprint(profile),due,expires)
    try:
        from hatchet_sdk import Hatchet
        await make_native_workflow_task(Hatchet()).aio_schedule(run_at=due,input=WorkflowWake(goal_id=goal_id,scope="external"))
    except Exception:
        # The committed active row is recoverable by shared maintenance.
        pass
    return public(row)


@router.get("/v2/agents/{caller_id}/workflows/{goal_id}")
async def status(caller_id:str,goal_id:UUID,request:Request,authorization:str=Header(default="")):
    authenticate(caller_id,authorization)
    require_ready(request)
    async with database() as db:
        row=await db.fetchrow("SELECT * FROM dz_external_workflows WHERE caller_id=$1 AND goal_id=$2",caller_id,goal_id)
    if row is None:
        raise HTTPException(404,"External workflow unavailable")
    return public(row)


@router.post("/v2/agents/{caller_id}/workflows/{goal_id}/cancel")
async def cancel(caller_id:str,goal_id:UUID,request:Request,authorization:str=Header(default="")):
    authenticate(caller_id,authorization)
    require_ready(request)
    async with database() as db:
        row=await db.fetchrow("""UPDATE dz_external_workflows SET state='cancelled',updated_at=now()
            WHERE caller_id=$1 AND goal_id=$2 AND state='active' RETURNING *""",caller_id,goal_id)
    if row is None:
        raise HTTPException(409,"Workflow not cancellable; reconcile any in-flight operation")
    return public(row)


async def execute_phase(goal_id,app_state):
    if not getattr(app_state,"external_workflows_ready",False):
        raise HTTPException(503,"External workflow unavailable")
    async with database() as db:
        lock="dz-external-workflow:"+str(goal_id)
        if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",lock):
            raise HTTPException(409,"External workflow already executing")
        try:
            row=await db.fetchrow("SELECT * FROM dz_external_workflows WHERE goal_id=$1",goal_id)
            if row is None:
                raise HTTPException(404,"External workflow unavailable")
            async def stop(state):
                await db.execute("""UPDATE dz_external_workflows SET state=$2,updated_at=now()
                    WHERE goal_id=$1 AND state IN ('active','inflight')""",goal_id,state)
                return {"goal_id":str(goal_id),"state":state}
            if row["state"]=="inflight":
                return await stop("uncertain")
            if row["state"]!="active":
                return {"goal_id":str(goal_id),"state":row["state"]}
            now=datetime.now(timezone.utc)
            if row["expires_at"]<=now:
                return await stop("blocked")
            if row["due_at"]>now:
                return {"goal_id":str(goal_id),"state":"active","reason":"timed_phase_wait",
                        "next_wake_at":row["due_at"].isoformat()}
            try:
                profile=profiles()[row["caller_id"]]
                frozen=json.loads(row["plan"]) if isinstance(row["plan"],str) else row["plan"]
                if (digest(frozen)!=row["plan_sha256"]
                        or profile_fingerprint(profile)!=row["profile_sha256"]):
                    raise PermissionError("Immutable caller grant changed")
                plan=ExternalWorkflow.model_validate(frozen)
                contracts,specs=validate_plan(profile,plan)
                seq=row["next_sequence"]
                phase=plan.phases[seq]
                prior=json.loads(row["receipts"]) if isinstance(row["receipts"],str) else row["receipts"]
                if len(prior)!=seq or any(r["phase_id"]!=plan.phases[i].id
                    or digest(r["data"])!=r["sha256"] for i,r in enumerate(prior)):
                    raise ValueError("External receipt integrity failure")
                async def authorize():
                    if (os.getenv("DRAGONZPYDER_EXTERNAL_CALLERS_ENABLED")!="1"
                            or profiles().get(profile.caller_id)!=profile
                            or datetime.now(timezone.utc)>=min(expiry,row["expires_at"])
                            or not os.getenv(profile.renewal_token_env)
                            or not await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_external_workflows
                                WHERE goal_id=$1 AND state IN ('active','inflight'))""",goal_id)):
                        raise PermissionError("External grant expired or revoked")
                token,expiry=await asyncio.wait_for(renew(profile,plan,row["plan_sha256"]),timeout=60)
                await authorize()
                requested={s.tool for s in phase.tool_chain.steps}
                phase_specs={k:v for k,v in specs.items() if k in requested}
                tools=await asyncio.wait_for(bind(profile,phase_specs,contracts,token,authorize),timeout=25) if phase_specs else []
            except Exception:
                return await stop("blocked")
            claimed=await db.fetchval("""UPDATE dz_external_workflows SET state='inflight',updated_at=now()
                WHERE goal_id=$1 AND state='active' AND next_sequence=$2 RETURNING goal_id""",goal_id,seq)
            if claimed!=goal_id:
                return {"goal_id":str(goal_id),"state":"cancelled"}
            try:
                dependencies={r["phase_id"]:r["data"] for r in prior if r["phase_id"] in phase.depends_on}
                result=await asyncio.wait_for(execute_chain(phase.tool_chain,tools=tools,dependencies=dependencies,
                    origin={},authorize=authorize,allow_computer=False),timeout=120)
                if not set(phase.required_tool_steps)<=set(result["successful_step_ids"]):
                    return await stop("blocked")
                data={"output":result["output"],"answer":result["answer"][:4000],
                      "successful_step_ids":result["successful_step_ids"],"provider_effect_verified":False}
                # Never persist the renewed bearer even if an external result echoes it.
                from .mcp_managed_catalog import _redact
                data=redact_delegation(data,delegation_headers(profile,token))
                packed(data)
                prior.append({"phase_id":phase.id,"data":data,"sha256":digest(data)})
                await authorize()
                completed=seq+1==len(plan.phases)
                due=datetime.now(timezone.utc)+(timedelta(minutes=plan.phases[seq+1].wait_after_previous_minutes)
                                               if not completed else timedelta())
                changed=await db.fetchval("""UPDATE dz_external_workflows SET state=$3,next_sequence=next_sequence+1,
                    receipts=$4::jsonb,due_at=$5,updated_at=now(),retry_at=NULL
                    WHERE goal_id=$1 AND next_sequence=$2 AND state='inflight' RETURNING goal_id""",
                    goal_id,seq,"completed" if completed else "active",json.dumps(prior),due)
                if changed!=goal_id:
                    return await stop("uncertain")
                return {"goal_id":str(goal_id),"state":"completed" if completed else "active"}
            except BaseException:
                # No retry after dispatch; a provider write may have taken effect.
                await stop("uncertain")
                raise
        finally:
            await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))",lock)


async def claim_waiters():
    async with database() as db:
        rows=await db.fetch("""WITH due AS (
            SELECT goal_id FROM dz_external_workflows
            WHERE ((state='active' AND due_at<=now()) OR
                   (state='inflight' AND updated_at<now()-interval '20 minutes'))
              AND (retry_at IS NULL OR retry_at<=now())
            ORDER BY due_at LIMIT 8 FOR UPDATE SKIP LOCKED)
            UPDATE dz_external_workflows AS w SET retry_at=now()+interval '2 minutes'
            FROM due WHERE w.goal_id=due.goal_id RETURNING w.goal_id""")
    return [str(row["goal_id"]) for row in rows]
