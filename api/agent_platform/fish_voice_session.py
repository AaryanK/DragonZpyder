"""Development-only server-side Fish ASR session, reusing canonical voice authority."""
import asyncio
import hashlib
import json
import time
from uuid import uuid5

import anyio
from fastapi import HTTPException, Request
from starlette.websockets import WebSocketDisconnect

from . import openrouter_voice as voice
from .fish_realtime_protocol import ASR_MODEL, asr_audio
from .fish_realtime_transport import asr_key, asr_socket, decode, send, MAX_SECONDS
from usage_ledger import ledger


async def _reserve(owner,session_id):
    # Durable single attempt marker; a reconnect cannot open another metered
    # provider session with the same grant. The existing daily quota still applies.
    event=uuid5(session_id,"fish-asr-stream-v1")
    async with voice._conversation_db() as db:
        saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_turns
            (owner_id,session_id,event_id,request_id,audio_sha256)
            VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
            owner,session_id,event,uuid5(session_id,str(event)),hashlib.sha256(b"fish-asr-stream-v1").hexdigest())
    if saved is None:raise HTTPException(409,"Recognition connection already attempted")
    return event


async def final_turn(owner,session_id,event,transcript,request):
    """Only called with a committed, non-degraded provider user turn."""
    rid=uuid5(session_id,str(event))
    async with voice._conversation_db() as db:
        key="dz-openrouter-voice:"+owner+":"+str(session_id)
        if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",key):
            raise HTTPException(409,"Voice turn already processing")
        try:
            row=await voice.authority(owner,session_id)
            count=await db.fetchval("SELECT count(*) FROM dz_openrouter_voice_turns WHERE owner_id=$1 AND session_id=$2",owner,session_id)
            if count>=voice.MAX_TURNS:raise HTTPException(429,"Voice allowance reached")
            saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_turns
                (owner_id,session_id,event_id,request_id,audio_sha256)
                VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
                owner,session_id,event,rid,hashlib.sha256(("fish-final:"+transcript).encode()).hexdigest())
            if saved is None:raise HTTPException(409,"Voice turn already attempted")
            choices=row["mcp_connection_ids"]
            if isinstance(choices,str):choices=json.loads(choices)
            async def reauthorize():await voice.authority(owner,session_id)
            result=await voice._chat_owned(voice.ChatInput(message=transcript,interaction_modality="voice",
                request_id=rid,conversation_id=row["conversation_id"],mcp_connection_ids=choices),
                request,owner,authority=reauthorize)
            from uuid import UUID
            await db.execute("""UPDATE dz_native_voice_sessions SET conversation_id=$3
                WHERE owner_id=$1 AND session_id=$2 AND state='active'""",owner,session_id,UUID(result["conversation_id"]))
            return {**result,"event_id":str(event),"transcript":transcript,
                    "speech_segments":len(voice.segments(result["message"]))}
        finally:
            await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))",key)


