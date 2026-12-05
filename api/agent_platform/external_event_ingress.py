"""Owner-scoped external signal ingress for the existing native event outbox.

A source is one explicitly registered event name, not a general credential,
MCP tool grant, internal-event publisher or arbitrary payload transport.
No new scheduler. Source keys are derived with a dedicated server key;
the raw source key is returned once, never stored or exposed to the model.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from uuid import UUID,uuid4

from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field

from . import native_workflows as native
from . import hatchet_library_events as events

EVENT_TYPE="external.webhook.received"
MAX_BODY=512
MAX_SKEW=300
MAX_DELIVERIES=100
router=APIRouter(tags=["external-event-ingress"])


def configured():
    return os.getenv("DRAGONZPYDER_EXTERNAL_WEBHOOKS_ENABLED")=="1"


def root_key():
    key=os.getenv("DRAGONZPYDER_EXTERNAL_WEBHOOK_KEY_HEX","")
    if not re.fullmatch(r"[0-9a-fA-F]{64}",key):
        raise HTTPException(503,"External webhook signing unavailable")
    return bytes.fromhex(key)


def ready():
    if not configured() or not events.ready():
        return False
    try:
        root_key()
        return True
    except HTTPException:
        return False


def require_ready():
    if not ready():
        raise HTTPException(503,"External webhook sources unavailable")


class SourceInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    label:str=Field(min_length=1,max_length=80)
    event_name:str=Field(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")


def source_secret(source_id):
    return hmac.new(root_key(),b"dragonzpyder-webhook-source-v1:"+str(source_id).encode("ascii"),
                    hashlib.sha256).hexdigest()


def signing_bytes(source_id,timestamp,body):
    return b"v1:"+str(source_id).encode("ascii")+b":"+timestamp.encode("ascii")+b":"+body


def authenticate(source_id,timestamp,signature,body,*,now=None):
    if (not re.fullmatch(r"[0-9]{10}",timestamp or "") or
            not re.fullmatch(r"sha256=[a-f0-9]{64}",signature or "") or len(body)>MAX_BODY):
        raise HTTPException(401,"Invalid webhook authentication")
    now=int(time.time()) if now is None else now
    if abs(now-int(timestamp))>MAX_SKEW:
        raise HTTPException(401,"Webhook timestamp outside accepted window")
    expected="sha256="+hmac.new(source_secret(source_id).encode("ascii"),
                      signing_bytes(source_id,timestamp,body),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):
        raise HTTPException(401,"Invalid webhook authentication")


def parse_delivery(body):
    def exact_pairs(pairs):
        if len({k for k,_ in pairs})!=len(pairs):
            raise ValueError("Duplicate keys")
        return dict(pairs)
    try:
        value=json.loads(body.decode("utf-8"),object_pairs_hook=exact_pairs)
        if type(value) is not dict or set(value)!={"delivery_id"} or type(value["delivery_id"]) is not str:
            raise ValueError("Invalid schema")
        delivery=UUID(value["delivery_id"])
        if str(delivery)!=value["delivery_id"]:
            raise ValueError("Noncanonical UUID")
        return delivery
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise HTTPException(422,"Expected only a canonical UUID delivery_id") from None


async def bounded_body(request):
    raw=bytearray()
    async for part in request.stream():
        if len(raw)+len(part)>MAX_BODY:
            raise HTTPException(413,"Webhook payload too large")
        raw.extend(part)
    return bytes(raw)


def public(row):
    return {"source_id":str(row["id"]),"label":row["label"],"event_name":row["event_name"],
            "expires_at":row["expires_at"].isoformat(),
            "state":row["visible_state"] if "visible_state" in row else row["state"],
            "event_type":EVENT_TYPE,"required_filter":{"field":"source_id","op":"eq","value":str(row["id"])},
            "delivery_path":"/v2/webhooks/sources/"+str(row["id"])}


async def list_sources(owner):
    require_ready()
    async with native._conversation_db() as db:
        rows=await db.fetch("""SELECT *,CASE WHEN state='active' AND expires_at<=now() THEN 'expired'
            ELSE state END AS visible_state FROM dz_external_event_sources WHERE owner_id=$1
            ORDER BY created_at DESC LIMIT 50""",owner)
    return [public(row) for row in rows]


async def create_source(owner,payload):
    require_ready()
    if not payload.label.strip() or any(ord(c)<32 or ord(c)==127 for c in payload.label):
        raise HTTPException(422,"Invalid source label")
    sid=uuid4()
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            active=await db.fetchval("""SELECT count(*) FROM dz_external_event_sources
                WHERE owner_id=$1 AND state='active' AND expires_at>now()""",owner)
            daily=await db.fetchval("""SELECT count(*) FROM dz_external_event_sources
                WHERE owner_id=$1 AND created_at>now()-interval '1 day'""",owner)
            if active>=5 or daily>=10:
                raise HTTPException(429,"External source allowance exhausted")
            row=await db.fetchrow("""INSERT INTO dz_external_event_sources
                (id,owner_id,label,event_name,state,expires_at)
                VALUES($1,$2,$3,$4,'active',now()+interval '30 days') RETURNING *""",
                sid,owner,payload.label.strip(),payload.event_name)
    return {**public(row),"signing_secret":source_secret(sid),"signature_format":"sha256=<hex HMAC-SHA256>",
            "timestamp_header":"X-DZ-Webhook-Timestamp","signature_header":"X-DZ-Webhook-Signature",
            "body_schema":{"delivery_id":"canonical UUID"}}


def exact_source_filter(filters):
    found=[f for f in filters if f["field"]=="source_id"]
    if len(found)!=1 or found[0]["op"]!="eq":
        raise ValueError("Exactly one source_id equality filter is required")
    try:
        sid=UUID(found[0]["value"])
        if str(sid)!=found[0]["value"]:
            raise ValueError("Noncanonical source ID")
    except (ValueError,TypeError,AttributeError):
        raise ValueError("Invalid external source filter") from None
    return sid


async def validate_source(db,owner,filters):
    require_ready()
    sid=exact_source_filter(filters)
    source=await db.fetchrow("""SELECT id,event_name FROM dz_external_event_sources
        WHERE id=$1 AND owner_id=$2 AND state='active' AND expires_at>now()""",sid,owner)
    if source is None:
        raise ValueError("External source unavailable or not owned")
    # The source itself determines the registered event name.
    for f in filters:
        if f["field"]=="event_name" and not events.matches(EVENT_TYPE,
                {"source_id":str(sid),"event_name":source["event_name"]},[f]):
            raise ValueError("Event name filter contradicts source")
    return sid


async def revoke_source(owner,sid):
    # Revocation remains available if the feature gate is later turned off.
    async with native._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            row=await db.fetchrow("""UPDATE dz_external_event_sources SET state='revoked',revoked_at=now()
                WHERE id=$1 AND owner_id=$2 AND state='active' RETURNING *""",sid,owner)
            if row is None:
                raise HTTPException(404,"External source unavailable")
            await db.execute("""UPDATE dz_event_subscriptions SET state='cancelled'
                WHERE owner_id=$1 AND event_type=$2 AND state IN ('draft','active')
                AND filters @> $3::jsonb""",owner,EVENT_TYPE,
                json.dumps([{"field":"source_id","op":"eq","value":str(sid)}]))
    return public(row)


async def accept(source_id,delivery_id):
    require_ready()
    async with native._conversation_db() as db:
        async with db.transaction():
            # Owner is obtained only from a trusted persisted source. Acquire
            # the same owner lock used by activation, publication and revocation.
            owner=await db.fetchval("SELECT owner_id FROM dz_external_event_sources WHERE id=$1",source_id)
            if owner is None:
                raise HTTPException(404,"External source unavailable")
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-event-owner:"+owner)
            row=await db.fetchrow("""SELECT event_name FROM dz_external_event_sources
                WHERE id=$1 AND owner_id=$2 AND state='active' AND expires_at>now()""",source_id,owner)
            if row is None:
                raise HTTPException(404,"External source unavailable")
            existing=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_external_event_deliveries
                WHERE source_id=$1 AND delivery_id=$2)""",source_id,delivery_id)
            if existing:
                return {"state":"duplicate","delivery_id":str(delivery_id)}
            count=await db.fetchval("""SELECT count(*) FROM dz_external_event_deliveries
                WHERE source_id=$1 AND received_at>now()-interval '1 day'""",source_id)
            if count>=MAX_DELIVERIES:
                raise HTTPException(429,"External source delivery allowance exhausted")
            await db.execute("""INSERT INTO dz_external_event_deliveries(source_id,delivery_id)
                VALUES($1,$2)""",source_id,delivery_id)
            # Even with no subscription, persist the delivery fence. A replay
            # cannot later satisfy a newly activated subscription.
            eid=await events.publish(db,owner=owner,event_type=EVENT_TYPE,subject=source_id,
                occurrence=delivery_id,data={"source_id":str(source_id),"event_name":row["event_name"]})
    return {"state":"accepted","delivery_id":str(delivery_id),"event_queued":eid is not None}


