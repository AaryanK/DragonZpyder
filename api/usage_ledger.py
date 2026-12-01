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
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID

import asyncpg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

log = logging.getLogger(__name__)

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
CREATE TABLE IF NOT EXISTS request_debug_snapshots (
  origin_key text PRIMARY KEY,
  origin_request_id uuid NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  encrypted_payload bytea NOT NULL
);
CREATE INDEX IF NOT EXISTS request_debug_snapshots_updated_idx ON request_debug_snapshots(updated_at);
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


# Opt-in debug fixtures only. An admin allowlist is not a blanket grant to
# inspect customer messages. Both capture and reveal require a dedicated owner.
def debug_owner_enabled(owner):
    allowed={v.strip() for v in os.getenv("DRAGONZPYDER_DEBUG_TRACE_OWNERS","").split(",") if v.strip()}
    return isinstance(owner,str) and owner in allowed


_DEBUG_SECRET_KEY=re.compile(r"(?:authorization|cookie|password|secret|api[_-]?key|(?:access|refresh|session|bearer|csrf)[_-]?token|private[_-]?key|credential)",re.I)
_DEBUG_SECRET_TEXT=re.compile(r"(?i)\b(?:bearer\s+[A-Za-z0-9._~+/=-]{12,}|(?:sk-(?:or-v1-)?|ghp_|github_pat_|xox[baprs]-)[A-Za-z0-9_-]{12,}|(?:api[_ -]?key|access[_ -]?token|password|authorization|secret)\s*[:=]\s*[^\s,;]+)")
_PRIVATE_FIELDS={"reasoning","reasoning_details","reasoning_content","thinking","analysis","chain_of_thought","redacted_thinking"}