async def run(ws,session_id):
    key=asr_key()
    if not key or not ledger.available or not voice.enabled():
        await ws.close(code=4403);return
    # WebSocket HTTP handshake has no arbitrary CSRF header. Authenticate
    # a bounded first application message using the canonical browser verifier.
    await ws.accept()
    reserved=None;started=None;received=0;reason="connection_interrupted"
    tasks=[];turns=asyncio.Queue(maxsize=1)
    lock=asyncio.Lock()
    async def publish(event):
        async with lock:
            await asyncio.wait_for(ws.send_json(event),3)
    try:
        auth=await asyncio.wait_for(ws.receive_text(),5)
        if len(auth)>512:raise ValueError("Invalid authentication frame")
        data=json.loads(auth)
        if set(data)!={"csrf"} or not isinstance(data["csrf"],str) or not 1<=len(data["csrf"])<=256:
            raise ValueError("Invalid authentication frame")
        headers=[(k,v) for k,v in ws.scope["headers"] if k.lower() not in (b"x-dz-csrf",b"authorization")]
        headers.append((b"x-dz-csrf",data["csrf"].encode("ascii")))
        req=Request({**ws.scope,"type":"http","method":"POST","headers":headers})
        owner=await voice._owner(req,changing=True)
        await voice.authority(owner,session_id)
        if not await voice.speech_budget_ready(ws.app.state.http):raise ValueError("Admission unavailable")
        reserved=await _reserve(owner,session_id)
        # Require durable admission before opening any billable connection.
        from .inference_telemetry import origin_headers,read_correlation
        corr=read_correlation({k.lower():v for k,v in origin_headers(owner,reserved,role="media").items()},trusted=True,operation="transcription")
        if not await ledger.record(request_id=str(reserved),app_id="agent-voice",trace_id=reserved.hex,
            requested_model="fish-audio/"+ASR_MODEL,served_model=None,generation_id=None,status="reserved",
            duration_ms=0,response=None,request_payload={"model":ASR_MODEL,"max_seconds":MAX_SECONDS},**corr):
            raise ValueError("Accounting unavailable")
        started=time.monotonic()
        async with asyncio.timeout(MAX_SECONDS):
            async with asr_socket(key) as (provider,state):
                await publish({"kind":"ready","max_seconds":MAX_SECONDS})
                async def capture():
                    nonlocal received
                    last_check=0.0
                    while True:
                        packet=await ws.receive()
                        if packet["type"]=="websocket.disconnect":return
                        if time.monotonic()>=last_check:
                            await voice.authority(owner,session_id);last_check=time.monotonic()+1
                        raw=packet.get("bytes")
                        if raw is not None:
                            # Limit total audio as well as wall time; reject burst uploads
                            # that could cost more than the admitted connection duration.
                            received+=len(raw)
                            if received>MAX_SECONDS*32000 or received>(time.monotonic()-started+1)*32000:
                                raise ValueError("Audio allowance exceeded")
                            await send(provider,asr_audio(raw))
                        else:
                            text=packet.get("text","")
                            if len(text)>128:raise ValueError("Invalid voice control")
                            control=json.loads(text)
                            if set(control)!={"speaking"} or type(control["speaking"]) is not bool:
                                raise ValueError("Invalid voice control")
                            await send(provider,{"type":"agent_speaking","speaking":control["speaking"]})
                async def recognize():
                    async for raw in provider:
                        event=state.accept(decode(raw))
                        if event is None:continue
                        if event["kind"]=="closed":return
                        if event["kind"]=="final":
                            eid=uuid5(session_id,"fish-turn:"+str(event["turn"]))
                            if turns.full():
                                await publish({"kind":"error","code":"follow_up_queue_full"})
                                return
                            turns.put_nowait((eid,event["text"]))
                        else:
                            await publish(event)
                async def execute():
                    while True:
                        eid,transcript=await turns.get()
                        await publish({"kind":"accepted","event_id":str(eid),"transcript":transcript})
                        # Canonical ledger owns the accepted turn. A socket loss
                        # does not retry the task or imply rollback.
                        result=await final_turn(owner,session_id,eid,transcript,req)
                        await publish({"kind":"answer","data":result})
                tasks=[asyncio.create_task(fn()) for fn in (capture,recognize,execute)]
                done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done:task.result()
                reason="connection_closed"
    except (Exception,WebSocketDisconnect):
        try:await publish({"kind":"error","code":"voice_stream_closed_check_chat"})
        except Exception:pass
    finally:
        for task in tasks:task.cancel()
        with anyio.CancelScope(shield=True):
            with anyio.move_on_after(3):
                await asyncio.gather(*tasks,return_exceptions=True)
            if started is not None:
                try:
                    with anyio.move_on_after(5):
                        await ledger.record(request_id=str(uuid5(reserved,"usage")),app_id="agent-voice",
                            trace_id=reserved.hex,requested_model="fish-audio/"+ASR_MODEL,served_model="fish-audio/"+ASR_MODEL,
                            generation_id=None,status="ok" if reason=="connection_closed" else "error",
                            duration_ms=int((time.monotonic()-started)*1000),
                            response={"provider":"fish-audio","audio_bytes":received},request_payload={"model":ASR_MODEL},
                            failure_code=None if reason=="connection_closed" else reason,**corr)
                except Exception:pass
            try:await ws.close(code=1000)
            except Exception:pass
