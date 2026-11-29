"""LiveKit transport worker. No model provider, tool authority or login cookies."""
import asyncio
import hashlib
import json
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli, room_io
from livekit.agents.llm import StopResponse
from livekit.plugins import deepgram, silero

server = AgentServer()

def settings():
    origin = os.environ["DRAGONZPYDER_VOICE_API_ORIGIN"].rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise ValueError("Invalid internal API origin")
    token = os.environ["DRAGONZPYDER_VOICE_WORKER_TOKEN"]
    if len(token) < 40 or not os.environ.get("DEEPGRAM_API_KEY"):
        raise ValueError("Dedicated voice credentials required")
    return origin, token

def scope_from_metadata(metadata, room):
    scope = json.loads(metadata)
    sid = UUID(scope["session_id"])
    if scope["room"] != room or room != "dz-voice-" + sid.hex:
        raise ValueError("Room scope mismatch")
    return {k: scope[k] for k in ("session_id", "room", "nonce")}

@server.rtc_session(agent_name="dragonzpyder-voice-transport")
async def entrypoint(ctx: JobContext):
    origin, token = settings()
    scope = scope_from_metadata(ctx.job.metadata, ctx.room.name)
    async with httpx.AsyncClient(base_url=origin, headers={"Authorization": "Bearer "+token},
                                 timeout=145, follow_redirects=False) as http:
        async def call(path, body, timeout):
            res = await http.post("/internal/agents/voice/modular/"+path, json=body, timeout=timeout)
            res.raise_for_status()
            return res.json()

        grant = await call("authorize", scope, 10)
        identity = grant["participant_identity"]
        expiry = datetime.fromisoformat(grant["expires_at"])
        await ctx.connect()
        session = AgentSession(
            stt=deepgram.STTv2(model=os.getenv("DRAGONZPYDER_VOICE_STT_MODEL", "flux-general-en")),
            tts=deepgram.TTS(model=os.getenv("DRAGONZPYDER_VOICE_TTS_MODEL", "aura-2-thalia-en")),
            vad=silero.VAD.load(), turn_detection="stt",
            preemptive_generation=False, allow_interruptions=True,
        )
        stopped = asyncio.Event()
        active = None
        seen = set()
        pending = asyncio.Queue(maxsize=8)
        transcript_task = None
        latest_transcript = None

        async def notify(data):
            if not stopped.is_set():
                await ctx.room.local_participant.publish_data(
                    json.dumps(data, ensure_ascii=False).encode(), reliable=True,
                    destination_identities=[identity], topic="dz.voice")

        speech_epoch=0

        @session.on("user_state_changed")
        def user_state_changed(event):
            nonlocal speech_epoch
            if event.new_state=="speaking":
                speech_epoch+=1

        async def streamed_turn(event_id, transcript, epoch):
            from agent_platform.voice_presentation import permits_provisional_speech, PhraseBuffer, spoken_text
            body={**scope,"event_id":event_id,"transcript":transcript}
            result=None
            acknowledged=False
            preview=permits_provisional_speech(transcript)
            buffer=PhraseBuffer()
            phrases=asyncio.Queue(maxsize=64)
            handle=None
            emitted=""
            preview_complete=False

            async def audio_input():
                while True:
                    phrase=await phrases.get()
                    if phrase is None:return
                    yield phrase

            def stop_preview():
                nonlocal preview,handle
                preview=False
                buffer.finish()
                if handle is not None:
                    try:handle.interrupt()
                    except Exception:pass
                while not phrases.empty():phrases.get_nowait()
                phrases.put_nowait(None)
                handle=None

            def enqueue(raw):
                nonlocal handle,emitted
                if not raw.strip():return
                # Keep speech restricted to the approved conversational fast
                # path. Tool activity, reset, or user barge-in invalidates it.
                if not preview or pending.qsize() or speech_epoch!=epoch or stopped.is_set():
                    stop_preview();return
                if phrases.full():
                    stop_preview();return
                if handle is None:
                    handle=session.say(audio_input(),allow_interruptions=True,add_to_chat_ctx=False)
                phrases.put_nowait(spoken_text(raw)+" ")
                emitted+=raw

            try:
                async with http.stream("POST","/internal/agents/voice/modular/turn/stream",
                                       json=body,timeout=145) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        event=json.loads(line[6:])
                        kind=event.get("type")
                        if kind=="progress":
                            await notify({"type":"progress","event_id":event_id,"phase":event.get("phase")})
                            if event.get("phase")=="tool_dispatched":
                                stop_preview()
                                if not acknowledged and pending.empty() and speech_epoch==epoch:
                                    acknowledged=True
                                    session.say("I'm working on that.",allow_interruptions=True,add_to_chat_ctx=False)
                        elif kind=="draft_reset":
                            await notify({"type":"draft_reset","event_id":event_id})
                            if emitted:stop_preview()
                            else:buffer.finish()
                        elif kind=="draft_delta":
                            delta=str(event.get("text",""))
                            await notify({"type":"draft_delta","event_id":event_id,"text":delta})
                            if preview:
                                for phrase in buffer.push(delta):enqueue(phrase)
                        elif kind=="done":
                            result=event["response"]
                        elif kind=="uncertain":
                            raise RuntimeError("Canonical turn unconfirmed")
                if result is None:
                    raise RuntimeError("Missing canonical receipt")
                if handle is not None and preview:
                    committed=str(result.get("message",""))
                    if result.get("status")=="completed" and committed.startswith(emitted):
                        tail=committed[len(emitted):]
                        if tail.strip():enqueue(tail)
                        if handle is not None and not phrases.full():
                            phrases.put_nowait(None)
                            preview_complete=True
                    if not preview_complete:stop_preview()
                return result,preview_complete
            except BaseException:
                stop_preview()
                raise

        async def execute(event_id, transcript):
            try:
                await notify({"type":"working","event_id":event_id})
                epoch=speech_epoch
                result,preview_complete = await streamed_turn(event_id, transcript, epoch)
                await call("authorize",scope,10)
                text = str(result.get("message",""))
                await notify({"type":"result","event_id":event_id,"transcript":transcript,
                              "conversation_id":result["conversation_id"],"message":text,
                              "status":result.get("status")})
                if not stopped.is_set() and text and pending.empty() and speech_epoch==epoch and not preview_complete:
                    from agent_platform.voice_presentation import spoken_text, speech_input
                    spoken = spoken_text(text)
                    if len(spoken)>4000:
                        spoken=spoken[:4000].rsplit(" ",1)[0]+" The full answer is in your chat."
                    session.say(speech_input(spoken), allow_interruptions=True, add_to_chat_ctx=False)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Do not retry an accepted or uncertain canonical turn.
                try:
                    await notify({"type":"uncertain","event_id":event_id})
                    if not stopped.is_set():
                        session.say("I could not confirm the result. Check your chat before repeating the request.",
                                    allow_interruptions=True, add_to_chat_ctx=False)
                except Exception:
                    pass

        async def flush_transcripts():
            nonlocal latest_transcript
            while not stopped.is_set():
                value=latest_transcript
                latest_transcript=None
                if value is not None:
                    await notify(value)
                await asyncio.sleep(.15)

        @session.on("user_input_transcribed")
        def transcription(ev):
            nonlocal latest_transcript
            latest_transcript={"type":"transcript","event_id":"live-transcript",
                "text":str(ev.transcript)[:12000],"final":bool(ev.is_final)}

        async def drain_turns():
            while not stopped.is_set():
                try:event_id,transcript=pending.get_nowait()
                except asyncio.QueueEmpty:return
                try:await execute(event_id,transcript)
                finally:pending.task_done()

        class TransportAgent(Agent):
            async def on_user_turn_completed(self, turn_ctx, new_message):
                nonlocal active
                transcript = (new_message.text_content or "").strip()
                event_id = hashlib.sha256(str(new_message.id).encode()).hexdigest()
                if not transcript or event_id in seen or stopped.is_set():
                    raise StopResponse()
                if len(transcript)>12000:
                    raise StopResponse()
                if pending.full():
                    session.say("There are several requests waiting. Please wait before adding another.",allow_interruptions=True,add_to_chat_ctx=False)
                    raise StopResponse()
                seen.add(event_id)
                pending.put_nowait((event_id,transcript))
                if active is None or active.done():
                    active=asyncio.create_task(drain_turns())
                else:
                    await notify({"type":"progress","event_id":event_id,"phase":"queued"})
                # No local LLM or preemptive tool execution. Playback cancellation
                # does not cancel or automatically replay the canonical request.
                raise StopResponse()

        @ctx.room.on("participant_disconnected")
        def participant_left(participant):
            if participant.identity == identity:
                stopped.set()

        await session.start(agent=TransportAgent(instructions="Transport only; no independent reasoning."),
                            room=ctx.room, room_options=room_io.RoomOptions(participant_identity=identity))
        transcript_task=asyncio.create_task(flush_transcripts())
        try:
            while not stopped.is_set() and datetime.now(timezone.utc)<expiry:
                try:
                    await asyncio.wait_for(stopped.wait(), timeout=3)
                except asyncio.TimeoutError:
                    await call("authorize",scope,10)
        finally:
            stopped.set()
            if transcript_task is not None:
                transcript_task.cancel()
                await asyncio.gather(transcript_task,return_exceptions=True)
            if active and not active.done():
                active.cancel()
                await asyncio.gather(active, return_exceptions=True)
            await session.aclose()
            await ctx.room.disconnect()

if __name__ == "__main__":
    cli.run_app(server)
