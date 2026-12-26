"""Explicit finite-workflow connector grants, independent of browser lifetime.

No credential or general account authority in the workflow DB. Original
session-bound workflows are unchanged. User review binds the immutable plan,
selected exact scheduled-read names, account/provider identities and expiry.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime,timezone
from typing import Annotated
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

from .mcp_connections import ConnectionDenied, reviewed_providers, require_gate


def enabled():
    return os.getenv("DRAGONZPYDER_MCP_DURABLE_GRANTS_ENABLED")=="1"


def require_enabled():
    if not enabled():
        raise ConnectionDenied("Durable connector grants unavailable")
    require_gate()


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                       separators=(",",":"),allow_nan=False).encode()).hexdigest()


def decode(value):
    return json.loads(value) if isinstance(value,str) else value


class ReadSelection(BaseModel):
    model_config=ConfigDict(extra="forbid")
    connection_id:str=Field(pattern=r"^c[a-f0-9]{30}$")
    tool_names:list[Annotated[str,Field(pattern=r"^[A-Za-z0-9_.:-]{1,160}$")]]=Field(min_length=1,max_length=40)


class ApproveGrant(BaseModel):
    model_config=ConfigDict(extra="forbid")
    review_digest:str=Field(pattern=r"^[a-f0-9]{64}$")
    expiry_hours:int=Field(ge=1,le=720,strict=True)
    selections:list[ReadSelection]=Field(min_length=1,max_length=10)


def eligible(row):
    from .native_workflows import WorkflowPlan,plan_digest,workflow_action_keys,workflow_plan_contracts
    plan=decode(row["plan"])
    if plan_digest(plan)!=row["plan_sha256"]:
        raise ConnectionDenied("Workflow integrity mismatch")
    parsed=WorkflowPlan.model_validate(plan)
    if (row["state"]!="active" or row["next_sequence"]!=0 or row["cancel_requested"]
            or row.get("connector_grant") is not None or row.get("trigger_grant_kind") is not None or not parsed.mcp_connection_ids
            or parsed.allow_computer or parsed.attachment_ids or parsed.workspace_snapshot is not None
            or parsed.origin_artifacts or parsed.allow_appearance or parsed.allow_media or workflow_action_keys(parsed.phases)):
        raise ConnectionDenied("Only unstarted finite MCP workflows without computer or initial files qualify")
    contracts=workflow_plan_contracts(parsed)
    from .workflow_chains import legacy_workflow_contracts
    allowed=set(legacy_workflow_contracts())|{"describe_tool","invoke_tool"}
    if any(s.tool not in allowed or contracts[s.tool].effect=="write"
           for p in parsed.phases if p.tool_chain for s in p.tool_chain.steps):
        raise ConnectionDenied("Read-only connector grant cannot extend other provider authority")
    return parsed,plan


def account_policy(record,provider,names):
    return {"connection_id":record["connection_id"],"label":record["label"],
            "provider_id":provider.provider_id,"endpoint":provider.mcp_url,"issuer":provider.issuer,
            "registration":provider.registration,"client_id":provider.client_id or provider.client_id_metadata_url,
            "token_endpoint_auth_method":provider.token_endpoint_auth_method,"sdk_mode":provider.sdk_mode,
            "granted_scopes":sorted(record["scopes"]),"tool_names":sorted(names)}


async def live_accounts(manager,owner,aliases):
    if manager is None:
        raise ConnectionDenied("Connector account manager unavailable")
    records={r["connection_id"]:r for r in await manager.list_connections(owner) if r["status"]=="active"}
    providers=reviewed_providers()
    results=[]
    for alias in sorted(aliases):
        record=records.get(alias)
        provider=providers.get(record["provider_id"]) if record else None
        if not provider or not provider.scheduled_tools:
            raise ConnectionDenied("Approved scheduled connector unavailable")
        results.append(account_policy(record,provider,provider.scheduled_tools))
    return results


async def review(manager,owner,row):
    require_enabled()
    parsed,plan=eligible(row)
    accounts=await live_accounts(manager,owner,parsed.mcp_connection_ids)
    payload={"goal_id":str(row["goal_id"]),"plan_sha256":row["plan_sha256"],"plan":plan,"accounts":accounts}
    return {**payload,"review_digest":digest(payload),"max_expiry_hours":720}


async def approve(db,manager,owner,goal_id,request:ApproveGrant,authorize):
    require_enabled()
    await authorize()
    async with db.transaction():
        # Same advisory key as execute_phase. No grant can be attached after
        # the executor has started with a broader session-bound tool catalog.
        if not await db.fetchval("SELECT pg_try_advisory_xact_lock(hashtextextended($1,0))",
                                 "dz-native-workflow:"+str(goal_id)):
            raise ConnectionDenied("Workflow already executing")
        row=await db.fetchrow("SELECT * FROM dz_native_workflows WHERE owner_id=$1 AND goal_id=$2 FOR UPDATE",owner,goal_id)
        if row is None:
            raise ConnectionDenied("Workflow unavailable")
        # DAG claims lock the workflow row before changing node attempts.
        # A parallel wave can have next_sequence=0 after execution started.
        if decode(row["plan"]).get("execution_mode")=="dag_v1" and await db.fetchval(
                "SELECT EXISTS(SELECT 1 FROM dz_native_workflow_nodes WHERE goal_id=$1 AND attempts>0)",goal_id):
            raise ConnectionDenied("Workflow already executing")
        preview=await review(manager,owner,row)
        if not hmac.compare_digest(preview["review_digest"],request.review_digest):
            raise ConnectionDenied("Workflow or account review changed")
        available={r["connection_id"]:r for r in preview["accounts"]}
        choices={r.connection_id:r.tool_names for r in request.selections}
        if (len(choices)!=len(request.selections) or set(choices)!=set(available)
                or sum(map(len,choices.values()))>40):
            raise ConnectionDenied("Choose exact reads for every selected account")
        scopes=[]
        for alias,names in sorted(choices.items()):
            if len(names)!=len(set(names)) or not set(names)<=set(available[alias]["tool_names"]):
                raise ConnectionDenied("Selected reads outside reviewed policy")
            scopes.append({**available[alias],"tool_names":sorted(names)})
        await authorize()
        payload={"version":1,"owner_id":owner,"goal_id":str(goal_id),
                 "plan_sha256":row["plan_sha256"],"accounts":scopes}
        expiry=await db.fetchval("""UPDATE dz_native_workflows SET connector_grant=$3::jsonb,
            connector_grant_sha256=$4,connector_grant_expires_at=now()+($5::integer*interval '1 hour'),updated_at=now()
            WHERE owner_id=$1 AND goal_id=$2 AND state='active' AND next_sequence=0
            AND NOT cancel_requested AND connector_grant IS NULL RETURNING connector_grant_expires_at""",
            owner,goal_id,json.dumps(payload),digest(payload),request.expiry_hours)
        if expiry is None:
            raise ConnectionDenied("Workflow grant admission lost")
    return {"goal_id":str(goal_id),"state":"active","expires_at":expiry.isoformat(),"accounts":scopes}


def checked_grant(row,owner,goal_id):
    if row.get("connector_grant") is None:
        return None
    require_enabled()
    payload=decode(row["connector_grant"])
    if (row.get("connector_grant_revoked_at") is not None or
            row.get("connector_grant_expires_at") is None or
            row["connector_grant_expires_at"]<=datetime.now(timezone.utc) or
            not hmac.compare_digest(digest(payload),row["connector_grant_sha256"]) or
            payload.get("version")!=1 or payload.get("owner_id")!=owner or
            payload.get("goal_id")!=str(goal_id) or payload.get("plan_sha256")!=row["plan_sha256"]):
        raise ConnectionDenied("Workflow connector grant expired, revoked or invalid")
    return payload


async def verify_identity(owner):
    from identity.http_bridge import _identity_db
    async with _identity_db() as db:
        active=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM identity_accounts
                                  WHERE subject=$1 AND status='active' AND source_active=TRUE)""",owner)
    if active is not True:
        raise ConnectionDenied("Workflow owner inactive")


