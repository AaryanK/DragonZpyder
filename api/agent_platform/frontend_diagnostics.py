"""Optional browser observations; not execution authority or session replay."""
from __future__ import annotations

import asyncio
import os
from typing import Literal
from time import monotonic
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

router = APIRouter(prefix="/v2/personal/frontend-diagnostics", tags=["frontend-diagnostics"])
MAX_BATCH = 16
MAX_BODY_BYTES = 8192
MAX_SESSION_EVENTS = 240
MAX_DAILY_EVENTS = 1200
MAX_DAILY_SESSIONS = 30
RETENTION_DAYS = 7
_last_prune = float("-inf")

Surface = Literal["chat","tasks","library","connections","memory","projects","activity","computer","customize","approvals","settings"]
Stage = Literal["boot","hydrate","render","authenticated","navigation","http","response_applied","request_unconfirmed","runtime_error","pagehide","pageshow"]
Endpoint = Literal["runtime_status","identity","chat","chat_stream","history","files","projects","workflows","appearance","memory","connections","approvals","delivery","request_status"]
Outcome = Literal["started","returned","failed","cancelled","unknown","recovered"]

class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ConsentInput(StrictInput):
    enabled: bool = Field(strict=True)

class BrowserEvent(StrictInput):
    ordinal: int = Field(strict=True, ge=1, le=MAX_SESSION_EVENTS)
    stage: Stage
    elapsed_ms: int = Field(strict=True, ge=0, le=86_400_000)
    surface: Surface | None = None
    shell: Literal["legacy","v4","loading"] | None = None
    theme: Literal["light","dark","system"] | None = None
    endpoint: Endpoint | None = None
    outcome: Outcome | None = None
    status_code: int | None = Field(default=None, strict=True, ge=100, le=599)
    duration_ms: int | None = Field(default=None, strict=True, ge=0, le=3_600_000)
    request_id: UUID | None = None
    category: Literal["javascript_error","unhandled_rejection","hydration_recovered","network_error","http_error","parse_error","auth_error","abort","bootstrap_error"] | None = None

class EventBatch(StrictInput):
    session_id: UUID
    events: list[BrowserEvent] = Field(min_length=1, max_length=MAX_BATCH)

def enabled():
    return os.getenv("DRAGONZPYDER_FRONTEND_DIAGNOSTICS_ENABLED") == "1"

async def read_input(request, model):
    """Bound the body and never echo rejected client metadata in a 422."""
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(413, "Diagnostic batch too large")
        raw.extend(chunk)
    try:
        return model.model_validate_json(raw)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Invalid diagnostic metadata") from None

async def owner(request, *, changing):
    from .personal_dependencies import _owner
    return await _owner(request, changing=changing)

def database():
    from .personal_dependencies import _conversation_db
    return _conversation_db()

def unavailable():
    return HTTPException(503, "Browser diagnostics storage unavailable")

async def set_consent(db, user, allowed):
    # Lock serializes session admission, appends, and revocation.
    async with db.transaction():
        await db.execute("""INSERT INTO dz_frontend_diagnostic_consent(owner_id,enabled)
          VALUES($1,$2) ON CONFLICT(owner_id) DO UPDATE SET enabled=excluded.enabled,updated_at=now()""",
          user,allowed)
        if not allowed:
            # Cascade removes observations. In-flight appends recheck under lock.
            await db.execute("DELETE FROM dz_frontend_diagnostic_sessions WHERE owner_id=$1", user)

async def require_consent(db, user):
    if await db.fetchval("SELECT enabled FROM dz_frontend_diagnostic_consent WHERE owner_id=$1 FOR UPDATE", user) is not True:
        raise HTTPException(403,"Browser diagnostics not authorized")

