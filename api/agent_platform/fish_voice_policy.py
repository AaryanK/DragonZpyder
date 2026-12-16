"""Enhanced voice evaluation policy. Fail closed if storage or caps are unavailable."""
import json
import os
import re
from decimal import Decimal, ROUND_UP
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException

def enhanced():
    return (os.getenv("RAILWAY_ENVIRONMENT_NAME") in ("development","test")
            and os.getenv("DRAGONZPYDER_FISH_ENHANCED_EVALUATION")=="1")

def buffered_allowed():
    return enhanced() and os.getenv("DRAGONZPYDER_FISH_BUFFERED_FALLBACK_EVALUATION")=="1"

def select_route(preference,fish_available):
    if not enhanced():
        if preference!="auto":raise HTTPException(403,"Alternate voice transport unavailable")
        return "legacy"
    if preference=="buffered":
        if not buffered_allowed():raise HTTPException(403,"Buffered voice fallback unavailable")
        return "buffered"
    if fish_available:return "fish"
    raise HTTPException(503,{"code":"fish_recognition_unavailable","buffered_fallback":buffered_allowed()})

async def route(db_factory,owner,session_id):
    if not enhanced():return "legacy"
    async with db_factory() as db:
        value=await db.fetchval("""SELECT fish_voice_route FROM dz_native_voice_sessions
            WHERE owner_id=$1 AND session_id=$2 AND state='active' AND expires_at>now()""",owner,session_id)
    if value not in ("fish","buffered","legacy"):raise HTTPException(403,"Voice route unavailable")
    return value

def limits():
    try:
        owner=int(os.getenv("DRAGONZPYDER_FISH_OWNER_DAILY_MICROUSD","100000"))
        global_=int(os.getenv("DRAGONZPYDER_FISH_GLOBAL_DAILY_MICROUSD","500000"))
    except ValueError:
        raise HTTPException(503,"Invalid voice budget configuration") from None
    if not 1000<=owner<=global_<=500000:
        raise HTTPException(503,"Invalid voice budget configuration")
    return owner,global_

def asr_reservation(seconds):
    # Conservative price envelope ($0.36/h plus five seconds close overhead).
    return int((Decimal(seconds+5)*Decimal(100)).to_integral_value(rounding=ROUND_UP))

def speech_reservation(chars):
    # Conservative evaluation ceiling, not a quoted Fish invoice.
    return max(2000,min(60000,chars*50))

