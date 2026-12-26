"""Best-effort durable execution journal; never an execution or replay authority.

Persist admitted scope start before execution, then append bounded callback
observations and periodic writer checkpoints independently of final receipts.
A callback start is not a confirmed provider dispatch. A missing event is
unknown. Writes fail open, and the last batch may be lost on hard process loss.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from uuid import UUID, uuid4

DDL = """
CREATE TABLE IF NOT EXISTS dz_execution_journal (
    attempt_id uuid NOT NULL,
    owner_id text NOT NULL,
    request_id uuid NOT NULL,
    goal_id uuid,
    phase integer,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 0 AND 1512),
    event text NOT NULL CHECK (event IN ('scope_started','callback_started',
        'callback_finished','writer_checkpoint','scope_ended')),
    kind text CHECK (kind IN ('model','tool')),
    family text,
    offset_ms double precision,
    duration_ms double precision,
    outcome text CHECK (outcome IN ('returned','failed','unknown','approval_required',
        'scope_returned','scope_raised','scope_cancelled','phase_committed','phase_stopped',
        'scope_ended_unconfirmed')),
    omitted integer,
    deployed_sha text,
    deployment_id uuid,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(attempt_id,ordinal),
    CHECK ((goal_id IS NULL AND phase IS NULL) OR
           (goal_id IS NOT NULL AND phase BETWEEN 0 AND 5))
);
CREATE INDEX IF NOT EXISTS dz_execution_journal_request
    ON dz_execution_journal(request_id,owner_id,recorded_at);
CREATE INDEX IF NOT EXISTS dz_execution_journal_recorded
    ON dz_execution_journal(recorded_at);
