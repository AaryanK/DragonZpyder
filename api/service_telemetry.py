"""Bounded metadata-only service trace journal, independent of execution authority.

The API drains a local queue into the existing admin evidence database. Trusted
Web and worker producers use service-specific authentication; Computer evidence
is admitted only from its nonce-bound signed response. No raw routes, request
bodies, exceptions, account IDs, or credentials are retained.
"""
from __future__ import annotations
import asyncio
from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import logging
import math
import os
import re
from threading import Lock, Event, Thread
from time import monotonic, time
from uuid import UUID, uuid4

log = logging.getLogger("dragonzpyder.service_trace")
SERVICES = {"api", "web", "worker", "computer"}
AREAS = {"chat","voice","workflows","mcp","identity","admin","inference","files","web","other"}
OPERATIONS = {
    "personal.request.execute","model.chat.completion","openrouter.chat.completions",
    "openrouter.audio.speech","openrouter.audio.transcriptions","openrouter.images.generations",
    "openrouter.embeddings","api.workflow.wake","api.workflow.dag.node","worker.workflow.wake",
    "worker.cron.wake","worker.event.wake","worker.maintenance","worker.recovery","worker.agent",
    "worker.canary","worker.operly","computer.runner.call","computer.readiness",
    "computer.mcp","computer.allocation","computer.cleanup","computer.status",
    "computer.operation","computer.reconciliation","storage.conversation","storage.identity","artifact.put","artifact.read","artifact.delete","artifact.describe","research.search","research.fetch","mcp.catalog","mcp.describe","mcp.invoke","api.workflow.schedule","api.workflow.phase","voice.transcription","voice.canonical_chat",
    "voice.speech","voice.speech_stream","voice.playback","web.proxy",
    *("http."+area for area in AREAS),
}
STAGES = {"started","headers","first_body","finished","disconnected","failed","cancelled",
          "returned","denied","unconfirmed","attempted","recorded","no_speech","rejected"}
QUEUE_LIMIT=4096
BATCH_LIMIT=128
_queue=deque()
_lock=Lock()
_counts={"observed":0,"persisted":0,"dropped":0,"write_failed":0}
_worker_stop=None
_worker_thread=None
SCHEMA="""
CREATE TABLE IF NOT EXISTS dz_service_trace_events(
  event_id uuid PRIMARY KEY, service text NOT NULL, trace_id text NOT NULL,
  span_id text NOT NULL, parent_span_id text, operation text NOT NULL, stage text NOT NULL,
  observed_at timestamptz NOT NULL, duration_ms double precision, status integer,
  origin_request_id uuid, goal_id uuid, linked_trace_id text,
  deployed_sha text, deployment_id uuid, recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS dz_service_trace_time ON dz_service_trace_events(recorded_at);
CREATE INDEX IF NOT EXISTS dz_service_trace_trace ON dz_service_trace_events(trace_id,recorded_at);
CREATE INDEX IF NOT EXISTS dz_service_trace_origin ON dz_service_trace_events(origin_request_id,recorded_at)
 WHERE origin_request_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS dz_service_trace_goal ON dz_service_trace_events(goal_id,recorded_at)
 WHERE goal_id IS NOT NULL;
"""
INSERT="""INSERT INTO dz_service_trace_events(event_id,service,trace_id,span_id,parent_span_id,
 operation,stage,observed_at,duration_ms,status,origin_request_id,goal_id,linked_trace_id,deployed_sha,deployment_id)
 VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15) ON CONFLICT(event_id) DO NOTHING"""
COLUMNS="service,trace_id,span_id,parent_span_id,operation,stage,observed_at,duration_ms,status,origin_request_id,goal_id,linked_trace_id,deployed_sha,deployment_id,recorded_at"
RECENT=f"SELECT {COLUMNS} FROM dz_service_trace_events WHERE recorded_at>=now()-interval '7 days' ORDER BY recorded_at DESC,event_id LIMIT 101"
TRACE=f"SELECT {COLUMNS} FROM dz_service_trace_events WHERE trace_id=$1 AND recorded_at>=now()-interval '7 days' ORDER BY observed_at,event_id LIMIT 1025"
REQUEST=f"""SELECT {COLUMNS} FROM dz_service_trace_events WHERE recorded_at>=now()-interval '7 days'
 AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
 AND trace_id IN (SELECT DISTINCT trace_id FROM dz_service_trace_events
 WHERE recorded_at>=now()-interval '7 days' AND
 ((origin_request_id=$1 AND service='api') OR goal_id IN
 (SELECT w.goal_id FROM dz_native_workflows w JOIN dz_first_party_chat_requests r
 ON w.request_id=r.request_id AND w.owner_id=r.owner_id WHERE r.request_id=$1)))
 ORDER BY observed_at,event_id LIMIT 1025"""