async def verify_authority(row,owner,goal_id):
    grant=checked_grant(row,owner,goal_id)
    if row.get("trigger_grant_kind") is not None:
        if grant is not None:
            raise ConnectionDenied("Conflicting workflow grants")
        from .native_workflows import verify_trigger_grant
        await verify_trigger_grant(owner,goal_id,row["session_hash"],row["trigger_grant_kind"])
    elif grant is None:
        from .native_workflows import verify_authority as original
        await original(owner,row["session_hash"])
    else:
        await verify_identity(owner)
    return grant


async def verify_connector(manager,owner,policy):
    current=(await live_accounts(manager,owner,[policy["connection_id"]]))[0]
    selected=policy["tool_names"]
    if not set(selected)<=set(current["tool_names"]) or {**current,"tool_names":selected}!=policy:
        raise ConnectionDenied("Workflow connector policy changed or revoked")


async def revoke(db,owner,goal_id):
    # Revocation works even if the connector feature is subsequently disabled.
    row=await db.fetchrow("""UPDATE dz_native_workflows SET connector_grant_revoked_at=now(),
        cancel_requested=TRUE,state=CASE WHEN state='inflight' THEN state ELSE 'cancelled' END,updated_at=now()
        WHERE owner_id=$1 AND goal_id=$2 AND connector_grant IS NOT NULL
        AND connector_grant_revoked_at IS NULL AND state IN ('active','inflight','preparing') RETURNING state""",owner,goal_id)
    if row is None:
        raise ConnectionDenied("No revocable workflow grant")
    return {"goal_id":str(goal_id),"state":row["state"],"revoked":True,"cancel_requested":True}


def status(row):
    if row.get("connector_grant") is None:
        return None
    grant=decode(row["connector_grant"])
    expiry=row["connector_grant_expires_at"]
    state=("revoked" if row.get("connector_grant_revoked_at") else
           "expired" if expiry<=datetime.now(timezone.utc) else
           "disabled" if not enabled() else "active")
    return {"state":state,"expires_at":expiry.isoformat(),
            "accounts":[{"connection_id":a["connection_id"],"label":a["label"],
                         "tool_names":a["tool_names"]} for a in grant["accounts"]]}
