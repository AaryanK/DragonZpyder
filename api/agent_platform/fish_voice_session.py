"""Development-only server-side Fish ASR session, reusing canonical voice authority."""
import asyncio
import base64
import os
import hashlib
import json
import time
from contextlib import AsyncExitStack
from decimal import Decimal, ROUND_UP
from uuid import uuid4, uuid5

import anyio
from fastapi import HTTPException, Request
from starlette.websockets import WebSocketDisconnect

from . import openrouter_voice as voice
from . import native_admin
from .fish_realtime_protocol import ASR_MODEL, asr_audio
from .fish_realtime_transport import asr_key, asr_socket, decode, send, asr_limits, stream_tts, tts_config
from .fish_voice_preview import Preview, eligible
from .fish_voice_progress import VoiceProgress, StatusSpeech, status_question
from .fish_voice_discussion import DiscussionSpeech, discussion_request, generate as generate_discussion, enabled as discussion_enabled
from .fish_key_budget import verify_fish_budget
from . import fish_voice_policy as policy
from .fish_voice_discussion import SpokenPhrases, canonical_readonly_request, semantic_candidate, semantic_route
from usage_ledger import ledger
from service_trace_hooks import traced_operation


ASR_MARKER=hashlib.sha256(b"fish-asr-stream-v1").hexdigest()
MAX_MEDIA_CONNECTIONS=12
DISCUSSION_MARKER=hashlib.sha256(b'fish-read-only-discussion-v1').hexdigest()
MAX_DISCUSSIONS=4
ROUTING_MARKER=hashlib.sha256(b'fish-semantic-routing-v1').hexdigest()
MAX_ROUTING_CALLS=6


async def _reserve(owner,session_id,db):
    """One provider connection at a time; fresh identity on each authorized resume.

    The caller holds a session-scoped advisory lock for the complete connection,
    including cleanup. A persistent attempt marker consumes allowance even when
    a provider connection fails. No raw audio or provider credential is stored.
    """
    remaining=await db.fetchval("""SELECT floor(extract(epoch FROM expires_at-now()))::int
        FROM dz_native_voice_sessions WHERE owner_id=$1 AND session_id=$2
        AND source_channel='browser' AND transport='openrouter'
        AND state='active' AND expires_at>now()""",owner,session_id)
    if remaining is None or remaining<10:
        raise HTTPException(403,"Voice session expired")
    count=await db.fetchval("""SELECT count(*) FROM dz_openrouter_voice_turns
        WHERE owner_id=$1 AND session_id=$2 AND audio_sha256=$3""",owner,session_id,ASR_MARKER)
    if count>=MAX_MEDIA_CONNECTIONS:
        raise HTTPException(429,"Voice recognition connection allowance reached")
    event=uuid5(session_id,"fish-asr-stream-v2:"+str(count))
    saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_turns
        (owner_id,session_id,event_id,request_id,audio_sha256)
        VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
        owner,session_id,event,uuid5(session_id,str(event)),ASR_MARKER)
    if saved is None:raise HTTPException(409,"Recognition connection already attempted")
    return event,remaining


async def reserve_discussion(owner,session_id,event_id,*,routing=False):
    """Share the canonical daily inference allowance; reserve before dispatch."""
    if not discussion_enabled():raise HTTPException(503,"Discussion unavailable")
    await voice.authority(owner,session_id)
    marker=ROUTING_MARKER if routing else DISCUSSION_MARKER
    maximum=MAX_ROUTING_CALLS if routing else MAX_DISCUSSIONS
    rid=uuid5(session_id,str(event_id))
    async with voice._conversation_db() as db:
        async with db.transaction():
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))",
                "dz-fish-discussion:"+owner+":"+str(session_id))
            count=await db.fetchval("""SELECT count(*) FROM dz_openrouter_voice_turns
                WHERE owner_id=$1 AND session_id=$2 AND audio_sha256=$3""",owner,session_id,marker)
            if count>=maximum:raise HTTPException(429,"Discussion inference allowance reached")
            saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_turns
                (owner_id,session_id,event_id,request_id,audio_sha256)
                VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
                owner,session_id,event_id,rid,marker)
            if saved is None:raise HTTPException(409,"Discussion already attempted")
            daily_limit=max(1,min(250,int(os.getenv("DRAGONZPYDER_FIRST_PARTY_DAILY_CALLS","25"))))
            admitted=await db.fetchval("""INSERT INTO dz_first_party_daily_quota
                (owner_id,quota_day,reserved_calls)
                VALUES($1,(now() AT TIME ZONE 'UTC')::date,1)
                ON CONFLICT (owner_id,quota_day) DO UPDATE
                SET reserved_calls=dz_first_party_daily_quota.reserved_calls+1
                WHERE dz_first_party_daily_quota.reserved_calls<$2
                RETURNING reserved_calls""",owner,daily_limit)
            if admitted is None:raise HTTPException(429,"Daily Agent request allowance reached")
    return rid


