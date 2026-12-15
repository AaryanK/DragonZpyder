"""Privacy-minimal admin analytics; independently unavailable sources remain unknown."""
import asyncio
from collections import defaultdict
from datetime import datetime, timezone

TOKEN_TOTALS = """
SELECT min(occurred_at) AS retained_since, max(occurred_at) AS latest_record,
count(*) AS model_calls, count(*) FILTER (WHERE status<>'ok') AS non_ok_calls,
sum(total_tokens)::bigint AS total_tokens, sum(input_tokens)::bigint AS input_tokens,
sum(output_tokens)::bigint AS output_tokens, count(*) FILTER (WHERE total_tokens IS NULL) AS missing_token_calls,
sum(total_tokens) FILTER (WHERE occurred_at>=date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')::bigint AS today_tokens,
count(*) FILTER (WHERE occurred_at>=date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' AND total_tokens IS NULL) AS today_missing_token_calls,
sum(provider_cost_usd)::text AS recorded_cost_usd
FROM model_usage_events
"""
TOKEN_DAILY = """
SELECT (occurred_at AT TIME ZONE 'UTC')::date::text AS day,
count(*) AS model_calls,count(*) FILTER (WHERE status<>'ok') AS non_ok_calls,
sum(total_tokens)::bigint AS total_tokens,sum(input_tokens)::bigint AS input_tokens,sum(output_tokens)::bigint AS output_tokens,
count(*) FILTER (WHERE total_tokens IS NULL) AS missing_token_calls,
sum(provider_cost_usd)::text AS recorded_cost_usd
FROM model_usage_events WHERE occurred_at>=((now() AT TIME ZONE 'UTC')::date-89)::timestamp AT TIME ZONE 'UTC'
GROUP BY 1 ORDER BY 1 LIMIT 90
"""
ORIGINS = """
SELECT owner_id,request_id FROM dz_first_party_chat_requests
WHERE created_at>=((now() AT TIME ZONE 'UTC')::date-29)::timestamp AT TIME ZONE 'UTC'
ORDER BY created_at DESC,owner_id,request_id LIMIT 10001
"""
ATTRIBUTED = """
SELECT origin_key,(occurred_at AT TIME ZONE 'UTC')::date::text AS day,
sum(total_tokens) AS tokens,count(*) AS calls,count(*) FILTER (WHERE total_tokens IS NULL) AS missing
FROM model_usage_events WHERE origin_key=ANY($1::text[])
AND occurred_at>=((now() AT TIME ZONE 'UTC')::date-29)::timestamp AT TIME ZONE 'UTC'
GROUP BY 1,2
"""
MODEL_ERRORS = """
SELECT occurred_at,origin_request_id AS request_id,app_id,requested_model AS model,
status,failure_code,duration_ms
FROM model_usage_events WHERE status<>'ok' AND occurred_at>=now()-interval '30 days'
ORDER BY occurred_at DESC LIMIT 101
"""
MCP_CONNECTIONS = """
SELECT provider_id,status,count(*) AS connections,count(DISTINCT owner_id) AS connected_owners,
count(*) FILTER (WHERE access_expires_at<=now()) AS access_token_expired
FROM dz_mcp_connections GROUP BY provider_id,status ORDER BY provider_id,status LIMIT 501
"""

