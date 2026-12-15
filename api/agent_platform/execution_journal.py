"""Best-effort durable execution journal; never an execution or replay authority.

Persist admitted scope start before execution, then append bounded callback
observations and periodic writer checkpoints independently of final receipts.
A callback start is not a confirmed provider dispatch. A missing event is
unknown. Writes fail open, and the last batch may be lost on hard process loss.
"""
from __future__ import annotations

import asyncio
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
    global _ready
    _ready = False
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