@router.get("/v2/personal/event-sources")
async def get_sources(request:Request):
    owner=await native._owner(request,changing=False)
    return JSONResponse({"sources":await list_sources(owner)},headers={"Cache-Control":"no-store"})


@router.post("/v2/personal/event-sources")
async def register_source(payload:SourceInput,request:Request):
    owner=await native._owner(request,changing=True)
    return JSONResponse(await create_source(owner,payload),headers={"Cache-Control":"no-store"})


@router.delete("/v2/personal/event-sources/{source_id}")
async def remove_source(source_id:UUID,request:Request):
    owner=await native._owner(request,changing=True)
    return JSONResponse(await revoke_source(owner,source_id),headers={"Cache-Control":"no-store"})


@router.post("/v2/webhooks/sources/{source_id}",status_code=202)
async def receive(source_id:UUID,request:Request):
    require_ready()
    if request.headers.get("content-type","").split(";")[0].strip().lower()!="application/json":
        raise HTTPException(415,"JSON webhook required")
    body=await bounded_body(request)
    authenticate(source_id,request.headers.get("x-dz-webhook-timestamp",""),
                 request.headers.get("x-dz-webhook-signature",""),body)
    return JSONResponse(await accept(source_id,parse_delivery(body)),status_code=202,
                        headers={"Cache-Control":"no-store"})
