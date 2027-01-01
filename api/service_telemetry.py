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
import json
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
    "computer.mcp","computer.allocation","computer.cleanup","computer.cancel","computer.status",
    "computer.operation","computer.reconciliation","storage.conversation","storage.identity","artifact.put","artifact.read","artifact.delete","artifact.describe","research.search","research.fetch","mcp.catalog","mcp.describe","mcp.invoke","api.workflow.schedule","api.workflow.phase","voice.transcription","voice.canonical_chat",
    "voice.speech","voice.speech_stream","voice.playback","voice.asr_turn","voice.language_observed","voice.audio_first","voice.audio_send","voice.audio_client_scheduled","api.workflow.dag.wave","api.workflow.dag.claim","web.proxy",
    *("http."+area for area in AREAS),
}
STAGES = {"started","headers","first_body","finished","disconnected","failed","cancelled",
          "returned","denied","unconfirmed","attempted","recorded","no_speech","rejected","body_finished"}
QUEUE_LIMIT=4096
BATCH_LIMIT=128
_queue=deque()
_lock=Lock()
_counts={"observed":0,"persisted":0,"dropped":0,"write_failed":0}
_epoch=str(uuid4())
_pending_health={}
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
ALTER TABLE dz_service_trace_events ADD COLUMN IF NOT EXISTS attempt_ref text;
ALTER TABLE dz_service_trace_events ADD COLUMN IF NOT EXISTS phase_sequence integer;
CREATE TABLE IF NOT EXISTS dz_service_trace_health(
 service text NOT NULL, epoch uuid NOT NULL, observed_at timestamptz NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now(), metrics jsonb NOT NULL,
 PRIMARY KEY(service,epoch)
);
CREATE INDEX IF NOT EXISTS dz_service_trace_health_time ON dz_service_trace_health(recorded_at);
CREATE INDEX IF NOT EXISTS dz_service_trace_time ON dz_service_trace_events(recorded_at);
CREATE INDEX IF NOT EXISTS dz_service_trace_trace ON dz_service_trace_events(trace_id,recorded_at);
CREATE INDEX IF NOT EXISTS dz_service_trace_origin ON dz_service_trace_events(origin_request_id,recorded_at)
 WHERE origin_request_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS dz_service_trace_goal ON dz_service_trace_events(goal_id,recorded_at)
 WHERE goal_id IS NOT NULL;
