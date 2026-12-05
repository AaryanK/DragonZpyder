"""External webhook signature, source selection and delivery fences."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timezone
import hashlib,hmac,json,os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

from agent_platform import external_event_ingress as ingress
from agent_platform import event_registry as registry
from agent_platform import hatchet_library_events as events
from agent_platform import native_workflows as native


def enabled(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_EXTERNAL_WEBHOOKS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_EXTERNAL_WEBHOOK_KEY_HEX","12"*32)
    monkeypatch.setattr(events,"ready",lambda:True)


def sign(source,body,stamp="1800000000"):
    return "sha256="+hmac.new(ingress.source_secret(source).encode("ascii"),
        ingress.signing_bytes(source,stamp,body),hashlib.sha256).hexdigest()


def test_source_specific_signature_expiry_and_strict_body(monkeypatch):
    enabled(monkeypatch)
    source,delivery=uuid4(),uuid4()
    raw=json.dumps({"delivery_id":str(delivery)}).encode()
    sig=sign(source,raw)
    ingress.authenticate(source,"1800000000",sig,raw,now=1800000000)
    assert ingress.parse_delivery(raw)==delivery
    for sid,stamp,signature,body,now in [
        (uuid4(),"1800000000",sig,raw,1800000000),
        (source,"1800000000",sig,raw,1800000301),
        (source,"1800000000",sig,raw+b" ",1800000000),
        (source,"1800000000","sha256="+"0"*64,raw,1800000000)]:
        with pytest.raises(HTTPException):
            ingress.authenticate(sid,stamp,signature,body,now=now)
    for body in (b'{}',json.dumps({"delivery_id":str(delivery),"owner_id":"other"}).encode(),
                ('{"delivery_id":"'+str(delivery)+'","delivery_id":"'+str(delivery)+'"}').encode()):
        with pytest.raises(HTTPException):
            ingress.parse_delivery(body)
    assert ingress.source_secret(source)!=ingress.source_secret(uuid4())
    assert "external.webhook.received" not in {e["type"] for e in registry.discover()}


def test_exact_source_required():
    sid=uuid4()
    good={"field":"source_id","op":"eq","value":str(sid)}
    assert ingress.exact_source_filter([good])==sid
    for filters in ([],[good,good],[{**good,"op":"ne"}],[{**good,"value":"guess"}]):
        with pytest.raises(ValueError):
            ingress.exact_source_filter(filters)


@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="requires isolated PostgreSQL")
def test_postgres_source_scope_replay_and_revocation(monkeypatch):
    import asyncpg
    enabled(monkeypatch)
    owner="webhook-test-"+uuid4().hex
    async def run():
        pool=await asyncpg.create_pool(os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"],min_size=1,max_size=4)
        @asynccontextmanager
        async def db_factory():
            async with pool.acquire() as db:
                yield db
        monkeypatch.setattr(native,"_conversation_db",db_factory)
        root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        source=None
        try:
            async with pool.acquire() as db:
                await db.execute((root/"20261205_external_event_sources.sql").read_text())
                await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_subscriptions (
                    id uuid PRIMARY KEY, owner_id text NOT NULL, session_hash text,
                    request_id uuid NOT NULL, plan jsonb NOT NULL,event_type text NOT NULL,filters jsonb NOT NULL,
                    include_event_file boolean NOT NULL DEFAULT FALSE,state text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now(),activated_at timestamptz,
                    expires_at timestamptz NOT NULL,event_id uuid,goal_id uuid,UNIQUE(owner_id,request_id))""")
                await db.execute("""CREATE TABLE IF NOT EXISTS dz_event_outbox (
                    event_id uuid PRIMARY KEY,owner_id text NOT NULL,event_type text NOT NULL,
                    subject uuid NOT NULL,data jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                    sent_at timestamptz,retry_at timestamptz NOT NULL DEFAULT now(),attempts integer NOT NULL DEFAULT 0)""")
            from uuid import UUID
            created=await ingress.create_source(owner,ingress.SourceInput(label="Test publisher",event_name="repo.changed"))
            source=UUID(created["source_id"])
            assert "signing_secret" in created
            assert "signing_secret" not in (await ingress.list_sources(owner))[0]
            assert await ingress.list_sources("other")==[]
            found=await events.discover_owned(owner,"repo.changed")
            assert found[0]["source_id"]==str(source)
            filters=[created["required_filter"]]
            async with pool.acquire() as db:
                with pytest.raises(ValueError):
                    await ingress.validate_source(db,"other",filters)
            first=uuid4()
            assert (await ingress.accept(source,first))["event_queued"] is False
            async with pool.acquire() as db:
                await db.execute("""INSERT INTO dz_event_subscriptions(id,owner_id,request_id,plan,event_type,filters,state,activated_at,expires_at)
                    VALUES($1,$2,$3,'{}'::jsonb,$4,$5::jsonb,'active',now(),now()+interval '1 hour')""",
                    uuid4(),owner,uuid4(),ingress.EVENT_TYPE,json.dumps(filters))
            assert (await ingress.accept(source,first))["state"]=="duplicate"
            second=uuid4()
            results=await asyncio.gather(ingress.accept(source,second),ingress.accept(source,second))
            assert sorted(r["state"] for r in results)==["accepted","duplicate"]
            assert sum(r.get("event_queued",False) for r in results)==1
            async with pool.acquire() as db:
                rows=await db.fetch("SELECT * FROM dz_event_outbox WHERE owner_id=$1",owner)
                assert len(rows)==1 and rows[0]["subject"]==source
                assert json.loads(rows[0]["data"])=={"source_id":str(source),"event_name":"repo.changed"}
            with pytest.raises(HTTPException):
                await ingress.revoke_source("other",source)
            await ingress.revoke_source(owner,source)
            with pytest.raises(HTTPException):
                await ingress.accept(source,uuid4())
            async with pool.acquire() as db:
                assert await db.fetchval("SELECT state FROM dz_event_subscriptions WHERE owner_id=$1",owner)=="cancelled"
        finally:
            async with pool.acquire() as db:
                await db.execute("DELETE FROM dz_event_subscriptions WHERE owner_id=$1",owner)
                await db.execute("DELETE FROM dz_event_outbox WHERE owner_id=$1",owner)
                if source:
                    await db.execute("DELETE FROM dz_external_event_deliveries WHERE source_id=$1",source)
                    await db.execute("DELETE FROM dz_external_event_sources WHERE id=$1",source)
            await pool.close()
    asyncio.run(run())