async def create_session(db, user):
    async with db.transaction():
        await require_consent(db,user)
        count = await db.fetchval("""SELECT count(*) FROM dz_frontend_diagnostic_sessions
          WHERE owner_id=$1 AND created_at>=date_trunc('day',now(),'UTC')""",user)
        if count >= MAX_DAILY_SESSIONS:
            raise HTTPException(429,"Browser diagnostic session limit reached")
        sid = uuid4()
        await db.execute("INSERT INTO dz_frontend_diagnostic_sessions(session_id,owner_id) VALUES($1,$2)",sid,user)
    return sid

async def append_batch(db, user, batch):
    async with db.transaction():
        await require_consent(db,user)
        session = await db.fetchval("""SELECT session_id FROM dz_frontend_diagnostic_sessions
          WHERE session_id=$1 AND owner_id=$2 AND created_at>now()-interval '24 hours'""",batch.session_id,user)
        if session is None:
            raise HTTPException(404,"Browser diagnostic session unavailable")
        # Under the owner lock, admission is bounded across sessions, replicas,
        # retries and concurrent batches. A replay retains the first observation.
        session_count = await db.fetchval("SELECT count(*) FROM dz_frontend_diagnostic_events WHERE session_id=$1",session)
        daily_count = await db.fetchval("""SELECT count(*) FROM dz_frontend_diagnostic_events
           WHERE owner_id=$1 AND recorded_at>=date_trunc('day',now(),'UTC')""",user)
        room = min(MAX_SESSION_EVENTS-session_count,MAX_DAILY_EVENTS-daily_count)
        if room <= 0:
            raise HTTPException(429,"Browser diagnostic event limit reached")
        # Request IDs supplied by a browser are not authority. Only retain a
        # confirmed owner-scoped ledger match; no row is created for a foreign ID.
        requested = list({e.request_id for e in batch.events if e.request_id is not None})
        linked = set()
        if requested:
            linked = {r["request_id"] for r in await db.fetch(
                "SELECT request_id FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=ANY($2::uuid[])",
                user,requested)}
        accepted = 0
        # Same event ordinal is idempotent even when a fetch response was lost.
        for e in batch.events:
            if accepted >= room:
                break
            inserted = await db.fetchval("""INSERT INTO dz_frontend_diagnostic_events
              (session_id,owner_id,ordinal,stage,elapsed_ms,surface,shell,theme,endpoint,outcome,status_code,duration_ms,request_id,category)
              VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
              ON CONFLICT(session_id,ordinal) DO NOTHING RETURNING ordinal""",
              session,user,e.ordinal,e.stage,e.elapsed_ms,e.surface,e.shell,e.theme,e.endpoint,e.outcome,
              e.status_code,e.duration_ms,e.request_id if e.request_id in linked else None,e.category)
            accepted += inserted is not None
        return {"accepted":accepted, "received":len(batch.events), "limit_reached":accepted>=room}

@router.get("/consent")
async def consent_status(request: Request):
    user = await owner(request,changing=False)
    try:
        async with asyncio.timeout(2):
            async with database() as db:
                allowed = await db.fetchval("SELECT enabled FROM dz_frontend_diagnostic_consent WHERE owner_id=$1",user)
        return {"available":enabled(),"enabled":allowed is True}
    except Exception:
        return {"available":False,"enabled":False}

@router.put("/consent")
async def update_consent(request: Request):
    user = await owner(request,changing=True)
    data = await read_input(request,ConsentInput)
    if data.enabled and not enabled():
        raise HTTPException(404,"Browser diagnostics unavailable")
    try:
        async with asyncio.timeout(5):
            async with database() as db:
                await set_consent(db,user,data.enabled)
        return {"available":enabled(),"enabled":data.enabled}
    except HTTPException:
        raise
    except Exception:
        raise unavailable() from None

@router.post("/session")
async def start_session(request: Request):
    user = await owner(request,changing=True)
    if not enabled():
        raise HTTPException(404,"Browser diagnostics unavailable")
    try:
        async with asyncio.timeout(3):
            async with database() as db:
                sid = await create_session(db,user)
        return {"session_id":str(sid),"expires_after_seconds":86400,"max_events":MAX_SESSION_EVENTS}
    except HTTPException:
        raise
    except Exception:
        raise unavailable() from None

