"""Owner-only normal-chat administrator telemetry isolation and revocation."""
import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from agent_platform import native_admin, first_party_chat as chat

OWNER="native-owner"
COOKIE="s"*43
TOKEN="t"*48

@pytest.mark.parametrize("prompt,expected",[
    ("Hello",False),("Create a DragonZpyder workflow for me",False),("Show me my token usage",False),
    ("What are my failed requests?",False),("How many active users are there?",True),
    ("What happened to failed requests today?",True),("Show platform tool failures and cost",True),
    ("Inspect request 8b45ac4c-168a-4043-8eed-652765b2dd35",True),
])
def test_intent_gate(prompt,expected):
    assert native_admin.admin_intent(prompt) is expected

def test_exact_opt_in_native_cookie_current_role_and_revoke(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID",OWNER)
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",TOKEN)
    calls=[];allowed=True
    def handler(req):
        calls.append(req)
        assert str(req.url)==native_admin._ROLE_URL
        assert req.headers["authorization"]=="Bearer "+TOKEN
        assert req.headers["cookie"]=="__Host-dz_identity="+COOKIE
        return httpx.Response(200,json={"actor":native_admin._actor(OWNER)}) if allowed else httpx.Response(403)
    async def check():
        nonlocal allowed
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            request=SimpleNamespace(headers={},cookies={"__Host-dz_identity":COOKIE},app=SimpleNamespace(state=SimpleNamespace(http=http)))
            live=AsyncMock()
            with pytest.raises(PermissionError):
                await native_admin.authorize(request,"other-account",live)
            request.headers={"authorization":"Bearer dzv_bridge"}
            with pytest.raises(PermissionError):
                await native_admin.authorize(request,OWNER,live)
            assert not calls and not live.await_count
            request.headers={}
            assert await native_admin.authorize(request,OWNER,live)==native_admin._actor(OWNER)
            allowed=False
            with pytest.raises(PermissionError):
                await native_admin.authorize(request,OWNER,live)
            assert len(calls)==2 and live.await_count==2
            monkeypatch.delenv("DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID")
            with pytest.raises(PermissionError):
                await native_admin.authorize(request,OWNER,live)
            assert len(calls)==2
    asyncio.run(check())

def test_native_admin_tool_schema_and_every_read_rechecks_role(monkeypatch):
    from agent_platform.surfaces.admin import ADMIN_READ_CONTEXT, AdminReadContext, build_admin_surface_tools
    from agent_platform.surfaces import SURFACES
    import admin_evidence
    read=AsyncMock(return_value={"view":"errors","sources":{"failures":{"state":"available","rows":[{"count":3}]}}})
    monkeypatch.setattr(admin_evidence,"evidence",read)
    async def check():
        assert not SURFACES.recognizes("dragonzpyder","admin")
        assert not SURFACES.recognizes("external","admin")
        with pytest.raises(PermissionError):build_admin_surface_tools()
        guard=AsyncMock()
        ctx=AdminReadContext(None,None,"a"*24,authorize=guard,native_read_only=True)
        state=ADMIN_READ_CONTEXT.set(ctx)
        try:
            tools={t.name:t for t in build_admin_surface_tools()}
            assert set(tools)=={"surface_admin_evidence","surface_admin_usage","surface_admin_model_calls","surface_admin_operations"}
            result=await tools["surface_admin_evidence"].ainvoke({"view":"errors"})
            assert result["data"]["sources"]["failures"]["rows"][0]["count"]==3
            assert guard.await_count==2 and read.await_count==1
            guard.side_effect=PermissionError("revoked")
            assert (await tools["surface_admin_evidence"].ainvoke({"view":"errors"}))["state"]=="unavailable"
            assert read.await_count==1
            guard.side_effect=[None,PermissionError("revoked during read")]
            assert (await tools["surface_admin_evidence"].ainvoke({"view":"errors"}))["state"]=="unavailable"
            assert read.await_count==2
            assert len(ctx.completed_evidence)==1
        finally:ADMIN_READ_CONTEXT.reset(state)
    asyncio.run(check())

def test_authenticated_chat_and_voice_return_live_admin_summary_but_persist_safe_receipt(monkeypatch):
    import agent_platform.admin_assistant as assistant
    from agent_platform import conversation_titles, hatchet_library_events
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID",OWNER)
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",TOKEN)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    monkeypatch.setattr(chat,"_owner",AsyncMock(return_value=OWNER))
    monkeypatch.setattr(hatchet_library_events,"ready",lambda:False)
    ordinary=AsyncMock(return_value={"message":"ordinary result","status":"completed"})
    monkeypatch.setattr(chat,"_execute_chat",ordinary)
    submitted=[]
    async def investigate(req,ledger,actor,question,history,*,native_authorize,native_origin):
        assert actor==native_admin._actor(OWNER) and history==[]
        assert await native_authorize()==actor
        submitted.append((question,native_origin))
        return {"request_id":str(native_origin[1]),"answer":"Recorded failures: 3; requests: 9.",
                "status":"completed","archived":True,"admin_reads":1,"sources":[{"label":"errors"}]}
    monkeypatch.setattr(assistant,"investigate",investigate)
    class DB:
        rows={}
        async def fetchval(self,sql,*args):
            if "INSERT INTO dz_first_party_chat_requests" in sql:
                owner,rid,fingerprint,cid,admission=args
                if (owner,rid) in self.rows:return None
                self.rows[(owner,rid)]={"request_id":rid,"fingerprint":fingerprint,"conversation_id":cid,"status":"accepted",
                                      "response":None,"objective_admission":admission}
                return rid
            if "pg_try_advisory_lock" in sql:return True
            if "cancel_requested" in sql:return False
            return None
        async def execute(self,sql,*args):
            if "status='completed'" in sql:
                owner,rid,response=args
                self.rows[(owner,rid)].update(status="completed",response=response)
            return "OK"
        async def fetchrow(self,sql,*args):
            return self.rows.get(tuple(args[:2]))
    db=DB()
    @asynccontextmanager
    async def factory():yield db
    monkeypatch.setattr(chat,"_conversation_db",factory)
    calls=[]
    def role(req):
        calls.append(req)
        return httpx.Response(200,json={"actor":native_admin._actor(OWNER)})
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(role)) as http:
            request=SimpleNamespace(headers={},cookies={"__Host-dz_identity":COOKIE},app=SimpleNamespace(state=SimpleNamespace(http=http)))
            await chat._chat_owned(chat.ChatInput(message="Hello",request_id=uuid4()),request,OWNER)
            assert not calls and ordinary.await_count==1
            for modality in ("text","voice"):
                rid=uuid4()
                payload=chat.ChatInput(message="Show platform failed requests and cost",request_id=rid,interaction_modality=modality)
                result=await chat._chat_owned(payload,request,OWNER,**({"authority":AsyncMock()} if modality=="voice" else {}))
                assert result["message"]=="Recorded failures: 3; requests: 9."
                saved=json.loads(db.rows[(OWNER,rid)]["response"])
                assert "Recorded failures" not in saved["message"] and saved["admin_report_archived"]
                assert db.rows[(OWNER,rid)]["objective_admission"] is None
                replay=await chat._chat_owned(payload,request,OWNER,**({"authority":AsyncMock()} if modality=="voice" else {}))
                assert replay["message"]==saved["message"]
            assert len(submitted)==2 and ordinary.await_count==1
            before=len(calls)
            denied=await chat._chat_owned(chat.ChatInput(message="Platform telemetry",request_id=uuid4()),request,"other")
            assert denied["termination_reason"]=="admin_access_denied" and len(calls)==before and len(submitted)==2
    asyncio.run(check())