def debug_projection(value, *, max_nodes=12000, max_text=160000):
    """Bounded best-effort redaction for expressly opted-in synthetic/own data.

    No arbitrary repr, hidden reasoning blocks, binary payloads or credential
    fields. Free-form text can still contain sensitive information: never use
    this view for broad customer surveillance. Return explicit truncation.
    """
    remaining=max_nodes
    text_left=max_text
    truncated=False
    redacted=False
    def visit(v,depth=0):
        nonlocal remaining,text_left,truncated,redacted
        remaining-=1
        if remaining<0 or depth>20:
            truncated=True
            return "[truncated]"
        if v is None or type(v) in (bool,int,float):
            return v
        if isinstance(v,str):
            # JSON tool envelopes need key-level redaction as well.
            if v[:1] in ("{","[") and len(v)<=160000:
                try:
                    parsed=json.loads(v)
                    if isinstance(parsed,(dict,list)):
                        return visit(parsed,depth+1)
                except (ValueError,RecursionError):
                    pass
            cleaned=re.sub(r"(?is)<(?:think|analysis|reasoning)>.*?(?:</(?:think|analysis|reasoning)>|$)",
                           "[private reasoning omitted]",v)
            cleaned=_DEBUG_SECRET_TEXT.sub("[credential redacted]",cleaned)
            redacted=redacted or cleaned!=v
            if len(cleaned)>text_left:
                truncated=True
                cleaned=cleaned[:max(0,text_left)]
            text_left=max(0,text_left-len(cleaned))
            return cleaned
        if isinstance(v,dict):
            if v.get("type") in ("reasoning","thinking","redacted_thinking","analysis"):
                redacted=True
                return {"type":"private_reasoning_omitted"}
            result={}
            for key,item in list(v.items())[:512]:
                if remaining<=0:
                    truncated=True
                    break
                if not isinstance(key,str):
                    redacted=True
                    continue
                lowered=key.casefold()
                if _DEBUG_SECRET_KEY.search(key) or lowered in _PRIVATE_FIELDS or lowered in {"signature","encrypted_content","image_url","input_audio","audio","base64","data_uri"}:
                    # Preserve safe scalar request reasoning configuration only.
                    if lowered=="reasoning" and isinstance(item,dict) and set(item)<={"effort","max_tokens","exclude","enabled"}:
                        result[key]=visit(item,depth+1)
                    else:
                        result[key]="[redacted]"
                        redacted=True
                    continue
                result[key[:160]]=visit(item,depth+1)
            truncated=truncated or len(v)>512
            return result
        if isinstance(v,(tuple,list)):
            out=[]
            for item in v[:512]:
                if remaining<=0:
                    truncated=True
                    break
                out.append(visit(item,depth+1))
            truncated=truncated or len(v)>512
            return out
        redacted=True
        return "[unsupported payload omitted]"
    data=visit(value)
    return {"data":data,"truncated":truncated,"redacted":redacted}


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

    def encrypt(self, request_payload, response_payload, request_id: str, *, debug_metadata=None):
        if self.encryption_key is None:
            return None
        import secrets
        nonce = secrets.token_bytes(12)
        value={"request":request_payload,"response":response_payload}
        if debug_metadata is not None:
            value["gateway_metadata"]=debug_metadata
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        return nonce + AESGCM(self.encryption_key).encrypt(nonce, data, request_id.encode())

    async def record(self, *, request_id: str, app_id: str, trace_id: str,
                     requested_model: str, served_model: str | None,
                     generation_id: str | None, status: str, duration_ms: int,
                     response: dict | None, request_payload: dict | None,
                     failure_code: str | None = None, origin_key=None, origin_request_id=None,
                     agent_role=None, workflow_phase=None, operation=None, debug_metadata=None):
        if self.pool is None:
            return False
        usage = token_usage(response)
        sealed = self.encrypt(request_payload, response, request_id, debug_metadata=debug_metadata)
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
                     encrypted_payload,origin_key,origin_request_id,agent_role,workflow_phase,operation,served_provider)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24)
                    ON CONFLICT(request_id) DO NOTHING""",
                    UUID(request_id), app_id, trace_id, requested_model, served_model,
                    generation_id, status, duration_ms,
                    usage["input_tokens"], usage["output_tokens"], usage["total_tokens"],
                    usage["cache_read_tokens"], usage["reasoning_tokens"],
                    usage["provider_cost_usd"], failure_code, digest(request_payload),
                    digest(response), sealed,origin_key,UUID(origin_request_id) if origin_request_id else None,
                    agent_role,workflow_phase,operation,served_provider,
                )
            return True
        except Exception:
            log.exception("Failed to persist model usage event %s", request_id)
            if self.required:
                raise
            return False

    def _decrypt(self, sealed, binding):
        if self.encryption_key is None or not sealed or len(sealed)>2_000_000:
            return None
        try:
            raw=AESGCM(self.encryption_key).decrypt(bytes(sealed[:12]),bytes(sealed[12:]),binding.encode())
            return json.loads(raw)
        except Exception:
            return None

    async def save_debug_snapshot(self, *, owner, request_id, snapshot):
        """Persist only opted-in owner diagnostics; never block agent delivery."""
        if not self.pool or self.encryption_key is None or not debug_owner_enabled(owner):
            return False
        from agent_platform.inference_telemetry import origin_key
        key=origin_key(owner,request_id)
        try:
            projected=debug_projection(snapshot,max_nodes=18000,max_text=300000)
            sealed=self.encrypt(projected,None,"debug:"+key)
            async with self.pool.acquire() as con:
                async with con.transaction():
                    await con.execute("DELETE FROM request_debug_snapshots WHERE updated_at<now()-interval '24 hours'")
                    await con.execute("""INSERT INTO request_debug_snapshots(origin_key,origin_request_id,encrypted_payload)
                        VALUES($1,$2,$3) ON CONFLICT(origin_key) DO UPDATE SET
                        encrypted_payload=excluded.encrypted_payload,updated_at=now()""",
                        key,UUID(str(request_id)),sealed)
            return True
        except Exception:
            # No raw payload or exception text in logs.
            return False

    async def reveal_debug(self, *, owner, request_id, gateway_request_id=None):
        """Reveal one protected snapshot or receipt for the exact opted-in owner.

        Read access expires after 24 hours, even when historical escrow remains.
        Caller must verify native administrator identity before calling.
        """
        if not debug_owner_enabled(owner):
            return {"state":"not_enabled"}
        if self.encryption_key is None or not self.pool:
            return {"state":"capture_unavailable"}
        from agent_platform.inference_telemetry import origin_key
        key=origin_key(owner,request_id)
        rid=UUID(str(request_id))
        try:
            async with self.pool.acquire() as con:
                if gateway_request_id is not None:
                    call_id=UUID(str(gateway_request_id))
                    sealed=await con.fetchval("""SELECT encrypted_payload FROM model_usage_events
                        WHERE origin_key=$1 AND origin_request_id=$2 AND request_id=$3
                        AND occurred_at>=now()-interval '24 hours'""",key,rid,call_id)
                    binding=str(call_id)
                else:
                    sealed=await con.fetchval("""SELECT encrypted_payload FROM request_debug_snapshots
                        WHERE origin_key=$1 AND origin_request_id=$2
                        AND updated_at>=now()-interval '24 hours'""",key,rid)
                    binding="debug:"+key
        except Exception:
            return {"state":"capture_unavailable"}
        # Fixed audit identifiers, no prompt, decrypted content or raw owner ID.
        log.info("protected_debug_read origin=%s receipt=%s found=%s",
                 rid,gateway_request_id or "request",bool(sealed))
        if not sealed:
            return {"state":"not_captured_or_expired"}
        payload=self._decrypt(sealed,binding)
        if payload is None:
            return {"state":"unreadable"}
        if gateway_request_id is None:
            # Snapshot was already projected at capture. Preserve its bounds.
            return {"state":"available","payload":payload.get("request")}
        return {"state":"available","payload":debug_projection(payload)}

    async def observations(self, *, origin_key=None, request_id=None, days=30, app_id=None, limit=200):
        if not self.pool:
            return None
        if type(limit) is not int or not 1<=limit<=500:
            raise ValueError("Invalid observation limit")
        async with self.pool.acquire() as con:
            rows=await con.fetch("""SELECT request_id,origin_request_id,occurred_at,app_id,trace_id,
                agent_role,workflow_phase,operation,requested_model,served_model,provider,served_provider,
                provider_generation_id,status,duration_ms,input_tokens,output_tokens,total_tokens,
                cache_read_tokens,reasoning_tokens,provider_cost_usd,failure_code
                FROM model_usage_events
                WHERE ($1::text IS NULL OR origin_key=$1)
                  AND ($2::uuid IS NULL OR origin_request_id=$2)
                  AND ($3::text IS NULL OR app_id=$3)
                  AND ($1::text IS NOT NULL OR occurred_at>=now()-($4::int*interval '1 day'))
                ORDER BY occurred_at DESC,request_id DESC LIMIT $5""",origin_key,request_id,app_id,days,limit+1)
        def safe(row):
            return {k: (v.isoformat() if isinstance(v,datetime) else str(v) if isinstance(v,(UUID,Decimal)) else v) for k,v in dict(row).items()}
        events=[safe(row) for row in rows[:limit]]
        costs=[Decimal(row["provider_cost_usd"]) for row in events if row["provider_cost_usd"] is not None]
        return {"observations":events,"truncated":len(rows)>limit,"recorded_calls":len(events),
                "missing_cost":sum(row["provider_cost_usd"] is None for row in events),
                "missing_token_usage":sum(row["total_tokens"] is None for row in events),
                "provider_cost_usd":str(sum(costs,Decimal(0))) if costs else None,
                "source":"gateway_usage_ledger","historical_unlinked_calls_excluded":origin_key is not None or request_id is not None}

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
