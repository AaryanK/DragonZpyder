import asyncio
import sys
from pathlib import Path
from contextlib import asynccontextmanager

import msgpack
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.fish_realtime_transport import asr_socket, stream_tts, decode, asr_key, asr_limits
from agent_platform.fish_voice_preview import Preview, eligible


class Socket:
    def __init__(self,events):
        self.events=asyncio.Queue()
        for event in events:self.events.put_nowait(msgpack.packb(event,use_bin_type=True))
        self.sent=[]
    async def send(self,raw):
        self.sent.append(decode(raw))
        if self.sent[-1].get("event")=="text":
            self.events.put_nowait(msgpack.packb({"event":"audio","audio":b"\\x00\\x01"*16},use_bin_type=True))
        if self.sent[-1].get("event")=="stop":
            self.events.put_nowait(msgpack.packb({"event":"finish","reason":"stop"},use_bin_type=True))
    async def recv(self):return await self.events.get()


def test_asr_connect_selects_exact_model_and_waits_for_ready():
    async def run():
        socket=Socket([{"type":"session_started","seq":0,"config":{"model":"transcribe-stream-2"}}])
        @asynccontextmanager
        async def connector(url,**kwargs):
            assert url=="wss://api.fish.audio/v1/asr/realtime"
            assert kwargs["additional_headers"]["model"]=="transcribe-stream-2"
            yield socket
        async with asr_socket("test-key",connector=connector) as (_,state):
            assert state.ready and socket.sent[0]["type"]=="config"
    asyncio.run(run())


def test_token_tts_emits_audio_before_end_of_input():
    async def run():
        socket=Socket([]);release=asyncio.Event()
        @asynccontextmanager
        async def connector(url,**kwargs):
            assert kwargs["additional_headers"]["model"]=="s3-pro-free"
            yield socket
        async def phrases():
            yield "Hello!"
            await release.wait()
            yield " How are you?"
        stream=stream_tts(phrases(),connector=connector,configuration=("test-key","voice"))
        first=await asyncio.wait_for(anext(stream),1)
        assert first and [x["event"] for x in socket.sent]==["start","text","flush"]
        release.set()
        assert [x async for x in stream]
        assert socket.sent[-1]=={"event":"stop"}
    asyncio.run(run())


def test_preview_never_speaks_tool_claim_and_invalidates_reset():
    async def run():
        assert eligible("hello!",[]) and not eligible("hello!",["connection"])
        assert eligible("नमस्ते",[]) and not eligible("send that email",[])
        p=Preview();p.emit({"type":"reset"})
        p.emit({"type":"delta","text":"Hel"});assert p.phrases.empty()
        p.emit({"type":"delta","text":"lo!"})
        assert p.phrases.get_nowait()=="Hello!"
        p.emit({"type":"delta","text":" Payment completed."})
        assert p.invalid and not p.matches("Hello! Payment completed.")
        q=Preview();q.emit({"type":"reset"});q.emit({"type":"delta","text":"Hello!"});q.finish()
        assert q.matches("Hello!") and not q.matches("Hello! New text")
        r=Preview();r.emit({"type":"reset"});r.emit({"type":"tool_status","status":"dispatched"})
        assert r.invalid
    asyncio.run(run())


@pytest.mark.parametrize("environment",["production","staging",""])
def test_metered_socket_fails_closed_outside_evaluation(monkeypatch,environment):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME",environment)
    monkeypatch.setenv("DRAGONZPYDER_FISH_STREAM_ASR_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_FISH_STREAM_ASR_API_KEY","test-"+"x"*32)
    assert not asr_key()


def test_recognition_duration_and_idle_limits_fail_closed(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_FISH_ASR_MAX_SECONDS",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_FISH_ASR_IDLE_SECONDS",raising=False)
    assert asr_limits()==(60,25)
    monkeypatch.setenv("DRAGONZPYDER_FISH_ASR_MAX_SECONDS","300")
    monkeypatch.setenv("DRAGONZPYDER_FISH_ASR_IDLE_SECONDS","60")
    assert asr_limits()==(300,60)
    for invalid in ("0","301","not-a-number"):
        monkeypatch.setenv("DRAGONZPYDER_FISH_ASR_MAX_SECONDS",invalid)
        assert asr_limits() is None
    monkeypatch.setenv("DRAGONZPYDER_FISH_ASR_MAX_SECONDS","60")
    monkeypatch.setenv("DRAGONZPYDER_FISH_ASR_IDLE_SECONDS","61")
    assert asr_limits() is None


def test_recognition_recoverable_error_and_language_metadata():
    from agent_platform.fish_realtime_protocol import AsrTurns
    state=AsrTurns()
    def event(kind,seq,**fields):return {"type":kind,"seq":seq,**fields}
    assert state.accept(event("session_started",0,config={"model":"transcribe-stream-2"}))=={"kind":"ready"}
    assert state.accept(event("speech_start",1,turn_index=0))=={"kind":"speech_start","turn":0}
    assert state.accept(event("error",2,error_type="engine_error",recoverable=True))=={"kind":"recoverable_error"}
    assert state.accept(event("committed",3,turn_index=0,text="Hello",degraded=True,user_turn=True))=={"kind":"ignored","turn":0}
    assert not state.closed
    assert state.accept(event("speech_start",4,turn_index=1))=={"kind":"speech_start","turn":1}
    assert state.accept(event("committed",5,turn_index=1,text="नमस्ते",degraded=False,user_turn=True,
        language_code="ne",audio_received_ms=1800,audio_processed_ms=1500))=={"kind":"final","turn":1,"text":"नमस्ते","language_code":"ne"}
    assert state.received_ms-state.processed_ms==300
