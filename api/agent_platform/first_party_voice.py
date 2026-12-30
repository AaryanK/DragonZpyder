"""Teardown-only compatibility for historical realtime voice calls.

New native sessions are admitted exclusively by openrouter_voice.
"""
from __future__ import annotations
import asyncio
import os
import re
from uuid import UUID
import httpx
from fastapi import APIRouter, HTTPException, Request
from .personal_dependencies import _owner, _conversation_db

router = APIRouter(prefix="/v2/personal/voice", tags=["retired-realtime-voice"])
_CALLS = "https://api.openai.com/v1/realtime/calls"


async def _hangup(client, key, call_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,180}",call_id or ""):
        return False
    try:
        result=await client.post(_CALLS+"/"+call_id+"/hangup",
                                 headers={"Authorization":"Bearer "+key},timeout=15)
        return result.status_code in (200,204,404)
    except httpx.HTTPError:
        return False


@router.post("/{session_id}/end")
async def end(session_id: UUID, request: Request):
    owner=await _owner(request,changing=True)
    key=os.getenv("DRAGONZPYDER_NATIVE_VOICE_API_KEY", "")
    if not key:
        raise HTTPException(503, "Voice hangup unavailable")
    async with _conversation_db() as db:
        async with db.transaction():
            row=await db.fetchrow("SELECT state,provider_call_id FROM dz_native_voice_sessions WHERE owner_id=$1 AND session_id=$2 AND transport='realtime' FOR UPDATE",owner,session_id)
            if row is None:
                raise HTTPException(404,"Voice session not found")
            if row["state"]=="closed":
                return {"session_id":str(session_id),"state":"closed"}
            if not row["provider_call_id"] or not await _hangup(request.app.state.http,key,row["provider_call_id"]):
                raise HTTPException(503,"Provider hangup not confirmed")
            await db.execute("UPDATE dz_native_voice_sessions SET state='closed',updated_at=now() WHERE owner_id=$1 AND session_id=$2",owner,session_id)
    return {"session_id":str(session_id),"state":"closed"}


async def cleanup_expired_voice(client):
    """Reconcile expired calls from PostgreSQL on every API replica/start."""
    while True:
        try:
            if os.getenv("DRAGONZPYDER_NATIVE_VOICE_API_KEY"):
                async with _conversation_db() as db:
                    async with db.transaction():
                        rows=await db.fetch("""SELECT owner_id,session_id,provider_call_id FROM dz_native_voice_sessions
                           WHERE transport='realtime' AND state IN ('active','unknown') AND provider_call_id IS NOT NULL AND expires_at<=now()
                           ORDER BY expires_at LIMIT 5 FOR UPDATE SKIP LOCKED""")
                        for row in rows:
                            if await _hangup(client,os.environ["DRAGONZPYDER_NATIVE_VOICE_API_KEY"],row["provider_call_id"]):
                                await db.execute("UPDATE dz_native_voice_sessions SET state='closed',updated_at=now() WHERE owner_id=$1 AND session_id=$2",row["owner_id"],row["session_id"])
        except asyncio.CancelledError:
            raise
        except Exception:
            # Fail closed: unresolved reservations continue blocking new calls.
            pass
        await asyncio.sleep(15)
