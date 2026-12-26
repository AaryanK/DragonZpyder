"""Provider-free privacy tests and disposable PostgreSQL lifecycle qualification."""
import asyncio
import os
from pathlib import Path
from uuid import uuid4
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from agent_platform import frontend_diagnostics as diag

def test_metadata_rejects_private_and_unbounded_fields():
    good={"ordinal":1,"stage":"render","elapsed_ms":12,"surface":"chat","shell":"legacy","theme":"light"}
    assert diag.BrowserEvent.model_validate(good).theme=="light"
    for field,value in [
        ("url","/app?conversation=PRIVATE"),("stack","password PRIVATE"),("surface","PRIVATE"),
        ("category","private error"),("shell","private"),("duration_ms",3600001),
        ("elapsed_ms",True),("ordinal",241),("request_id","private"),("message","private"),
        ("endpoint","/files/private"),("status_code",999)
    ]:
        with pytest.raises(ValidationError):
            diag.BrowserEvent.model_validate({**good,field:value})
    with pytest.raises(ValidationError):
        diag.EventBatch.model_validate({"session_id":uuid4(),"events":[good]*17})

def test_authenticated_route_fail_closed_and_redacted(monkeypatch):
    app=FastAPI();app.include_router(diag.router)
    calls=[]
    async def owner(request,*,changing):
        calls.append(changing)
        if request.headers.get("x-test-owner")!="synthetic":
            raise HTTPException(401)
        if changing and request.headers.get("x-test-csrf")!="synthetic":
            raise HTTPException(403)
        return "fixture-owner"
    monkeypatch.setattr(diag,"owner",owner)
    client=TestClient(app);base="/v2/personal/frontend-diagnostics"
    auth={"x-test-owner":"synthetic","x-test-csrf":"synthetic"}
    monkeypatch.setenv("DRAGONZPYDER_FRONTEND_DIAGNOSTICS_ENABLED","1")
    assert client.post(base+"/events",json={},headers={}).status_code==401
    assert client.post(base+"/events",json={},headers={"x-test-owner":"synthetic"}).status_code==403
    reject=client.post(base+"/events",json={"session_id":str(uuid4()),"events":[{"stage":"PRIVATE secret","ordinal":1,"elapsed_ms":1}]},headers=auth)
    assert reject.status_code==422 and "PRIVATE" not in reject.text
    assert client.post(base+"/events",content="x"*8193,headers=auth).status_code==413
    monkeypatch.delenv("DRAGONZPYDER_FRONTEND_DIAGNOSTICS_ENABLED")
    assert client.post(base+"/session",headers=auth).status_code==404
    assert client.put(base+"/consent",json={"enabled":True},headers=auth).status_code==404
    assert all(calls)

@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="disposable PostgreSQL required")
def test_pg_consent_owner_scope_correlation_dedup_and_retention(monkeypatch):
    import asyncpg
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    schema="frontend_diag_"+uuid4().hex
    root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
    own,foreign=uuid4(),uuid4()
    @asynccontextmanager
    async def connect():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("SET search_path TO "+schema)
            yield db
        finally:
            await db.close()
    def event(n,request):
        return dict(ordinal=n,stage="http",elapsed_ms=100,surface="chat",endpoint="chat_stream",
                    outcome="failed",status_code=503,duration_ms=21,request_id=request)
    async def run():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("CREATE SCHEMA "+schema)
            async with connect() as c:
                migration=(root/"20261226_frontend_diagnostics.sql").read_text()
                await c.execute(migration);await c.execute(migration)
                await c.execute("CREATE TABLE dz_first_party_chat_requests(owner_id text,request_id uuid,PRIMARY KEY(owner_id,request_id))")
                await c.execute("INSERT INTO dz_first_party_chat_requests VALUES('a',$1),('b',$2)",own,foreign)
                with pytest.raises(HTTPException) as denied:
                    await diag.create_session(c,"a")
                assert denied.value.status_code==403
                await diag.set_consent(c,"a",True);await diag.set_consent(c,"b",True)
                sid=await diag.create_session(c,"a");other=await diag.create_session(c,"b")
                batch=diag.EventBatch.model_validate({"session_id":sid,"events":[event(1,own),event(2,foreign)]})
                assert (await diag.append_batch(c,"a",batch))["accepted"]==2
                assert (await diag.append_batch(c,"a",batch))["accepted"]==0
                with pytest.raises(HTTPException) as exc:
                    await diag.append_batch(c,"b",batch)
                assert exc.value.status_code==404
                rows=await c.fetch(diag.SESSION_EVENTS,sid)
                assert len(rows)==2 and rows[0]["request_id"]==own and rows[1]["request_id"] is None
                assert len(await c.fetch(diag.REQUEST_EVENTS,own))==1
                assert not await c.fetch(diag.REQUEST_EVENTS,foreign)
                assert not await c.fetch(diag.SESSION_EVENTS,other)
                # Revocation removes every retained observation and blocks the old session.
                await diag.set_consent(c,"a",False)
                assert not await c.fetch(diag.SESSION_EVENTS,sid)
                with pytest.raises(HTTPException):
                    await diag.append_batch(c,"a",batch)
                await diag.set_consent(c,"a",True)
                with pytest.raises(HTTPException) as expired:
                    await diag.append_batch(c,"a",batch)
                assert expired.value.status_code==404
                assert len(await c.fetch(diag.SESSION_ROWS,None))==1
                await c.execute("UPDATE dz_frontend_diagnostic_sessions SET created_at=now()-interval '8 days'")
                assert not await c.fetch(diag.SESSION_ROWS,None)
            await diag.prune_frontend_diagnostics(connect)
            async with connect() as c:
                assert await c.fetchval("SELECT count(*) FROM dz_frontend_diagnostic_sessions")==0
                assert await c.fetchval("SELECT count(*) FROM dz_first_party_chat_requests")==2
        finally:
            await db.execute("DROP SCHEMA "+schema+" CASCADE");await db.close()
    asyncio.run(run())
