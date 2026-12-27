"""Offline contracts; no paid inference."""
import asyncio
import base64
import io
import json
import wave
from types import SimpleNamespace
from uuid import uuid4
from contextlib import asynccontextmanager
from pathlib import Path
import sys

import httpx
import pytest
from fastapi import HTTPException, Request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import openrouter_voice as voice
from provider_gateway import provider_request
from usage_ledger import ledger

def fixture_audio(frames=3200,channels=1,rate=16000):
    f=io.BytesIO()
    with wave.open(f,"wb") as w:
        w.setnchannels(channels);w.setsampwidth(2);w.setframerate(rate)
        w.writeframes(b"\0\0"*frames*channels)
    return base64.b64encode(f.getvalue()).decode()

def configured(monkeypatch):
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME",raising=False)
    for k in ("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED","DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED",
              "DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_AGENTS_ENABLED",
              "DRAGONZPYDER_IDENTITY_HTTP_ENABLED"):monkeypatch.setenv(k,"1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY","capped-"+"x"*32)
    for k in ("LIVEKIT_API_KEY","LIVEKIT_API_SECRET","DEEPGRAM_API_KEY"):monkeypatch.delenv(k,raising=False)

def test_enabled_without_extra_provider(monkeypatch):
    configured(monkeypatch)
    assert voice.enabled()
    monkeypatch.delenv("DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY")
    assert not voice.enabled()

def test_wav_and_speech_policy():
    raw=fixture_audio()
    assert len(voice.decode_wav(raw))==6444
    for invalid in (fixture_audio(rate=48000),fixture_audio(channels=2),fixture_audio(frames=100),
                    fixture_audio(frames=480001),raw[:-4],"not-base64"):
        with pytest.raises(ValueError):voice.decode_wav(invalid)
    voice.validate_voice_payload("/audio/transcriptions",{"model":voice.STT,"input_audio":{"data":raw,"format":"wav"}})
    voice.validate_voice_payload("/audio/speech",{"model":voice.TTS,"input":"Hello","voice":voice.VOICE,"response_format":"mp3"})
    with pytest.raises(ValueError):voice.validate_voice_payload("/audio/speech",{"model":"other/model","input":"Hello","voice":voice.VOICE,"response_format":"mp3"})
    chunks=voice.segments("This is a sentence. "*500)
    assert len(chunks)==4 and len(chunks[0])<=300 and all(len(x)<=900 for x in chunks)
    assert chunks[-1].endswith("The rest of the answer is in chat.")
    assert voice.segments("Short answer.")==["Short answer."]