GROUPS="""SELECT service,operation,stage,count(*) AS observations,max(recorded_at) AS last_seen,
 count(*) FILTER(WHERE status>=400) AS http_errors,
 percentile_cont(.95) WITHIN GROUP(ORDER BY duration_ms) AS p95_ms
 FROM dz_service_trace_events WHERE recorded_at>=now()-interval '24 hours'
 GROUP BY service,operation,stage ORDER BY observations DESC LIMIT 241"""


def enabled():
    return os.getenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED")=="1"

def hex_id(value,size):
    return value if isinstance(value,str) and re.fullmatch(f"[0-9a-f]{{{size}}}",value) and any(c!="0" for c in value) else None

def uuid_value(value):
    try:
        return UUID(str(value)) if str(UUID(str(value)))==str(value) else None
    except (ValueError,TypeError,AttributeError):
        return None

def revision():
    sha=os.getenv("RAILWAY_GIT_COMMIT_SHA","")
    return {"deployed_sha":sha if re.fullmatch("[0-9a-f]{40}",sha) else None,
            "deployment_id":str(ident) if (ident:=uuid_value(os.getenv("RAILWAY_DEPLOYMENT_ID"))) else None}

def event(service,trace_id,span_id,parent_span_id,operation,stage,*,duration_ms=None,status=None,
          origin_request_id=None,goal_id=None,linked_trace_id=None,observed_at=None):
    return {"event_id":str(uuid4()),"service":service,"trace_id":trace_id,"span_id":span_id,
            "parent_span_id":parent_span_id,"operation":operation,"stage":stage,
            "observed_at":observed_at or datetime.now(timezone.utc).isoformat(),
            "duration_ms":duration_ms,"status":status,
            "origin_request_id":str(origin_request_id) if origin_request_id else None,
            "goal_id":str(goal_id) if goal_id else None,"linked_trace_id":linked_trace_id,**revision()}

def normalize(item,service):
    """Return trusted scalar SQL tuple; service authority is selected by caller."""
    if not isinstance(item,dict) or set(item)!={"event_id","service","trace_id","span_id","parent_span_id",
        "operation","stage","observed_at","duration_ms","status","origin_request_id","goal_id",
        "linked_trace_id","deployed_sha","deployment_id"} or service not in SERVICES or item["service"]!=service:
        raise ValueError("Invalid trace event")
    e=item
    eid=uuid_value(e["event_id"])
    trace=hex_id(e["trace_id"],32);span=hex_id(e["span_id"],16);parent=hex_id(e["parent_span_id"],16)
    operation=e["operation"]; stage=e["stage"]
    if not eid or not trace or not span or (e["parent_span_id"] is not None and not parent) or parent==span or operation not in OPERATIONS or stage not in STAGES:
        raise ValueError("Invalid trace identity")
    if service=="web" and not (operation.startswith("http.") or operation=="web.proxy"):
        raise ValueError("Invalid Web operation")
    if service=="worker" and not operation.startswith("worker."):
        raise ValueError("Invalid worker operation")
    if service=="computer" and not operation.startswith("computer."):
        raise ValueError("Invalid runner operation")
    stamp=datetime.fromisoformat(e["observed_at"])
    if stamp.tzinfo is None or abs((datetime.now(timezone.utc)-stamp).total_seconds())>8*86400:
        raise ValueError("Invalid timestamp")
    duration=e["duration_ms"]; status=e["status"]
    if duration is not None and (type(duration) not in (float,int) or not math.isfinite(duration) or not 0<=duration<=86400000):
        raise ValueError("Invalid duration")
    if status is not None and (type(status) is not int or not 100<=status<=599):
        raise ValueError("Invalid HTTP status")
    origin=uuid_value(e["origin_request_id"]);goal=uuid_value(e["goal_id"])
    if (e["origin_request_id"] is not None and not origin) or (e["goal_id"] is not None and not goal):
        raise ValueError("Invalid request link")
    # Only server-authorized API admission/voice may link a Personal request.
    if origin and (service!="api" or operation not in {"personal.request.execute", *("voice."+s for s in ("transcription","canonical_chat","speech","speech_stream","playback"))}):
        raise ValueError("Untrusted request link")
    link=hex_id(e["linked_trace_id"],32)
    sha=e["deployed_sha"];deploy=uuid_value(e["deployment_id"])
    if (e["linked_trace_id"] is not None and not link) or (sha is not None and not re.fullmatch("[0-9a-f]{40}",sha)) or (e["deployment_id"] is not None and not deploy):
        raise ValueError("Invalid deployment/link")
    return eid,service,trace,span,parent,operation,stage,stamp,duration,status,origin,goal,link,sha,deploy