@router.post("/events")
async def record_events(request: Request):
    user = await owner(request,changing=True)
    if not enabled():
        raise HTTPException(404,"Browser diagnostics unavailable")
    batch = await read_input(request,EventBatch)
    try:
        async with asyncio.timeout(3):
            async with database() as db:
                return await append_batch(db,user,batch)
    except HTTPException:
        raise
    except Exception:
        raise unavailable() from None

async def prune_frontend_diagnostics(connect):
    """Bounded cleanup in existing maintenance worker; keep running after flag off."""
    global _last_prune
    now=monotonic()
    if now-_last_prune<300:
        return
    _last_prune=now
    try:
        async with asyncio.timeout(2):
            async with connect() as db:
                # Migration is optional; absence does not impair chat maintenance.
                if not await db.fetchval("SELECT to_regclass('dz_frontend_diagnostic_sessions') IS NOT NULL"):
                    return
                await db.execute("""WITH expired AS (
                    SELECT session_id FROM dz_frontend_diagnostic_sessions
                    WHERE created_at<now()-interval '7 days' LIMIT 30
                    FOR UPDATE SKIP LOCKED
                ) DELETE FROM dz_frontend_diagnostic_sessions s USING expired e WHERE s.session_id=e.session_id""")
    except Exception:
        return

# These read-only queries are called solely through the existing audited Admin
# evidence service; the owner identifier is projected to its existing HMAC ref.
SESSION_ROWS = """WITH recent AS (SELECT session_id,owner_id,created_at FROM dz_frontend_diagnostic_sessions
 WHERE created_at>=now()-interval '7 days' AND ($1::uuid IS NULL OR session_id=$1)
 ORDER BY created_at DESC,session_id LIMIT 101)
 SELECT s.session_id,s.owner_id,s.created_at,
 (SELECT max(e.recorded_at) FROM dz_frontend_diagnostic_events e WHERE e.session_id=s.session_id) AS last_observed_at,
 (SELECT count(*) FROM dz_frontend_diagnostic_events e WHERE e.session_id=s.session_id) AS observed_events,
 EXISTS(SELECT 1 FROM dz_frontend_diagnostic_events e WHERE e.session_id=s.session_id AND e.stage='pagehide') AS pagehide_observed,
 EXISTS(SELECT 1 FROM dz_frontend_diagnostic_events e WHERE e.session_id=s.session_id AND (e.stage='runtime_error' OR e.outcome='failed')) AS issue_observed
 FROM recent s ORDER BY s.created_at DESC,s.session_id"""
EVENT_FIELDS = """e.session_id,e.ordinal,e.stage,e.elapsed_ms,e.surface,e.shell,e.theme,e.endpoint,e.outcome,
 e.status_code,e.duration_ms,e.request_id,e.category,e.recorded_at"""
SESSION_EVENTS = "SELECT "+EVENT_FIELDS+""" FROM dz_frontend_diagnostic_events e
 JOIN dz_frontend_diagnostic_sessions s USING(session_id,owner_id)
 WHERE e.session_id=$1 AND s.created_at>=now()-interval '7 days'
 ORDER BY e.ordinal LIMIT 241"""
REQUEST_EVENTS = "SELECT "+EVENT_FIELDS+""" FROM dz_frontend_diagnostic_events e
 JOIN dz_frontend_diagnostic_sessions s USING(session_id,owner_id)
 JOIN dz_first_party_chat_requests r ON r.owner_id=e.owner_id AND r.request_id=e.request_id
 WHERE e.request_id=$1 AND s.created_at>=now()-interval '7 days'
 ORDER BY e.recorded_at,e.session_id,e.ordinal LIMIT 241"""