"""
REVISION_MIGRATION = """
ALTER TABLE dz_execution_journal ADD COLUMN IF NOT EXISTS deployed_sha text;
ALTER TABLE dz_execution_journal ADD COLUMN IF NOT EXISTS deployment_id uuid;
"""
INSERT = """
INSERT INTO dz_execution_journal
(attempt_id,owner_id,request_id,goal_id,phase,ordinal,event,kind,family,
 offset_ms,duration_ms,outcome,omitted,deployed_sha,deployment_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
ON CONFLICT (attempt_id,ordinal) DO NOTHING
"""
_ready = False
_trace_ready = False
_trace_cleanup_ready = False
_TRACE_INSERT = """
INSERT INTO dz_request_trace_events(event_id,attempt_id,owner_id,request_id,goal_id,phase,
 ordinal,stage,outcome,operation_id,parent_operation_id,trace_id,span_id,tool_name,
 capability_ref,callback_ref,parent_callback_ref,offset_ms,duration_ms,reason_code,
 exception_kind,effect_certainty,metadata,observed_at)
VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23::jsonb,$24)
ON CONFLICT(event_id) DO NOTHING
"""
_MAX_CALLS = 256
_MAX_CHECKPOINTS = 512
_INTERVAL = 2
_TERMINAL = 513


def revision_identity(sha, deployment):
    """Validate only platform-provided commit and deployment identifiers."""
    safe_sha=sha if isinstance(sha,str) and re.fullmatch(r"[0-9a-f]{40}",sha) else None
    safe_id=None
    if isinstance(deployment,str) and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",deployment):
        safe_id=UUID(deployment)
    return safe_sha,safe_id


async def prepare(connect):
    global _ready, _trace_ready, _trace_cleanup_ready
    _ready = False
    _trace_ready = False
    _trace_cleanup_ready = False
    try:
        async with asyncio.timeout(5):
            async with connect() as db:
                async with db.transaction():
                    await db.execute("SET LOCAL lock_timeout = '2s'")
                    if not await db.fetchval("SELECT to_regclass('dz_execution_journal') IS NOT NULL"):
                        await db.execute(DDL)
                    elif not await db.fetchval("""
                        SELECT count(*)=2 FROM pg_attribute
                        WHERE attrelid=to_regclass('dz_execution_journal')
                        AND attname IN ('deployed_sha','deployment_id') AND NOT attisdropped
                    """):
                        await db.execute(REVISION_MIGRATION)
        _ready = True
    except Exception:
        pass
    # The preview requires explicit migration and config. Failure to read
    # grants/table readiness must never disable the legacy execution journal.
    from .request_trace import enabled
    try:
        async with asyncio.timeout(2):
            async with connect() as db:
                _trace_cleanup_ready=bool(await db.fetchval("""SELECT COALESCE(
                    has_table_privilege(current_user,to_regclass('dz_request_trace_events'),'DELETE'),false)"""))
                if enabled():
                    _trace_ready=_trace_cleanup_ready and bool(await db.fetchval("""SELECT bool_and(COALESCE(
                        has_table_privilege(current_user,to_regclass('dz_request_trace_events'),priv),false))
                        FROM unnest(ARRAY['SELECT','INSERT']) AS priv"""))
    except Exception:
        _trace_ready=False
        _trace_cleanup_ready=False


async def prune_request_traces(connect):
    """Bound maintenance cost; never touch request records or other ledgers."""
    if not _trace_cleanup_ready:
        return
    try:
        async with asyncio.timeout(2):
            async with connect() as db:
                await db.execute("""WITH expired AS (
                    SELECT event_id FROM dz_request_trace_events
                    WHERE recorded_at<now()-interval '7 days'
                    ORDER BY recorded_at LIMIT 5000 FOR UPDATE SKIP LOCKED
                ) DELETE FROM dz_request_trace_events t USING expired e
                    WHERE t.event_id=e.event_id""")
    except Exception:
        pass


async def persist_title_observation(connect, *, owner, request_id, conversation_id, metadata, duration_ms):
    """Persist one optional title event after the foreground scope closes.
    
    Do not infer a causal link to an execution attempt; the only correlation
    is the exact owner/request/conversation fence. Title text is validated a
    second time at the persistence boundary. Failure never retries inference.
    """
    from .request_trace import enabled, _span_refs
    from .conversation_titles import (_TITLE_TRACE_OUTCOMES,_TITLE_TRACE_REASONS,
        _TITLE_TRACE_CANDIDATE_STATES,title_trace_text)
    import math
    if not _trace_ready or not enabled() or not isinstance(metadata,dict):
        return
    outcome=metadata.get("title_outcome");reason=metadata.get("title_reason")
    state=metadata.get("title_candidate_state")
    if outcome not in _TITLE_TRACE_OUTCOMES or reason not in _TITLE_TRACE_REASONS or state not in _TITLE_TRACE_CANDIDATE_STATES:
        return
    safe={"title_outcome":outcome,"title_reason":reason,"title_candidate_state":state}
    fallback=title_trace_text(metadata.get("title_fallback"))
    if fallback is not None:safe["title_fallback"]=fallback
    if state=="captured":
        candidate=title_trace_text(metadata.get("title_candidate"))
        if candidate is not None and os.getenv("DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED")=="1":
            safe["title_candidate"]=candidate
        else:safe["title_candidate_state"]="redacted"
    elapsed=round(duration_ms,3) if type(duration_ms) in (int,float) and math.isfinite(duration_ms) and 0<=duration_ms<=1e9 else None
    trace_id,span_id=_span_refs()
    # An optional title fallback is not evidence that the user's objective
    # failed. Settle as a retained observation with the precise title outcome.
    query="""
INSERT INTO dz_request_trace_events(
    event_id,attempt_id,owner_id,request_id,ordinal,stage,outcome,trace_id,span_id,
    offset_ms,duration_ms,effect_certainty,metadata,observed_at)
SELECT $1,$2,$3,$4,1,'title_generation','retained',$6,$7,
    COALESCE($8,0),$8,'not_applicable',$9::jsonb,now()
WHERE EXISTS(SELECT 1 FROM dz_first_party_chat_requests
    WHERE owner_id=$3 AND request_id=$4 AND conversation_id=$5 AND status='completed')
