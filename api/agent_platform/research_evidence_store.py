"""Owner/request-scoped source observations, committed before specialist return."""
import asyncio
import hashlib
import json

from .web_research import retained_source_record


def bind_source_store(db_factory, *, owner, conversation_id, run_id):
    async def persist(record):
        item=retained_source_record(record)
        if item is None:
            return False
        key=hashlib.sha256(item["url"].encode()).hexdigest()
        try:
            async with asyncio.timeout(8):
                async with db_factory() as db:
                    saved=await db.fetchval("""INSERT INTO dz_agent_research_evidence
                        (owner_id,conversation_id,run_id,url_sha256,record)
                        SELECT $1,$2,$3,$4,$5::jsonb
                        WHERE EXISTS (SELECT 1 FROM dz_first_party_chat_requests r
                            WHERE r.owner_id=$1 AND r.conversation_id=$2 AND r.request_id=$3
                            AND r.status='accepted' AND NOT r.cancel_requested)
                        ON CONFLICT (owner_id,conversation_id,run_id,url_sha256)
                        DO UPDATE SET record=EXCLUDED.record,updated_at=now()
                        RETURNING url_sha256""",owner,conversation_id,run_id,key,json.dumps(item))
            return saved==key
        except Exception:
            # Never expose database details or claim durable evidence on failure.
            return False
    return persist


async def load_source_records(db, *, owner, conversation_id, run_id):
    try:
        async with asyncio.timeout(5):
            rows=await db.fetch("""SELECT url_sha256,record FROM dz_agent_research_evidence
                WHERE owner_id=$1 AND conversation_id=$2 AND run_id=$3
                ORDER BY updated_at DESC LIMIT 16""",owner,conversation_id,run_id)
    except Exception:
        return {}
    result={}
    for row in rows:
        try:
            raw=row["record"]
            item=retained_source_record(json.loads(raw) if isinstance(raw,str) else raw)
            if item and hashlib.sha256(item["url"].encode()).hexdigest()==row["url_sha256"].strip():
                result[item["url"]]=item
        except (TypeError,ValueError,KeyError):
            continue
    return result
