"""Read-only evidence projections for the private operations control center.

No arbitrary SQL, customer content, credentials, serialized state or raw
exception strings. A missing source is never a zero. Existing stores remain
authoritative; this module does not persist or replay anything.
"""
import asyncio
from datetime import datetime, timezone
from uuid import UUID

CATALOG = """
SELECT schemaname AS schema, relname AS table, n_live_tup AS estimated_rows,
       n_dead_tup AS estimated_dead_rows, seq_scan, idx_scan,
       pg_total_relation_size(relid) AS total_bytes,
       last_autovacuum, last_autoanalyze
FROM pg_stat_user_tables
WHERE schemaname = 'public'
ORDER BY relname LIMIT 251
"""
COLUMNS = """
SELECT table_name AS table, column_name AS column, data_type, is_nullable
FROM information_schema.columns WHERE table_schema='public'
ORDER BY table_name, ordinal_position LIMIT 2001
"""
RECENT = """
SELECT request_id, conversation_id, status, cancel_requested, created_at,
       updated_at, CASE WHEN jsonb_typeof(progress_events)='array'
       THEN jsonb_array_length(progress_events) END AS progress_count
FROM dz_first_party_chat_requests
WHERE created_at >= now() - interval '30 days'
ORDER BY created_at DESC LIMIT 101
"""
REQUEST = """
SELECT request_id, conversation_id, status, cancel_requested, created_at,
       updated_at, CASE WHEN jsonb_typeof(progress_events)='array'
       THEN jsonb_array_length(progress_events) END AS progress_count
FROM dz_first_party_chat_requests WHERE request_id=$1
ORDER BY created_at DESC LIMIT 21
"""
WORKFLOWS = """
SELECT goal_id, request_id, conversation_id, state, next_sequence,
       cancel_requested, created_at, updated_at, scheduled_wake_at,
       failure_report IS NOT NULL AS has_failure_report
FROM dz_native_workflows w WHERE request_id=$1
AND EXISTS (SELECT 1 FROM dz_first_party_chat_requests r
            WHERE r.request_id=w.request_id AND r.owner_id=w.owner_id
            AND r.conversation_id=w.conversation_id)
ORDER BY created_at DESC LIMIT 101
"""
COVERAGE = """
SELECT count(*) AS recorded_calls,
       count(origin_request_id) AS with_origin_request,
       count(total_tokens) AS with_token_usage,
       count(provider_cost_usd) AS with_cost,
       count(nullif(trace_id,'')) AS with_trace_id,
       max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at >= now() - interval '30 days'
"""
FAILURES = """
SELECT app_id, requested_model, failure_code, count(*) AS occurrences,
       min(occurred_at) AS first_seen, max(occurred_at) AS last_seen
FROM model_usage_events WHERE occurred_at >= now() - interval '30 days'
AND status <> 'ok' GROUP BY app_id,requested_model,failure_code
ORDER BY occurrences DESC, app_id, requested_model, failure_code LIMIT 101
"""
def _safe(rows, limit):
    def value(v):
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        if isinstance(v, datetime):
            return v.isoformat()
        if isinstance(v, UUID):
            return str(v)
        raise TypeError("Unexpected evidence type")
    return {"state": "available", "rows": [
        {k: value(v) for k, v in dict(row).items()} for row in rows[:limit]],
        "truncated": len(rows) > limit}


async def _read(connect, sql, *args, limit=100):
    try:
        async with asyncio.timeout(7):
            async with connect() as db:
                async with db.transaction(readonly=True):
                    rows = await db.fetch(sql, *args)
        return _safe(rows, limit)
    except Exception:
        return {"state": "unavailable", "rows": [], "truncated": False}


async def evidence(ledger, view, request_id=None):
    from agent_platform.first_party_chat import _conversation_db
    from identity.http_bridge import _identity_db
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def usage_db():
        if ledger.pool is None:
            raise RuntimeError("Usage unavailable")
        async with ledger.pool.acquire() as db:
            yield db

    result = {"view": view, "observed_at": datetime.now(timezone.utc).isoformat(),
              "sources": {}}
    if view == "catalog":
        async def store(connect):
            tables, columns = await asyncio.gather(
                _read(connect, CATALOG, limit=250),
                _read(connect, COLUMNS, limit=2000))
            return {"tables": tables, "columns": columns}
        names = ("application", "identity", "usage")
        stores = await asyncio.gather(*(store(c) for c in
                                       (_conversation_db, _identity_db, usage_db)))
        result["sources"] = dict(zip(names, stores))
        result["note"] = ("Logical connection roles may point to the same physical database. "
                          "Only public schema metadata is inspected; no row contents. "
                          "Row counts are PostgreSQL estimates and column visibility depends on grants. "
                          "Hatchet and runner-only connections are not inspected here.")
    elif view == "recent":
        result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        result["note"] = "Latest 100 persisted requests in 30 days; not a live request census."
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        # Request IDs are owner-scoped in the chat ledger. Never guess which
        # owner a UUID belongs to when more than one record is found.
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            result["sources"]["workflows"] = await _read(_conversation_db, WORKFLOWS, request_id)
            try:
                async with asyncio.timeout(7):
                    observations = await ledger.observations(request_id=request_id, limit=100)
                # The existing reviewed observation projection is metadata only.
                result["inference"] = observations
                result["note"] = ("Inference matches by origin request UUID in the last 30 days; "
                                  "older or unlinked calls are not represented. "
                                  "A match is correlation evidence, not proof of complete execution.")
            except Exception:
                result["inference"] = None
        else:
            result["note"] = "Correlation withheld: exactly one matching persisted chat request is required."
        result["request_id"] = str(request_id)
    elif view == "coverage":
        coverage, failures = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
                                                  _read(usage_db, FAILURES))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures}
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups are limited to 100.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