def test_gateway_capped_key_no_extra_account_and_redacted_receipt(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY","unrestricted-must-not-use")
    monkeypatch.setattr(ledger,"pool",object())
    events=[];calls=[]
    async def record(**kw):events.append(kw);return True
    monkeypatch.setattr(ledger,"record",record)
    class Runtime:
        async def enter(self):return True
        async def charge(self):return True
        async def leave(self):pass
    def handle(req):
        calls.append(req)
        assert req.headers["authorization"]=="Bearer capped-"+"x"*32
        if req.url.path.endswith("/key"):
            return httpx.Response(200,json={"data":{"limit":0.5,"limit_remaining":0.4,"limit_reset":None}})
        body=json.loads(req.content)
        if req.url.path.endswith("/transcriptions"):
            assert body["model"]==voice.STT
            return httpx.Response(200,json={"text":"private transcript","usage":{"cost":0.00001}},headers={"x-generation-id":"gen-stt"})
        assert body["model"]==voice.TTS and body["voice"]==voice.VOICE
        return httpx.Response(200,content=b"ID3"+b"x"*30,headers={"content-type":"audio/mpeg","x-generation-id":"gen-tts"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            app=SimpleNamespace(state=SimpleNamespace(http=http,provider_runtime=Runtime()))
            req=Request({"type":"http","method":"POST","path":"/test","headers":[(b"content-type",b"application/json")],"app":app})
            a=await voice.gateway(req,"/audio/transcriptions",{"model":voice.STT,"input_audio":{"data":fixture_audio(),"format":"wav"}})
            b=await voice.gateway(req,"/audio/speech",{"model":voice.TTS,"input":"private text","voice":voice.VOICE,"response_format":"mp3"})
            assert json.loads(a.body)["text"]=="private transcript" and b.body.startswith(b"ID3")
    asyncio.run(run())
    assert len(calls)==4 and len(events)==2
    assert all(e["app_id"]=="agent-voice" and set(e["request_payload"])=={"model","operation"} for e in events)
    assert events[0]["generation_id"]=="gen-stt" and events[1]["generation_id"]=="gen-tts"
    assert "private transcript" not in str(events) and "private text" not in str(events)

def test_authority_denied_without_matching_session(monkeypatch):
    configured(monkeypatch)
    class DB:
        async def fetchrow(self,sql,*args):
            assert "owner_id=$1" in sql and "transport='openrouter'" in sql
            return None
    @asynccontextmanager
    async def conn():yield DB()
    monkeypatch.setattr(voice,"_conversation_db",conn)
    with pytest.raises(HTTPException) as e:
        asyncio.run(voice.authority("wrong-owner",uuid4()))
    assert e.value.status_code==403


def test_postgres_voice_turn_and_speech_replay_fences(monkeypatch):
    """Actual transaction/advisory locks and constraints, mocked paid calls."""
    import os
    import asyncpg
    from fastapi.responses import JSONResponse,Response
    from uuid import UUID
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("Disposable PostgreSQL DSN required")
    configured(monkeypatch)
    owner="voice-test-"+uuid4().hex
    sid,cid,event,bad_event=uuid4(),uuid4(),uuid4(),uuid4()
    current_owner=owner
    calls=[]
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:yield db
        finally:await db.close()
    async def authenticated(request,changing):
        return current_owner
    async def verify(user,ref):
        assert user==owner and ref=="test-session-ref"
    async def gateway(request,path,payload,*,voice_origin=None):
        from uuid import uuid5
        assert voice_origin in {(owner,uuid5(sid,str(event))),(owner,uuid5(sid,str(bad_event)))}
        calls.append(path)
        if path.endswith("/transcriptions"):return JSONResponse({"text":"Hello agent"})
        return Response(b"ID3"+b"x"*30,media_type="audio/mpeg")
    async def chat(payload,request,user,authority):
        await authority()
        assert payload.message=="Hello agent" and user==owner
        calls.append("canonical_chat")
        from uuid import uuid5
        from agent_platform.gateway_stream import read_completion_stream
        from agent_platform.gateway_protocol import AgentProtocolError,validate_agent_response
        class FixtureSSE:
            async def aiter_lines(self):
                def line(delta,finish=None,usage=None):
                    return "data: "+json.dumps({"id":"gen-fixture","model":"test",
                        "choices":[{"index":0,"delta":delta,"finish_reason":finish,"native_finish_reason":finish}],
                        **({"usage":usage} if usage is not None else {})})
                yield line({"content":"Confirmed answer."},"stop")
                # Documented OpenRouter accounting frame repeats terminal
                # reason/role; identical metadata cannot conceal payload.
                yield line({"content":"UNCONFIRMED EXTRA TEXT","role":"assistant"} if payload.request_id==uuid5(sid,str(bad_event)) else {"content":"","role":"assistant"},
                    "stop",{"prompt_tokens":5,"completion_tokens":2})
                yield "data: [DONE]"
        try:
            completion=validate_agent_response(await read_completion_stream(FixtureSSE()),"test")
        except AgentProtocolError:
            raise HTTPException(503,"Canonical reply unavailable") from None
        result={"request_id":str(payload.request_id),"conversation_id":str(cid),"message":completion["choices"][0]["message"]["content"],"status":"completed"}
        async with db_factory() as db:
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,fingerprint,conversation_id,status,response)
                VALUES($1,$2,$3,$4,'completed',$5::jsonb)""",
                owner,payload.request_id,"a"*64,cid,json.dumps(result))
        return result
    monkeypatch.setattr(voice,"_conversation_db",db_factory)
    monkeypatch.setattr(voice,"_owner",authenticated)
    monkeypatch.setattr(voice,"verify_authority",verify)
    monkeypatch.setattr(voice,"gateway",gateway)
    monkeypatch.setattr(voice,"_chat_owned",chat)
    async def run():
        nonlocal current_owner
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        async with db_factory() as db:
            await db.execute((migrations/"20261122_first_party_chat.sql").read_text())
        # Exercise the real production bootstrap and a repeated startup against
        # the disposable PostgreSQL DB, without contacting a paid provider.
        with monkeypatch.context() as production:
            production.setenv("RAILWAY_ENVIRONMENT_NAME","production")
            production.setenv("OPENROUTER_API_KEY","existing-"+"x"*32)
            production.delenv("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED")
            production.setattr(ledger,"pool",object())
            production.setattr(voice,"_schema_ready",False)
            await voice.prepare_production_schema()
            assert voice.enabled()
            await voice.prepare_production_schema()
            assert voice.enabled()
        async with db_factory() as db:
            await db.execute("""INSERT INTO dz_native_voice_sessions
                (owner_id,session_id,state,expires_at,transport,agent_mode,conversation_id,session_reference)
                VALUES($1,$2,'active',now()+interval '5 minutes','openrouter',TRUE,$3,'test-session-ref')""",owner,sid,cid)
        request=SimpleNamespace()
        payload=voice.Utterance(event_id=event,audio=fixture_audio())
        try:
            result=await voice.turn(sid,payload,request)
            assert result["message"]=="Confirmed answer." and result["speech_segments"]==1
            replay=await voice.turn(sid,payload,request)
            assert replay["request_id"]==result["request_id"]
            assert calls==["/audio/transcriptions","canonical_chat"]
            with pytest.raises(HTTPException) as conflict:
                await voice.turn(sid,voice.Utterance(event_id=event,audio=fixture_audio(3201)),request)
            assert conflict.value.status_code==409
            audio=await voice.speech(sid,event,0,request)
            assert audio.body.startswith(b"ID3")
            assert await voice.playback_receipt(sid,event,0,request)=={"recorded":True}
            async with db_factory() as db:
                ended=await db.fetchval("SELECT playback_ended_at FROM dz_openrouter_voice_speech WHERE owner_id=$1 AND session_id=$2 AND event_id=$3 AND segment=0",owner,sid,event)
            assert ended is not None
            assert await voice.playback_receipt(sid,event,0,request)=={"recorded":True}
            async with db_factory() as db:
                assert ended==await db.fetchval("SELECT playback_ended_at FROM dz_openrouter_voice_speech WHERE owner_id=$1 AND session_id=$2 AND event_id=$3 AND segment=0",owner,sid,event)
            with pytest.raises(HTTPException) as duplicate:
                await voice.speech(sid,event,0,request)
            assert duplicate.value.status_code==409
            current_owner=owner+"-stranger"
            with pytest.raises(HTTPException) as denied:
                await voice.turn(sid,payload,request)
            assert denied.value.status_code==403
            current_owner=owner
            failed=voice.Utterance(event_id=bad_event,audio=fixture_audio())
            with pytest.raises(HTTPException) as rejected:
                await voice.turn(sid,failed,request)
            assert rejected.value.status_code==503 and rejected.value.detail["code"]=="voice_agent_unconfirmed"
            with pytest.raises(HTTPException) as blocked_speech:
                await voice.speech(sid,bad_event,0,request)
            assert blocked_speech.value.status_code==404
            assert (await voice.turn_status(sid,bad_event,request))["status"]=="unconfirmed"
            with pytest.raises(HTTPException) as blocked_replay:
                await voice.turn(sid,failed,request)
            assert blocked_replay.value.status_code==409
            await voice.end(sid,request)
            with pytest.raises(HTTPException) as closed:
                await voice.speech(sid,event,0,request)
            assert closed.value.status_code==403
            assert calls==["/audio/transcriptions","canonical_chat","/audio/speech","/audio/transcriptions","canonical_chat"]
            # Closed sessions still consume the existing UTC-day cap.
            async with db_factory() as db:
                for _ in range(2):
                    await db.execute("""INSERT INTO dz_native_voice_sessions
                        (owner_id,session_id,state,expires_at,transport,agent_mode,conversation_id,session_reference)
                        VALUES($1,$2,'closed',now()+interval '5 minutes','openrouter',TRUE,$3,'test-session-ref')""",owner,uuid4(),cid)
            # Production has no daily start cap; the same persisted closed
            # sessions still trigger the staging cap and override policy.
            with monkeypatch.context() as production:
                production.setenv("RAILWAY_ENVIRONMENT_NAME","production")
                production.setenv("DRAGONZPYDER_VOICE_OWNER_DAILY_SESSIONS","0")
                production.setenv("DRAGONZPYDER_VOICE_SERVICE_DAILY_SESSIONS","0")
                async with db_factory() as db:
                    assert (await voice._session_availability(db,owner))["available"] is True
            availability=json.loads((await voice.availability(request)).body)
            assert availability["available"] is False and availability["code"]=="voice_owner_daily_limit"
            assert 1<=availability["retry_after_seconds"]<=86400 and set(availability)=={"available","code","outcome","retry_after_seconds"}
            current_owner=owner+"-stranger"
            assert json.loads((await voice.availability(request)).body)["available"] is True
            current_owner=owner
            monkeypatch.setattr(voice,"session_reference",lambda request:"test-session-ref")
            async def forbidden_budget(*args):raise AssertionError("Blocked quota must not call provider")
            monkeypatch.setattr(voice,"speech_budget_ready",forbidden_budget)
            with pytest.raises(HTTPException) as quota:
                await voice.start(voice.SessionOffer(session_id=uuid4()),request)
            assert quota.value.status_code==429 and quota.value.detail["code"]=="voice_owner_daily_limit"
            assert quota.value.headers["Retry-After"]==str(quota.value.detail["retry_after_seconds"])
            async with db_factory() as db:
                assert await db.fetchval("SELECT count(*) FROM dz_native_voice_sessions WHERE owner_id=$1",owner)==3
        finally:
            async with db_factory() as db:
                for table in ("dz_openrouter_voice_speech","dz_openrouter_voice_turns","dz_native_voice_sessions","dz_first_party_chat_requests"):
                    await db.execute("DELETE FROM "+table+" WHERE owner_id=$1",owner)
    asyncio.run(run())


def test_transport_normalizes_native_and_phone_codecs():
    import struct
    for rate,channels in ((8000,1),(16000,1),(24000,2),(48000,2)):
        frame=struct.pack("<h",1200)*channels
        body=voice.Utterance(event_id=uuid4(),audio=base64.b64encode(frame*(rate//5)).decode(),
            format="pcm_s16le",sample_rate=rate,channels=channels)
        normalized=voice.normalize_audio(body)
        with wave.open(io.BytesIO(normalized),"rb") as wav:
            assert wav.getframerate()==16000 and wav.getnchannels()==1
            assert wav.getnframes()==3200
            assert wav.readframes(1)==struct.pack("<h",1200)
    for codec,octet,expected in (("mulaw",255,0),("mulaw",0,-32124),("alaw",213,8),("alaw",85,-8)):
        body=voice.Utterance(event_id=uuid4(),audio=base64.b64encode(bytes([octet])*1600).decode(),
            format=codec,sample_rate=8000,channels=1)
        with wave.open(io.BytesIO(voice.normalize_audio(body)),"rb") as wav:
            assert wav.getnframes()==3200
            assert wav.readframes(1)==struct.pack("<h",expected)
    bad=voice.Utterance(event_id=uuid4(),audio=base64.b64encode(b"x"*1600).decode(),
        format="mulaw",sample_rate=48000,channels=1)
    with pytest.raises(ValueError):voice.normalize_audio(bad)
    with pytest.raises(ValueError):voice.normalize_audio(bad.model_copy(update={"format":"pcm_s16le","sample_rate":16000,"channels":2,"audio":base64.b64encode(b"x"*1601).decode()}))

def test_bridge_token_bound_to_session_and_original_authority(monkeypatch):
    configured(monkeypatch)
    sid=uuid4()
    token="dzv_"+"x"*43
    digest=voice.bridge_digest(token)
    requests=[]
    class DB:
        async def fetchrow(self,sql,*args):
            assert "expires_at>now()" in sql and "state='active'" in sql
            return {"owner_id":"owner","bridge_token_sha256":digest} if args==(sid,digest) else None
    @asynccontextmanager
    async def db():yield DB()
    async def authority(owner,session):
        requests.append((owner,session))
        assert owner=="owner" and session==sid
    monkeypatch.setattr(voice,"_conversation_db",db)
    monkeypatch.setattr(voice,"authority",authority)
    async def run():
        request=SimpleNamespace(headers={"authorization":"Bearer "+token})
        assert await voice.voice_owner(request,sid)=="owner"
        with pytest.raises(HTTPException) as wrong:
            await voice.voice_owner(request,uuid4())
        assert wrong.value.status_code==403
        with pytest.raises(HTTPException) as invalid:
            await voice.voice_owner(SimpleNamespace(headers={"authorization":"Bearer invalid"}),sid)
        assert invalid.value.status_code==401
    asyncio.run(run())
    assert requests==[("owner",sid)]

def test_production_voice_uses_existing_key_without_new_flag(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.delenv("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY")
    monkeypatch.setenv("OPENROUTER_API_KEY","existing-"+ "x"*32)
    monkeypatch.setattr(ledger,"pool",object())
    monkeypatch.setattr(voice,"_schema_ready",False)
    assert not voice.enabled()
    monkeypatch.setattr(voice,"_schema_ready",True)
    assert voice.enabled()
    assert voice.provider_key()=="existing-"+"x"*32
    monkeypatch.setenv("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED","0")
    assert not voice.enabled()
    monkeypatch.delenv("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED")
    monkeypatch.setattr(ledger,"pool",None)
    assert not voice.enabled()

def test_production_voice_gateway_uses_accounting_without_hourly_quota(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.delenv("DRAGONZPYDER_OPENROUTER_VOICE_ENABLED")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_MEDIA_OPENROUTER_API_KEY")
    monkeypatch.setenv("OPENROUTER_API_KEY","existing-"+"x"*32)
    monkeypatch.setattr(ledger,"pool",object())
    monkeypatch.setattr(voice,"_schema_ready",True)
    calls=[];charges=[]
    class Runtime:
        async def enter(self):return True
        async def charge(self):pytest.fail("Production speech must not consult process hourly quota")
        async def leave(self):pass
    async def record(**kw):return True
    monkeypatch.setattr(ledger,"record",record)
    async def quota(limit):
        pytest.fail("Production speech must not consult shared hourly quota")
    monkeypatch.setattr(ledger,"charge_agent_hour",quota)
    def handle(req):
        calls.append(req)
        assert req.headers["authorization"]=="Bearer existing-"+"x"*32
        assert req.url.path.endswith("/audio/transcriptions")
        return httpx.Response(200,json={"text":"hello"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            app=SimpleNamespace(state=SimpleNamespace(http=http,provider_runtime=Runtime()))
            req=Request({"type":"http","method":"POST","path":"/test","headers":[(b"content-type",b"application/json")],"app":app})
            payload={"model":voice.STT,"input_audio":{"data":fixture_audio(),"format":"wav"}}
            assert (await voice.gateway(req,"/audio/transcriptions",payload)).status_code==200
            assert (await voice.gateway(req,"/audio/transcriptions",payload)).status_code==200
    asyncio.run(run())
    assert len(calls)==2

@pytest.mark.parametrize(
    "environment,setting,has_origin,upstream_status,use_fish,media,bad_audio",
    [
        ("production", "1", True, 200, True, "audio/mpeg", False),
        ("production", "1", True, 200, True, "application/octet-stream", False),
        ("production", "1", True, 200, True, "application/json", True),
        ("production", "1", True, 200, True, "audio/mpeg", True),
        ("production", "1", True, 429, True, "application/json", False),
        ("production", "0", True, 200, False, "audio/mpeg", False),
        ("production", "1", False, 200, False, "audio/mpeg", False),
        ("staging", "1", True, 200, False, "audio/mpeg", False),
    ],
)
def test_production_fish_speech_via_openrouter(
    monkeypatch, environment, setting, has_origin, upstream_status, use_fish, media, bad_audio
):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", environment)
    monkeypatch.setenv("DRAGONZPYDER_OPENROUTER_FISH_TTS", setting)
    monkeypatch.delenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "existing-" + "x" * 32)
    monkeypatch.setattr(ledger, "pool", object())
    calls, events = [], []

    async def ready(http):
        return True

    async def record(**event):
        events.append(event)
        return True

    monkeypatch.setattr(voice, "speech_budget_ready", ready)
    monkeypatch.setattr(ledger, "record", record)

    class Runtime:
        async def enter(self): return True
        async def charge(self): return True
        async def leave(self): pass

    text = "This answer has already been committed."
    canonical = {"model": voice.TTS, "input": text, "voice": voice.VOICE, "response_format": "mp3"}
    fish = {"model": "fish-audio/s3-pro", "input": text, "response_format": "mp3",
            "provider": {"only": ["fish-audio"], "allow_fallbacks": False}}
    voice_origin = (str(uuid4()), uuid4()) if has_origin else None
    audio = b'{"error":"invalid provider response"}' if bad_audio else b"ID3" + b"\0" * 20

    def handle(request):
        calls.append(request)
        assert str(request.url) == "https://openrouter.ai/api/v1/audio/speech"
        assert request.headers["authorization"] == "Bearer " + voice.provider_key()
        assert json.loads(request.content) == (fish if use_fish else canonical)
        if upstream_status == 429:
            return httpx.Response(429, json={"error": "Private provider failure"})
        return httpx.Response(200, content=audio, headers={
            "content-type": media, "x-generation-id": "gen-voice-fish-test",
        })

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            app = SimpleNamespace(state=SimpleNamespace(http=http, provider_runtime=Runtime()))
            req = Request({"type": "http", "method": "POST", "path": "/test",
                           "headers": [(b"content-type", b"application/json")], "app": app})
            if upstream_status == 429 or bad_audio:
                with pytest.raises(HTTPException) as exc:
                    await voice.gateway(req, "/audio/speech", canonical, voice_origin=voice_origin)
                assert exc.value.status_code == (429 if upstream_status == 429 else 503)
                assert exc.value.detail["outcome"] == "committed"
            else:
                response = await voice.gateway(req, "/audio/speech", canonical, voice_origin=voice_origin)
                assert response.body == audio and response.headers["x-dragonzpyder-audit"] == "persisted"
                assert response.headers["content-type"] == "audio/mpeg"

    asyncio.run(run())
    assert len(calls) == len(events) == 1
    assert events[0]["requested_model"] == (fish if use_fish else canonical)["model"]
    if upstream_status == 200:
        assert events[0]["generation_id"] == "gen-voice-fish-test"
    if bad_audio:
        assert events[0]["status"] == "error" and events[0]["failure_code"] == "invalid_audio_type"
    assert text not in str(events)


def test_production_schema_failure_does_not_enable_voice(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("OPENROUTER_API_KEY","existing-"+"x"*32)
    monkeypatch.setattr(ledger,"pool",object())
    monkeypatch.setattr(voice,"_schema_ready",True)
    @asynccontextmanager
    async def unavailable():
        raise RuntimeError("migration role unavailable")
        yield
    monkeypatch.setattr(voice,"_conversation_db",unavailable)
    asyncio.run(voice.prepare_production_schema())
    assert not voice.enabled()

@pytest.mark.parametrize("path,status,outcome,code",[
    ("/audio/transcriptions",502,"not_submitted","voice_transcription_provider_unavailable"),
    ("/audio/speech",502,"committed","voice_speech_provider_unavailable"),
    ("/audio/transcriptions",503,"not_submitted","voice_transcription_service_or_accounting_unavailable"),
])
def test_gateway_reports_safe_voice_failure_phase(monkeypatch,path,status,outcome,code):
    import provider_gateway
    from fastapi.responses import JSONResponse
    async def reject(*args,**kwargs):
        return JSONResponse({"error":{"message":"private provider detail"}},status_code=status)
    monkeypatch.setattr(provider_gateway,"provider_request",reject)
    body=({"model":voice.STT,"input_audio":{"data":fixture_audio(),"format":"wav"}} if path.endswith("transcriptions")
          else {"model":voice.TTS,"input":"Hello","voice":voice.VOICE,"response_format":"mp3"})
    request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(provider_runtime=object())))
    with pytest.raises(HTTPException) as failure:
        asyncio.run(voice.gateway(request,path,body))
    assert failure.value.detail=={"code":code,"outcome":outcome}

def test_native_voice_capability_only_advertises_canonical_transport(monkeypatch):
    from agent_platform.first_party_chat import status
    configured(monkeypatch)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_VOICE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_VOICE_AGENT_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_VOICE_API_KEY","unused-old-key")
    monkeypatch.setenv("DRAGONZPYDER_MODULAR_VOICE_ENABLED","1")
    result=asyncio.run(status())
    assert result["openrouter_voice_enabled"] is True
    assert result["voice_enabled"] is False
    assert result["voice_agent_enabled"] is False
    assert result["modular_voice_enabled"] is False

def test_canonical_session_offer_keeps_transport_neutral_fields():
    session=uuid4()
    offer=voice.SessionOffer(session_id=session)
    assert offer.session_id==session and offer.conversation_id is None
    assert offer.mcp_connection_ids==[] and offer.source=="browser"


def test_fish_free_speech_evaluation_uses_exact_model_and_never_falls_back(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","development")
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_API_KEY","fish-test-"+"y"*32)
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID","test-voice")
    monkeypatch.setattr(ledger,"pool",object())
    events=[];calls=[]
    async def record(**kw):events.append(kw);return True
    monkeypatch.setattr(ledger,"record",record)
    class Runtime:
        async def enter(self):return True
        async def charge(self):return True
        async def leave(self):pass
    def handle(req):
        calls.append(req)
        if req.url.host=="openrouter.ai":
            assert req.url.path.endswith("/key")
            assert req.headers["authorization"]=="Bearer capped-"+"x"*32
            return httpx.Response(200,json={"data":{"limit":0.5,"limit_remaining":0.4,"limit_reset":None}})
        if req.url.path=="/apikey/self":
            assert req.url.host=="api.fish.audio"
            return httpx.Response(200,json={"key_type":"scoped","effective_scopes":["tts:write"],
                "spend_limit_reset":"never","spend_limit_usd":"0.50","spend_current_usd":"0.10",
                "spend_remaining_usd":"0.40","spend_limit_exceeded":False})
        assert str(req.url)=="https://api.fish.audio/v1/tts"
        assert req.headers["authorization"]=="Bearer fish-test-"+"y"*32
        assert req.headers["model"]=="s3-pro-free"
        assert json.loads(req.content)=={"text":"नमस्ते, hello","reference_id":"test-voice","format":"mp3","latency":"normal"}
        return httpx.Response(429,json={"message":"private provider rejection"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            app=SimpleNamespace(state=SimpleNamespace(http=http,provider_runtime=Runtime()))
            req=Request({"type":"http","method":"POST","path":"/test","headers":[(b"content-type",b"application/json")],"app":app})
            with pytest.raises(HTTPException) as exc:
                await voice.gateway(req,"/audio/speech",{"model":voice.TTS,"input":"नमस्ते, hello","voice":voice.VOICE,"response_format":"mp3"})
            assert exc.value.status_code==429
            assert exc.value.detail["outcome"]=="committed"
    asyncio.run(run())
    assert len(calls)==3 and len(events)==1
    assert events[0]["requested_model"]=="fish-audio/s3-pro-free"
    assert events[0]["response"]["provider"]=="fish-audio"
    assert "नमस्ते" not in str(events) and "private provider rejection" not in str(events)

@pytest.mark.parametrize("environment",["production","staging",""])
def test_fish_free_speech_evaluation_is_not_a_production_fallback(monkeypatch,environment):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME",environment)
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_API_KEY","fish-test-"+"y"*32)
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID","test-voice")
    async def admitted(http):return True
    monkeypatch.setattr(voice,"speech_budget_ready",admitted)
    async def run():
        app=SimpleNamespace(state=SimpleNamespace(http=None,provider_runtime=None))
        req=Request({"type":"http","method":"POST","path":"/test","headers":[(b"content-type",b"application/json")],"app":app})
        response=await provider_request(req,"/audio/speech",app_id="agent-voice",runtime=None,
            voice_payload={"model":voice.TTS,"input":"Hello","voice":voice.VOICE,"response_format":"mp3"})
        assert response.status_code==503
    asyncio.run(run())


@pytest.mark.parametrize("persisted",[True,False])
def test_fish_pcm_stream_finishes_only_after_accounting(monkeypatch,persisted):
    configured(monkeypatch)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","development")
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_API_KEY","fish-test-"+"y"*32)
    monkeypatch.setenv("DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID","test-voice")
    monkeypatch.setattr(ledger,"pool",object())
    events=[];calls=[];releases=[]
    async def record(**kw):events.append(kw);return persisted
    monkeypatch.setattr(ledger,"record",record)
    class Runtime:
        async def enter(self):return True
        async def charge(self):return True
        async def leave(self):releases.append(True)
    audio=b"\x00\x01"*2408
    class Audio(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield audio[:4801]
            yield audio[4801:]
    def handle(req):
        calls.append(req)
        if req.url.host=="openrouter.ai":
            assert req.url.path.endswith("/key")
            return httpx.Response(200,json={"data":{"limit":0.5,"limit_remaining":0.4,"limit_reset":None}})
        if req.url.path=="/apikey/self":
            assert req.url.host=="api.fish.audio"
            return httpx.Response(200,json={"key_type":"scoped","effective_scopes":["tts:write"],
                "spend_limit_reset":"never","spend_limit_usd":"0.50","spend_current_usd":"0.10",
                "spend_remaining_usd":"0.40","spend_limit_exceeded":False})
        assert str(req.url)=="https://api.fish.audio/v1/tts"
        assert req.headers["model"]=="s3-pro-free"
        assert json.loads(req.content)=={"text":"नमस्ते, hello","reference_id":"test-voice","format":"pcm","sample_rate":24000,"latency":"balanced"}
        return httpx.Response(200,stream=Audio(),headers={"content-type":"application/octet-stream"})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            app=SimpleNamespace(state=SimpleNamespace(http=http,provider_runtime=Runtime()))
            req=Request({"type":"http","method":"POST","path":"/test","headers":[(b"content-type",b"application/json"),(b"x-dz-voice-stream",b"pcm-v1")],"app":app})
            res=await voice.gateway(req,"/audio/speech",{"model":voice.TTS,"input":"नमस्ते, hello","voice":voice.VOICE,"response_format":"mp3"},voice_origin=(str(uuid4()),uuid4()))
            assert res.headers["x-dz-voice-stream"]=="pcm-v1"
            iterator=res.body_iterator
            first=json.loads((await anext(iterator)).decode().removeprefix("data: "))
            assert first["type"]=="pcm" and not events
            rest=[json.loads(x.decode().removeprefix("data: ")) async for x in iterator]
            decoded=b"".join(base64.b64decode(x["data"]) for x in [first,*rest] if x["type"]=="pcm")
            assert decoded==audio
            assert rest[-1]==({"type":"done"} if persisted else {"type":"error","code":"accounting_unavailable"})
    asyncio.run(run())
    assert len(calls)==3 and len(events)==1 and len(releases)==1
    assert events[0]["requested_model"]=="fish-audio/s3-pro-free"
    assert "नमस्ते" not in str(events)


@pytest.mark.parametrize("counts,expected",[
    ({"daily":3,"active":1},"voice_owner_daily_limit"),
    ({"global_daily":12},"voice_service_daily_limit"),
    ({"active":1},"voice_owner_session_active"),
    ({"global_active":2},"voice_service_busy"),
    ({},"voice_admission_available"),
])
def test_voice_session_availability_safe_typed_reason(counts,expected):
    from unittest.mock import AsyncMock
    record={"daily":0,"active":0,"global_daily":0,"global_active":0,"retry_after":3600,**counts}
    db=SimpleNamespace(fetchrow=AsyncMock(return_value=record))
    result=asyncio.run(voice._session_availability(db,"owner-fixture"))
    assert result["code"]==expected
    assert result["available"] is (expected=="voice_admission_available")
    assert not set(result)&{"daily","active","global_daily","global_active"}
    assert db.fetchrow.await_args.args[1]=="owner-fixture"
    if expected.endswith("daily_limit"):
        with pytest.raises(HTTPException) as denied:voice._deny_session_admission(result,uuid4())
        assert denied.value.headers=={"Retry-After":"3600"} and denied.value.status_code==429


@pytest.mark.parametrize("environment,owner_override,service_override,expected",[
    ("production",None,None,"voice_admission_available"),
    ("production","6","24","voice_owner_daily_limit"),
    ("production","0","24","voice_service_daily_limit"),
    ("production","bad","-1","voice_owner_daily_limit"),
    ("staging","0","0","voice_owner_daily_limit"),
])
def test_daily_voice_starts_are_operator_policy(monkeypatch,environment,owner_override,service_override,expected):
    from unittest.mock import AsyncMock
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME",environment)
    for key,val in [("DRAGONZPYDER_VOICE_OWNER_DAILY_SESSIONS",owner_override),("DRAGONZPYDER_VOICE_SERVICE_DAILY_SESSIONS",service_override)]:
        if val is None:monkeypatch.delenv(key,raising=False)
        else:monkeypatch.setenv(key,val)
    counts={"daily":7,"global_daily":30,"active":0,"global_active":0,"retry_after":42}
    db=SimpleNamespace(fetchrow=AsyncMock(return_value=counts))
    assert asyncio.run(voice._session_availability(db,"owner-fixture"))["code"]==expected
    if expected=="voice_admission_available":
        counts["active"]=1
        assert asyncio.run(voice._session_availability(db,"owner-fixture"))["code"]=="voice_owner_session_active"
        counts.update(active=0,global_active=2)
        assert asyncio.run(voice._session_availability(db,"owner-fixture"))["code"]=="voice_service_busy"