def enqueue(item):
    if not enabled():
        return
    try:
        normalize(item,item["service"])
    except (ValueError,TypeError,AttributeError):
        return
    with _lock:
        _counts["observed"]+=1
        if len(_queue)>=QUEUE_LIMIT:
            _counts["dropped"]+=1;return
        _queue.append(item)
    log.info("DZ_SERVICE_TRACE service=%s trace=%s span=%s operation=%s stage=%s duration_ms=%s status=%s",
             item["service"],item["trace_id"],item["span_id"],item["operation"],item["stage"],item["duration_ms"],item["status"])

def health():
    with _lock:
        return {"enabled":enabled(),"pending":len(_queue),**_counts}

def _take():
    with _lock:
        return [_queue.popleft() for _ in range(min(len(_queue),BATCH_LIMIT))]

def _settle(batch,ok):
    with _lock:
        if ok:_counts["persisted"]+=len(batch)
        else:_counts["write_failed"]+=len(batch) # explicitly unknown; no unbounded replay

async def persist(items,service=None):
    if not isinstance(items,list) or not 1<=len(items)<=BATCH_LIMIT:
        raise ValueError("Invalid batch size")
    values=[normalize(x,service or x["service"]) for x in items]
    from agent_platform.first_party_chat import _conversation_db
    async with asyncio.timeout(3):
        async with _conversation_db() as db:
            await db.executemany(INSERT,values)

async def drain():
    """Independent writer, never on the user response's critical path."""
    last_prune=0.0
    while True:
        await asyncio.sleep(.5)
        batch=_take()
        if batch:
            try:
                await persist(batch)
            except Exception:
                _settle(batch,False)
            else:_settle(batch,True)
        if monotonic()-last_prune>=60:
            last_prune=monotonic()
            try:
                from agent_platform.first_party_chat import _conversation_db
                async with asyncio.timeout(2):
                    async with _conversation_db() as db:
                        await db.execute("""WITH expired AS (SELECT event_id FROM dz_service_trace_events
                        WHERE recorded_at<now()-interval '7 days' ORDER BY recorded_at LIMIT 5000)
                        DELETE FROM dz_service_trace_events t USING expired e WHERE t.event_id=e.event_id""")
            except Exception:pass

def start_worker():
    """Forward worker observations off the Hatchet execution thread."""
    global _worker_stop,_worker_thread
    if not enabled():return
    from agent_platform.native_workflows import _worker_endpoint
    try:endpoint,token=_worker_endpoint()
    except RuntimeError:return
    endpoint=endpoint.rsplit("/internal/",1)[0]+"/internal/admin/service-trace"
    _worker_stop=Event()
    def run():
        import httpx
        with httpx.Client(trust_env=False,follow_redirects=False,timeout=3) as http:
            while not _worker_stop.wait(.5):
                batch=_take()
                if batch:
                    ok=False
                    try:ok=http.post(endpoint,json=batch,headers={"Authorization":"Bearer "+token}).status_code==200
                    except Exception:pass
                    _settle(batch,ok)
    _worker_thread=Thread(target=run,daemon=True,name="dz-worker-service-trace")
    _worker_thread.start()