async def attributed_tokens(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    from admin_evidence import _safe
    try:
        async with asyncio.timeout(10):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    origins=await db.fetch(ORIGINS)
            owners={origin_key(row["owner_id"],row["request_id"]):row["owner_id"] for row in origins[:10000]}
            rows=[]
            if owners:
                async with usage_db() as db:
                    async with db.transaction(readonly=True):
                        rows=await db.fetch(ATTRIBUTED,list(owners))
            daily=defaultdict(lambda:{"owners":set(),"tokens":0,"known":0,"missing":0})
            for row in rows:
                group=daily[row["day"]]
                group["missing"]+=row["missing"]
                if row["tokens"] is not None:
                    group["owners"].add(owners[row["origin_key"]])
                    group["tokens"]+=int(row["tokens"])
                    group["known"]+=row["calls"]-row["missing"]
            result=[]
            for day,g in sorted(daily.items()):
                count=len(g["owners"])
                result.append({"day":day,"attributed_tokens":g["tokens"] if count else None,
                    "owners_with_known_tokens":count,"known_token_calls":g["known"],"missing_token_calls":g["missing"],
                    "average_known_tokens_per_attributed_owner":round(g["tokens"]/count,2) if count else None})
            report=_safe(result,30)
            report.update({"sampled_requests":len(owners),"sample_limit_reached":len(origins)>10000,
                "scope":"Known metered calls linked to up to 10,000 recent first-party chat origins. Not all users or workflows."})
            return report
    except Exception:
        return {"state":"unavailable","rows":[],"truncated":False}

async def mcp_inventory():
    from admin_evidence import _safe
    from agent_platform.mcp_connections import reviewed_providers
    try:
        providers=reviewed_providers()
        rows=[]
        for p in sorted(providers.values(),key=lambda p:p.provider_id):
            rows.append({"provider":p.provider_id,"description":p.description,"registration":p.registration,
                "transport_mode":p.sdk_mode,"reviewed_read_tools":", ".join(sorted(p.readonly_tools)),
                "reviewed_scheduled_tools":", ".join(sorted(p.scheduled_tools)),
                "reviewed_routine_actions":", ".join(sorted(p.routine_action_tools)),
                "reviewed_approval_actions":", ".join(sorted(name for name,_ in p.approval_tools)),
                "requested_scopes":", ".join(p.requested_scopes)})
        return _safe(rows,100)
    except Exception:
        return {"state":"unavailable","rows":[],"truncated":False}

async def mcp_accounts(request):
    from admin_evidence import _safe
    manager=getattr(request.app.state,"mcp_connections",None)
    if manager is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(5):
            async with manager.pool.acquire() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(MCP_CONNECTIONS)
        return _safe(rows,500)
    except Exception:
        return {"state":"unavailable","rows":[],"truncated":False}


# Correlate existing runtime boundary observations to the configured provider
# inventory without performing provider discovery or borrowing user authority.
# Full pseudonymous keys and owner/account identifiers stay inside this function.
MCP_PROVIDER_KEYS = """
SELECT owner_id,public_alias,provider_id FROM dz_mcp_connections
ORDER BY updated_at DESC,owner_id,public_alias LIMIT 10001
"""

async def mcp_observed_providers(request, history, registry):
    import hashlib
    import re
    from admin_evidence import _safe
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    manager=getattr(getattr(getattr(request,"app",None),"state",None),"mcp_connections",None)
    if manager is None or history.get("state")!="available" or registry.get("state")!="available":
        return unavailable
    try:
        async with asyncio.timeout(5):
            async with manager.pool.acquire() as db:
                async with db.transaction(readonly=True):
                    keys=await db.fetch(MCP_PROVIDER_KEYS)
        providers={r["provider"] for r in registry["rows"]}
        mapping={}
        ambiguous=set()
        for row in keys[:10000]:
            owner,alias,provider=row["owner_id"],row["public_alias"],row["provider_id"]
            if not isinstance(owner,str) or not isinstance(alias,str) or not re.fullmatch(r"c[a-f0-9]{30}",alias):
                continue
            if provider not in providers:
                continue
            key=hashlib.sha256(("dz-mcp-ops-v1\0"+owner+"\0"+alias).encode()).hexdigest()
            if key in mapping:
                ambiguous.add(key)
            mapping[key]=provider
        aggregated={}
        unmatched=0
        for row in history.get("rows",[]):
            key=row.get("connection_reference")
            provider=mapping.get(key) if key not in ambiguous else None
            stage=row.get("stage")
            if provider is None or stage not in ("mcp_describe","mcp_invoke"):
                unmatched+=1
                continue
            group=aggregated.setdefault((provider,stage),{"provider":provider,"stage":stage,
                "observed_operations":0,"returned":0,"failed":0,"denied":0,"other_outcomes":0,"matched_connection_groups":0})
            for field in ("observed_operations","returned","failed","denied","other_outcomes"):
                n=row.get(field)
                if type(n) is not int or n<0:
                    raise ValueError("Invalid operation counter")
                group[field]+=n
            group["matched_connection_groups"]+=1
        result=_safe(sorted(aggregated.values(),key=lambda r:(r["provider"],r["stage"])),100)
        result.update({"sampled_connection_rows":min(len(keys),10000),
                       "connection_sample_capped":len(keys)>10000,
                       "unmatched_history_groups":unmatched,
                       "history_truncated":bool(history.get("truncated")),
                       "scope":"Matched observed describe/invoke boundaries; describe may use cache. Not a live list of tools or a census."})
        result["truncated"]=bool(result["truncated"] or history.get("truncated") or len(keys)>10000 or unmatched)
        return result
    except Exception:
        return unavailable
