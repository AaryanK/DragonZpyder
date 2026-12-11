"""Read-only, bounded Hatchet scheduler inventory. No task dispatch or mutation."""
import asyncio
from datetime import datetime, timedelta, timezone
from time import monotonic
from uuid import UUID


def unavailable():
    return {"state":"unavailable","rows":[],"truncated":False,"observed_at":None}


def report(rows, *, truncated=False):
    return {"state":"available","rows":rows,"truncated":truncated,
            "observed_at":datetime.now(timezone.utc).isoformat()}


def _count(value):
    return value if type(value) is int and value>=0 else None


def _timestamp(value):
    return value.isoformat() if isinstance(value,datetime) else None


def _worker_id(value):
    try:
        return str(UUID(str(value)))
    except (ValueError,TypeError,AttributeError):
        return None


def project_workers(payload):
    workers=getattr(payload,"rows",None)
    if not isinstance(workers,list):
        return unavailable()
    rows=[]
    for worker in workers[:100]:
        status=getattr(getattr(worker,"status",None),"value",None)
        actions=getattr(worker,"actions",None)
        workflows=getattr(worker,"registered_workflows",None)
        slots=getattr(worker,"slot_config",None)
        default_slot=slots.get("default") if isinstance(slots,dict) else None
        durable_slot=slots.get("durable") if isinstance(slots,dict) else None
        # Never return arbitrary worker labels, names, webhook URLs or task data.
        rows.append({
            "worker_id":_worker_id(getattr(getattr(worker,"metadata",None),"id",None)),
            "worker_family":"dragonzpyder-agent-worker" if getattr(worker,"name",None)=="dragonzpyder-agent-worker" else "other",
            "status":status if status in ("ACTIVE","INACTIVE","PAUSED") else None,
            "last_heartbeat_at":_timestamp(getattr(worker,"last_heartbeat_at",None)),
            "last_listener_established":_timestamp(getattr(worker,"last_listener_established",None)),
            "registered_actions":len(actions) if isinstance(actions,list) else None,
            "registered_workflows":len(workflows) if isinstance(workflows,list) else None,
            "slot_config_entries":len(slots) if isinstance(slots,dict) else None,
            "default_slot_limit":_count(getattr(default_slot,"limit",None)),
            "default_slots_available":_count(getattr(default_slot,"available",None)),
            "durable_slot_limit":_count(getattr(durable_slot,"limit",None)),
            "durable_slots_available":_count(getattr(durable_slot,"available",None)),
        })
    pagination=getattr(payload,"pagination",None)
    return report(rows,truncated=len(workers)>100 or getattr(pagination,"next_page",None) is not None)


def project_queues(payload):
    queues=getattr(payload,"queues",None)
    if not isinstance(queues,dict):
        return unavailable()
    # Names can carry arbitrary tenant identifiers; return counts only.
    counts=[_count(v) for v in queues.values()]
    unknown=sum(v is None for v in counts)
    return report([{"reported_queues":len(counts),"queues_without_numeric_count":unknown,
                    "queued_step_runs_total":sum(counts) if unknown==0 else None}])


def project_tasks(payload, since, until):
    if not isinstance(payload,list):
        return unavailable()
    known={"QUEUED","RUNNING","COMPLETED","FAILED","CANCELLED"}
    counts={}
    for item in payload:
        status=getattr(getattr(item,"status",None),"value",None)
        count=_count(getattr(item,"count",None))
        if status in known and count is not None:
            # Duplicate or unknown status is not silently interpreted as zero.
            if status in counts:
                return unavailable()
            counts[status]=count
    return report([{"status":status.lower(),"count":counts.get(status),
                    "window_start":since.isoformat(),"window_end":until.isoformat()}
                   for status in sorted(known)])


def _read_source(source):
    try:
        # Use the SDK's configured tenant and TLS/REST client. Generated GET
        # methods support bounded transport timeouts and pagination (v1 SDK).
        # No arbitrary endpoint or tenant supplied by a browser.
        from hatchet_sdk.config import ClientConfig
        from hatchet_sdk.clients.v1.api_client import BaseRestClient
        from hatchet_sdk.clients.rest.api.worker_api import WorkerApi
        from hatchet_sdk.clients.rest.api.tenant_api import TenantApi
        from hatchet_sdk.clients.rest.api.task_api import TaskApi
        config=ClientConfig()
        client=BaseRestClient(config)
        with client.client() as api:
            args={"tenant":config.tenant_id,"_request_timeout":(2.0,3.0)}
            if source=="workers":
                return project_workers(WorkerApi(api).worker_list(limit=101,**args))
            if source=="queue":
                return project_queues(TenantApi(api).tenant_get_step_run_queue_metrics(**args))
            if source=="tasks":
                until=datetime.now(timezone.utc)
                since=until-timedelta(hours=24)
                return project_tasks(TaskApi(api).v1_task_list_status_metrics(
                    since=since,until=until,**args),since,until)
    except Exception:
        # No provider exception text, client configuration or auth details.
        pass
    return unavailable()


class HatchetMonitor:
    """One in-flight read per source, with a short per-process cache.

    SDK REST requests run in threads. A timed-out HTTP consumer does not cancel
    the underlying thread and admit unlimited replacements. The single-flight
    slot is retained until the original read actually completes.
    """
    def __init__(self, read=_read_source, clock=monotonic):
        self.read=read
        self.clock=clock
        self.tasks={}
        self.cache={}

    async def source(self, name):
        cached=self.cache.get(name)
        if cached is not None and self.clock()-cached[0]<15:
            return cached[1]
        task=self.tasks.get(name)
        if task is None:
            task=asyncio.create_task(asyncio.to_thread(self.read,name))
            self.tasks[name]=task
        done,_=await asyncio.wait({task},timeout=5)
        if not done:
            return unavailable()
        try:
            value=task.result()
        except (Exception,asyncio.CancelledError):
            value=unavailable()
        if self.tasks.get(name) is task:
            self.tasks.pop(name,None)
            self.cache[name]=(self.clock(),value)
        return value

    async def snapshot(self):
        names=("workers","queue","tasks")
        values=await asyncio.gather(*(self.source(name) for name in names))
        return dict(zip(names,values))


monitor=HatchetMonitor()
