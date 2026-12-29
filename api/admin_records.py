"""Bounded administrator-only investigation archive and sanitized HTTP error journal."""
import asyncio
import json
import logging
import os
from uuid import UUID, uuid4
from agent_platform.execution_journal import revision_identity

log=logging.getLogger("dragonzpyder.admin")
SCHEMA="""
CREATE TABLE IF NOT EXISTS dz_admin_error_events (
    id uuid PRIMARY KEY, occurred_at timestamptz NOT NULL DEFAULT now(),
    service text NOT NULL, area text NOT NULL, method text NOT NULL, status integer NOT NULL,
    category text NOT NULL
);
ALTER TABLE dz_admin_error_events ADD COLUMN IF NOT EXISTS deployed_sha text;
ALTER TABLE dz_admin_error_events ADD COLUMN IF NOT EXISTS deployment_id uuid;
CREATE INDEX IF NOT EXISTS dz_admin_error_events_time_idx ON dz_admin_error_events(occurred_at DESC);
CREATE TABLE IF NOT EXISTS dz_admin_investigations (
    id uuid PRIMARY KEY, actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    question text NOT NULL, report jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS dz_admin_investigations_actor_idx ON dz_admin_investigations(actor,created_at DESC);
"""
AREAS=frozenset({"chat","voice","workflows","mcp","identity","admin","inference","files","web","other"})
METHODS=frozenset({"GET","POST","PUT","PATCH","DELETE","HEAD","OPTIONS"})
CATEGORIES=frozenset({"http_error","unhandled_exception"})
_write_slots=asyncio.Semaphore(8)
SERVICES=frozenset({"api","web"})

def area_for(path):
    # No arbitrary URL, query, credentials, user IDs or exception message in journal.
    for prefix,area in (("/internal/admin","admin"),("/admin","admin"),("/v2/personal/chat","chat"),
        ("/v2/personal/voice","voice"),("/v2/personal/workflows","workflows"),
        ("/v2/personal/goals","workflows"),("/internal/mcp","mcp"),("/identity","identity"),
        ("/internal/agent","inference"),("/v1","inference"),("/v2/personal/files","files")):
        if path==prefix or path.startswith(prefix+"/"):
            return area
    return "other"

def should_record(status):
    return type(status) is int and (500<=status<=599 or status in (408,409,422,429))

async def prepare():
    from agent_platform.personal_dependencies import _conversation_db
    async with asyncio.timeout(10):
        async with _conversation_db() as db:
            await db.execute(SCHEMA)
            from service_telemetry import SCHEMA as TRACE_SCHEMA
            await db.execute(TRACE_SCHEMA)

def log_event(service,area,method,status,category):
    """Emit only the allowlisted error projection, independent of database availability."""
    if service not in SERVICES or area not in AREAS or method not in METHODS or category not in CATEGORIES or not should_record(status):
        return False
    log.warning("admin_http_error service=%s area=%s method=%s status=%s category=%s",service,area,method,status,category)
    return True

async def record(service,area,method,status,category,*,deployed_sha=None,deployment_id=None):
    if not log_event(service,area,method,status,category):
        return False
    # API metadata comes from the local service, not client headers. Web identity
    # is supplied by the authenticated Web service; old senders remain unknown.
    if service=="api":
        deployed_sha=os.getenv("RAILWAY_GIT_COMMIT_SHA")
        deployment_id=os.getenv("RAILWAY_DEPLOYMENT_ID")
    sha,ident=revision_identity(deployed_sha,deployment_id)
    if _write_slots.locked():
        log.warning("admin_http_error persistence_overloaded")
        return False
    try:
        from agent_platform.personal_dependencies import _conversation_db
        async with _write_slots, asyncio.timeout(1):
            async with _conversation_db() as db:
                await db.execute("INSERT INTO dz_admin_error_events(id,service,area,method,status,category,deployed_sha,deployment_id) VALUES($1,$2,$3,$4,$5,$6,$7,$8)",uuid4(),service,area,method,status,category,sha,ident)
        return True
    except Exception:
        log.warning("admin_http_error persistence_unavailable")
        return False

async def archive(actor,question,report,*,checkpoint=False):
    from agent_platform.personal_dependencies import _conversation_db
    try:
        rid=UUID(report["request_id"])
        report={**report,"checkpoint_open":bool(checkpoint)}
        encoded=json.dumps(report,ensure_ascii=False,allow_nan=False)
        if len(question)>4000 or len(encoded.encode())>256000:
            return False
        async with asyncio.timeout(5):
            async with _conversation_db() as db:
                # Only the same actor/question may advance an open checkpoint.
                # A final archive is immutable; exact retry confirms the same record.
                changed=await db.fetchval("""INSERT INTO dz_admin_investigations(id,actor,question,report)
                    VALUES($1,$2,$3,$4::jsonb)
                    ON CONFLICT(id) DO UPDATE SET report=EXCLUDED.report
                    WHERE dz_admin_investigations.actor=EXCLUDED.actor
                      AND dz_admin_investigations.question=EXCLUDED.question
                      AND dz_admin_investigations.report->>'checkpoint_open'='true'
                      AND (COALESCE((dz_admin_investigations.report->>'checkpoint_sequence')::int,0)
                           <= COALESCE((EXCLUDED.report->>'checkpoint_sequence')::int,0))
                    RETURNING true""",rid,actor,question,encoded)
                if changed is True: return True
                return bool(await db.fetchval("SELECT EXISTS(SELECT 1 FROM dz_admin_investigations WHERE id=$1 AND actor=$2 AND question=$3 AND report=$4::jsonb)",rid,actor,question,encoded))
    except Exception:
        log.warning("admin investigation archive unavailable")
        return False

async def investigations(actor,ident=None):
    from agent_platform.personal_dependencies import _conversation_db
    async with asyncio.timeout(5):
        async with _conversation_db() as db:
            async with db.transaction(readonly=True):
                if ident:
                    row=await db.fetchrow("SELECT id,created_at,question,report FROM dz_admin_investigations WHERE actor=$1 AND id=$2",actor,ident)
                    if not row: return None
                    result=json.loads(row["report"]) if isinstance(row["report"],str) else row["report"]
                    return {"id":str(row["id"]),"created_at":row["created_at"].isoformat(),"question":row["question"],"report":result}
                rows=await db.fetch("SELECT id,created_at,question,report->>'status' AS status FROM dz_admin_investigations WHERE actor=$1 ORDER BY created_at DESC,id DESC LIMIT 101",actor)
                return {"investigations":[{"id":str(row["id"]),"created_at":row["created_at"].isoformat(),"question":row["question"],"status":row["status"]} for row in rows[:100]],"truncated":len(rows)>100}

HTTP_ERRORS="""SELECT occurred_at,service,area,method,status,category,
CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
deployment_id FROM dz_admin_error_events WHERE occurred_at>=now()-interval '30 days' ORDER BY occurred_at DESC LIMIT 101"""
HTTP_ERROR_GROUPS="""SELECT service,area,status,category,CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
deployment_id,count(*) AS occurrences,max(occurred_at) AS last_seen FROM dz_admin_error_events WHERE occurred_at>=now()-interval '30 days' GROUP BY 1,2,3,4,5,6 ORDER BY occurrences DESC LIMIT 101"""