async def reserve(db_factory,owner,session_id,event_id,operation,microusd):
    if not enhanced():return
    owner_cap,global_cap=limits()
    if operation not in ("asr","speech") or type(microusd) is not int or not 1<=microusd<=owner_cap:
        raise HTTPException(429,"Voice budget unavailable")
    async with db_factory() as db:
        async with db.transaction():
            # Global lock serializes the daily sum and insert across API replicas.
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended('dz-fish-daily-budget-v1',0))")
            row=await db.fetchrow("""SELECT coalesce(sum(reserved_microusd),0) AS total,
                coalesce(sum(reserved_microusd) FILTER (WHERE owner_id=$1),0) AS personal
                FROM dz_fish_voice_budget WHERE created_at>=date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'""",owner)
            if row["total"]+microusd>global_cap or row["personal"]+microusd>owner_cap:
                raise HTTPException(429,"Voice daily budget reached")
            saved=await db.fetchval("""INSERT INTO dz_fish_voice_budget(owner_id,session_id,event_id,operation,reserved_microusd)
                VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
                owner,session_id,event_id,operation,microusd)
            if saved is None:raise HTTPException(409,"Voice media already reserved")

def _aad(owner,session_id,event_id):
    return ("dz-fish-context-v1:"+owner+":"+str(session_id)+":"+str(event_id)).encode()

def _cipher():
    # Reuse the existing owner-scoped encrypted artifact storage primitive.
    from .artifacts import cipher
    return cipher()

async def ready(db_factory):
    if not enhanced():return False
    try:
        limits();_cipher();vocabulary();pronunciation("")
        async with db_factory() as db:
            await db.execute("SELECT fish_voice_route,fish_context_epoch FROM dz_native_voice_sessions LIMIT 0")
            await db.execute("SELECT owner_id,session_id,event_id,kind,ciphertext,conversation_id FROM dz_fish_voice_context LIMIT 0")
            await db.execute("SELECT owner_id,session_id,event_id,operation,reserved_microusd FROM dz_fish_voice_budget LIMIT 0")
            for table in ("dz_fish_voice_context","dz_fish_voice_budget"):
                if not await db.fetchval("SELECT has_table_privilege(current_user,$1,'INSERT')",table):return False
        return True
    except Exception:return False

async def context_epoch(db_factory,owner,session_id):
    if not enhanced():return 0
    async with db_factory() as db:
        return await db.fetchval("""SELECT fish_context_epoch FROM dz_native_voice_sessions
            WHERE owner_id=$1 AND session_id=$2 AND state='active' AND expires_at>now()""",owner,session_id)

async def save_exchange(db_factory,owner,session_id,event_id,kind,question,answer,*,epoch=None):
    if not enhanced():return False
    if kind not in ("canonical","discussion"):raise ValueError("Invalid exchange kind")
    raw=json.dumps([question[:2000],answer[:2000]],ensure_ascii=False).encode()
    nonce=os.urandom(12)
    sealed=nonce+_cipher().encrypt(nonce,raw,_aad(owner,session_id,event_id))
    async with db_factory() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-fish-context:"+owner)
            row=await db.fetchrow("""SELECT conversation_id,fish_context_epoch FROM dz_native_voice_sessions
                WHERE owner_id=$1 AND session_id=$2 AND state='active' AND expires_at>now()""",owner,session_id)
            if row is None or (epoch is not None and row["fish_context_epoch"]!=epoch):return False
            cid=row["conversation_id"]
            if cid:
                await db.execute("""UPDATE dz_fish_voice_context SET conversation_id=$3
                    WHERE owner_id=$1 AND session_id=$2 AND conversation_id IS NULL""",owner,session_id,cid)
            await db.execute("""INSERT INTO dz_fish_voice_context(owner_id,session_id,event_id,kind,ciphertext,conversation_id)
                VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING""",owner,session_id,event_id,kind,sealed,cid)
            await db.execute("""DELETE FROM dz_fish_voice_context WHERE owner_id=$1 AND session_id=$2
                AND event_id IN (SELECT event_id FROM dz_fish_voice_context WHERE owner_id=$1 AND session_id=$2
                    ORDER BY created_at DESC,event_id DESC OFFSET 24)""",owner,session_id)
            return True

async def history_consent(db,owner):
    if not await db.fetchval("SELECT to_regclass('dz_personal_memory_settings') IS NOT NULL"):return False
    return bool(await db.fetchval("""SELECT recall_enabled AND history_enabled
        FROM dz_personal_memory_settings WHERE owner_id=$1""",owner))

async def exchanges(db_factory,owner,session_id):
    if not enhanced():return []
    async with db_factory() as db:
        consent=await history_consent(db,owner)
        rows=await db.fetch("""SELECT x.session_id,x.event_id,x.kind,x.ciphertext FROM dz_fish_voice_context x
            JOIN dz_native_voice_sessions cur ON cur.owner_id=$1 AND cur.session_id=$2
            WHERE x.owner_id=$1 AND x.created_at>=now()-interval '30 days'
                AND cur.state='active' AND cur.expires_at>now()
                AND (x.session_id=$2 OR ($3::boolean AND cur.conversation_id IS NOT NULL
                AND x.conversation_id=cur.conversation_id AND EXISTS(SELECT 1 FROM dz_first_party_conversations c
                    WHERE c.owner_id=$1 AND c.id=cur.conversation_id)))
            ORDER BY x.created_at DESC,x.event_id DESC LIMIT 8""",owner,session_id,consent)
    cipher=_cipher();out=[]
    for row in reversed(rows):
        raw=bytes(row["ciphertext"])
        pair=json.loads(cipher.decrypt(raw[:12],raw[12:],_aad(owner,row["session_id"],row["event_id"])))
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) for x in pair):
            raise ValueError("Invalid stored voice exchange")
        out.append((row["kind"],pair[0],pair[1]))
    return out

async def clear_context(db_factory,owner,session_id):
    if not enhanced():raise HTTPException(503,"Voice context unavailable")
    async with db_factory() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-fish-context:"+owner)
            row=await db.fetchrow("""SELECT conversation_id FROM dz_native_voice_sessions
                WHERE owner_id=$1 AND session_id=$2 AND state='active' AND expires_at>now()""",owner,session_id)
            if row is None:raise HTTPException(403,"Voice session expired")
            cid=row["conversation_id"]
            await db.execute("""UPDATE dz_native_voice_sessions SET fish_context_epoch=fish_context_epoch+1
                WHERE owner_id=$1 AND (session_id=$2 OR ($3::uuid IS NOT NULL AND conversation_id=$3))""",owner,session_id,cid)
            await db.execute("""DELETE FROM dz_fish_voice_context WHERE owner_id=$1
                AND (session_id=$2 OR ($3::uuid IS NOT NULL AND conversation_id=$3))""",owner,session_id,cid)

async def prune_context(db_factory,owner=None):
    if not enhanced():return
    async with db_factory() as db:
        if not await db.fetchval("SELECT to_regclass('dz_fish_voice_context') IS NOT NULL"):return
        settings=await db.fetchval("SELECT to_regclass('dz_personal_memory_settings') IS NOT NULL")
        consent="EXISTS(SELECT 1 FROM dz_personal_memory_settings m WHERE m.owner_id=x.owner_id AND m.recall_enabled AND m.history_enabled)" if settings else "false"
        await db.execute("""DELETE FROM dz_fish_voice_context x USING dz_native_voice_sessions s
            WHERE x.owner_id=s.owner_id AND x.session_id=s.session_id AND ($1::text IS NULL OR x.owner_id=$1)
            AND (x.created_at<now()-interval '30 days' OR ((s.state<>'active' OR s.expires_at<=now())
            AND (x.conversation_id IS NULL OR NOT ("""+consent+"""))))""",owner)

def vocabulary():
    # Operator-approved product terms only; never extract private names from chats.
    raw=os.getenv("DRAGONZPYDER_FISH_VOCABULARY_JSON",'["DragonZpyder","GEN_UI","Fish Audio","MCP"]')
    try:
        values=json.loads(raw)
        if not isinstance(values,list) or len(values)>100 or not all(isinstance(v,str) and 1<=len(v)<=32 and v.strip()==v and not any(ord(c)<32 for c in v) for v in values):
            raise ValueError()
        return values
    except (ValueError,TypeError):
        raise HTTPException(503,"Invalid voice vocabulary") from None

def pronunciation(text):
    # Exact operator-approved aliases apply only to speech, never chat evidence.
    raw=os.getenv("DRAGONZPYDER_FISH_PRONUNCIATION_JSON","{}")
    try:
        mapping=json.loads(raw)
        if not isinstance(mapping,dict) or len(mapping)>50 or not all(isinstance(k,str) and isinstance(v,str) and 1<=len(k)<=32 and 1<=len(v)<=64 and not any(ord(c)<32 for c in k+v) for k,v in mapping.items()):
            raise ValueError()
    except (ValueError,TypeError):raise HTTPException(503,"Invalid pronunciation configuration") from None
    if not mapping:return text
    pattern=r"(?<!\w)(?:"+"|".join(re.escape(k) for k in sorted(mapping,key=len,reverse=True))+r")(?!\w)"
    return re.sub(pattern,lambda m:mapping[m.group()],text)

def pause_update(resumed_count):
    # Fish auto mode remains responsible for user-turn classification.
    return {"type":"configure","turn_detection":{"mode":"auto","eager":True,
        "silence_timeout_ms":min(12000,5000+1000*max(0,min(7,resumed_count)))}}

def transient_close(error):
    from websockets.exceptions import InvalidStatus,ConnectionClosed
    if isinstance(error,InvalidStatus):
        return getattr(error.response,"status_code",None) in (429,502,503,504)
    if isinstance(error,ConnectionClosed):
        code=getattr(getattr(error,"rcvd",None),"code",None)
        return code in (None,1001,1006,1011,1012,1013)
    return isinstance(error,(OSError,TimeoutError))
