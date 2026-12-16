"""Owner/request-scoped source observations, committed before specialist return."""
import asyncio
import hashlib
import json

from .web_research import retained_source_record,merge_source_records


def bind_source_store(db_factory, *, owner, conversation_id, run_id):
    async def persist(record):
        item=retained_source_record(record)
        if item is None:
            return False
        key=hashlib.sha256(item["url"].encode()).hexdigest()
        try:
            async with asyncio.timeout(8):
                async with db_factory() as db:
                    async with db.transaction():
                        admitted=await db.fetchval("""SELECT request_id FROM dz_first_party_chat_requests
                            WHERE owner_id=$1 AND conversation_id=$2 AND request_id=$3
                            AND status='accepted' AND NOT cancel_requested FOR UPDATE""",owner,conversation_id,run_id)
                        if admitted!=run_id:return False
                        previous=await db.fetchval("""SELECT record FROM dz_agent_research_evidence
                            WHERE owner_id=$1 AND conversation_id=$2 AND run_id=$3 AND url_sha256=$4 FOR UPDATE""",
                            owner,conversation_id,run_id,key)
                        if previous is not None:
                            old=retained_source_record(json.loads(previous) if isinstance(previous,str) else previous)
                            # One run grants an immutable URL version. Never overwrite
                            # a committed digest with a different byte observation.
                            if old is None or old["source_sha256"]!=item["source_sha256"]:return False
                            item=merge_source_records(item,old)
                        encoded=json.dumps(item,ensure_ascii=False,separators=(",",":"))
                        if len(encoded.encode())>62000:return False
                        saved=await db.fetchval("""INSERT INTO dz_agent_research_evidence
                            (owner_id,conversation_id,run_id,url_sha256,record)
                            VALUES ($1,$2,$3,$4,$5::jsonb)
                            ON CONFLICT(owner_id,conversation_id,run_id,url_sha256)
                            DO UPDATE SET record=EXCLUDED.record,updated_at=now()
                            RETURNING url_sha256""",owner,conversation_id,run_id,key,encoded)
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
                item["durable_evidence_saved"]=True
                result[item["url"]]=item
        except (TypeError,ValueError,KeyError):
            continue
    return result


def bind_answer_review_store(db_factory,*,owner,conversation_id,run_id,objective):
    objective_digest=hashlib.sha256(objective.encode()).hexdigest()
    async def persist(receipt):
        try:
            encoded=json.dumps(receipt,ensure_ascii=False,separators=(",",":"))
            if len(encoded.encode())>50000:return False
            async with asyncio.timeout(5):
                async with db_factory() as db:
                    saved=await db.fetchval("""INSERT INTO dz_agent_research_answer_reviews
                        (owner_id,conversation_id,run_id,objective_sha256,review)
                        SELECT $1,$2,$3,$4,$5::jsonb WHERE EXISTS(
                            SELECT 1 FROM dz_first_party_chat_requests r
                            WHERE r.owner_id=$1 AND r.conversation_id=$2 AND r.request_id=$3
                            AND r.status='accepted' AND NOT r.cancel_requested)
                        ON CONFLICT(owner_id,run_id,objective_sha256)
                        DO UPDATE SET review=EXCLUDED.review,updated_at=now()
                        RETURNING run_id""",owner,conversation_id,run_id,objective_digest,encoded)
            return saved==run_id
        except Exception:
            return False
    return persist


async def load_answer_review(db,*,owner,conversation_id,ancestors,objective):
    if not isinstance(objective,str) or not objective:return None
    digest=hashlib.sha256(objective.encode()).hexdigest()
    try:
        async with asyncio.timeout(5):
            value=await db.fetchval("""SELECT v.review FROM dz_agent_research_answer_reviews v
                JOIN dz_first_party_chat_requests r ON r.owner_id=v.owner_id AND r.request_id=v.run_id
                WHERE v.owner_id=$1 AND v.conversation_id=$2 AND v.run_id=ANY($3::uuid[])
                AND v.objective_sha256=$4 AND r.conversation_id=$2 AND r.status='completed'
                AND NOT r.cancel_requested ORDER BY array_position($3::uuid[],v.run_id) LIMIT 1""",
                owner,conversation_id,ancestors,digest)
        return json.loads(value) if isinstance(value,str) else value
    except Exception:
        return None
