"""Metadata-only Web edge observations and authenticated trace propagation.

Use the existing administrative service credential only for the private API
transport; never forward a browser-supplied trace parent or proof. No additional
request latency is introduced by exporting: the bounded queue drains separately.
"""
from collections import deque
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
import asyncio
import hashlib
import hmac
import logging
import os
import re
from time import monotonic,time
from uuid import UUID,uuid4

log=logging.getLogger("dragonzpyder.web.trace")
_context=ContextVar("dz_web_trace",default=None)
_queue=deque()
_counts={"observed":0,"dropped":0,"failed":0,"accepted":0}
LIMIT=4096
_epoch=str(uuid4())

def enabled():return os.getenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED")=="1"

def area(path):
    for prefix,value in (("/admin","admin"),("/dz/v2/personal/chat","chat"),("/dz/v2/personal/voice","voice"),
      ("/dz/v2/personal/workflows","workflows"),("/dz/v2/personal/goals","workflows"),("/dz/internal/mcp","mcp"),
      ("/dz/identity","identity"),("/dz/v2/personal/files","files"),("/app","web")):
        if path==prefix or path.startswith(prefix+"/"):return value
    return "other"

def emit(ctx,operation,stage,started,status=None):
    if ctx is None or not enabled():return
    trace,span,parent=ctx
    sha=os.getenv("RAILWAY_GIT_COMMIT_SHA","")
    try:deployment=str(UUID(os.getenv("RAILWAY_DEPLOYMENT_ID","")))
    except ValueError:deployment=None
    row={"event_id":str(uuid4()),"service":"web","trace_id":trace,"span_id":span,"parent_span_id":parent,
      "operation":operation,"stage":stage,"observed_at":datetime.now(timezone.utc).isoformat(),
      "duration_ms":(monotonic()-started)*1000,"status":status,"origin_request_id":None,
      "goal_id":None,"linked_trace_id":None,"deployed_sha":sha if re.fullmatch("[0-9a-f]{40}",sha) else None,
      "deployment_id":deployment}
    _counts["observed"]+=1
    if len(_queue)>=LIMIT:_counts["dropped"]+=1;return
    _queue.append(row)
    log.info("DZ_SERVICE_TRACE service=web trace=%s span=%s operation=%s stage=%s duration_ms=%s status=%s",
             trace,span,operation,stage,row["duration_ms"],status)

def signed_headers(method,path):
    ctx=_context.get();secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    if not enabled() or ctx is None or len(secret)<40:return {}
    parent=f"00-{ctx[0]}-{ctx[1]}-01";stamp=str(int(time()))
    proof=hmac.new(secret.encode(),f"dz-edge-v1\n{stamp}\n{method}\n{path}\n{parent}".encode(),hashlib.sha256).hexdigest()
    return {"traceparent":parent,"x-dz-trace-time":stamp,"x-dz-trace-proof":proof}

def proxy_trace(fn):
    @wraps(fn)
    async def wrapped(*args,**kwargs):
        parent=_context.get()
        if parent is None:return await fn(*args,**kwargs)
        ctx=(parent[0],uuid4().hex[:16],parent[1]);token=_context.set(ctx);started=monotonic()
        emit(ctx,"web.proxy","started",started)
        try:
            response=await fn(*args,**kwargs)
            # Stream return means upstream response headers, not stream completion.
            emit(ctx,"web.proxy","returned",started,response.status_code)
            return response
        except asyncio.CancelledError:
            emit(ctx,"web.proxy","cancelled",started);raise
        except BaseException:
            emit(ctx,"web.proxy","failed",started);raise
        finally:_context.reset(token)
    return wrapped

async def drain(http,api):
    secret=os.getenv("DRAGONZPYDER_ADMIN_TOKEN","")
    if len(secret)<40:return
    last_health=0.0
    while True:
        await asyncio.sleep(.5)
        if monotonic()-last_health>=30:
            last_health=monotonic()
            try:
                await http.post(api+"/internal/admin/service-trace",json={"health":{
                    "epoch":_epoch,"observed_at":datetime.now(timezone.utc).isoformat(),
                    "metrics":{"enabled":enabled(),"pending":len(_queue),"observed":_counts["observed"],
                    "persisted":_counts["accepted"],"dropped":_counts["dropped"],"write_failed":_counts["failed"]}}},
                    headers={"authorization":"Bearer "+secret,"cookie":""},timeout=3,follow_redirects=False)
            except Exception:pass
        if not _queue:continue
        batch=[_queue.popleft() for _ in range(min(len(_queue),128))]
        try:
            response=await http.post(api+"/internal/admin/service-trace",json=batch,
                headers={"authorization":"Bearer "+secret,"cookie":""},timeout=3,follow_redirects=False)
            if response.status_code!=200:raise RuntimeError("Trace batch rejected")
        except Exception:
            _counts["failed"]+=len(batch)
            log.warning("DZ_WEB_TRACE_EXPORT_UNCONFIRMED count=%s",len(batch))
        else:_counts["accepted"]+=len(batch)

class EdgeTraceMiddleware:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if not enabled() or scope["type"] not in {"http","websocket"}:
            return await self.app(scope,receive,send)
        ctx=(uuid4().hex,uuid4().hex[:16],None);token=_context.set(ctx)
        operation="http."+area(scope.get("path",""));started=monotonic()
        status=None;first=False;finished=False
        emit(ctx,operation,"started",started)
        async def observed(message):
            nonlocal status,first,finished
            await send(message)
            kind=message["type"]
            if kind=="http.response.start":
                status=message["status"];emit(ctx,operation,"headers",started,status)
            elif kind in ("http.response.body","websocket.send"):
                if not first and (message.get("body") or kind=="websocket.send"):
                    first=True;emit(ctx,operation,"first_body",started,status)
                if kind=="http.response.body" and not message.get("more_body",False):
                    finished=True;emit(ctx,operation,"finished",started,status)
            elif kind=="websocket.close":
                finished=True;emit(ctx,operation,"finished",started)
        try:
            await self.app(scope,receive,observed)
        except asyncio.CancelledError:
            emit(ctx,operation,"cancelled",started,status);raise
        except BaseException:
            emit(ctx,operation,"failed",started,status);raise
        else:
            if not finished:emit(ctx,operation,"disconnected",started,status)
        finally:_context.reset(token)
