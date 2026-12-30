"""Teardown-only compatibility for historical LiveKit voice rooms.

No new room grants or transcript dispatch. Keep bounded provider cleanup
until existing reservations have been reconciled.
"""
from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
import os
import re
from urllib.parse import urlsplit
from uuid import UUID
from fastapi import APIRouter,HTTPException,Request
from .personal_dependencies import _owner, _conversation_db

router=APIRouter(tags=["retired-modular-voice"])


def config():
    """Only credentials needed to close an existing provider room."""
    url=os.getenv("LIVEKIT_URL","")
    parsed=urlsplit(url)
    if (parsed.scheme!="wss" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ("","/")):
        raise ValueError("Explicit secure LiveKit URL required")
    key=os.getenv("LIVEKIT_API_KEY","")
    secret=os.getenv("LIVEKIT_API_SECRET","")
    if not key or len(secret)<24:
        raise ValueError("Dedicated voice cleanup credentials required")
    return url,key,secret


@asynccontextmanager
async def livekit_api():
    from livekit import api
    from aiohttp import ClientTimeout
    url,key,secret,*_=config()
    async with api.LiveKitAPI(url=url,api_key=key,api_secret=secret,timeout=ClientTimeout(total=10)) as client:
        yield client


async def delete_room(room):
    from livekit import api
    if not re.fullmatch(r"dz-voice-[a-f0-9]{32}",room):
        return False
    try:
        async with livekit_api() as client:
            await client.room.delete_room(api.DeleteRoomRequest(room=room))
        return True
    except Exception:
        # An explicit confirmed absence is safe; other transport errors retain
        # the reservation for the expiry reconciliation loop.
        try:
            async with livekit_api() as client:
                rooms=await client.room.list_rooms(api.ListRoomsRequest(names=[room]))
            return not rooms.rooms
        except Exception:
            return False


@router.post("/v2/personal/voice/modular/{session_id}/end")
async def end(session_id:UUID,request:Request):
    owner=await _owner(request,changing=True)
    async with _conversation_db() as db:
        row=await db.fetchrow("""SELECT state,room_name FROM dz_native_voice_sessions
            WHERE owner_id=$1 AND session_id=$2 AND transport='modular'""",owner,session_id)
        if row is None:raise HTTPException(404,"Voice session not found")
        if row["state"]=="closed":return {"session_id":str(session_id),"state":"closed"}
        # Revoke execution authority before trying to disconnect audio.
        await db.execute("""UPDATE dz_native_voice_sessions SET state='unknown',updated_at=now()
            WHERE owner_id=$1 AND session_id=$2""",owner,session_id)
    if not await delete_room(row["room_name"]):raise HTTPException(503,"Voice hangup unconfirmed")
    async with _conversation_db() as db:
        await db.execute("""UPDATE dz_native_voice_sessions SET state='closed',updated_at=now()
            WHERE owner_id=$1 AND session_id=$2""",owner,session_id)
    return {"session_id":str(session_id),"state":"closed"}


async def cleanup_expired_modular():
    while True:
        try:
            if os.getenv("LIVEKIT_API_KEY"):
                async with _conversation_db() as db:
                    rows=await db.fetch("""SELECT owner_id,session_id,room_name FROM dz_native_voice_sessions
                        WHERE transport='modular' AND state IN ('starting','active','unknown') AND expires_at<=now()
                        ORDER BY expires_at LIMIT 5""")
                    for row in rows:
                        if await delete_room(row["room_name"]):
                            await db.execute("""UPDATE dz_native_voice_sessions SET state='closed',updated_at=now()
                                WHERE owner_id=$1 AND session_id=$2 AND expires_at<=now()""",row["owner_id"],row["session_id"])
        except asyncio.CancelledError:raise
        except Exception:pass
        await asyncio.sleep(15)
