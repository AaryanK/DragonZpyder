"""Offline Hatchet adapter tests; no provider calls or paid inference."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from agent_platform import hatchet_cron as cron
from agent_platform import native_workflows as native
from agent_platform.execution_contract import explicit_cron_intent,explicit_cron_grant


@pytest.mark.parametrize("prompt,expected",[
    ("Create a cron job for 3 runs over 7 days", (3,7)),
    ("Create a recurring workflow every morning for 10 runs over 30 days", (10,30)),
    ("Create a recurring workflow every morning", None),
    ("Create a cron job for 11 runs over 7 days", None),
    ("Create a cron job for 3 runs over 31 days", None),
    ("Explain how to create a cron job for 3 runs over 7 days", None),
])
def test_explicit_grant(prompt,expected):
    assert explicit_cron_grant(prompt)==expected


def test_recurrence_is_distinct_from_finite_work():
    assert explicit_cron_intent("Create a workflow to check prices every day")
    assert not explicit_cron_intent("Create a workflow to review every file")
    assert not explicit_cron_intent("Do not create a recurring workflow")


def test_expression_envelope_does_not_calculate_schedule():
    assert cron.expression_envelope("0  9 * * 1-5")=="0 9 * * 1-5"
    assert cron.expression_envelope("*/15 * * * *")=="*/15 * * * *"
    for bad in ("@daily","0 9 * * * *","0 9 * * MON","0 9 * * *; delete"):
        with pytest.raises(ValueError):
            cron.expression_envelope(bad)


def test_occurrence_id_is_based_on_hatchet_run():
    subscription,run=uuid4(),uuid4()
    assert cron.occurrence_request_id(subscription,run)==cron.occurrence_request_id(subscription,run)
    assert cron.occurrence_request_id(subscription,run)!=cron.occurrence_request_id(subscription,uuid4())
    assert cron.occurrence_request_id(subscription,run)!=cron.occurrence_request_id(uuid4(),run)


class MemoryDB:
    def __init__(self):
        self.row=None
        self.runs={}
        self.goal_state="completed"
    @asynccontextmanager
    async def transaction(self):
        yield
    async def fetchval(self,sql,*args):
        if "pg_try_advisory_lock" in sql:
            return True
        if "count(*)" in sql:
            return 0
        if "SELECT state FROM dz_native_workflows" in sql:
            return self.goal_state
        raise AssertionError(sql)
    async def fetchrow(self,sql,*args):
        if "SELECT state,goal_id FROM dz_native_cron_runs" in sql:
            return self.runs.get(args[1])
        if "SELECT * FROM dz_native_crons" in sql:
            if self.row is None:
                return None
            if "owner_id=$1 AND id=$2" in sql:
                return self.row if self.row["owner_id"]==args[0] and self.row["id"]==args[1] else None
            if "id=$1 AND owner_id=$2" in sql:
                return self.row if self.row["id"]==args[0] and self.row["owner_id"]==args[1] else None
            return self.row if self.row["id"]==args[0] else None
        if "SET provider_id=$2,state='active'" in sql:
            self.row.update(provider_id=args[1],state="active")
            return self.row
        if "SET state='cancelled'" in sql:
            if self.row["owner_id"]!=args[0] or self.row["id"]!=args[1]:
                return None
            self.row["state"]="cancelled"
            return self.row
        if "SET state='uncertain'" in sql:
            self.row["state"]="uncertain"
            return self.row
        raise AssertionError(sql)
    async def execute(self,sql,*args):
        if "pg_advisory" in sql:
            return
        if "INSERT INTO dz_native_crons" in sql:
            cid,owner,session,rid,plan,expr,expiry,cap=args
            self.row=dict(id=cid,owner_id=owner,session_hash=session,request_id=rid,
                          plan=plan,expression=expr,provider_id=None,state="preparing",
                          expires_at=expiry,max_runs=cap,claimed_runs=0,last_goal_id=None)
        elif "INSERT INTO dz_native_cron_runs" in sql:
            self.runs[args[1]]=dict(state="claimed",goal_id=args[2])
        elif "claimed_runs=claimed_runs+1" in sql:
            self.row["claimed_runs"]+=1
            self.row["last_goal_id"]=args[1]
        elif "UPDATE dz_native_cron_runs SET state" in sql:
            self.runs[args[1]]["state"]=args[2]
        elif "SET state='exhausted'" in sql:
            self.row["state"]="exhausted"
        elif "SET state='uncertain'" in sql:
            self.row["state"]="uncertain"
        elif "SET state='revoked'" in sql:
            self.row["state"]="revoked"
        elif "SET state=$2" in sql:
            self.row["state"]=args[1]
        else:
            raise AssertionError(sql)


@pytest.fixture
def fixture(monkeypatch):
    db=MemoryDB()
    @asynccontextmanager
    async def db_factory():
        yield db
    monkeypatch.setattr(native,"_conversation_db",db_factory)
    monkeypatch.setattr(cron,"require_ready",lambda:None)
    monkeypatch.setattr(native,"verify_authority",AsyncMock())
    monkeypatch.setattr(native,"_require_conversation",AsyncMock())
    provider_id=uuid4()
    sdk_create=AsyncMock(return_value=SimpleNamespace(metadata=SimpleNamespace(id=str(provider_id))))
    sdk_delete=AsyncMock()
    import hatchet_sdk
    monkeypatch.setattr(hatchet_sdk,"Hatchet",lambda:SimpleNamespace(cron=SimpleNamespace(aio_delete=sdk_delete)))
    monkeypatch.setattr(cron,"make_cron_task",lambda _:SimpleNamespace(aio_create_cron=sdk_create))
    monkeypatch.setattr(native,"schedule",AsyncMock(return_value={"state":"scheduled"}))
    plan=native.WorkflowPlan(objective="Return test answer",conversation_id=uuid4(),request_id=uuid4(),
         phases=[native.WorkflowPhase(id="test",objective="Say hello",expected_answer="hello")])
    return db,plan,provider_id,sdk_create,sdk_delete


def test_native_cron_create_dispatch_replay_and_cancel(fixture):
    db,plan,provider_id,sdk_create,sdk_delete=fixture
    async def scenario():
        result=await cron.create(owner="owner",session_hash="session",plan=plan,
                                 expression="0 9 * * *",max_runs=3,days=7)
        assert result["state"]=="active"
        assert result["hatchet_cron_id"]==str(provider_id)
        cid=db.row["id"]
        assert sdk_create.await_args.kwargs["expression"]=="0 9 * * *"
        assert sdk_create.await_args.kwargs["input"].cron_id==cid
        await cron.create(owner="owner",session_hash="session",plan=plan,
                          expression="0 9 * * *",max_runs=3,days=7)
        assert sdk_create.await_count==1
        first=uuid4()
        result=await cron.dispatch(cid,first,None)
        assert result["state"]=="scheduled"
        assert await cron.dispatch(cid,first,None)==result
        assert native.schedule.await_count==1
        assert native.schedule.await_args.kwargs["plan"].request_id==cron.occurrence_request_id(cid,first)
        assert native.schedule.await_args.kwargs["trigger_fired"] is True
        with pytest.raises(Exception) as e:
            await cron.cancel("other-owner",cid)
        assert e.value.status_code==404
        assert sdk_delete.await_count==0
        result=await cron.cancel("owner",cid)
        assert result["state"]=="cancelled"
        assert result["hatchet_delete_confirmed"]
        sdk_delete.assert_awaited_once_with(cron_id=str(provider_id))
        assert (await cron.dispatch(cid,uuid4(),None))["state"]=="cancelled"
        assert native.schedule.await_count==1
    asyncio.run(scenario())


def test_native_cron_run_cap(fixture):
    db,plan,provider_id,sdk_create,sdk_delete=fixture
    async def scenario():
        await cron.create(owner="owner",session_hash="session",plan=plan,
                          expression="*/5 * * * *",max_runs=1,days=7)
        cid=db.row["id"]
        assert (await cron.dispatch(cid,uuid4(),None))["state"]=="scheduled"
        assert db.row["state"]=="exhausted"
        assert (await cron.dispatch(cid,uuid4(),None))["state"]=="exhausted"
        assert native.schedule.await_count==1
    asyncio.run(scenario())

def test_permanent_cron_real_manual_occurrences_and_revocation(fixture):
    db,plan,provider_id,sdk_create,sdk_delete=fixture
    async def scenario():
        result=await cron.create(owner="owner",session_hash="session",plan=plan,
                                 expression="*/5 * * * *",max_runs=None,days=None)
        assert result["expires_at"] is None and result["max_runs"] is None
        cid=db.row["id"]
        request=uuid4()
        with pytest.raises(Exception) as denied:
            await cron.run_now("other",cid,request,None)
        assert denied.value.status_code==404
        native.schedule.assert_not_awaited()
        first=await cron.run_now("owner",cid,request,None)
        assert first["state"]=="scheduled"
        assert first==await cron.run_now("owner",cid,request,None)
        for _ in range(11):
            assert (await cron.dispatch(cid,uuid4(),None))["state"]=="scheduled"
        assert native.schedule.await_count==12 and db.row["claimed_runs"]==12
        assert db.row["state"]=="active"
        native.verify_authority.assert_awaited_with("owner","session",allow_expired=True)
        assert native.schedule.await_args.kwargs["trigger_grant_kind"]=="cron"
        native.verify_authority.side_effect=PermissionError("revoked")
        assert (await cron.dispatch(cid,uuid4(),None))["state"]=="revoked"
        assert native.schedule.await_count==12
        sdk_delete.assert_awaited_once()
    asyncio.run(scenario())