"""
INSERT="""INSERT INTO dz_service_trace_events(event_id,service,trace_id,span_id,parent_span_id,
 operation,stage,observed_at,duration_ms,status,origin_request_id,goal_id,linked_trace_id,deployed_sha,deployment_id,attempt_ref,phase_sequence)
 VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17) ON CONFLICT(event_id) DO NOTHING"""
COLUMNS="service,trace_id,span_id,parent_span_id,operation,stage,observed_at,duration_ms,status,origin_request_id,goal_id,linked_trace_id,deployed_sha,deployment_id,recorded_at,attempt_ref,phase_sequence"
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
 FROM (SELECT DISTINCT ON (service,trace_id,span_id,operation,stage,
   CASE WHEN operation LIKE 'http.%' AND stage='finished' THEN NULL ELSE event_id END)
   * FROM dz_service_trace_events WHERE recorded_at>=now()-interval '24 hours'
   ORDER BY service,trace_id,span_id,operation,stage,
   CASE WHEN operation LIKE 'http.%' AND stage='finished' THEN NULL ELSE event_id END,
   duration_ms DESC NULLS LAST) observed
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
          origin_request_id=None,goal_id=None,linked_trace_id=None,observed_at=None,attempt_ref=None,phase_sequence=None):
    row={"event_id":str(uuid4()),"service":service,"trace_id":trace_id,"span_id":span_id,
            "parent_span_id":parent_span_id,"operation":operation,"stage":stage,
            "observed_at":observed_at or datetime.now(timezone.utc).isoformat(),
            "duration_ms":duration_ms,"status":status,
            "origin_request_id":str(origin_request_id) if origin_request_id else None,
            "goal_id":str(goal_id) if goal_id else None,"linked_trace_id":linked_trace_id,**revision()}
    if attempt_ref is not None or phase_sequence is not None:
        row.update(attempt_ref=attempt_ref,phase_sequence=phase_sequence)
    return row

def normalize(item,service):
    """Return trusted scalar SQL tuple; service authority is selected by caller."""
    if not isinstance(item,dict) or set(item)-{"attempt_ref","phase_sequence"}!={"event_id","service","trace_id","span_id","parent_span_id",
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
    attempt=e.get("attempt_ref");sequence=e.get("phase_sequence")
    if attempt is not None or sequence is not None:
        if service!="api" or operation!="api.workflow.dag.node" or not goal or not isinstance(attempt,str) or not re.fullmatch(r"att_[0-9a-f]{32}",attempt) or type(sequence) is not int or not 0<=sequence<=1000:
            raise ValueError("Invalid DAG attempt correlation")
    return eid,service,trace,span,parent,operation,stage,stamp,duration,status,origin,goal,link,sha,deploy,attempt,sequence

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

# Per-process epochs prevent restarts from resetting earlier counters. Computer
# snapshots come only from a separately authenticated runner response.
COUNTER_KEYS={"enabled","observed","persisted","pending","dropped","write_failed"}
RESOURCE_KEYS={"memory_current","memory_limit","anon","file","inactive_file","slab","kernel","shmem","pids_current",
 "runner_rss","runner_heap_used","other_visible_process_rss_sum","other_visible_processes","process_reads_missing",
 "process_scan_complete","descendant_rss_sum","descendant_processes","local_allocations","local_busy","local_creating","local_idle"}
OWNER_GROUP_KEYS={"active_roots_observed","owner_groups_observed","largest_owner_rss_sum","largest_owner_process_count","largest_owner_cpu_ticks"}
RESOURCE_V2_KEYS={"active_file","cpu_usec","io_read_bytes","io_write_bytes","latest_workloads","latest_cache_advice"}
WORKLOAD_COUNTERS={"duration_ms","memory_before_bytes","peak_memory_bytes","memory_after_bytes","cpu_usec","read_bytes","write_bytes","peak_rss_sum_bytes","peak_processes","samples"}
WORKLOAD_DELTAS={"file_delta_bytes","anon_delta_bytes"}
STARTUP_KEYS={"fresh_guest_isolation","coordination","namespace_coordination","computer_qualification","namespace_network","python_workspace",
 "fresh_guest_browser","descendant_cleanup","workspace_handoff","snapshot_rollback","personal_disk","concurrent_guests"}
EXPORT_KEYS={"configured","pending","inflight","queued","accepted","failed","dropped"}

def health_snapshot():
    return {"epoch":_epoch,"observed_at":datetime.now(timezone.utc).isoformat(),"metrics":health()}

def normalize_health(item,service):
    if service not in SERVICES or not isinstance(item,dict) or set(item)!={"epoch","observed_at","metrics"}:
        raise ValueError("Invalid health envelope")
    epoch=uuid_value(item["epoch"])
    stamp=datetime.fromisoformat(item["observed_at"])
    if not epoch or stamp.tzinfo is None or abs((datetime.now(timezone.utc)-stamp).total_seconds())>8*86400:
        raise ValueError("Invalid health identity")
    metrics=item["metrics"]
    def nonnegative(n):
        return type(n) is int and 0<=n<=2**53-1
    if not isinstance(metrics,dict):raise ValueError("Invalid metrics")
    if service=="computer":
        base_keys=RESOURCE_KEYS|{"startup","external_export","largest_visible_processes"}
        if set(metrics) not in (base_keys,base_keys|OWNER_GROUP_KEYS,base_keys|OWNER_GROUP_KEYS|RESOURCE_V2_KEYS):raise ValueError("Invalid Computer metrics")
        if RESOURCE_V2_KEYS <= set(metrics):
            def signed_delta(n):
                return type(n) is int and -(2**53-1)<=n<=2**53-1
            if any(metrics[k] is not None and not nonnegative(metrics[k]) for k in ("active_file","cpu_usec","io_read_bytes","io_write_bytes")):
                raise ValueError("Invalid extended resource counters")
            profiles=metrics["latest_workloads"]
            if not isinstance(profiles,dict) or set(profiles)-{"python.exec","terminal.exec"}:
                raise ValueError("Invalid workload profiles")
            for profile in profiles.values():
                if (not isinstance(profile,dict) or set(profile)!=WORKLOAD_COUNTERS|WORKLOAD_DELTAS|{"ok","cleanup"} or
                    any(type(profile[k]) is not bool for k in ("ok","cleanup")) or
                    not nonnegative(profile["duration_ms"]) or not nonnegative(profile["samples"]) or
                    any(profile[k] is not None and not nonnegative(profile[k]) for k in WORKLOAD_COUNTERS) or
                    any(profile[k] is not None and not signed_delta(profile[k]) for k in WORKLOAD_DELTAS)):
                    raise ValueError("Invalid workload resource profile")
            advice=metrics["latest_cache_advice"]
            if advice is not None and (not isinstance(advice,dict) or set(advice)!={"app","outcome","requested_bytes","file_cache_delta_bytes"} or
                    advice["app"] not in ("chromium","blender") or advice["outcome"] not in ("accepted","failed") or
                    (advice["outcome"]=="accepted" and (not nonnegative(advice["requested_bytes"]) or not 0<advice["requested_bytes"]<=64*1024*1024)) or
                    (advice["outcome"]=="failed" and advice["requested_bytes"] is not None) or
                    (advice["file_cache_delta_bytes"] is not None and not signed_delta(advice["file_cache_delta_bytes"]))):
                raise ValueError("Invalid cache advice metrics")
        if type(metrics["process_scan_complete"]) is not bool:raise ValueError("Invalid scan flag")
        if any(v is not None and not nonnegative(v) for k,v in metrics.items() if k in (RESOURCE_KEYS|OWNER_GROUP_KEYS)-{"process_scan_complete"}):
            raise ValueError("Invalid resource counter")
        processes=metrics["largest_visible_processes"]
        if not isinstance(processes,list) or len(processes)>8 or any(not isinstance(v,dict) or set(v)!={"family","rss","descendant"} or type(v["descendant"]) is not bool or
            v["family"] not in {"python","python3","node","chromium","chrome","ffmpeg","bwrap","Xvfb","soffice.bin","blender","openscad","other"} or
            not nonnegative(v["rss"]) for v in processes):raise ValueError("Invalid process metrics")
        startup=metrics["startup"];export=metrics["external_export"]
        if (not isinstance(startup,dict) or set(startup)-STARTUP_KEYS or any(
            not isinstance(v,dict) or set(v)!={"ms","ok"} or not nonnegative(v["ms"]) or type(v["ok"]) is not bool for v in startup.values())):
            raise ValueError("Invalid startup metrics")
        if (not isinstance(export,dict) or set(export)!=EXPORT_KEYS or any(
            (type(v) is not bool if k in {"configured","inflight"} else not nonnegative(v)) for k,v in export.items())):
            raise ValueError("Invalid exporter counters")
    elif (set(metrics)!=COUNTER_KEYS or type(metrics["enabled"]) is not bool or
          any(not nonnegative(v) for k,v in metrics.items() if k!="enabled")):
        raise ValueError("Invalid writer counters")
    return service,epoch,stamp,json.dumps(metrics,separators=(",",":"))

async def persist_health(item,service):
    values=normalize_health(item,service)
    from agent_platform.first_party_chat import _conversation_db
    async with asyncio.timeout(3):
        async with _conversation_db() as db:
            await db.execute("""INSERT INTO dz_service_trace_health(service,epoch,observed_at,metrics)
              VALUES($1,$2,$3,$4::jsonb) ON CONFLICT(service,epoch) DO UPDATE SET
              observed_at=excluded.observed_at,metrics=excluded.metrics,recorded_at=now()
              WHERE excluded.observed_at>dz_service_trace_health.observed_at""",*values)

def enqueue_computer_health(item):
    if not enabled():return
    _,epoch,stamp,_=normalize_health(item,"computer")
    with _lock:
        if len(_pending_health)>=64 and epoch not in _pending_health:return
        old=_pending_health.get(epoch)
        if old is None or stamp>datetime.fromisoformat(old["observed_at"]):_pending_health[epoch]=item

HEALTH_SUMMARY="""WITH services(service) AS (VALUES ('api'),('web'),('worker'),('computer'))
 SELECT s.service,count(h.epoch) FILTER(WHERE h.observed_at>=now()-interval '2 minutes') AS fresh_reporters,
 count(h.epoch) FILTER(WHERE h.observed_at<now()-interval '2 minutes') AS stale_reporters,
 max(h.observed_at) AS last_observed,
 sum((h.metrics->>'observed')::bigint) FILTER(WHERE h.observed_at>=now()-interval '2 minutes' AND s.service<>'computer')::bigint AS observed,
 sum((h.metrics->>'persisted')::bigint) FILTER(WHERE h.observed_at>=now()-interval '2 minutes' AND s.service<>'computer')::bigint AS persisted,
 sum((h.metrics->>'pending')::bigint) FILTER(WHERE h.observed_at>=now()-interval '2 minutes' AND s.service<>'computer')::bigint AS pending,
 sum((h.metrics->>'dropped')::bigint) FILTER(WHERE h.observed_at>=now()-interval '2 minutes' AND s.service<>'computer')::bigint AS dropped,
 sum((h.metrics->>'write_failed')::bigint) FILTER(WHERE h.observed_at>=now()-interval '2 minutes' AND s.service<>'computer')::bigint AS write_failed
 FROM services s LEFT JOIN dz_service_trace_health h ON h.service=s.service AND h.recorded_at>=now()-interval '7 days'
 GROUP BY s.service ORDER BY s.service"""
HEALTH_ROWS="""SELECT service,epoch,observed_at,recorded_at,
  now()-observed_at>interval '2 minutes' AS stale,metrics::text AS metrics
  FROM dz_service_trace_health WHERE recorded_at>=now()-interval '7 days'
  ORDER BY observed_at DESC LIMIT 101"""
# Missing is a candidate gap, not evidence of a crash. Recent/open spans and
# explicitly observed terminal results are excluded; long streams may still run.
# The lease token is never returned; sha256(uuid_send(...)) matches the
# existing opaque public attempt reference. Dependency edges are sequence IDs.
DAG_ATTEMPTS="""WITH goals AS (
 SELECT DISTINCT goal_id FROM dz_service_trace_events WHERE trace_id=$1
 AND goal_id IS NOT NULL AND recorded_at>=now()-interval '7 days'
), phases AS (
 SELECT w.goal_id,(p.ordinality-1)::int AS sequence,p.value
 FROM dz_native_workflows w JOIN goals g USING(goal_id)
 CROSS JOIN LATERAL jsonb_array_elements(w.plan->'phases') WITH ORDINALITY p(value,ordinality)
 WHERE w.plan->>'execution_mode'='dag_v1'
)
 SELECT n.goal_id,n.sequence,n.state,n.error_code,n.attempts,
 a.attempt_number,a.state AS attempt_state,a.started_at AS claimed_at,a.finished_at AS settled_at,
 a.execution_started_at,a.execution_finished_at,
 CASE WHEN a.attempt_id IS NOT NULL THEN 'att_'||substr(encode(sha256(convert_to('dz-dag-attempt-v1:','UTF8')||uuid_send(a.attempt_id)),'hex'),1,32) END AS attempt_ref,
 (SELECT string_agg(parent.sequence::text,',' ORDER BY parent.sequence)
 FROM phases parent WHERE parent.goal_id=n.goal_id AND
 coalesce(p.value->'depends_on','[]'::jsonb) ? (parent.value->>'id')) AS dependency_sequences
 FROM dz_native_workflow_nodes n JOIN goals g USING(goal_id)
 JOIN phases p ON p.goal_id=n.goal_id AND p.sequence=n.sequence
 LEFT JOIN dz_native_workflow_node_attempts a ON a.goal_id=n.goal_id AND a.phase_id=n.phase_id
 ORDER BY n.goal_id,n.sequence,a.attempt_number LIMIT 101"""
INCIDENTS="""WITH terminal AS (
 SELECT DISTINCT ON (service,trace_id,span_id,operation)
 service,trace_id,span_id,operation,stage,status,duration_ms,observed_at
 FROM dz_service_trace_events WHERE recorded_at>=now()-interval '24 hours'
 AND stage IN ('finished','failed','cancelled','disconnected','returned','denied','unconfirmed','rejected','recorded')
 ORDER BY service,trace_id,span_id,operation,
 (stage IN ('failed','unconfirmed','rejected') OR coalesce(status,0)>=400) DESC,
 duration_ms DESC NULLS LAST,observed_at DESC)
 SELECT service,operation,count(*) AS terminal_spans,
 count(*) FILTER(WHERE stage IN ('failed','unconfirmed','rejected') OR status>=400) AS issue_spans,
 max(duration_ms) AS max_ms,percentile_cont(.95) WITHIN GROUP(ORDER BY duration_ms) AS p95_ms,
 (array_agg(trace_id ORDER BY duration_ms DESC NULLS LAST))[1] AS slow_trace_id,
 (array_agg(trace_id ORDER BY observed_at DESC) FILTER(WHERE stage IN ('failed','unconfirmed','rejected') OR status>=400))[1] AS recent_issue_trace_id
 FROM terminal GROUP BY service,operation ORDER BY issue_spans DESC,p95_ms DESC NULLS LAST LIMIT 31"""
GAPS="""SELECT service,operation,trace_id,span_id,min(observed_at) AS first_seen
 FROM dz_service_trace_events WHERE recorded_at>=now()-interval '24 hours'
 GROUP BY service,operation,trace_id,span_id
 HAVING bool_or(stage='started') AND NOT bool_or(stage IN
 ('finished','body_finished','failed','cancelled','disconnected','returned','denied','unconfirmed','rejected'))
 AND max(observed_at)<now()-interval '5 minutes'
 ORDER BY first_seen DESC LIMIT 101"""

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
    last_prune=0.0;last_health=0.0
    while True:
        await asyncio.sleep(.5)
        batch=_take()
        if batch:
            try:
                await persist(batch)
            except Exception:
                _settle(batch,False)
            else:_settle(batch,True)
        if monotonic()-last_health>=30:
            last_health=monotonic()
            with _lock:
                snapshots=list(_pending_health.values());_pending_health.clear()
            try:await persist_health(health_snapshot(),"api")
            except Exception:pass
            for snapshot in snapshots:
                try:await persist_health(snapshot,"computer")
                except Exception:pass
        if monotonic()-last_prune>=60:
            last_prune=monotonic()
            try:
                from agent_platform.first_party_chat import _conversation_db
                async with asyncio.timeout(2):
                    async with _conversation_db() as db:
                        await db.execute("""WITH expired AS (SELECT event_id FROM dz_service_trace_events
                        WHERE recorded_at<now()-interval '7 days' ORDER BY recorded_at LIMIT 5000)
                        DELETE FROM dz_service_trace_events t USING expired e WHERE t.event_id=e.event_id""")
                        await db.execute("DELETE FROM dz_service_trace_health WHERE recorded_at<now()-interval '7 days'")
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
            last_health=0.0
            while not _worker_stop.wait(.5):
                if monotonic()-last_health>=30:
                    last_health=monotonic()
                    try:http.post(endpoint,json={"health":health_snapshot()},headers={"Authorization":"Bearer "+token})
                    except Exception:pass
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

def measurement(operation,stage,*,duration_ms=None):
    """One measured observation with its own span identity under the current
    authenticated context; repeated media turns must not alias one socket span."""
    if not enabled():return
    try:
        from opentelemetry import trace
        ctx=trace.get_current_span().get_span_context()
        if ctx.is_valid:
            enqueue(event("api",f"{ctx.trace_id:032x}",uuid4().hex[:16],f"{ctx.span_id:016x}",
                          operation,stage,duration_ms=duration_ms))
    except Exception:pass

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
        current=trace.get_current_span();ctx=current.get_span_context()
        if ctx.is_valid:
            enqueue(event("api",f"{ctx.trace_id:032x}",f"{ctx.span_id:016x}",
                          f"{current.parent.span_id:016x}" if getattr(current,"parent",None) and current.parent.is_valid else None,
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
                        finished=True;checkpoint(operation,"body_finished",duration_ms=(monotonic()-started)*1000,status=status)
                elif kind=="websocket.close":
                    finished=True;checkpoint(operation,"body_finished",duration_ms=(monotonic()-started)*1000)
            try:
                await self.app(scope,receive,observed_send)
            except asyncio.CancelledError:
                checkpoint(operation,"cancelled",duration_ms=(monotonic()-started)*1000,status=status);raise
            except BaseException:
                checkpoint(operation,"failed",duration_ms=(monotonic()-started)*1000,status=status);raise
            else:
                if not finished:checkpoint(operation,"disconnected",duration_ms=(monotonic()-started)*1000,status=status)