def test_buffered_voice_reads_exact_admin_archive_only_with_live_role(monkeypatch):
    from fastapi import HTTPException
    from fastapi.responses import Response
    from agent_platform import openrouter_voice as voice, fish_voice_policy
    import admin_records
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_ADMIN_OWNER_ID",OWNER)
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",TOKEN)
    rid=uuid4(); sid=uuid4(); event=uuid4()
    saved=native_admin.receipt(uuid4(),report={"status":"completed","archived":True,"request_id":str(rid)})
    archive=AsyncMock(return_value={"report":{"answer":"Recorded failures: three.","admin_reads":1,"sources":[{"label":"errors"}]}})
    monkeypatch.setattr(admin_records,"investigations",archive)
    monkeypatch.setattr(voice,"voice_owner",AsyncMock(return_value=OWNER))
    monkeypatch.setattr(voice,"authority",AsyncMock(return_value={}))
    monkeypatch.setattr(fish_voice_policy,"route",AsyncMock(return_value="openrouter"))
    synth=AsyncMock(return_value=Response(content=b"ID3"+b"x"*30,media_type="audio/mpeg"))
    monkeypatch.setattr(voice,"gateway",synth)
    class DB:
        async def fetchrow(self,sql,*args):return {"response":saved}
        async def fetchval(self,sql,*args):return 0
    @asynccontextmanager
    async def factory():yield DB()
    monkeypatch.setattr(voice,"_conversation_db",factory)
    allowed=True
    async def check():
        nonlocal allowed
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"actor":native_admin._actor(OWNER)}) if allowed else httpx.Response(403))) as http:
            request=SimpleNamespace(headers={},cookies={"__Host-dz_identity":COOKIE},app=SimpleNamespace(state=SimpleNamespace(http=http)))
            audio=await voice.speech(sid,event,0,request)
            assert audio.body.startswith(b"ID3")
            assert archive.await_args.args==(native_admin._actor(OWNER),rid)
            assert synth.await_args.args[2]["input"]=="Recorded failures: three."
            assert "Recorded failures" not in saved["message"]
            allowed=False
            with pytest.raises(HTTPException) as denied:
                await voice.speech(sid,event,0,request)
            assert denied.value.status_code==403 and synth.await_count==1 and archive.await_count==1
            allowed=True;request.headers={"authorization":"Bearer dzv_bridge"}
            with pytest.raises(HTTPException) as bridge:
                await voice.speech(sid,event,0,request)
            assert bridge.value.status_code==403 and synth.await_count==1
    asyncio.run(check())
