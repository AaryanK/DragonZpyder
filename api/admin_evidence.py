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
       updated_at, CASE WHEN status='completed' THEN
           extract(epoch FROM (updated_at-created_at))::double precision*1000 END AS ledger_elapsed_ms,
       CASE WHEN response->>'status' IN ('completed','incomplete','failed','cancelled','unknown')
            THEN response->>'status' END AS execution_status,
       CASE WHEN jsonb_typeof(progress_events)='array'
       THEN jsonb_array_length(progress_events) END AS progress_count
FROM dz_first_party_chat_requests
WHERE created_at >= now() - interval '30 days'
ORDER BY created_at DESC LIMIT 101
"""
REQUEST = """
SELECT request_id, conversation_id, status, cancel_requested, created_at,
       updated_at, CASE WHEN status='completed' THEN
           extract(epoch FROM (updated_at-created_at))::double precision*1000 END AS ledger_elapsed_ms,
       CASE WHEN response->>'status' IN ('completed','incomplete','failed','cancelled','unknown')
            THEN response->>'status' END AS execution_status,
       CASE WHEN jsonb_typeof(progress_events)='array'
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
# Public root-stream projection: bounded snapshots, not exhaustive tracing.
# Only explicitly reviewed scalar fields are returned. Never return event JSON.
TOOL_EVENTS = """
SELECT (e.event->>'sequence')::bigint AS sequence,
       e.event->>'id' AS call_id, e.event->>'name' AS tool,
       e.event->>'status' AS status,
       CASE WHEN e.event->>'elapsed_ms' ~ '^[0-9]{1,10}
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
            (result["sources"]["workflows"], result["sources"]["tool_events"],
             result["sources"]["callback_receipts"], result["sources"]["callback_events"]) = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512))
            try:
                async with asyncio.timeout(7):
                    observations = await ledger.observations(request_id=request_id, limit=100)
                # The existing reviewed observation projection is metadata only.
                result["inference"] = observations
                result["note"] = ("Inference matches by origin request UUID in the last 30 days; "
                                  "older or unlinked calls are not represented. "
                                  "A match is correlation evidence, not proof of complete execution. Callback receipts are available only when persisted; older receipts may not have per-call observations. Callback durations and offsets are relative to each collector, not wall-clock spans.")
            except Exception:
                result["inference"] = None
        else:
            result["note"] = "Correlation withheld: exactly one matching persisted chat request is required."
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["note"] = ("Sample: latest 1000 persisted chat requests in 30 days. Root streaming snapshots "
                          "only, up to 512 events per request; missing or evicted events are not zero. "
                          "Returned is not verified success. Durations are observed between stream events, "
                          "not precise dispatcher timings. Nonstreaming, subagents and workflows may be absent.")
    elif view == "coverage":
        coverage, failures = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
                                                  _read(usage_db, FAILURES))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures}
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups are limited to 100.")
    else:
        raise ValueError("Unsupported evidence view")
    return result

            THEN (e.event->>'elapsed_ms')::bigint END AS elapsed_ms,
       CASE WHEN e.event->>'server_observed_at' ~ '^[0-9T:+.Z-]{1,40}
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

            THEN e.event->>'server_observed_at' END AS observed_at
FROM dz_first_party_chat_requests r
CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.progress_events)='array' THEN r.progress_events
         ELSE '[]'::jsonb END) AS e(event)
WHERE r.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
AND e.event->>'type'='tool_status'
AND e.event->>'id' ~ '^[A-Za-z0-9_-]{1,128}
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

AND e.event->>'name' ~ '^[A-Za-z0-9_.-]{1,80}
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

AND e.event->>'status' IN ('dispatched','returned','failed','unconfirmed')
AND e.event->>'sequence' ~ '^[0-9]{1,10}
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

ORDER BY sequence LIMIT 513
"""
TOOL_SUMMARY = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id, request_id, progress_events
    FROM dz_first_party_chat_requests
    WHERE created_at >= now()-interval '30 days'
    ORDER BY created_at DESC, owner_id, request_id LIMIT 1000
), events AS (
    SELECT s.owner_id, s.request_id, e.event->>'id' AS call_id,
           e.event->>'name' AS tool, e.event->>'status' AS status,
           CASE WHEN e.event->>'elapsed_ms' ~ '^[0-9]{1,10}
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

                THEN (e.event->>'elapsed_ms')::bigint END AS elapsed_ms
    FROM sampled s CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(s.progress_events)='array'
             THEN s.progress_events ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'type'='tool_status'
      AND e.event->>'id' ~ '^[A-Za-z0-9_-]{1,128}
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

      AND e.event->>'name' ~ '^[A-Za-z0-9_.-]{1,80}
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

      AND e.event->>'status' IN ('dispatched','returned','failed','unconfirmed')
), calls AS (
    SELECT owner_id, request_id, call_id, tool,
           bool_or(status='dispatched') AS dispatched,
           bool_or(status='returned') AS returned,
           bool_or(status='failed') AS failed,
           max(elapsed_ms) FILTER (WHERE status IN ('returned','failed')) AS elapsed_ms
    FROM events GROUP BY owner_id, request_id, call_id, tool
)
SELECT tool, count(*) AS observed_calls,
       count(*) FILTER (WHERE dispatched) AS dispatch_observed,
       count(*) FILTER (WHERE returned AND NOT failed) AS returned,
       count(*) FILTER (WHERE failed) AS reported_failed,
       count(*) FILTER (WHERE NOT returned AND NOT failed) AS outcome_unconfirmed,
       count(elapsed_ms) AS timed_calls,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY elapsed_ms))::bigint AS p95_observed_ms
