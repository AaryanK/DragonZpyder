"""Bounded MCP resource observation through the official SDK and native events.

A notification is a hint, not a payload or replayable event. Persist only the
digest of a successful authorized text snapshot. Hatchet's existing maintenance
wake leases observations; no worker credentials, permanent model or new scheduler.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from typing import Literal
from uuid import UUID,uuid4,uuid5

from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field

from . import native_workflows as native,hatchet_library_events as events
from . import mcp_host as host
from .mcp_connections import ConnectionDenied,reviewed_providers

EVENT_TYPE="mcp.resource.changed"
router=APIRouter(tags=["mcp-resource-observation"])


def ready():
    return (os.getenv("DRAGONZPYDER_MCP_RESOURCE_WATCHES_ENABLED")=="1"
            and events.ready() and host.sdk_auto_ready())


def require_ready():
    if not ready():
        raise HTTPException(503,"MCP resource observation unavailable")


class WatchInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    connection_id:str=Field(pattern=r"^c[a-f0-9]{30}$")
    resource_uri:str=Field(min_length=1,max_length=512)
    mode:Literal["listen","poll"]
    expiry_hours:int=Field(default=1,ge=1,le=24)


def account_policy(record,provider,uri):
    return {"connection_id":record["connection_id"],"provider_id":provider.provider_id,
            "endpoint":provider.mcp_url,"issuer":provider.issuer,"sdk_mode":provider.sdk_mode,
            "registration":provider.registration,"client_id":provider.client_id or provider.client_id_metadata_url,
            "scopes":sorted(record["scopes"]),"uri":uri}


async def resolve(manager,owner,alias,uri,expected=None):
    require_ready()
    if manager is None or not host.valid_primitive_id("resource",uri):
        raise ConnectionDenied("Invalid resource watch scope")
    async def policy():
        rows=await manager.list_connections(owner)
        record=next((r for r in rows if r["connection_id"]==alias and r["status"]=="active"),None)
        provider=reviewed_providers().get(record["provider_id"]) if record else None
        if not provider or provider.sdk_mode!=host.MODERN or uri not in provider.resource_uris:
            raise ConnectionDenied("Resource not independently reviewed")
        return account_policy(record,provider,uri)
    before=await policy()
    if expected is not None and before!=expected:
        raise ConnectionDenied("Watch account or provider policy changed")
    grant=await manager.grant_primitive(owner=owner,alias=alias,kind="resource",identifier=uri,authorized=True)
    if before!=await policy() or grant.url!=before["endpoint"] or grant.sdk_mode!=host.MODERN:
        raise ConnectionDenied("Watch grant changed during refresh")
    return before,grant


async def snapshot(client,uri):
    raw=host._wire(await client.read_resource(uri,cache_mode="bypass"))
    if raw.get("resultType",raw.get("result_type","complete"))!="complete" or host._size(raw)>host.MAX_RESULT_BYTES:
        raise host.McpHostUnavailable("Incomplete or oversized watch snapshot")
    items=raw.get("contents")
    if not isinstance(items,list) or not 1<=len(items)<=32:
        raise host.McpHostUnavailable("Unsupported watch resource")
    texts=[]
    for item in items:
        if (not isinstance(item,dict) or item.get("uri")!=uri or
                not isinstance(item.get("text"),str) or "blob" in item):
            raise host.McpHostUnavailable("Watch resource outside exact text scope")
        texts.append(item["text"])
    return hashlib.sha256(json.dumps(texts,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


async def observe(grant,mode,previous=None):
    """Open stream before snapshot, check honored exact URI, then bounded listen.
    No automatic fallback. Poll mode is separately requested by the owner.
    A new snapshot differing from the prior committed snapshot is the event.
    """
    uri=grant.primitive_id
    if grant.primitive_kind!="resource":
        raise ConnectionDenied("Exact resource grant required")
    async with asyncio.timeout(12):
        async with host.open_sdk_client(grant) as client:
            advertised=host.profile(client.protocol_version,client.server_capabilities,backend=host.MODERN)["advertised"]
            if not advertised["resources"]:
                raise host.McpHostUnavailable("Resource not advertised")
            if mode=="poll":
                return await snapshot(client,uri)
            if mode!="listen" or client.protocol_version!="2026-07-28" or not advertised["resource_subscriptions"]:
                raise host.McpHostUnavailable("Modern resource subscription not supported")
            from mcp.client.subscriptions import ResourceUpdated
            async with client.listen(resource_subscriptions=[uri]) as sub:
                if uri not in (sub.honored.resource_subscriptions or []):
                    raise host.McpHostUnavailable("Requested resource subscription not honored")
                current=await snapshot(client,uri)
                if previous is None or current!=previous:
                    return current
                try:
                    async with asyncio.timeout(2):
                        async for event in sub:
                            # Sub-resource notifications never widen the read scope.
                            if isinstance(event,ResourceUpdated) and str(event.uri)==uri:
                                current=await snapshot(client,uri)
                                if current!=previous:
                                    return current
                except TimeoutError:
                    pass
                return current


def public(row):
    return {"watch_id":str(row["id"]),"connection_id":row["connection_id"],
            "resource_uri":row["resource_uri"],"mode":row["mode"],
            "state":row["visible_state"] if "visible_state" in row else row["state"],
            "expires_at":row["expires_at"].isoformat(),"last_checked_at":row["last_checked_at"].isoformat() if row["last_checked_at"] else None,
            "last_error":row["last_error"],"event_type":EVENT_TYPE,
            "required_filter":{"field":"watch_id","op":"eq","value":str(row["id"])},
            "delivery":"observed_snapshot_changes_not_all_provider_events"}


async def create(owner,session_hash,manager,payload):
    require_ready()
    await native.verify_authority(owner,session_hash)
    policy,grant=await resolve(manager,owner,payload.connection_id,payload.resource_uri)
    baseline=await observe(grant,payload.mode)
    await native.verify_authority(owner,session_hash)
    sid=uuid4()
    async with native._conversation_db() as db:
        async with db.transaction():
            # Globally bound pilot capacity; owner-specific limits also enforced.
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-mcp-watch-capacity")
            total=await db.fetchval("SELECT count(*) FROM dz_mcp_resource_watches WHERE state='active' AND expires_at>now()")
            count=await db.fetchval("SELECT count(*) FROM dz_mcp_resource_watches WHERE owner_id=$1 AND state='active' AND expires_at>now()",owner)
            if total>=10 or count>=3:
                raise HTTPException(429,"Resource watch capacity exhausted")
            row=await db.fetchrow("""INSERT INTO dz_mcp_resource_watches
                (id,owner_id,session_hash,connection_id,resource_uri,mode,policy,snapshot_sha256,state,expires_at,last_checked_at)
                VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8,'active',now()+($9::integer*interval '1 hour'),now()) RETURNING *""",
                sid,owner,session_hash,payload.connection_id,payload.resource_uri,payload.mode,json.dumps(policy),baseline,payload.expiry_hours)
    return public(row)


async def list_watches(owner):
    require_ready()
    async with native._conversation_db() as db:
        rows=await db.fetch("""SELECT *,CASE WHEN state='active' AND expires_at<=now() THEN 'expired'
            ELSE state END AS visible_state FROM dz_mcp_resource_watches WHERE owner_id=$1
            ORDER BY created_at DESC LIMIT 50""",owner)
    return [public(row) for row in rows]


async def validate_watch(db,owner,filters):
    require_ready()
    found=[f for f in filters if f["field"]=="watch_id"]
    if len(found)!=1 or found[0]["op"]!="eq":
        raise ValueError("Exactly one watch_id equality filter required")
    sid=UUID(found[0]["value"])
    if str(sid)!=found[0]["value"]:
        raise ValueError("Noncanonical watch identifier")
    row=await db.fetchrow("""SELECT id FROM dz_mcp_resource_watches WHERE id=$1 AND owner_id=$2
        AND state='active' AND expires_at>now()""",sid,owner)
    if row is None:
        raise ValueError("Resource watch unavailable or not owned")
    return sid


async def revoke(owner,sid):
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            row=await db.fetchrow("""UPDATE dz_mcp_resource_watches SET state='revoked'
                WHERE id=$1 AND owner_id=$2 AND state='active' RETURNING *""",sid,owner)
            if row is None:
                raise HTTPException(404,"Resource watch unavailable")
            await db.execute("""UPDATE dz_event_subscriptions SET state='cancelled'
                WHERE owner_id=$1 AND event_type=$2 AND state IN ('draft','active') AND filters @> $3::jsonb""",
                owner,EVENT_TYPE,json.dumps([{"field":"watch_id","op":"eq","value":str(sid)}]))
    return public(row)


async def check_one(manager,row):
    owner,sid,lease=row["owner_id"],row["id"],row["lease_id"]
    try:
        async with asyncio.timeout(20):
            await native.verify_authority(owner,row["session_hash"])
            policy=native.as_json(row["policy"])
            _,grant=await resolve(manager,owner,row["connection_id"],row["resource_uri"],policy)
            current=await observe(grant,row["mode"],row["snapshot_sha256"])
            await native.verify_authority(owner,row["session_hash"])
            # Refresh and account checks run again before publication; no provider data
            # or bearer token enters the event, receipt or worker payload.
            await resolve(manager,owner,row["connection_id"],row["resource_uri"],policy)
            async with native._conversation_db() as db:
                async with db.transaction():
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
                    live=await db.fetchrow("""SELECT * FROM dz_mcp_resource_watches WHERE id=$1 AND owner_id=$2
                        AND state='active' AND expires_at>now() AND lease_id=$3 AND lease_until>now() FOR UPDATE""",sid,owner,lease)
                    if live is None:
                        return False
                    changed=current!=live["snapshot_sha256"]
                    revision=live["revision"]+int(changed)
                    if changed:
                        await events.publish(db,owner=owner,event_type=EVENT_TYPE,subject=sid,
                            occurrence=uuid5(sid,"observation:"+str(revision)),
                            data={"watch_id":str(sid),"revision":revision})
                    await db.execute("""UPDATE dz_mcp_resource_watches SET snapshot_sha256=$2,revision=$3,
                        last_checked_at=now(),last_error=NULL,lease_id=NULL,lease_until=NULL,next_check_at=now()+interval '2 minutes'
                        WHERE id=$1""",sid,current,revision)
            return changed
    except Exception as exc:
        # No false change on failed reads. No raw exception/provider text persisted.
        error="authority_unavailable" if isinstance(exc,(PermissionError,ConnectionDenied)) else "observation_unconfirmed"
        async with native._conversation_db() as db:
            await db.execute("""UPDATE dz_mcp_resource_watches SET last_error=$3,lease_id=NULL,lease_until=NULL,
                next_check_at=now()+interval '5 minutes' WHERE id=$1 AND lease_id=$2 AND state='active'""",sid,lease,error)
        return False


async def maintenance(manager):
    if not ready() or manager is None:
        return 0
    async with native._conversation_db() as db:
        rows=await db.fetch("""WITH due AS (
            SELECT id FROM dz_mcp_resource_watches WHERE state='active' AND expires_at>now()
            AND next_check_at<=now() AND (lease_until IS NULL OR lease_until<=now())
            ORDER BY next_check_at,id LIMIT 2 FOR UPDATE SKIP LOCKED)
            UPDATE dz_mcp_resource_watches w SET lease_id=$1,lease_until=now()+interval '2 minutes'
            FROM due WHERE w.id=due.id RETURNING w.*""",uuid4())
    results=await asyncio.gather(*(check_one(manager,row) for row in rows),return_exceptions=True)
    return sum(r is True for r in results)


@router.get("/v2/personal/mcp-resource-watches")
async def read_watches(request:Request):
    owner=await native._owner(request,changing=False)
    return JSONResponse({"watches":await list_watches(owner)},headers={"Cache-Control":"no-store"})


@router.post("/v2/personal/mcp-resource-watches")
async def register_watch(payload:WatchInput,request:Request):
    owner=await native._owner(request,changing=True)
    try:
        result=await create(owner,native.session_reference(request),getattr(request.app.state,"mcp_connections",None),payload)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except (ConnectionDenied,PermissionError,host.McpHostUnavailable,TimeoutError):
        raise HTTPException(409,"Reviewed resource or requested observation mode unavailable") from None


@router.delete("/v2/personal/mcp-resource-watches/{watch_id}")
async def revoke_watch(watch_id:UUID,request:Request):
    return JSONResponse(await revoke(await native._owner(request,changing=True),watch_id),headers={"Cache-Control":"no-store"})
