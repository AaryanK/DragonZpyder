"""Finite workflow connector grants: owner, policy, expiry and execution fencing."""
import asyncio
from datetime import datetime,timedelta,timezone
import json,os,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_durable_grants as grants
from agent_platform.mcp_connections import ConnectionDenied,ReviewedProvider
from agent_platform import native_workflows as native


def provider():
    return ReviewedProvider.parse({"provider_id":"example","mcp_url":"https://example.com/mcp",
        "issuer":"https://example.com","readonly_tools":["lookup","list"],"scheduled_tools":["lookup","list"],
        "requested_scopes":["read"],"client_id":"test"})


def fixture(monkeypatch):
    monkeypatch.setattr(grants,"require_gate",lambda:None)
    monkeypatch.setenv("DRAGONZPYDER_MCP_DURABLE_GRANTS_ENABLED","1")
    p=provider()
    monkeypatch.setattr(grants,"reviewed_providers",lambda:{"example":p})
    owner,goal,alias="owner",uuid4(),"c"+"a"*30
    plan=native.WorkflowPlan(objective="Read a report",phases=[native.WorkflowPhase(id="read",
        objective="Read one record",expected_answer="ok")],conversation_id=uuid4(),request_id=uuid4(),
        mcp_connection_ids=[alias])
    frozen=native.validate_plan(plan)
    row={"goal_id":goal,"owner_id":owner,"session_hash":"original","state":"active",
         "next_sequence":0,"cancel_requested":False,"plan":frozen,"plan_sha256":native.plan_digest(frozen)}
    record={"connection_id":alias,"provider_id":"example","label":"Example","scopes":["read"],"status":"active"}
    manager=SimpleNamespace(list_connections=AsyncMock(return_value=[record]))
    return row,record,manager


def test_grant_review_exact_plan_and_live_policy(monkeypatch):
    row,record,manager=fixture(monkeypatch)
    async def run():
        preview=await grants.review(manager,"owner",row)
        assert preview["accounts"][0]["tool_names"]==["list","lookup"]
        assert preview["review_digest"]==grants.digest({k:v for k,v in preview.items() if k not in ("review_digest","max_expiry_hours")})
        policy={**preview["accounts"][0],"tool_names":["lookup"]}
        await grants.verify_connector(manager,"owner",policy)
        record["scopes"]=["read","write"]
        with pytest.raises(ConnectionDenied):
            await grants.verify_connector(manager,"owner",policy)
        row["state"]="inflight"
        with pytest.raises(ConnectionDenied):
            await grants.review(manager,"owner",row)
    asyncio.run(run())


def test_session_independent_but_not_owner_or_expiry_independent(monkeypatch):
    row,record,manager=fixture(monkeypatch)
    original=AsyncMock()
    identity=AsyncMock()
    monkeypatch.setattr(native,"verify_authority",original)
    monkeypatch.setattr(grants,"verify_identity",identity)
    async def run():
        assert await grants.verify_authority(row,"owner",row["goal_id"]) is None
        original.assert_awaited_once_with("owner","original")
        account=grants.account_policy(record,provider(),["lookup"])
        payload={"version":1,"owner_id":"owner","goal_id":str(row["goal_id"]),
                 "plan_sha256":row["plan_sha256"],"accounts":[account]}
        row.update(connector_grant=payload,connector_grant_sha256=grants.digest(payload),
                   connector_grant_expires_at=datetime.now(timezone.utc)+timedelta(hours=1))
        assert await grants.verify_authority(row,"owner",row["goal_id"])==payload
        identity.assert_awaited_once_with("owner")
        assert original.await_count==1
        with pytest.raises(ConnectionDenied):
            await grants.verify_authority(row,"other",row["goal_id"])
        row["connector_grant_expires_at"]=datetime.now(timezone.utc)-timedelta(seconds=1)
        with pytest.raises(ConnectionDenied):
            await grants.verify_authority(row,"owner",row["goal_id"])
        assert original.await_count==1
        row["connector_grant_expires_at"]=datetime.now(timezone.utc)+timedelta(hours=1)
        monkeypatch.delenv("DRAGONZPYDER_MCP_DURABLE_GRANTS_ENABLED")
        with pytest.raises(ConnectionDenied):
            await grants.verify_authority(row,"owner",row["goal_id"])
        assert original.await_count==1
    asyncio.run(run())


@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="requires isolated workflow PostgreSQL")
def test_postgres_approval_fence_and_revocation(monkeypatch):
    import asyncpg
    row,record,manager=fixture(monkeypatch)
    row["owner_id"]="grant-test-"+uuid4().hex
    async def run():
        pool=await asyncpg.create_pool(os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"],min_size=1,max_size=4)
        root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        goal,owner=row["goal_id"],row["owner_id"]
        try:
            async with pool.acquire() as db:
                await db.execute((root/"20261126_native_workflows.sql").read_text())
                await db.execute((root/"20261205_mcp_durable_grants.sql").read_text())
                await db.execute("""INSERT INTO dz_native_workflows(goal_id,owner_id,session_hash,request_id,conversation_id,
                    plan,plan_sha256,ceiling_usd,state) VALUES($1,$2,$3,$4,$5,$6::jsonb,$7,0.5,'active')""",
                    goal,owner,"original",uuid4(),uuid4(),json.dumps(row["plan"]),row["plan_sha256"])
            preview=await grants.review(manager,owner,row)
            req=grants.ApproveGrant(review_digest=preview["review_digest"],expiry_hours=1,
                selections=[{"connection_id":record["connection_id"],"tool_names":["lookup"]}])
            async def approve(who=owner):
                async with pool.acquire() as db:
                    return await grants.approve(db,manager,who,goal,req,AsyncMock())
            with pytest.raises(ConnectionDenied):
                await approve("other")
            async with pool.acquire() as db:
                async with db.transaction():
                    await db.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,0))","dz-native-workflow:"+str(goal))
                    with pytest.raises(ConnectionDenied):
                        await approve()
            results=await asyncio.gather(approve(),approve(),return_exceptions=True)
            assert sum(isinstance(r,dict) for r in results)==1
            assert sum(isinstance(r,ConnectionDenied) for r in results)==1
            async with pool.acquire() as db:
                saved=await db.fetchrow("SELECT * FROM dz_native_workflows WHERE goal_id=$1",goal)
                assert grants.checked_grant(saved,owner,goal)["accounts"][0]["tool_names"]==["lookup"]
                assert (await grants.revoke(db,owner,goal))["state"]=="cancelled"
                saved=await db.fetchrow("SELECT * FROM dz_native_workflows WHERE goal_id=$1",goal)
                with pytest.raises(ConnectionDenied):
                    grants.checked_grant(saved,owner,goal)
        finally:
            async with pool.acquire() as db:
                await db.execute("DELETE FROM dz_native_workflows WHERE goal_id=$1",goal)
            await pool.close()
    asyncio.run(run())
