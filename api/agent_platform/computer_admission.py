"""Durable admission and reconciliation records for one scoped computer run.

These reservations cap operator-approved exposure and concurrency. They do
not invent actual provider charges or imply Railway enforces a hard lifetime.
Production caps outstanding exposure, not cumulative historical estimates.
Confirmed destroyed records remain in the ledger for accounting; uncertain
allocations retain their holds. Nonproduction keeps the daily ceiling.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from decimal import Decimal
import logging
import os
from uuid import UUID

from .budget_reservations import amount
from .computer import ComputerScope, ScopedComputerTransport, configured_computer_backend, namespace_allocation_id
from .computer_run import ComputerRun, ComputerRunGrant, ComputerAdmissionDenied

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ComputerAdmissionPolicy:
    maximum_session_usd: str
    owner_daily_usd: str
    global_daily_usd: str
    owner_active: int = 1
    global_active: int = 4
    outstanding_only: bool = False
    runtime_backend: str = "railway_vm"
    namespace_wait_seconds: int = 90
    owner_daily_slot_seconds: int = 0
    global_daily_slot_seconds: int = 0

    @classmethod
    def from_environment(cls):
        one=amount(os.environ["DRAGONZPYDER_COMPUTER_MAX_SESSION_USD"])
        owner=amount(os.environ["DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD"])
        global_limit=amount(os.environ["DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD"])
        # Optional explicitly configured launch allowances raise the daily
        # ceiling only; they never reduce the existing hold or erase history.
        if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production":
            if os.getenv("DRAGONZPYDER_COMPUTER_OWNER_DAILY_FLOOR_USD"):
                owner=max(owner,amount(os.environ["DRAGONZPYDER_COMPUTER_OWNER_DAILY_FLOOR_USD"]))
            if os.getenv("DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_FLOOR_USD"):
                global_limit=max(global_limit,amount(os.environ["DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_FLOOR_USD"]))
            global_limit=max(global_limit,owner)
        production=os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production"
        # Configured capacity is an operator ceiling, not a provider guarantee.
        # Reserve slots for template builds, external allocations and cleanup.
        configured_global=int(os.getenv("DRAGONZPYDER_COMPUTER_GLOBAL_ACTIVE", "8" if production else "4"))
        configured_owner=int(os.getenv("DRAGONZPYDER_COMPUTER_OWNER_ACTIVE", "4" if production else "1"))
        backend=configured_computer_backend()
        if backend=="railway_vm":
            provider_limit=int(os.getenv("DRAGONZPYDER_COMPUTER_PROVIDER_VM_LIMIT", "0"))
            headroom=int(os.getenv("DRAGONZPYDER_COMPUTER_PROVIDER_HEADROOM", "2"))
        else:
            # Do not apply VM inventory limits to a distinct fixed-capacity
            # Railway service. The runner independently enforces one active session.
            provider_limit=int(os.getenv("DRAGONZPYDER_NAMESPACE_MAX_SESSIONS","1"))
            if provider_limit!=1:
                raise ValueError("Invalid dedicated namespace service capacity")
            headroom=0
        if not 0<=provider_limit<=1000 or not 0<=headroom<=100 or (provider_limit and provider_limit<=headroom):
            raise ValueError("Invalid provider sandbox capacity configuration")
        if not 1<=configured_owner<=configured_global<=100:
            raise ValueError("Invalid configured sandbox capacity")
        effective_global=min(configured_global,provider_limit-headroom) if provider_limit else configured_global
        return cls(str(one),str(owner),str(global_limit),owner_active=min(configured_owner,effective_global),
                   global_active=effective_global,outstanding_only=production,
                   runtime_backend=backend,
                   namespace_wait_seconds=int(os.getenv("DRAGONZPYDER_NAMESPACE_WAIT_SECONDS","90")),
                   owner_daily_slot_seconds=int(os.getenv("DRAGONZPYDER_NAMESPACE_OWNER_DAILY_SLOT_SECONDS","0")),
                   global_daily_slot_seconds=int(os.getenv("DRAGONZPYDER_NAMESPACE_GLOBAL_DAILY_SLOT_SECONDS","0")))

    def __post_init__(self):
        one, owner, global_limit=map(amount,(self.maximum_session_usd,self.owner_daily_usd,self.global_daily_usd))
        if (one>owner or owner>global_limit or type(self.owner_active) is not int
                or type(self.global_active) is not int or type(self.outstanding_only) is not bool
                or not 1<=self.owner_active<=self.global_active<=100
                or type(self.namespace_wait_seconds) is not int or not 1<=self.namespace_wait_seconds<=120
                or any(type(v) is not int or not 0<=v<=86400 for v in (self.owner_daily_slot_seconds,self.global_daily_slot_seconds))
                or (self.owner_daily_slot_seconds and self.global_daily_slot_seconds and self.owner_daily_slot_seconds>self.global_daily_slot_seconds)
                or (self.runtime_backend!="railway_vm" and not re.fullmatch(r"namespace:[0-9a-f]{32}",self.runtime_backend))):
            raise ValueError("Invalid sandbox admission policy")



async def prepare_sandbox_capacity_schema():
    """Apply only additive dispatch/wait columns to existing agent tables.

    Historical reservations remain NULL (unknown), never assumed undispatched.
    No identity, grants, or existing allocation states are changed.
    """
    import asyncio
    from .first_party_chat import _conversation_db
    try:
        async with asyncio.timeout(12):
            async with _conversation_db() as db:
                async with db.transaction():
                    await db.execute("SET LOCAL lock_timeout = '3s'")
                    await db.execute("SET LOCAL statement_timeout = '5s'")
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-sandbox-capacity-schema-v1")
                    await db.execute("SELECT run_id FROM dz_computer_allocations LIMIT 0")
                    await db.execute("SELECT goal_id FROM dz_native_workflows LIMIT 0")
                    await db.execute("ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS dispatch_started boolean")
                    await db.execute("ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS runtime_backend text NOT NULL DEFAULT 'railway_vm'")
                    await db.execute("""ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS slot_seconds_reserved integer CHECK(slot_seconds_reserved BETWEEN 60 AND 1800), ADD COLUMN IF NOT EXISTS slot_seconds_settled bigint CHECK(slot_seconds_settled>=0)""")
                    await db.execute("""CREATE TABLE IF NOT EXISTS dz_computer_waiters (
    run_id uuid PRIMARY KEY,
    owner_id text NOT NULL,
    runtime_backend text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL
)""")
                    await db.execute("CREATE INDEX IF NOT EXISTS dz_computer_waiters_backend_order ON dz_computer_waiters(runtime_backend,created_at,run_id)")
                    await db.execute("ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS warm_conversation_id uuid, ADD COLUMN IF NOT EXISTS warm_session_hash text, ADD COLUMN IF NOT EXISTS warm_until timestamptz, ADD COLUMN IF NOT EXISTS warm_hard_expires_at timestamptz")
                    await db.execute("ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS capacity_wait_since timestamptz, ADD COLUMN IF NOT EXISTS capacity_retry_at timestamptz")
        log.info("DZ_SANDBOX_CAPACITY_SCHEMA ready")
        return True
    except Exception:
        log.warning("DZ_SANDBOX_CAPACITY_SCHEMA unavailable")
        return False


async def release_stale_undispatched(db_factory):
    """Release only explicitly fenced never-dispatched rows after the run bound."""
    async with db_factory() as db:
        rows=await db.fetch("""WITH candidates AS (
            SELECT run_id FROM dz_computer_allocations WHERE state='reserved'
              AND sandbox_id IS NULL AND dispatch_started IS FALSE
              AND updated_at < now()-interval '15 minutes'
            ORDER BY updated_at LIMIT 16 FOR UPDATE SKIP LOCKED
        ) UPDATE dz_computer_allocations AS a SET state='destroyed',updated_at=now(),slot_seconds_settled=CASE WHEN a.slot_seconds_reserved IS NOT NULL THEN 0 END
          FROM candidates AS c WHERE a.run_id=c.run_id AND a.state='reserved'
          AND a.dispatch_started IS FALSE RETURNING a.run_id""")
    return len(rows)


async def reconcile_stale_allocations(db_factory, transport, *, owner_id=None, reclaim_idle=False, include_unknown=False):
    """Internal bounded reconciliation using original ledger scope, never request data."""
    # The run grant is at most 600 seconds; 30 minutes is deliberately
    # beyond its execution/cleanup window. Claim old reserved/active rows
    # left by a crash as uncertain, not destroyed. SKIP LOCKED plus the
    # updated_at claim prevents overlapping reconcilers and throttles
    # repeated failed attempts (two minutes once uncertain) without holding
    # a DB lock across provider I/O. Claim one so cancellation cannot strand
    # a batch of rows whose provider call never started.
    # New namespace admission must not poll the retired VM service. The
    # original records remain untouched; explicit legacy audit is opt-in.
    active_backend=getattr(transport,"backend",None)
    if not isinstance(active_backend,str) or not active_backend.startswith("namespace:"):
        active_backend=None
    elif os.getenv("DRAGONZPYDER_LEGACY_VM_RECONCILIATION_ENABLED")=="1" and owner_id is None and include_unknown:
        active_backend=None
    stale = """(created_at < now()-interval '30 minutes'
              AND ((state='uncertain' AND updated_at < now()-interval '2 minutes')
                OR (state IN ('reserved','active') AND updated_at < now()-interval '30 minutes')))"""
    # An atomic checkout clears warm_until. Only reclaim an unexpired
    # active session under pressure when its idle marker is still present.
    idle = "warm_until IS NOT NULL" if reclaim_idle else "warm_until <= now()"
    warm = """(warm_conversation_id IS NOT NULL AND (
        (state='active' AND (""" + idle + """ OR warm_hard_expires_at <= now()))
        OR (state='uncertain' AND updated_at < now()-interval '2 minutes')))"""
    sql = """WITH candidates AS (
            SELECT run_id FROM dz_computer_allocations
            WHERE state IN ('reserved','active','uncertain')
              AND ({condition})
              AND ($1::text IS NULL OR owner_id=$1)
              AND ($1::text IS NOT NULL OR sandbox_id IS NOT NULL OR $2::boolean)
              AND ($3::text IS NULL OR runtime_backend=$3)
            ORDER BY (runtime_backend NOT LIKE 'namespace:%'),(sandbox_id IS NULL),updated_at,run_id LIMIT 1 FOR UPDATE SKIP LOCKED
        )
        UPDATE dz_computer_allocations AS a
        SET state='uncertain',updated_at=clock_timestamp()
        FROM candidates AS c WHERE a.run_id=c.run_id
        RETURNING a.run_id,a.owner_id,a.client_session_id,a.sandbox_id,a.updated_at,a.runtime_backend"""
    async with db_factory() as db:
        try:
            rows = await db.fetch(sql.format(condition=stale + " OR " + warm), owner_id, include_unknown, active_backend)
        except Exception as exc:
            # Compatibility when optional additive schema is not present.
            if getattr(exc, "sqlstate", None) != "42703":
                raise
            rows = await db.fetch(sql.format(condition=stale), owner_id, include_unknown, active_backend)
    confirmed = 0
    for row in rows:
        try:
            scope = ComputerScope('personal',row['owner_id'],row['client_session_id'])
            sandbox_id=row["sandbox_id"]
            claimed_at=row["updated_at"]
            scoped_transport=transport.for_backend(row["runtime_backend"]) if hasattr(transport,"for_backend") else transport
            if sandbox_id is None:
                if (owner_id is None and not include_unknown) or not hasattr(scoped_transport,"find_allocation"):
                    continue
                inventory=await scoped_transport.find_allocation(scope=scope)
                matches=inventory["matches"]
                if len(matches)!=1 or inventory.get("inventory_truncated"):
                    continue
                sandbox_id=matches[0]["id"]
                async with db_factory() as db:
                    updated=await db.fetchval("""UPDATE dz_computer_allocations SET sandbox_id=$3
                        WHERE run_id=$1 AND owner_id=$2 AND state='uncertain'
                          AND sandbox_id IS NULL AND updated_at=$4
                        RETURNING run_id""",row["run_id"],row["owner_id"],sandbox_id,claimed_at)
                    if updated!=row["run_id"]:
                        continue
            # A destroyed VM may no longer expose its root-owned scope file.
            # Use signed exact-ID provider absence, never infer destruction
            # from a 403, empty inventory, timeout, or failed VM state.
            try:
                result = await scoped_transport.destroy_authorized(sandbox_id,scope=scope)
                destroyed = result.get("destroyed") is True
            except Exception:
                destroyed = False
            if not destroyed and hasattr(scoped_transport, "confirm_absence"):
                destroyed = await scoped_transport.confirm_absence(sandbox_id,scope=scope)
            if not destroyed:
                log.warning("DZ_COMPUTER_RECONCILIATION_UNCONFIRMED")
                continue
            async with db_factory() as db:
                updated=await db.fetchval("""UPDATE dz_computer_allocations
                    SET state='destroyed',updated_at=now(),slot_seconds_settled=CASE WHEN slot_seconds_reserved IS NULL THEN NULL
                      WHEN dispatch_started IS FALSE THEN 0
                      ELSE GREATEST(0,CEIL(EXTRACT(EPOCH FROM clock_timestamp()-created_at)))::bigint END
                    WHERE run_id=$1 AND owner_id=$2 AND state='uncertain'
                      AND sandbox_id=$3 AND updated_at=$4 RETURNING run_id""",
                    row['run_id'],row["owner_id"],sandbox_id,claimed_at)
            if updated==row["run_id"]:
                confirmed += 1
                log.info('DZ_COMPUTER_RECONCILED confirmed_destroy')
        except Exception:
            log.warning('DZ_COMPUTER_RECONCILIATION_UNCONFIRMED')
    return {"claimed":len(rows), "confirmed":confirmed}


class ComputerAdmission:
    def __init__(self, db_factory, *, scope, run_id, policy, slot_seconds=300):
        if (not isinstance(scope,ComputerScope) or scope.kind!="personal"
                or not isinstance(run_id,UUID) or not isinstance(policy,ComputerAdmissionPolicy)):
            raise ValueError("Trusted Personal computer admission required")
        self.db_factory=db_factory
        self.scope=scope
        self.run_id=run_id
        self.policy=policy
        if type(slot_seconds) is not int or not 60<=slot_seconds<=1800:
            raise ValueError("Invalid computer slot reservation")
        self.slot_seconds=slot_seconds if policy.runtime_backend.startswith("namespace:") else None

    async def register_waiter(self, seconds):
        """Bounded FIFO ticket; does not reserve money, a computer, or a tool call."""
        if self.slot_seconds is None:
            return False
        if type(seconds) is not int or not 1<=seconds<=125:
            raise ValueError("Invalid computer queue deadline")
        async with self.db_factory() as db:
            async with db.transaction():
                await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))",
                                 "dragonzpyder-computer-admission-v1")
                await db.execute("DELETE FROM dz_computer_waiters WHERE expires_at<=clock_timestamp()")
                if await db.fetchval("SELECT EXISTS(SELECT 1 FROM dz_computer_allocations WHERE run_id=$1)",self.run_id):
                    raise ComputerAdmissionDenied("duplicate_allocation")
                counts=await db.fetchrow("""SELECT COUNT(*) AS total,
                    COUNT(*) FILTER(WHERE owner_id=$2) AS owned FROM dz_computer_waiters
                    WHERE runtime_backend=$1""",self.policy.runtime_backend,self.scope.principal_id)
                if counts["total"]>=16 or counts["owned"]>=2:
                    raise ComputerAdmissionDenied("computer_queue_full")
                row=await db.fetchval("""INSERT INTO dz_computer_waiters(run_id,owner_id,runtime_backend,expires_at)
                    VALUES($1,$2,$3,clock_timestamp()+$4::int*interval '1 second')
                    ON CONFLICT DO NOTHING RETURNING run_id""",self.run_id,self.scope.principal_id,
                    self.policy.runtime_backend,seconds)
                if row!=self.run_id:
                    raise ComputerAdmissionDenied("duplicate_allocation")
        return True

    async def remove_waiter(self):
        """Delete only this trusted request's ticket; expiry handles lost connections."""
        if self.slot_seconds is not None:
            async with self.db_factory() as db:
                await db.execute("""DELETE FROM dz_computer_waiters WHERE run_id=$1 AND owner_id=$2
                    AND runtime_backend=$3""",self.run_id,self.scope.principal_id,self.policy.runtime_backend)

    async def reconcile_known_stale(self, transport):
        """Recover old allocations for this trusted principal, including lost IDs."""
        await self._reconcile_stale(transport, owner_id=self.scope.principal_id)

    async def reconcile_global_stale(self, transport):
        """Internal capacity maintenance for known VM IDs across Personal owners.

        Never use a caller-supplied owner or VM ID for destruction. Restore each
        original scope from the trusted allocation ledger. Global maintenance
        does not inventory-scan unknown IDs.
        """
        await self._reconcile_stale(transport, owner_id=None)

    async def _reconcile_stale(self, transport, *, owner_id):
        return await reconcile_stale_allocations(self.db_factory, transport, owner_id=owner_id, reclaim_idle=True)

    async def reserve(self, *, require_waiter=False):
        # One global lock serializes both global and owner limits across
        # API replicas. This is an allocation path, not a per-token hot path.
        async with self.db_factory() as db:
            async with db.transaction():
                await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))",
                                 "dragonzpyder-computer-admission-v1")
                previous=await db.fetchrow("SELECT state FROM dz_computer_allocations WHERE run_id=$1",self.run_id)
                if previous is not None:
                    raise ComputerAdmissionDenied("duplicate_allocation")
                if self.slot_seconds is not None:
                    if require_waiter and not await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_computer_waiters
                        WHERE run_id=$1 AND owner_id=$2 AND runtime_backend=$3 AND expires_at>clock_timestamp())""",
                        self.run_id,self.scope.principal_id,self.policy.runtime_backend):
                        raise ComputerAdmissionDenied("computer_queue_timeout")
                    # All admission paths, including durable phases, honor
                    # existing live tickets. FIFO order is fixed by the DB.
                    head=await db.fetchval("""SELECT run_id FROM dz_computer_waiters
                        WHERE runtime_backend=$1 AND expires_at>clock_timestamp()
                        ORDER BY created_at,run_id LIMIT 1""",self.policy.runtime_backend)
                    if head is not None and head!=self.run_id:
                        raise ComputerAdmissionDenied("computer_capacity_queued")
                totals=await db.fetchrow("""SELECT
                    COUNT(*) FILTER (WHERE runtime_backend=$3 AND state IN ('reserved','active','uncertain')) AS active,
                    COUNT(*) FILTER (WHERE runtime_backend=$3 AND owner_id=$1 AND state='uncertain') AS owner_uncertain,
                    COUNT(*) FILTER (WHERE runtime_backend=$3 AND owner_id=$1 AND state='uncertain' AND sandbox_id IS NULL) AS owner_unknown_id,
                    COUNT(*) FILTER (WHERE runtime_backend=$3 AND owner_id=$1 AND state IN ('reserved','active','uncertain')) AS owner_active,
                    COALESCE(SUM(held_usd) FILTER (WHERE ($3='railway_vm' OR runtime_backend=$3) AND
                        ((NOT $2::boolean AND quota_day=(now() AT TIME ZONE 'UTC')::date)
                         OR state IN ('reserved','active','uncertain'))),0) AS exposure,
                    COALESCE(SUM(held_usd) FILTER (WHERE owner_id=$1 AND ($3='railway_vm' OR runtime_backend=$3) AND
                        ((NOT $2::boolean AND quota_day=(now() AT TIME ZONE 'UTC')::date) OR state IN ('reserved','active','uncertain'))),0) AS owner_exposure
                    FROM dz_computer_allocations""",self.scope.principal_id,self.policy.outstanding_only,self.policy.runtime_backend)
                hold=amount(self.policy.maximum_session_usd)
                reason = None
                if totals["owner_active"]>=self.policy.owner_active:
                    reason = "owner_concurrency_exhausted"
                elif totals["active"]>=self.policy.global_active:
                    reason = "global_concurrency_exhausted"
                elif totals["owner_exposure"]+hold>amount(self.policy.owner_daily_usd):
                    reason = "owner_spend_reservation_exhausted"
                elif totals["exposure"]+hold>amount(self.policy.global_daily_usd):
                    reason = "global_spend_reservation_exhausted"
                if reason:
                    log.warning("DZ_COMPUTER_ADMISSION_DENIED reason=%s owner_active=%s global_active=%s owner_uncertain=%s owner_unknown_id=%s",
                        reason,totals["owner_active"],totals["active"],totals["owner_uncertain"],totals["owner_unknown_id"])
                    log.info('DZ_COMPUTER_EXPOSURE owner_held_usd=%s global_held_usd=%s session_hold_usd=%s owner_cap_usd=%s global_cap_usd=%s',totals['owner_exposure'],totals['exposure'],hold,self.policy.owner_daily_usd,self.policy.global_daily_usd)
                    raise ComputerAdmissionDenied(reason)
                if self.slot_seconds is not None and (self.policy.owner_daily_slot_seconds or self.policy.global_daily_slot_seconds):
                    # UTC admission-day quota. Prior-day outstanding holds
                    # remain reserved; completed old days do not consume today.
                    usage=await db.fetchrow("""SELECT
                        COALESCE(SUM(COALESCE(slot_seconds_settled,slot_seconds_reserved)),0) AS total,
                        COALESCE(SUM(COALESCE(slot_seconds_settled,slot_seconds_reserved))
                          FILTER(WHERE owner_id=$2),0) AS owned
                        FROM dz_computer_allocations WHERE runtime_backend=$1
                          AND (quota_day=(now() AT TIME ZONE 'UTC')::date
                            OR state IN ('reserved','active','uncertain'))""",
                        self.policy.runtime_backend,self.scope.principal_id)
                    if self.policy.owner_daily_slot_seconds and usage["owned"]+self.slot_seconds>self.policy.owner_daily_slot_seconds:
                        raise ComputerAdmissionDenied("owner_slot_time_budget_exhausted")
                    if self.policy.global_daily_slot_seconds and usage["total"]+self.slot_seconds>self.policy.global_daily_slot_seconds:
                        raise ComputerAdmissionDenied("global_slot_time_budget_exhausted")
                await db.execute("""INSERT INTO dz_computer_allocations
                    (run_id,owner_id,client_session_id,held_usd,state,dispatch_started,runtime_backend,slot_seconds_reserved)
                    VALUES($1,$2,$3,$4,'reserved',false,$5,$6)""",
                    self.run_id,self.scope.principal_id,self.scope.client_session_id,hold,self.policy.runtime_backend,self.slot_seconds)
                if self.slot_seconds is not None:
                    await db.execute("DELETE FROM dz_computer_waiters WHERE run_id=$1 AND owner_id=$2",self.run_id,self.scope.principal_id)

    async def mark_dispatched(self):
        """Persist dispatch fence and deterministic namespace identity before provider I/O."""
        expected=(namespace_allocation_id(self.scope,self.policy.runtime_backend)
                  if self.policy.runtime_backend!="railway_vm" else None)
        async with self.db_factory() as db:
            result=await db.fetchval("""UPDATE dz_computer_allocations
                SET dispatch_started=true,sandbox_id=$3,updated_at=now()
                WHERE run_id=$1 AND owner_id=$2 AND state='reserved'
                  AND dispatch_started IS FALSE AND sandbox_id IS NULL
                RETURNING run_id""",self.run_id,self.scope.principal_id,expected)
            if result!=self.run_id:
                raise RuntimeError("Sandbox allocation dispatch fence unavailable")

    async def allocated(self, sandbox_id):
        if self.policy.runtime_backend!="railway_vm" and sandbox_id!=namespace_allocation_id(self.scope,self.policy.runtime_backend):
            raise RuntimeError("Namespace allocation identity mismatch")
        async with self.db_factory() as db:
            result=await db.fetchval("""UPDATE dz_computer_allocations
                SET sandbox_id=$3,state='active',updated_at=now()
                WHERE run_id=$1 AND owner_id=$2 AND state='reserved'
                  AND (sandbox_id IS NULL OR sandbox_id=$3)
                RETURNING run_id""",self.run_id,self.scope.principal_id,sandbox_id)
            if result!=self.run_id:
                raise RuntimeError("Durable computer allocation evidence missing")

    async def release_undispatched(self):
        """Release only this run's reserved row when transport was never invoked.

        No provider receipt is inferred for an allocation that may have been
        dispatched. Existing active and uncertain rows are never released here.
        """
        async with self.db_factory() as db:
            await db.execute("""UPDATE dz_computer_allocations
                SET state='destroyed',updated_at=now(),slot_seconds_settled=CASE WHEN slot_seconds_reserved IS NOT NULL THEN 0 END
                WHERE run_id=$1 AND owner_id=$2 AND state='reserved'
                  AND sandbox_id IS NULL AND dispatch_started IS FALSE""", self.run_id,self.scope.principal_id)
            state=await db.fetchval("""SELECT state FROM dz_computer_allocations
                WHERE run_id=$1 AND owner_id=$2""",self.run_id,self.scope.principal_id)
            if state not in (None,"destroyed"):
                raise RuntimeError("Undispatched allocation release unconfirmed")

    async def finish(self, *, attempted, confirmed, sandbox_id):
        if not attempted:
            return
        # Preserve the original estimate and confirmed lifecycle state.
        # Production releases the outstanding-exposure slot on destruction;
        # nonproduction still counts the estimate for the UTC day.
        async with self.db_factory() as db:
            result=await db.fetchval("""UPDATE dz_computer_allocations
                SET state=$3,sandbox_id=COALESCE(sandbox_id,$4),updated_at=now(),
                    slot_seconds_settled=CASE WHEN $3='destroyed' AND slot_seconds_reserved IS NOT NULL
                        THEN CASE WHEN dispatch_started IS FALSE THEN 0 ELSE GREATEST(0,CEIL(EXTRACT(EPOCH FROM clock_timestamp()-created_at)))::bigint END
                        ELSE slot_seconds_settled END
                WHERE run_id=$1 AND owner_id=$2 AND state IN ('reserved','active','uncertain')
                RETURNING run_id""",self.run_id,self.scope.principal_id,
                "destroyed" if confirmed else "uncertain",sandbox_id)
            if result!=self.run_id:
                raise RuntimeError("Durable cleanup receipt unavailable")


@dataclass(frozen=True)
class WarmComputerLease:
    admission: ComputerAdmission
    sandbox_id: str
    expires_at: datetime
    seconds_left: float


class WarmComputerPool:
    """Opt-in Personal browser conversation lease, not new allocation authority.

    The trusted first-party caller holds the conversation lock. An idle marker
    is consumed atomically. Original signed scope, lifetime and admission hold
    never change.
    """
    def __init__(self, db_factory, *, owner, conversation_id, session_hash, policy):
        if (not isinstance(conversation_id, UUID) or not isinstance(session_hash, str)
                or not re.fullmatch(r"[0-9a-f]{64}", session_hash)
                or not isinstance(policy, ComputerAdmissionPolicy)):
            raise ValueError("Trusted browser conversation lease required")
        self.db_factory = db_factory
        self.owner = owner
        self.conversation_id = conversation_id
        self.session_hash = session_hash
        self.policy = policy

    async def claim(self):
        async with self.db_factory() as db:
            row = await db.fetchrow("""WITH candidate AS (
                SELECT run_id FROM dz_computer_allocations
                WHERE owner_id=$1 AND warm_conversation_id=$2 AND warm_session_hash=$3 AND runtime_backend=$4
                  AND state='active' AND sandbox_id IS NOT NULL
                  AND warm_until>clock_timestamp()
                  AND warm_hard_expires_at>clock_timestamp()+interval '90 seconds'
                ORDER BY warm_until DESC LIMIT 1 FOR UPDATE SKIP LOCKED
            ) UPDATE dz_computer_allocations AS a
              SET warm_until=NULL,updated_at=clock_timestamp()
              FROM candidate AS c WHERE a.run_id=c.run_id
              RETURNING a.run_id,a.client_session_id,a.sandbox_id,a.warm_hard_expires_at,
                EXTRACT(EPOCH FROM (a.warm_hard_expires_at-clock_timestamp())) AS seconds_left
            """, self.owner, self.conversation_id, self.session_hash,self.policy.runtime_backend)
        if row is None:
            return None
        if row["client_session_id"] != str(row["run_id"]):
            raise RuntimeError("Warm allocation scope mismatch")
        scope = ComputerScope("personal", self.owner, row["client_session_id"])
        admission = ComputerAdmission(self.db_factory, scope=scope, run_id=row["run_id"],
                                      policy=self.policy)
        return WarmComputerLease(admission, row["sandbox_id"], row["warm_hard_expires_at"],
                                 float(row["seconds_left"]))

    async def park(self, admission, sandbox_id, expires_at):
        if (not isinstance(admission, ComputerAdmission)
                or admission.scope.principal_id != self.owner
                or admission.scope.client_session_id != str(admission.run_id)
                or not isinstance(expires_at, datetime) or expires_at.tzinfo is None):
            raise ValueError("Warm lease scope mismatch")
        async with self.db_factory() as db:
            result = await db.fetchval("""UPDATE dz_computer_allocations
                SET warm_conversation_id=$3,warm_session_hash=$4,
                    warm_hard_expires_at=$6,
                    warm_until=LEAST(clock_timestamp()+interval '60 seconds',$6),
                    updated_at=clock_timestamp()
                WHERE run_id=$1 AND owner_id=$2 AND state='active'
                  AND sandbox_id=$5 AND client_session_id=CAST($1 AS text) AND runtime_backend=$7
                  AND warm_until IS NULL
                  AND (warm_conversation_id IS NULL OR warm_conversation_id=$3)
                  AND (warm_session_hash IS NULL OR warm_session_hash=$4)
                  AND (warm_hard_expires_at IS NULL OR warm_hard_expires_at=$6)
                  AND $6::timestamptz>clock_timestamp()+interval '90 seconds'
                RETURNING run_id
            """, admission.run_id, self.owner, self.conversation_id, self.session_hash,
                sandbox_id, expires_at,self.policy.runtime_backend)
        return result == admission.run_id


def admitted_run(*, db_factory, owner, run_id, policy, transport,
                 deadline_seconds=180, max_calls=16, authorize=None, pre_reserved=False, warm_pool=None):
    scope=ComputerScope("personal",owner,str(run_id))
    admission=ComputerAdmission(db_factory,scope=scope,run_id=run_id,policy=policy,slot_seconds=deadline_seconds+120)
    return ComputerRun(transport,ComputerRunGrant(scope,max_calls=max_calls,
                       deadline_seconds=deadline_seconds),admission=admission,authorize=authorize,pre_reserved=pre_reserved,warm_pool=warm_pool)