FROM calls GROUP BY tool ORDER BY observed_calls DESC,tool LIMIT 101
"""
TOOL_COVERAGE = """
WITH sampled AS (
    SELECT progress_events FROM dz_first_party_chat_requests
    WHERE created_at >= now()-interval '30 days'
    ORDER BY created_at DESC, owner_id, request_id LIMIT 1000
)
SELECT count(*) AS sampled_requests,
       count(*) FILTER (WHERE CASE WHEN jsonb_typeof(progress_events)='array'
           THEN jsonb_array_length(progress_events)>0 ELSE false END) AS with_progress,
       count(*) FILTER (WHERE CASE WHEN jsonb_typeof(progress_events)='array'
           THEN jsonb_array_length(progress_events)>=512 ELSE false END) AS at_snapshot_limit,
       count(*) FILTER (WHERE progress_events @> '[{"type":"tool_status"}]'::jsonb) AS with_tool_events
FROM sampled
"""


# Chat responses and completed phase reports already persist callback snapshots.
# Project reviewed scalar metadata only, never return the response/report JSON.
RECEIPTS = """
WITH target AS (
    SELECT owner_id, request_id, conversation_id, response, updated_at
    FROM dz_first_party_chat_requests WHERE request_id=$1
    AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
), receipts AS (
    SELECT 'chat'::text AS source, NULL::uuid AS goal_id, NULL::integer AS phase,
           t.updated_at AS recorded_at, t.response->'execution_telemetry' AS telemetry
    FROM target t WHERE jsonb_typeof(t.response->'execution_telemetry')='object'
    UNION ALL
    SELECT 'workflow_phase', w.goal_id, p.sequence, p.created_at,
           p.report->'execution_telemetry'
    FROM target t JOIN dz_native_workflows w ON w.request_id=t.request_id
         AND w.owner_id=t.owner_id AND w.conversation_id=t.conversation_id
    JOIN dz_native_workflow_phases p ON p.goal_id=w.goal_id
    WHERE jsonb_typeof(p.report->'execution_telemetry')='object'
)
"""
CALLBACK_RECEIPTS = RECEIPTS + """
SELECT source, goal_id, phase, recorded_at,
       CASE WHEN telemetry->>'status' IN ('completed','incomplete','failed','cancelled','unknown')
            THEN telemetry->>'status' END AS execution_status,
       CASE WHEN telemetry->>'elapsed_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?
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

            THEN (telemetry->>'elapsed_ms')::double precision END AS elapsed_ms,
       CASE WHEN telemetry->>'model_started' ~ '^[0-9]{1,9}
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

            THEN (telemetry->>'model_started')::integer END AS model_started,
       CASE WHEN telemetry->>'tool_started' ~ '^[0-9]{1,9}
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

            THEN (telemetry->>'tool_started')::integer END AS tool_started,
       CASE WHEN telemetry->>'tool_failed' ~ '^[0-9]{1,9}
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

            THEN (telemetry->>'tool_failed')::integer END AS tool_failed,
       CASE WHEN telemetry->>'unfinished_callbacks' ~ '^[0-9]{1,9}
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

            THEN (telemetry->>'unfinished_callbacks')::integer END AS unfinished_callbacks,
       CASE WHEN telemetry->>'callback_observation_complete' IN ('true','false')
            THEN (telemetry->>'callback_observation_complete')::boolean END AS callback_observation_complete,
       CASE WHEN jsonb_typeof(telemetry->'call_observations')='array'
            THEN jsonb_array_length(telemetry->'call_observations') END AS retained_observations,
       CASE WHEN telemetry->>'call_observations_omitted' ~ '^[0-9]{1,9}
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

            THEN (telemetry->>'call_observations_omitted')::integer END AS omitted_observations
FROM receipts ORDER BY recorded_at, source, goal_id, phase LIMIT 101
"""
# Stable, privacy-reviewed families only. Unknown/dynamic tool names are grouped.
CALLBACK_EVENTS = RECEIPTS + """
SELECT r.source, r.goal_id, r.phase, r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,9}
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

            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'kind' AS kind,
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?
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

            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?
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

            THEN (e.event->>'duration_ms')::double precision END AS duration_ms
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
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
