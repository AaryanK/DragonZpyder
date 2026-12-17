import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import fish_voice_policy as policy
from agent_platform.fish_voice_discussion import discussion_request
from agent_platform.fish_realtime_protocol import asr_config


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","test")
    monkeypatch.setenv("DRAGONZPYDER_FISH_ENHANCED_EVALUATION","1")
    monkeypatch.setenv("DRAGONZPYDER_FISH_OWNER_DAILY_MICROUSD","100000")
    monkeypatch.setenv("DRAGONZPYDER_FISH_GLOBAL_DAILY_MICROUSD","150000")


def test_explicit_fallback_not_automatic(enabled,monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FISH_BUFFERED_FALLBACK_EVALUATION","1")
    assert policy.select_route("auto",True)=="fish"
    with pytest.raises(HTTPException) as exc:
        policy.select_route("auto",False)
    assert exc.value.detail=={"code":"fish_recognition_unavailable","buffered_fallback":True}
    assert policy.select_route("buffered",False)=="buffered"
    monkeypatch.setenv("DRAGONZPYDER_FISH_BUFFERED_FALLBACK_EVALUATION","0")
    with pytest.raises(HTTPException):policy.select_route("buffered",False)


def test_natural_conversation_does_not_route_operational_requests():
    assert discussion_request("What is Fourier analysis?",working=True,automatic=True)
    assert discussion_request("Tell me more",history=[("prior","reply")],automatic=True)
    for instruction in ("Send the email","What is my account balance?","Check the latest repository status","Update the file"):
        assert discussion_request(instruction,working=True,automatic=True) is None


def test_language_auto_detection_and_adaptive_pause(enabled,monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FISH_VOCABULARY_JSON",'["DragonZpyder","MCP"]')
    config=asr_config(terms=policy.vocabulary())
    assert config["language_hints"]==[]
    assert config["context"]["terms"]==["DragonZpyder","MCP"]
    assert policy.pause_update(0)["turn_detection"]["silence_timeout_ms"]==5000
    assert policy.pause_update(7)["turn_detection"]["silence_timeout_ms"]==12000
    monkeypatch.setenv("DRAGONZPYDER_FISH_PRONUNCIATION_JSON",'{"MCP":"M C P"}')
    assert policy.pronunciation("MCP and MCPserver")=="M C P and MCPserver"


def test_concurrent_media_reservations_enforce_owner_and_global_cap(enabled):
    # A deliberately serialized mock implements the DB transaction boundary;
    # real PostgreSQL multi-replica qualification is a separate release gate.
    async def run():
        rows={};lock=asyncio.Lock()
        class DB:
            @asynccontextmanager
            async def transaction(self):
                async with lock:yield
            async def execute(self,sql,*args):
                assert "pg_advisory_xact_lock" in sql
            async def fetchrow(self,sql,owner):
                return {"total":sum(rows.values()),"personal":sum(v for k,v in rows.items() if k[0]==owner)}
            async def fetchval(self,sql,owner,session,event,operation,amount):
                key=(owner,session,event,operation)
                if key in rows:return None
                rows[key]=amount;return event
        @asynccontextmanager
        async def db():yield DB()
        sid=uuid4()
        async def charge(owner,amount):
            try:
                await policy.reserve(db,owner,sid,uuid4(),"speech",amount)
                return True
            except HTTPException as exc:
                assert exc.status_code==429
                return False
        assert sum(await asyncio.gather(charge("a",60000),charge("a",60000)))==1
        assert await charge("b",60000)
        assert not await charge("c",40000)
        assert sum(rows.values())==120000
    asyncio.run(run())


def test_reservation_estimate_and_invalid_caps(enabled,monkeypatch):
    assert policy.asr_reservation(300)==30500
    monkeypatch.setenv("DRAGONZPYDER_FISH_OWNER_DAILY_MICROUSD","500001")
    with pytest.raises(HTTPException):policy.limits()
