"""Append-only PostgreSQL usage ledger and encrypted payload escrow.

Never treat missing provider usage as zero. Prompts and model outputs are *not*
stored unless an operator configures a separate AES-256-GCM encryption key.
The ledger is independent of OpenTelemetry sampling/export availability.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID

import asyncpg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from agent_platform.execution_journal import revision_identity

log = logging.getLogger(__name__)

def observation_filters(params):
    """Fixed UTC date window and keyset cursor, for operator-only queries."""
    import re
    start,end=params.get("start"),params.get("end")
    if bool(start)!=bool(end):
        raise ValueError("Both dates are required")
    if start:
        first,last=date.fromisoformat(start),date.fromisoformat(end)
        if first.isoformat()!=start or last.isoformat()!=end or not 0<=(last-first).days<90:
            raise ValueError("Invalid UTC date window")
    else:
        last=datetime.now(timezone.utc).date()
        first=last-timedelta(days=29)
    lower=datetime.combine(first,time.min,timezone.utc)
    upper=datetime.combine(last+timedelta(days=1),time.min,timezone.utc)
    cursor_at,cursor_id=params.get("before_at"),params.get("before_id")
    if bool(cursor_at)!=bool(cursor_id):
        raise ValueError("Both cursor fields are required")
    before=None
    if cursor_at:
        stamp=datetime.fromisoformat(cursor_at)
        if stamp.tzinfo is None or not lower<=stamp<upper:
            raise ValueError("Invalid cursor timestamp")
        before=(stamp,UUID(cursor_id))
    app=params.get("app") or None
    if app and not re.fullmatch(r"[a-z0-9_-]{2,60}",app):
        raise ValueError("Invalid application")
    raw=params.get("request_id") or None
    return {"request_id":UUID(raw) if raw else None,"app_id":app,
            "bounds":(lower,upper),"before":before}


SCHEMA = """
CREATE TABLE IF NOT EXISTS model_usage_events (
  request_id uuid PRIMARY KEY,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  app_id text NOT NULL,
  trace_id text NOT NULL,
  requested_model text NOT NULL,
  served_model text,
  provider text NOT NULL DEFAULT 'openrouter',
  provider_generation_id text,
  status text NOT NULL,
  duration_ms integer NOT NULL,
  input_tokens bigint,
  output_tokens bigint,
  total_tokens bigint,
  cache_read_tokens bigint,
  reasoning_tokens bigint,
  provider_cost_usd numeric(20,10),
  failure_code text,
  request_sha256 text,
  response_sha256 text,
  encrypted_payload bytea
);
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS origin_key text;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS origin_request_id uuid;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS agent_role text;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS workflow_phase integer;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS operation text;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS served_provider text;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_request_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_instruction_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_user_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_assistant_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_tool_result_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_other_message_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_schema_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_overhead_bytes bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS context_reserved_output_tokens bigint;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS deployed_sha text;
ALTER TABLE model_usage_events ADD COLUMN IF NOT EXISTS deployment_id uuid;
CREATE INDEX IF NOT EXISTS model_usage_events_origin_idx ON model_usage_events(origin_key, occurred_at);
CREATE INDEX IF NOT EXISTS model_usage_events_origin_request_idx ON model_usage_events(origin_request_id, occurred_at);
CREATE INDEX IF NOT EXISTS model_usage_events_time_idx ON model_usage_events(occurred_at DESC);
CREATE INDEX IF NOT EXISTS model_usage_events_app_time_idx ON model_usage_events(app_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS model_usage_events_model_time_idx ON model_usage_events(requested_model, occurred_at DESC);
-- Hourly global admission counter, separate from the append-only usage ledger.
-- PostgreSQL ON CONFLICT UPDATE serializes every API replica on the same bucket.
CREATE TABLE IF NOT EXISTS agent_hourly_call_budget (
  bucket timestamptz PRIMARY KEY,
  call_count bigint NOT NULL CHECK (call_count >= 0)
);
"""


def safe_int(value):
    if type(value) is int and value >= 0:
        return value
    return None


def safe_cost(value):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            return None
        return number.quantize(Decimal("0.0000000001"))
    except (ValueError, InvalidOperation, TypeError):
        return None


def digest(value) -> str | None:
    if value is None:
        return None
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def token_usage(response) -> dict:
    usage = response.get("usage", {}) if isinstance(response, dict) else {}
    if not isinstance(usage, dict):
        usage = {}
    details = usage.get("completion_tokens_details") or {}
    prompt_details = usage.get("prompt_tokens_details") or {}
    if not isinstance(details, dict):
        details = {}
    if not isinstance(prompt_details, dict):
        prompt_details = {}
    return {
        "input_tokens": safe_int(usage.get("prompt_tokens")),
        "output_tokens": safe_int(usage.get("completion_tokens")),
        "total_tokens": safe_int(usage.get("total_tokens")),
        "cache_read_tokens": safe_int(prompt_details.get("cached_tokens")),
        "reasoning_tokens": safe_int(details.get("reasoning_tokens")),
        # Usage may omit cost entirely; never substitute zero or price estimates.
        "provider_cost_usd": safe_cost(usage.get("cost")),
    }


def gateway_context_sizes(payload):
    """Measure normalized compact JSON bytes, never retain text or schemas.

    This is the gateway envelope received by the existing usage recorder,
    not provider wire bytes or a tokenizer measurement. Categories partition
    the encoded envelope: message-object bytes, tool-array bytes, remainder.
    User and assistant roles can contain history; no inferred source labels.
    """
    if not isinstance(payload,dict) or not isinstance(payload.get("messages"),list):
        return (None,)*9
    def size(value):
        return len(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8"))
    roles={"system":0,"developer":0,"user":1,"assistant":2,"tool":3,"function":3}
    counts=[0]*5
    try:
        total=size(payload)
        for message in payload["messages"]:
            role=message.get("role") if isinstance(message,dict) else None
            index=roles.get(role,4) if isinstance(role,str) else 4
            counts[index]+=size(message)
        schema=size(payload["tools"]) if "tools" in payload else 0
        overhead=total-sum(counts)-schema
        if overhead<0:
            return (None,)*9
        reserved=payload.get("max_tokens",payload.get("max_completion_tokens"))
        if type(reserved) is not int or not 0<=reserved<=1_000_000_000:
            reserved=None
        if "max_tokens" in payload and "max_completion_tokens" in payload and payload["max_tokens"]!=payload["max_completion_tokens"]:
            reserved=None
        return (total,*counts,schema,overhead,reserved)
    except (TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
        return (None,)*9


class UsageLedger:
    def __init__(self):
        self.pool = None
        self.encryption_key = None
        self.required = False

    async def open(self):
        self.required = os.getenv("DRAGONZPYDER_USAGE_REQUIRED", "0") == "1"
        key = os.getenv("DRAGONZPYDER_AUDIT_ENCRYPTION_KEY", "")
        if key:
            try:
                raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
            except (ValueError, TypeError) as exc:
                raise ValueError("Invalid audit encryption key") from exc
            if len(raw) != 32:
                raise ValueError("Audit encryption key must contain exactly 32 bytes")
            self.encryption_key = raw
        dsn = os.getenv("DRAGONZPYDER_USAGE_DATABASE_URL", "")
        if not dsn:
            if self.required:
                raise RuntimeError("Usage database required but not configured")
            return
        try:
            self.pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=4, command_timeout=7)
            async with self.pool.acquire() as con:
                await con.execute(SCHEMA)
        except Exception:
            log.exception("Usage ledger database setup failed")
            if self.pool is not None:
                await self.pool.close()
                self.pool = None
            if self.required:
                raise

    async def charge_agent_hour(self, limit: int) -> bool:
        """Atomically admit an agent inference call across all API replicas.

        A failed or indeterminate database operation NEVER admits paid inference.
        This is call-count admission, not a USD spending or per-run budget.
        """
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Invalid agent hourly call ceiling")
        if self.pool is None:
            raise RuntimeError("Shared inference quota requires PostgreSQL")
        async with self.pool.acquire() as con:
            row = await con.fetchrow(
                """INSERT INTO agent_hourly_call_budget(bucket,call_count)
                   VALUES(date_trunc('hour', now()), 1)
                   ON CONFLICT(bucket) DO UPDATE
                     SET call_count = agent_hourly_call_budget.call_count + 1
                   WHERE agent_hourly_call_budget.call_count < $1
                   RETURNING call_count""", limit,
            )
        return row is not None

    async def close(self):
        if self.pool:
            await self.pool.close()
            self.pool = None

    @property
    def available(self) -> bool:
        return self.pool is not None

    def encrypt(self, request_payload, response_payload, request_id: str):
        if self.encryption_key is None:
            return None
        # Native foreground image input is ephemeral: retain usage, digest and
        # structural accounting but never copy its prompt, image or derived
        # response to the optional encrypted payload audit.
        if isinstance(request_payload, dict) and any(
            isinstance(message, dict) and isinstance(message.get("content"), list)
            and any(isinstance(part, dict) and part.get("type") == "image_url"
                    for part in message["content"])
            for message in request_payload.get("messages", [])):
            return None
        import secrets
        nonce = secrets.token_bytes(12)
        data = json.dumps({"request": request_payload, "response": response_payload},
                          ensure_ascii=False, separators=(",", ":")).encode()
        return nonce + AESGCM(self.encryption_key).encrypt(nonce, data, request_id.encode())

    async def record(self, *, request_id: str, app_id: str, trace_id: str,
                     requested_model: str, served_model: str | None,
                     generation_id: str | None, status: str, duration_ms: int,
                     response: dict | None, request_payload: dict | None,
                     failure_code: str | None = None, origin_key=None, origin_request_id=None,
                     agent_role=None, workflow_phase=None, operation=None):
        if self.pool is None:
            return False
        usage = token_usage(response)
        sealed = self.encrypt(request_payload, response, request_id)
        served_provider = response.get("provider") if isinstance(response,dict) else None
        if not isinstance(served_provider,str) or not __import__("re").fullmatch(r"[A-Za-z0-9_. /-]{1,100}",served_provider):
            served_provider=None
        try:
            async with self.pool.acquire() as con:
                await con.execute(
                    """INSERT INTO model_usage_events
                    (request_id,app_id,trace_id,requested_model,served_model,
                     provider_generation_id,status,duration_ms,input_tokens,
                     output_tokens,total_tokens,cache_read_tokens,reasoning_tokens,
                     provider_cost_usd,failure_code,request_sha256,response_sha256,
                     encrypted_payload,origin_key,origin_request_id,agent_role,workflow_phase,operation,served_provider,
                     context_request_bytes,context_instruction_bytes,context_user_bytes,context_assistant_bytes,context_tool_result_bytes,context_other_message_bytes,context_schema_bytes,context_overhead_bytes,context_reserved_output_tokens,
                     deployed_sha,deployment_id)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27,$28,$29,$30,$31,$32,$33,$34,$35)
                    ON CONFLICT(request_id) DO NOTHING""",
                    UUID(request_id), app_id, trace_id, requested_model, served_model,
                    generation_id, status, duration_ms,
                    usage["input_tokens"], usage["output_tokens"], usage["total_tokens"],
                    usage["cache_read_tokens"], usage["reasoning_tokens"],
                    usage["provider_cost_usd"], failure_code, digest(request_payload),
                    digest(response), sealed,origin_key,UUID(origin_request_id) if origin_request_id else None,
                    agent_role,workflow_phase,operation,served_provider,
                    *gateway_context_sizes(request_payload), *revision_identity(
                        os.getenv("RAILWAY_GIT_COMMIT_SHA"),os.getenv("RAILWAY_DEPLOYMENT_ID")),
                )
            return True
        except Exception:
            log.exception("Failed to persist model usage event %s", request_id)
            if self.required:
                raise
            return False

    async def observations(self, *, origin_key=None, request_id=None, days=30, app_id=None, limit=200, bounds=None, before=None):
        if not self.pool:
            return None
        if type(limit) is not int or not 1<=limit<=500:
            raise ValueError("Invalid observation limit")
        lower,upper=bounds or (None,None)
        cursor_at,cursor_id=before or (None,None)
        if before and not bounds:
            raise ValueError("Keyset cursor requires fixed date bounds")
        async with self.pool.acquire() as con:
            rows=await con.fetch("""SELECT request_id,origin_request_id,occurred_at,app_id,trace_id,
                agent_role,workflow_phase,operation,requested_model,served_model,provider,served_provider,
                provider_generation_id,status,duration_ms,input_tokens,output_tokens,total_tokens,
                cache_read_tokens,reasoning_tokens,provider_cost_usd,failure_code
                FROM model_usage_events
                WHERE ($1::text IS NULL OR origin_key=$1)
                  AND ($2::uuid IS NULL OR origin_request_id=$2)
                  AND ($3::text IS NULL OR app_id=$3)
                  AND ($6::timestamptz IS NOT NULL OR $1::text IS NOT NULL OR occurred_at>=now()-($4::int*interval '1 day'))
                  AND ($6::timestamptz IS NULL OR occurred_at >= $6)
                  AND ($7::timestamptz IS NULL OR occurred_at < $7)
                  AND ($8::timestamptz IS NULL OR (occurred_at,request_id) < ($8,$9::uuid))
                ORDER BY occurred_at DESC,request_id DESC LIMIT $5""",origin_key,request_id,app_id,days,limit+1,lower,upper,cursor_at,cursor_id)
        def safe(row):
            return {k: (v.isoformat() if isinstance(v,datetime) else str(v) if isinstance(v,(UUID,Decimal)) else v) for k,v in dict(row).items()}
        events=[safe(row) for row in rows[:limit]]
        costs=[Decimal(row["provider_cost_usd"]) for row in events if row["provider_cost_usd"] is not None]
        result={"observations":events,"truncated":len(rows)>limit,"recorded_calls":len(events),
                "missing_cost":sum(row["provider_cost_usd"] is None for row in events),
                "missing_token_usage":sum(row["total_tokens"] is None for row in events),
                "provider_cost_usd":str(sum(costs,Decimal(0))) if costs else None,
                "source":"gateway_usage_ledger","historical_unlinked_calls_excluded":origin_key is not None or request_id is not None}
        if bounds:
            result["pagination"]={"start":lower.date().isoformat(),"end":(upper-timedelta(days=1)).date().isoformat(),
                                  "next_cursor":{"before_at":events[-1]["occurred_at"],"before_id":events[-1]["request_id"]} if len(rows)>limit else None}
        return result

    async def summary(self, *, days: int = 30, app_id: str | None = None):
        if not self.pool:
            return None
        days = max(1, min(days, 90))
        async with self.pool.acquire() as con:
            totals = await con.fetchrow(
                """SELECT COUNT(*) AS calls, COUNT(*) FILTER (WHERE status <> 'ok') AS failures,
                   COALESCE(SUM(input_tokens),0) AS input_tokens,
                   COALESCE(SUM(output_tokens),0) AS output_tokens,
                   COALESCE(SUM(total_tokens),0) AS total_tokens,
                   SUM(provider_cost_usd) AS provider_cost_usd,
                   COUNT(*) FILTER (WHERE total_tokens IS NULL) AS missing_token_usage,
                   COUNT(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
                   FROM model_usage_events
                   WHERE occurred_at >= now() - ($1::int * interval '1 day')
                   AND ($2::text IS NULL OR app_id = $2)""", days, app_id)
            group = await con.fetch(
                """SELECT app_id, requested_model, COUNT(*) AS calls,
                   SUM(input_tokens) AS input_tokens,
                   SUM(output_tokens) AS output_tokens,
                   SUM(total_tokens) AS total_tokens,
                   SUM(provider_cost_usd) AS provider_cost_usd
                   FROM model_usage_events
                   WHERE occurred_at >= now() - ($1::int * interval '1 day')
                   AND ($2::text IS NULL OR app_id = $2)
                   GROUP BY app_id, requested_model ORDER BY calls DESC LIMIT 200""", days, app_id)
            daily = await con.fetch(
                """SELECT to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
                   COUNT(*) AS calls, COUNT(*) FILTER (WHERE status <> 'ok') AS failures,
                   SUM(total_tokens) AS total_tokens, SUM(provider_cost_usd) AS provider_cost_usd,
                   COUNT(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost,
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_duration_ms
                   FROM model_usage_events
                   WHERE occurred_at >= now() - ($1::int * interval '1 day')
                   AND ($2::text IS NULL OR app_id = $2)
                   GROUP BY 1 ORDER BY 1 LIMIT 91""", days, app_id)
        def json_safe(row):
            return {k: str(v) if isinstance(v, Decimal) else v for k, v in dict(row).items()}
        return {"days": days, "app_id": app_id, "totals": json_safe(totals),
                "groups": [json_safe(row) for row in group],
                "daily": [json_safe(row) for row in daily]}


ledger = UsageLedger()