ON CONFLICT(event_id) DO NOTHING
"""
    try:
        async with asyncio.timeout(1.5):
            async with connect() as db:
                await db.execute(query,uuid4(),uuid4(),owner,request_id,conversation_id,
                    trace_id,span_id,elapsed,json.dumps(safe))
    except Exception:
        pass


class ExecutionJournal:
    def __init__(self, connect, *, owner, request_id, goal_id=None, phase=None):
        self.connect = connect
        self.identity = (uuid4(),owner,request_id,goal_id,phase)
        # Freeze the observing process identity when the execution scope starts.
        # Never replace historical metadata with the currently deployed version.
        self.revision = revision_identity(os.getenv("RAILWAY_GIT_COMMIT_SHA"),
                                          os.getenv("RAILWAY_DEPLOYMENT_ID"))
        self.collector = None
        self.persisted = set()
        self.trace_persisted = set()
        self.checkpoint = 0
        self.task = None

    async def _write(self, records):
        pending = [r for r in records if r[0] not in self.persisted]
        if not pending:
            return True
        try:
            async with asyncio.timeout(1.5):
                async with self.connect() as db:
                    async with db.transaction():
                        await db.executemany(INSERT,[self.identity+r+self.revision for r in pending])
            self.persisted.update(r[0] for r in pending)
            return True
        except Exception:
            # An unknown commit may already have succeeded. Retry the same
            # ordinal, never the underlying tool or model call.
            return False

    async def _write_trace(self):
        if not _trace_ready or self.collector is None:
            return
        trace=getattr(self.collector,"trace",None)
        if trace is None:
            return
        rows=[r for r in trace.rows() if r["event_id"] not in self.trace_persisted]
        if not rows:
            return
        keys=("ordinal","stage","outcome","operation_id","parent_operation_id","trace_id","span_id",
              "tool_name","capability_ref","callback_ref","parent_callback_ref","offset_ms","duration_ms",
              "reason_code","exception_kind","effect_certainty")
        items=[(r["event_id"],*self.identity,*(r[k] for k in keys),
                json.dumps(r["metadata"]),r["observed_at"]) for r in rows]
        try:
            async with asyncio.timeout(1.5):
                async with self.connect() as db:
                    async with db.transaction():
                        await db.executemany(_TRACE_INSERT,items)
            self.trace_persisted.update(r["event_id"] for r in rows)
        except Exception:
            # A lost commit can only re-insert identical immutable event IDs.
            # No execution is retried or inferred from a missing trace.
            pass

    def _records(self):
        rows = [(0,"scope_started",None,None,None,None,None,None)]
        omitted = None
        if self.collector is not None:
            observations, omitted = self.collector.journal_observations()
            for item in observations[:_MAX_CALLS]:
                seq = item["sequence"]
                kind = item["kind"]
                family = "model" if kind=="model" else item["family"]
                # The collector already maps account-specific names to fixed
                # families; never serialize raw callback IDs or payloads.
                start = 2*seq-1
                rows.append((start,"callback_started",kind,family,
                             item["started_offset_ms"],None,None,None))
                if item["outcome"] in ("returned","failed","unknown","approval_required"):
                    rows.append((start+1,"callback_finished",kind,family,
                                 item["started_offset_ms"],item["duration_ms"],item["outcome"],None))
        return rows, omitted

    async def flush(self, *, checkpoint=False, terminal=None):
        rows, omitted = self._records()
        if checkpoint and self.checkpoint<_MAX_CHECKPOINTS:
            self.checkpoint+=1
            rows.append((1000+self.checkpoint,"writer_checkpoint",None,None,None,None,None,omitted))
        if terminal is not None:
            rows.append((_TERMINAL,"scope_ended",None,None,None,None,terminal,omitted))
        if _trace_ready and self.collector is not None:
            # Both observational writes have the existing 1.5s deadline.
            # Do not add a second sequential wait to request settlement.
            await asyncio.gather(self._write(rows), self._write_trace())
        else:
            await self._write(rows)

    async def _periodic(self):
        tick = 0
        while True:
            await asyncio.sleep(_INTERVAL)
            tick+=1
            try:
                await self.flush(checkpoint=tick%5==0)
            except Exception:
                # Observation formatting must not kill the writer.
                pass

    async def start(self):
        await self.flush()
        self.task=asyncio.create_task(self._periodic())

    async def close(self, outcome):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)
            self.task=None
        try:
            await self.flush(terminal=outcome)
        except Exception:
            pass


async def begin(connect, *, owner, request_id, goal_id=None, phase=None):
    if not _ready:
        return None
    journal=ExecutionJournal(connect,owner=owner,request_id=request_id,goal_id=goal_id,phase=phase)
    try:
        await journal.start()
        return journal
    except Exception:
        return None