def stop_worker():
    if _worker_stop is not None:_worker_stop.set()
    if _worker_thread is not None:_worker_thread.join(timeout=4)

def verified_parent(headers,method,path):
    """Accept an exact Web-issued HMAC or already authenticated private worker/gateway parent."""
    parent=headers.get("traceparent","")
    if not re.fullmatch(r"00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}",parent) or not hex_id(parent[3:35],32) or not hex_id(parent[36:52],16):
        return None
    token=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    stamp=headers.get("x-dz-trace-time",""); sig=headers.get("x-dz-trace-proof","")
    if len(token)>=40 and re.fullmatch(r"[0-9]{10}",stamp) and abs(time()-int(stamp))<=120 and re.fullmatch(r"[0-9a-f]{64}",sig):
        expected=hmac.new(token.encode(),f"dz-edge-v1\n{stamp}\n{method}\n{path}\n{parent}".encode(),hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig,expected):return parent
    worker_paths={"/internal/agents/native-workflow/wake","/internal/agents/native-event/wake",
                  "/internal/agents/native-cron/wake","/internal/agents/sandbox-maintenance",
                  "/internal/agents/foreground-recovery"}
    key=("DRAGONZPYDER_AGENT_GATEWAY_SERVICE_TOKEN" if path.startswith("/internal/agent/v1/")
         else "DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN" if path in worker_paths
         else "DRAGONZPYDER_AGENT_SERVICE_TOKEN" if path=="/internal/agents/run" else None)
    secret=os.getenv(key,"") if key else ""
    if len(secret)>=40 and hmac.compare_digest(headers.get("authorization",""),"Bearer "+secret):
        return parent
    return None

def checkpoint(operation,stage,*,duration_ms=None,status=None,origin_request_id=None):
    if not enabled():return
    try:
        from opentelemetry import trace
        ctx=trace.get_current_span().get_span_context()
        if ctx.is_valid:
            enqueue(event("api",f"{ctx.trace_id:032x}",f"{ctx.span_id:016x}",None,
                          operation,stage,duration_ms=duration_ms,status=status,origin_request_id=origin_request_id))
    except Exception:pass

class ServiceTraceMiddleware:
    """ASGI lifecycle includes pre-auth rejection, first body, terminal send and abort."""
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"] not in {"http","websocket"} or not enabled() or scope.get("path")=="/internal/admin/service-trace":
            return await self.app(scope,receive,send)
        from starlette.datastructures import Headers
        from admin_records import area_for
        from observability import operation_span
        path=scope.get("path","");method=scope.get("method","GET")
        parent=verified_parent(Headers(scope=scope),method,path)
        operation="http."+area_for(path)
        started=monotonic();status=None;first=False;finished=False
        with operation_span(operation,parent_headers={"traceparent":parent or ""}) as span:
            async def observed_send(message):
                nonlocal status,first,finished
                await send(message)
                kind=message["type"]
                if kind=="http.response.start":
                    status=message["status"];span.set_attribute("http.response.status_code",status)
                    checkpoint(operation,"headers",duration_ms=(monotonic()-started)*1000,status=status)
                elif kind in ("http.response.body","websocket.send"):
                    if not first and (message.get("body") or kind=="websocket.send"):
                        first=True;checkpoint(operation,"first_body",duration_ms=(monotonic()-started)*1000,status=status)
                    if kind=="http.response.body" and not message.get("more_body",False):
                        finished=True;checkpoint(operation,"finished",duration_ms=(monotonic()-started)*1000,status=status)
                elif kind=="websocket.close":
                    finished=True;checkpoint(operation,"finished",duration_ms=(monotonic()-started)*1000)
            try:
                await self.app(scope,receive,observed_send)
            except asyncio.CancelledError:
                checkpoint(operation,"cancelled",duration_ms=(monotonic()-started)*1000,status=status);raise
            except BaseException:
                checkpoint(operation,"failed",duration_ms=(monotonic()-started)*1000,status=status);raise
            else:
                if not finished:checkpoint(operation,"disconnected",duration_ms=(monotonic()-started)*1000,status=status)