@traced_operation("voice.canonical_chat")
async def final_turn(owner,session_id,event,transcript,request,progress=None,readonly=False):
    """Only called with a committed, non-degraded provider user turn."""
    rid=uuid5(session_id,str(event))
    async with voice._conversation_db() as db:
        key="dz-openrouter-voice:"+owner+":"+str(session_id)
        if not await db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",key):
            raise HTTPException(409,"Voice turn already processing")
        try:
            row=await voice.authority(owner,session_id)
            count=await db.fetchval("SELECT count(*) FROM dz_openrouter_voice_turns WHERE owner_id=$1 AND session_id=$2 AND audio_sha256 NOT IN ($3,$4)",owner,session_id,ASR_MARKER,ROUTING_MARKER)
            if count>=voice.MAX_TURNS:raise HTTPException(429,"Voice allowance reached")
            saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_turns
                (owner_id,session_id,event_id,request_id,audio_sha256)
                VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING event_id""",
                owner,session_id,event,rid,hashlib.sha256(("fish-final:"+transcript).encode()).hexdigest())
            if saved is None:raise HTTPException(409,"Voice turn already attempted")
            choices=row["mcp_connection_ids"]
            if isinstance(choices,str):choices=json.loads(choices)
            async def reauthorize():await voice.authority(owner,session_id)
            readonly=bool(readonly and policy.enhanced() and not choices and not native_admin.admin_intent(transcript) and canonical_readonly_request(transcript))
            if progress and progress.preview and (not progress.preview.permits(transcript,choices) or (progress.preview.general and not readonly)):
                progress.preview.cancel()
            context=()
            if policy.enhanced():
                try:context=tuple((q[:1000],a[:1200]) for kind,q,a in await policy.exchanges(voice._conversation_db,owner,session_id) if kind=="discussion")[-4:]
                except Exception:context=()
            result=await voice._chat_owned(voice.ChatInput(message=transcript,interaction_modality="voice",
                request_id=rid,conversation_id=row["conversation_id"],mcp_connection_ids=choices),
                request,owner,emit=progress.emit if progress is not None else None,authority=reauthorize,**({"voice_context":context} if context else {}),**({"voice_readonly":True} if readonly else {}))
            from uuid import UUID
            await db.execute("""UPDATE dz_native_voice_sessions SET conversation_id=$3
                WHERE owner_id=$1 AND session_id=$2 AND state='active'""",owner,session_id,UUID(result["conversation_id"]))
            return {**result,"event_id":str(event),"transcript":transcript,
                    "speech_segments":len(voice.segments(result["message"]))}
        finally:
            await db.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))",key)


async def run(ws,session_id):
    key=asr_key()
    limits=asr_limits()
    if not key or limits is None or not ledger.available or not voice.enabled():
        await ws.close(code=4403);return
    # WebSocket HTTP handshake has no arbitrary CSRF header. Authenticate
    # a bounded first application message using the canonical browser verifier.
    max_seconds,idle_seconds=limits
    await ws.accept()
    reserved=None;started=None;received=0;reason="connection_interrupted"
    tasks=[];turns=asyncio.Queue(maxsize=1);active_preview=None
    muted=False;discard_through=-1;open_turn=-1
    working=False;speaking=False;last_activity=time.monotonic();speech_open=False
    progress=None;status_speech=None;status_task=None;status_count=0;last_status=0.0
    audio_lag_ms=0
    discussion_task=None;discussion_speech=None;discussion_history=[]
    active_eid=None;status_eid=None;discussion_eid=None
    committed_speech=None;committed_task=None;committed_eid=None
    enhanced=policy.enhanced();shared_history=[];resumed_count=0;last_pause_update=-1
    context_epoch=None
    lock=asyncio.Lock();speech_lock=asyncio.Lock()
    resources=AsyncExitStack()
    audio_receipts={} # Bounded one-time client scheduling observations, not audible playback.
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
        if enhanced:
            if await policy.route(voice._conversation_db,owner,session_id)!="fish":raise ValueError("Fish recognition grant required")
            if not await policy.ready(voice._conversation_db):raise ValueError("Enhanced voice storage unavailable")
            await policy.prune_context(voice._conversation_db,owner)
            shared_history=await policy.exchanges(voice._conversation_db,owner,session_id)
            discussion_history=[(q,a) for kind,q,a in shared_history if kind=="discussion"][-4:]
            context_epoch=await policy.context_epoch(voice._conversation_db,owner,session_id)
        if not await voice.speech_budget_ready(ws.app.state.http):raise ValueError("Admission unavailable")
        # Allow for the default model's higher per-hour rate and close overhead.
        reserve=(Decimal(max_seconds+5)*Decimal("0.36")/Decimal(3600)).quantize(Decimal("0.01"),rounding=ROUND_UP)
        if not await verify_fish_budget(ws.app.state.http,key,"stt:write",reserve):
            raise ValueError("Recognition key or budget unavailable")
        # This separate media lock prevents parallel billable recognition
        # sockets across workers without blocking the canonical turn lock.
        media_db=await resources.enter_async_context(voice._conversation_db())
        media_lock="dz-fish-recognition:"+owner+":"+str(session_id)
        if not await media_db.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))",media_lock):
            raise HTTPException(409,"Recognition already connected")
        reserved,remaining=await _reserve(owner,session_id,media_db)
        max_seconds=min(max_seconds,remaining)
        await policy.reserve(voice._conversation_db,owner,session_id,reserved,"asr",policy.asr_reservation(max_seconds))
        # Require durable admission before opening any billable connection.
        from .inference_telemetry import origin_headers,read_correlation
        corr=read_correlation({k.lower():v for k,v in origin_headers(owner,reserved,role="media").items()},trusted=True,operation="transcription")
        if not await ledger.record(request_id=str(reserved),app_id="agent-voice",trace_id=reserved.hex,
            requested_model="fish-audio/"+ASR_MODEL,served_model=None,generation_id=None,status="reserved",
            duration_ms=0,response=None,request_payload={"model":ASR_MODEL,"max_seconds":max_seconds},**corr):
            raise ValueError("Accounting unavailable")
        started=time.monotonic()
        async with asyncio.timeout(max_seconds):
            # Preserve vocabulary and auto language detection across media windows.
            # Historical transcripts are not transmitted to Fish ASR on reconnect.
            async with asr_socket(key,terms=policy.vocabulary() if enhanced else ()) as (provider,state):
                last_activity=time.monotonic()
                await publish({"kind":"ready","max_seconds":max_seconds,"idle_seconds":idle_seconds})
                async def capture():
                    nonlocal received,active_preview,muted,discard_through,speaking,last_activity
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
                            if received>max_seconds*32000 or received>(time.monotonic()-started+1)*32000:
                                raise ValueError("Audio allowance exceeded")
                            await send(provider,asr_audio(bytes(len(raw)) if muted else raw))
                        else:
                            text=packet.get("text","")
                            if len(text)>128:raise ValueError("Invalid voice control")
                            control=json.loads(text)
                            if set(control)=={"muted"} and type(control["muted"]) is bool:
                                muted=control["muted"]
                                if muted:
                                    discard_through=max(discard_through,open_turn)
                                    while not turns.empty():turns.get_nowait()
                            elif set(control)=={"interrupt_event"} and isinstance(control["interrupt_event"],str):
                                target=control["interrupt_event"]
                                # A delayed client stop may refer to an already
                                # ended response. Never apply it to a newer turn.
                                if active_preview and target==str(active_eid):active_preview.cancel()
                                if status_speech and target==str(status_eid):status_speech.cancel()
                                if committed_speech and target==str(committed_eid):committed_speech.cancel()
                                if discussion_speech and target==str(discussion_eid):
                                    discussion_speech.cancel()
                                    if discussion_task and not discussion_task.done():discussion_task.cancel()
                            elif control=={"interrupt":True}:
                                if committed_speech:committed_speech.cancel()
                                if active_preview:active_preview.cancel()
                                if status_speech:status_speech.cancel()
                                if discussion_speech:discussion_speech.cancel()
                                if discussion_task and not discussion_task.done():discussion_task.cancel()
                            elif set(control)=={"audio_receipt"} and isinstance(control["audio_receipt"],str):
                                sent=audio_receipts.pop(control["audio_receipt"],None)
                                if sent is not None and time.monotonic()-sent<=120:
                                    from service_telemetry import measurement
                                    measurement("voice.audio_client_scheduled","recorded",duration_ms=(time.monotonic()-sent)*1000)
                            elif set(control)=={"speaking"} and type(control["speaking"]) is bool:
                                speaking=control["speaking"]
                                last_activity=time.monotonic()
                                await send(provider,{"type":"agent_speaking","speaking":speaking})
                            else:raise ValueError("Invalid voice control")
                async def recognize():
                    nonlocal open_turn,discard_through,last_activity,speech_open,audio_lag_ms,status_speech,status_task,status_count,last_status,discussion_task,discussion_speech,discussion_eid,status_eid,resumed_count,last_pause_update,context_epoch
                    last_check=0.0;turn_started=None
                    async for raw in provider:
                        if time.monotonic()>=last_check:
                            await voice.authority(owner,session_id);last_check=time.monotonic()+1
                        packet=decode(raw)
                        if packet.get("type")=="error" and not (packet.get("recoverable") is True and packet.get("error_type")=="engine_error"):
                            raise ValueError("ASR provider interrupted")
                        index=packet.get("turn_index")
                        if type(index) is int and index>=0:
                            open_turn=max(open_turn,index)
                            if muted:discard_through=max(discard_through,index)
                        event=state.accept(packet)
                        audio_lag_ms=max(0,state.received_ms-state.processed_ms)
                        if audio_lag_ms>5000:raise ValueError("Recognition falling behind live audio")
                        if event is None:continue
                        if event["kind"]=="closed":return
                        if event["kind"]=="recoverable_error":
                            speech_open=False
                            await publish({"kind":"recognition_retry"});continue
                        if event["kind"] in ("final","ignored"):
                            speech_open=False
                        if muted or event.get("turn",-1)<=discard_through:continue
                        if event["kind"] in ("speech_start","draft","preview","user_turn","final","resume"):
                            last_activity=time.monotonic()
                            if event["kind"]!="final":speech_open=True
                        if event["kind"]=="resume" and enhanced:resumed_count=min(7,resumed_count+1)
                        if event["kind"]=="user_turn":
                            if committed_speech:committed_speech.cancel()
                            if active_preview:active_preview.cancel()
                            if status_speech:status_speech.cancel()
                            if discussion_speech:discussion_speech.cancel()
                            if discussion_task and not discussion_task.done():discussion_task.cancel()
                        if event["kind"]=="speech_start":turn_started=(event.get("turn"),time.monotonic())
                        if event["kind"]=="final":
                            from service_telemetry import measurement
                            elapsed=(time.monotonic()-turn_started[1])*1000 if turn_started and turn_started[0]==event.get("turn") else None
                            measurement("voice.asr_turn","returned",duration_ms=elapsed)
                            turn_started=None
                            # Fish reports language at final recognition. This is
                            # availability latency, not internal detection compute.
                            measurement("voice.language_observed","recorded" if event.get("language_code") else "unconfirmed",duration_ms=elapsed if event.get("language_code") else None)
                            eid=uuid5(reserved,"fish-turn:"+str(event["turn"]))
                            if enhanced:
                                latest_epoch=await policy.context_epoch(voice._conversation_db,owner,session_id)
                                context_epoch=latest_epoch
                                # Re-read owner-authorized history for every new turn;
                                # consent changes and clear operations cannot leave stale recall.
                                shared_history[:]=await policy.exchanges(voice._conversation_db,owner,session_id)
                                discussion_history[:]=[(q,a) for kind,q,a in shared_history if kind=="discussion"][-4:]
                            if enhanced and resumed_count!=last_pause_update:
                                await send(provider,policy.pause_update(resumed_count))
                                last_pause_update=resumed_count
                            privileged_intent=native_admin.admin_intent(event["text"])
                            topic=discussion_request(event["text"],working=working,history=discussion_history,
                                automatic=enhanced) if discussion_enabled() and not privileged_intent else None
                            status_turn=not privileged_intent and working and progress is not None and status_question(event["text"])
                            if enhanced and not privileged_intent and not topic and not status_turn and semantic_candidate(event["text"],working,discussion_history):
                                try:
                                    route_id=await reserve_discussion(owner,session_id,uuid5(eid,"semantic-route"),routing=True)
                                    async def authorize_route():await voice.authority(owner,session_id)
                                    topic=await semantic_route(owner=owner,event_id=route_id,transcript=event["text"],
                                        history=list(discussion_history),working=working,authorize=authorize_route)
                                except Exception:topic=None
                            if topic and not status_turn:
                                if discussion_task and not discussion_task.done():
                                    await publish({"kind":"discussion_unavailable","event_id":str(eid),"reason":"previous_discussion_ending"})
                                    continue
                                if active_preview:active_preview.cancel()
                                if status_speech:status_speech.cancel()
                                discussion_eid=eid
                                discussion_speech=DiscussionSpeech()
                                discussion_task=asyncio.create_task(discuss(eid,topic,discussion_speech,event.get("language_code")))
                                discussion_task.add_done_callback(lambda done:None if done.cancelled() else done.exception())
                                continue
                            if status_turn:
                                # A genuine read-only question does not enter the
                                # mutation queue or launch another model run.
                                report=progress.projection(queued=not turns.empty())
                                await publish({"kind":"task_status","event_id":str(eid),**report})
                                if status_count<4 and time.monotonic()-last_status>=3 and tts_config():
                                    status_count+=1;last_status=time.monotonic()
                                    if status_speech:status_speech.cancel()
                                    if status_task and not status_task.done():
                                        # Do not overlap metered speech streams.
                                        continue
                                    status_eid=eid
                                    status_speech=StatusSpeech(report["text"])
                                    async def speak_status(sid,utterance):
                                        ok=await play_preview(sid,utterance,channel="status")
                                        await publish({"kind":"status_done" if ok else "status_reset","event_id":str(sid)})
                                    status_task=asyncio.create_task(speak_status(eid,status_speech))
                                    status_task.add_done_callback(lambda done:None if done.cancelled() else done.exception())
                                continue
                            if turns.full():
                                await publish({"kind":"follow_up_rejected","code":"follow_up_queue_full"})
                                continue
                            turns.put_nowait((eid,event["text"],event.get("language_code")))
                        else:
                            await publish(event)
                async def play_preview(eid,preview,channel='preview',admin_guard=None):
                    # All provider speech streams share one audio admission lane.
                    if preview.invalid:return False
                    async with speech_lock:
                        if preview.invalid:return False
                        return await play_speech(eid,preview,channel,admin_guard=admin_guard)

                async def play_speech(eid,preview,channel,admin_guard=None):
                    # Wait for the first admitted phrase before opening synthesis.
                    config=tts_config()
                    if not config:return False
                    while not preview.invalid and not preview.ended and preview.phrases.empty():
                        await asyncio.sleep(.025)
                    if preview.invalid or preview.phrases.empty():return False
                    if admin_guard is not None:await admin_guard()
                    reserve=Decimal("0.06") if channel in ("discussion","canonical") or getattr(preview,"general",False) else Decimal("0.02")
                    if not await verify_fish_budget(ws.app.state.http,config[0],"tts:write",reserve):
                        return False
                    if preview.invalid:return False
                    usage_id=uuid5(eid,"fish-"+channel+"-speech")
                    try:await policy.reserve(voice._conversation_db,owner,session_id,usage_id,"speech",int(reserve*1000000))
                    except Exception:return False
                    preview_corr=read_correlation({k.lower():v for k,v in origin_headers(owner,uuid5(session_id,str(eid)),role="media").items()},
                                                  trusted=True,operation="speech")
                    if not await ledger.record(request_id=str(usage_id),app_id="agent-voice",trace_id=usage_id.hex,
                        requested_model="fish-audio/s3-pro-free",served_model=None,generation_id=None,status="reserved",duration_ms=0,
                        response=None,request_payload={"model":"s3-pro-free","max_chars":3000 if channel=="canonical" else 1200 if channel=="discussion" or getattr(preview,"general",False) else 240},**preview_corr):
                        return False
                    start=time.monotonic();total=0;success=False;first_audio=None;send_ms=0.0
                    from service_telemetry import measurement,enabled as trace_enabled
                    async def phrases():
                        async for phrase in preview.input():
                            yield policy.pronunciation(phrase) if enhanced else phrase
                    async def relay():
                        nonlocal total,first_audio,send_ms
                        next_admin_check=0.0
                        if admin_guard is not None:await admin_guard()
                        async for audio in stream_tts(phrases(),configuration=config):
                            if preview.invalid:return False
                            await voice.authority(owner,session_id)
                            if admin_guard is not None and time.monotonic()>=next_admin_check:
                                await admin_guard();next_admin_check=time.monotonic()+5
                            for offset in range(0,len(audio),4800):
                                if preview.invalid:return False
                                chunk=audio[offset:offset+4800]
                                if first_audio is None:
                                    first_audio=time.monotonic()
                                    measurement("voice.audio_first","returned",duration_ms=(first_audio-start)*1000)
                                # Keep at most one second of synthesized PCM ahead of
                                # playback, rather than overflowing browser buffers.
                                ahead=total/48000-(time.monotonic()-first_audio)-1
                                if ahead>0:await asyncio.sleep(ahead)
                                if preview.invalid:return False
                                first_chunk=total==0
                                total+=len(chunk)
                                send_started=time.monotonic()
                                frame={"kind":channel+"_pcm","event_id":str(eid),"data":base64.b64encode(chunk).decode("ascii")}
                                if first_chunk and trace_enabled():
                                    for key,stamp in list(audio_receipts.items()):
                                        if send_started-stamp>120:audio_receipts.pop(key,None)
                                    if len(audio_receipts)<64:
                                        receipt=uuid4().hex
                                        audio_receipts[receipt]=send_started
                                        frame["audio_receipt"]=receipt
                                await publish(frame)
                                send_ms+=(time.monotonic()-send_started)*1000
                        return not preview.invalid and total>=16
                    player=asyncio.create_task(relay());cancel=asyncio.create_task(preview.cancelled.wait())
                    try:
                        done,_=await asyncio.wait((player,cancel),return_when=asyncio.FIRST_COMPLETED)
                        if player in done and not preview.invalid:success=bool(player.result())
                    except Exception:
                        success=False
                    finally:
                        player.cancel();cancel.cancel()
                        with anyio.CancelScope(shield=True):
                            with anyio.move_on_after(3):await asyncio.gather(player,cancel,return_exceptions=True)
                            try:
                                with anyio.move_on_after(5) as audit_scope:
                                    recorded=await ledger.record(request_id=str(uuid5(usage_id,"usage")),app_id="agent-voice",trace_id=usage_id.hex,
                                        requested_model="fish-audio/s3-pro-free",served_model="fish-audio/s3-pro-free",generation_id=None,
                                        status="ok" if success else "error",duration_ms=int((time.monotonic()-start)*1000),
                                        response={"provider":"fish-audio","media_bytes":total},request_payload={"model":"s3-pro-free"},
                                        failure_code=None if success else "preview_interrupted",**preview_corr)
                                success=bool(success and not audit_scope.cancel_called and recorded)
                            except Exception:success=False
                    measurement("voice.speech_stream","returned" if success else "unconfirmed",duration_ms=(time.monotonic()-start)*1000)
                    if total:measurement("voice.audio_send","returned" if success else "unconfirmed",duration_ms=send_ms)
                    return success

                async def discuss(eid,topic,utterance,language=None):
                    nonlocal last_activity
                    epoch=context_epoch
                    player=None
                    started_discussion=False
                    try:
                        rid=await reserve_discussion(owner,session_id,eid)
                        if utterance.invalid:return
                        await publish({"kind":"discussion_started","event_id":str(eid),"topic":topic})
                        started_discussion=True
                        async def audio_lane():
                            try:
                                complete=await play_preview(eid,utterance,channel="discussion")
                                return bool(complete and utterance.audio_available)
                            finally:utterance.disable_audio()
                        player=asyncio.create_task(audio_lane())
                        async def authorize():await voice.authority(owner,session_id)
                        async def on_text(delta):
                            await publish({"kind":"discussion_delta","event_id":str(eid),"text":delta})
                        result=await generate_discussion(owner=owner,event_id=rid,question=topic,
                            history=list(discussion_history),progress=progress.projection() if progress else None,
                            speech=utterance,authorize=authorize,on_text=on_text,language=language,
                            canonical_context=[(q,a) for kind,q,a in shared_history if kind=="canonical"][-4:])
                        spoken=await player
                        if result and not utterance.invalid:
                            saved=await policy.save_exchange(voice._conversation_db,owner,session_id,eid,"discussion",topic,result,epoch=epoch)
                            if not enhanced or saved:
                                discussion_history.append((topic,result))
                                shared_history.append(("discussion",topic,result));del shared_history[:-8]
                            del discussion_history[:-4]
                            await publish({"kind":"discussion_done","event_id":str(eid),"text":result,"spoken":bool(spoken)})
                        else:
                            await publish({"kind":"discussion_reset","event_id":str(eid)})
                    except asyncio.CancelledError:
                        if started_discussion:
                            try:await publish({"kind":"discussion_reset","event_id":str(eid)})
                            except Exception:pass
                        raise
                    except Exception:
                        try:await publish({"kind":"discussion_reset" if started_discussion else "discussion_unavailable","event_id":str(eid)})
                        except Exception:pass
                    finally:
                        utterance.cancel()
                        if player:
                            player.cancel()
                            await asyncio.gather(player,return_exceptions=True)
                        last_activity=time.monotonic()

                async def committed_audio(eid,answer,utterance,admin_guard=None):
                    # Canonical result must already have committed; the socket never
                    # speaks provisional tool claims. Fence all existing segment
                    # attempts so legacy HTTP cannot replay this audio generation.
                    try:
                        if admin_guard is not None:await admin_guard()
                        parts=voice.segments(answer)
                        if not parts:return
                        async with voice._conversation_db() as db:
                            async with db.transaction():
                                exists=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_openrouter_voice_turns v
                                    JOIN dz_first_party_chat_requests c ON c.owner_id=v.owner_id AND c.request_id=v.request_id
                                    WHERE v.owner_id=$1 AND v.session_id=$2 AND v.event_id=$3 AND c.status='completed')""",owner,session_id,eid)
                                if not exists:raise ValueError("Missing committed answer")
                                for index in range(len(parts)):
                                    saved=await db.fetchval("""INSERT INTO dz_openrouter_voice_speech(owner_id,session_id,event_id,segment)
                                        VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING RETURNING segment""",owner,session_id,eid,index)
                                    if saved is None:raise ValueError("Speech already attempted")
                        # Supply the entire committed projection incrementally
                        # through one TTS stream rather than four HTTP dispatches.
                        async def feed():
                            try:
                                buffer=SpokenPhrases()
                                for part in parts:
                                    for phrase in buffer.push(part+" "):await utterance.put(phrase)
                                tail=buffer.finish()
                                if tail.strip():await utterance.put(tail)
                            finally:utterance.ended=True
                        feeder=asyncio.create_task(feed())
                        try:
                            ok=await play_preview(eid,utterance,channel="canonical",admin_guard=admin_guard)
                            if not ok:utterance.cancel()
                            await publish({"kind":"canonical_done" if ok and utterance.audio_available else "canonical_reset","event_id":str(eid)})
                        finally:
                            feeder.cancel();await asyncio.gather(feeder,return_exceptions=True)
                    except Exception:
                        try:await publish({"kind":"canonical_reset","event_id":str(eid)})
                        except Exception:pass
                    finally:utterance.cancel()

                async def execute():
                    nonlocal active_preview,active_eid,working,last_activity,progress,status_speech,committed_speech,committed_task,committed_eid
                    while True:
                        eid,transcript,language=await turns.get()
                        epoch=context_epoch
                        working=True
                        await publish({"kind":"accepted","event_id":str(eid),"transcript":transcript,"language_code":language})
                        # A narrow, opt-in conversational fast path uses the
                        # canonical root stream. Tool-bearing replies stay committed-only.
                        admission=await voice.authority(owner,session_id)
                        choices=admission["mcp_connection_ids"]
                        if isinstance(choices,str):choices=json.loads(choices)
                        privileged_intent=native_admin.admin_intent(transcript)
                        readonly=bool(enhanced and not choices and not privileged_intent and canonical_readonly_request(transcript))
                        preview=Preview(general=readonly) if (not privileged_intent and os.getenv("DRAGONZPYDER_FISH_TOKEN_TTS_EVALUATION")=="1"
                            and tts_config() and (readonly or eligible(transcript,choices))
                            and not (discussion_task and not discussion_task.done())) else None
                        active_preview=preview;active_eid=eid
                        progress=VoiceProgress(preview)
                        player=asyncio.create_task(play_preview(eid,preview)) if preview else None
                        try:
                            task=asyncio.create_task(final_turn(owner,session_id,eid,transcript,req,progress,readonly))
                            retained=getattr(ws.app.state,"native_stream_tasks",None)
                            if retained is None:
                                retained=set();ws.app.state.native_stream_tasks=retained
                            retained.add(task)
                            def release(done):
                                retained.discard(done)
                                if not done.cancelled():done.exception()
                            task.add_done_callback(release)
                            # Loss of the media socket must not replay or cancel
                            # a canonical operation already accepted by the ledger.
                            result=await asyncio.shield(task)
                            if status_speech:status_speech.cancel()
                            early=False
                            if preview:
                                preview.finish()
                                if not preview.matches(result["message"]) or preview.invalid:
                                    preview.cancel();player.cancel()
                                    await asyncio.gather(player,return_exceptions=True)
                                else:
                                    early=bool(await player) and preview.matches(result["message"])
                                await publish({"kind":"preview_done" if early else "preview_reset","event_id":str(eid)})
                            admin_result=result.get("admin_read_only") is True
                            admin_guard=None
                            if admin_result and result.get("admin_report_archived"):
                                async def admin_guard():
                                    async def live():await voice.authority(owner,session_id)
                                    await native_admin.authorize(req,owner,live)
                                try:await admin_guard()
                                except (PermissionError,HTTPException):
                                    result={**result,"message":"Administrator access is no longer available in this session.","admin_report_archived":False}
                                    admin_guard=None
                            if enhanced and not admin_result:
                                # No privileged telemetry in ordinary voice history.
                                try:
                                    if await policy.save_exchange(voice._conversation_db,owner,session_id,eid,"canonical",transcript,result["message"],epoch=epoch):
                                        shared_history.append(("canonical",transcript,result["message"]));del shared_history[:-8]
                                except Exception:pass
                            canonical_audio=bool(enhanced and not early and tts_config() and
                                (not admin_result or admin_guard is not None) and
                                not (discussion_task and not discussion_task.done()) and turns.empty() and not speech_open)
                            if canonical_audio and committed_task and not committed_task.done():
                                committed_speech.cancel()
                                canonical_audio=False
                            await publish({"kind":"answer","data":{**result,"preview_spoken":early,"canonical_audio_pending":canonical_audio}})
                            if canonical_audio:
                                committed_eid=eid;committed_speech=DiscussionSpeech()
                                committed_task=asyncio.create_task(committed_audio(eid,result["message"],committed_speech,admin_guard=admin_guard))
                                committed_task.add_done_callback(lambda done:None if done.cancelled() else done.exception())
                        finally:
                            if preview:preview.cancel()
                            if player:
                                player.cancel()
                                await asyncio.gather(player,return_exceptions=True)
                            active_preview=None;active_eid=None;progress=None
                            working=False;last_activity=time.monotonic()
                async def idle_watch():
                    while True:
                        await asyncio.sleep(1)
                        # Do not interrupt an active turn or ongoing agent task.
                        safe_to_pause=not (working or speaking or speech_open or not turns.empty() or (discussion_task and not discussion_task.done()) or (committed_task and not committed_task.done()))
                        now=time.monotonic()
                        if safe_to_pause and now-started>=max_seconds-4:
                            await publish({"kind":"media_window_ended","resumable":True})
                            return
                        if safe_to_pause and now-last_activity>=idle_seconds:
                            await publish({"kind":"idle_timeout","resumable":True})
                            return
                tasks=[asyncio.create_task(fn()) for fn in (capture,recognize,execute,idle_watch)]
                done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done:task.result()
                reason="connection_closed"
    except (Exception,WebSocketDisconnect) as exc:
        try:
            if enhanced and policy.transient_close(exc):
                await publish({"kind":"recoverable_disconnect","resumable":True,"code":"recognition_interrupted"})
            else:
                await publish({"kind":"error","code":"voice_stream_closed_check_chat"})
        except Exception:pass
    finally:
        if status_speech:status_speech.cancel()
        if status_task:tasks.append(status_task)
        if discussion_speech:discussion_speech.cancel()
        if discussion_task:tasks.append(discussion_task)
        if committed_speech:committed_speech.cancel()
        if committed_task:tasks.append(committed_task)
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
                            response={"provider":"fish-audio","audio_bytes":received,"last_asr_lag_ms":audio_lag_ms},request_payload={"model":ASR_MODEL},
                            failure_code=None if reason=="connection_closed" else reason,**corr)
                except Exception:pass
            try:
                with anyio.move_on_after(5):await resources.aclose()
            finally:
                try:await ws.close(code=1000)
                except Exception:pass
