"""Tests for bounded, read-only evidence views."""
import asyncio
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from admin_evidence import _read, _safe, REQUEST, WORKFLOWS


def test_serialization_and_truncation():
    ident = uuid4()
    now = datetime.now(timezone.utc)
    report = _safe([{"id": ident, "when": now, "missing": None}, {"id": uuid4()}], 1)
    assert report == {"state": "available", "rows": [
        {"id": str(ident), "when": now.isoformat(), "missing": None}], "truncated": True}


def test_missing_source_is_not_zero():
    @asynccontextmanager
    async def broken():
        raise RuntimeError("private connection details")
        yield
    result = asyncio.run(_read(broken, REQUEST, uuid4()))
    assert result == {"state": "unavailable", "rows": [], "truncated": False}


def test_reads_are_read_only_and_parameterized():
    ident = uuid4()
    class Connection:
        @asynccontextmanager
        async def transaction(self, *, readonly):
            assert readonly is True
            yield
        async def fetch(self, sql, *args):
            assert sql == REQUEST
            assert args == (ident,)
            return []
    @asynccontextmanager
    async def connect():
        yield Connection()
    assert asyncio.run(_read(connect, REQUEST, ident)) == {
        "state": "available", "rows": [], "truncated": False}


def test_sensitive_payloads_not_selected():
    assert "response," not in REQUEST
    assert "owner_id," not in REQUEST
    assert "failure_report IS NOT NULL" in WORKFLOWS
    assert "r.owner_id=w.owner_id" in WORKFLOWS


def test_tool_projection_is_bounded_and_excludes_raw_event_payload():
    from admin_evidence import TOOL_EVENTS, TOOL_SUMMARY, TOOL_COVERAGE
    assert "WHERE r.request_id=$1" in TOOL_EVENTS
    assert "LIMIT 513" in TOOL_EVENTS
    assert "LIMIT 1000" in TOOL_SUMMARY and "LIMIT 1000" in TOOL_COVERAGE
    assert "owner_id, request_id, call_id, tool" in TOOL_SUMMARY
    assert "returned AND NOT failed" in TOOL_SUMMARY
    assert "outcome_unconfirmed" in TOOL_SUMMARY
    assert "SELECT e.event" not in TOOL_EVENTS
    assert "at_snapshot_limit" in TOOL_COVERAGE


def test_admin_evidence_requires_admin_token_and_valid_filters(monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import admin_evidence
    admin, runtime = "A"*48, "R"*48
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN", admin)
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN", runtime)
    async def fake(ledger, view, request_id):
        return {"view": view, "request_id": str(request_id)}
    monkeypatch.setattr(admin_evidence, "evidence", fake)
    route = "/internal/admin/evidence"
    with TestClient(main.app) as client:
        assert client.get(route).status_code == 401
        assert client.get(route, headers={"authorization": "Bearer "+runtime}).status_code == 401
        headers = {"authorization": "Bearer "+admin}
        assert client.post(route, headers=headers).status_code == 405
        assert client.get(route+"?view=invalid", headers=headers).status_code == 400
        assert client.get(route+"?view=request&request_id=invalid", headers=headers).status_code == 400
        response = client.get(route+"?view=tools", headers=headers)
        assert response.status_code == 200
        assert response.json()["view"] == "tools"
        assert response.headers["cache-control"] == "no-store"


def test_real_postgres_tool_projection():
    import json
    import os
    import asyncpg
    import pytest
    from admin_evidence import TOOL_EVENTS, TOOL_SUMMARY, TOOL_COVERAGE
    dsn = os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db = await asyncpg.connect(dsn)
        request_id = uuid4()
        try:
            # Temporary table shadows public table on this isolated connection;
            # no mutation of any existing persistent schema or records.
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
                (owner_id text, request_id uuid, created_at timestamptz DEFAULT now(),
                 progress_events jsonb)""")
            events = [
                {"type":"tool_status","sequence":1,"id":"a","name":"search","status":"dispatched"},
                {"type":"tool_status","sequence":2,"id":"a","name":"search","status":"returned","elapsed_ms":50,"private":"do not expose"},
                {"type":"tool_status","sequence":3,"id":"b","name":"search","status":"failed","elapsed_ms":100},
                {"type":"tool_status","sequence":4,"id":"c","name":"search","status":"dispatched"},
                {"type":"plan_status","sequence":5,"items":[{"title":"private"}]},
            ]
            await db.execute("INSERT INTO dz_first_party_chat_requests(owner_id,request_id,progress_events) VALUES ($1,$2,$3::jsonb)",
                             "test",request_id,json.dumps(events))
            observed=await db.fetch(TOOL_EVENTS,request_id)
            assert len(observed)==4
            assert "private" not in str(observed)
            summary=await db.fetchrow(TOOL_SUMMARY)
            assert summary["observed_calls"]==3 and summary["dispatch_observed"]==2
            assert summary["returned"]==1 and summary["reported_failed"]==1
            assert summary["outcome_unconfirmed"]==1 and summary["timed_calls"]==2
            coverage=await db.fetchrow(TOOL_COVERAGE)
            assert coverage["sampled_requests"]==1 and coverage["with_tool_events"]==1
            await db.execute("INSERT INTO dz_first_party_chat_requests(owner_id,request_id,progress_events) VALUES ($1,$2,'[]')",
                             "other",request_id)
            assert not await db.fetch(TOOL_EVENTS,request_id)
        finally:
            await db.close()
    asyncio.run(scenario())


def test_callback_per_call_timing_is_bounded_and_private():
    from agent_platform.run_telemetry import RunTelemetry
    from langchain_core.messages import ToolMessage
    ticks=iter(range(0,10000000000,1000000))
    t=RunTelemetry(clock=lambda:next(ticks))
    for i in range(257):
        t.on_tool_start({"name":"mcp_read_private_account"},"secret arguments",run_id=str(i))
        t.on_tool_end(ToolMessage(name="mcp_read_private_account",tool_call_id=str(i),
                                 content="private payload"),run_id=str(i))
    r=t.snapshot(status="completed")
    assert r["tool_started"]==257 and len(r["call_observations"])==256
    assert r["call_observations_omitted"]==1
    assert r["call_observations"][0]["family"]=="mcp_capability"
    assert r["call_observations"][0]["duration_ms"]==1
    assert "private" not in str(r) and "secret" not in str(r)
    t.on_tool_start({"name":"web_search"},"",run_id="pending")
    assert t.snapshot(status="incomplete")["unfinished_callbacks"]==1


def test_real_postgres_operational_projections():
    import json
    import os
    import asyncpg
    import pytest
    from admin_evidence import (CALLBACK_RECEIPTS, CALLBACK_EVENTS, WORKFLOW_INVENTORY,
        WORKFLOW_RECENT, CRON_INVENTORY, CRON_RECENT, EVENT_OUTBOX, PRODUCT_ACTIVITY,
        PRODUCT_DAILY, PRODUCT_RETENTION, REQUEST_ATTENTION, WORKFLOWS,
        FAILED_CHAT, FAILED_CALLBACK_RECEIPTS, FAILED_CALLBACK_EVENTS, FAILURE_COVERAGE, FAILURE_GROUPS)
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        rid,cid,gid,cronid=uuid4(),uuid4(),uuid4(),uuid4()
        try:
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
              (owner_id text, request_id uuid, conversation_id uuid, status text, response jsonb,
               cancel_requested bool DEFAULT false, created_at timestamptz DEFAULT now(),
               updated_at timestamptz DEFAULT now(), progress_events jsonb DEFAULT '[]',failure_evidence jsonb);
              CREATE TEMP TABLE dz_native_workflows
              (goal_id uuid, owner_id text, request_id uuid, conversation_id uuid, state text,
               next_sequence int DEFAULT 0, cancel_requested bool DEFAULT false,
               created_at timestamptz DEFAULT now(),updated_at timestamptz DEFAULT now(),
               scheduled_wake_at timestamptz,capacity_wait_since timestamptz,
               capacity_retry_at timestamptz,failure_report jsonb,blocked_reason text);
              CREATE TEMP TABLE dz_native_workflow_phases
              (goal_id uuid,sequence int,report jsonb,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_native_crons
              (id uuid,state text,expires_at timestamptz,claimed_runs int,max_runs int,
               created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_native_cron_runs
              (cron_id uuid,run_id uuid,state text,goal_id uuid,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_event_outbox
              (event_type text,created_at timestamptz DEFAULT now(),sent_at timestamptz,
               retry_at timestamptz,attempts int);""")
            telemetry={"status":"completed","elapsed_ms":12.5,"model_started":1,"tool_started":1,
              "tool_failed":0,"unfinished_callbacks":0,"callback_observation_complete":True,
              "call_observations_omitted":0,"call_observations":[{"sequence":1,"kind":"tool",
              "family":"secret_dynamic_account","outcome":"returned","started_offset_ms":1.2,
              "duration_ms":3.4,"arguments":"private"}]}
            response=json.dumps({"status":"completed","execution_telemetry":telemetry,"message":"private"})
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,conversation_id,status,response,created_at)
                VALUES ('owner',$1,$2,'completed',$3::jsonb,now()-interval '9 days')""",rid,cid,response)
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,conversation_id,status,created_at,updated_at)
                VALUES ('owner',$1,$2,'accepted',now()-interval '8 days',now()-interval '8 days')""",uuid4(),cid)
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,conversation_id,status,created_at)
                VALUES ('owner',$1,$2,'uncertain',now()-interval '2 days')""",uuid4(),cid)
            await db.execute("""INSERT INTO dz_native_workflows
                (goal_id,owner_id,request_id,conversation_id,state,updated_at,failure_report)
                VALUES ($1,'owner',$2,$3,'inflight',now()-interval '21 minutes','{"private":true}'),
                       ($4,'other',$2,$3,'active',now(),null)""",gid,rid,cid,uuid4())
            await db.execute("INSERT INTO dz_native_workflow_phases(goal_id,sequence,report) VALUES ($1,0,$2::jsonb)",gid,response)
            await db.execute("INSERT INTO dz_native_crons(id,state,expires_at,claimed_runs,max_runs) VALUES ($1,'active',now()+interval '1 day',1,3)",cronid)
            await db.execute("INSERT INTO dz_native_cron_runs(cron_id,run_id,state,goal_id) VALUES ($1,$2,'claimed',$3)",cronid,uuid4(),gid)
            await db.execute("INSERT INTO dz_event_outbox(event_type,retry_at,attempts) VALUES ('workflow.failed',now()-interval '1 minute',2)")
            receipts=await db.fetch(CALLBACK_RECEIPTS,rid)
            assert len(receipts)==2 and all(r["elapsed_ms"]==12.5 for r in receipts)
            observations=await db.fetch(CALLBACK_EVENTS,rid)
            assert len(observations)==2 and all(r["family"]=="other" for r in observations)
            assert "private" not in str(observations) and "secret" not in str(observations)
            assert len(await db.fetch(WORKFLOWS,rid))==1
            state={r["state"]:r for r in await db.fetch(WORKFLOW_INVENTORY)}
            assert state["inflight"]["inflight_last_update_over_20m"]==1
            assert len(await db.fetch(WORKFLOW_RECENT))==2
            assert (await db.fetchrow(CRON_INVENTORY))["claimed_runs"]==1
            assert len(await db.fetch(CRON_RECENT))==1
            assert (await db.fetchrow(EVENT_OUTBOX))["pending_retry_due"]==1
            activity=await db.fetchrow(PRODUCT_ACTIVITY)
            assert activity["active_owners_30_calendar_days"]==1 and activity["requests_30_calendar_days"]==3
            assert len(await db.fetch(PRODUCT_DAILY))==3
            retention=await db.fetchrow(PRODUCT_RETENTION)
            assert retention["d1_returned"]==1 and retention["d7_returned"]==1
            assert retention["d30_eligible"]==0
            assert len(await db.fetch(REQUEST_ATTENTION))==2
            failed_id=await db.fetchval("SELECT request_id FROM dz_first_party_chat_requests WHERE status='uncertain'")
            failure=json.dumps({"category":"timeout","stage":"execution","execution_telemetry":telemetry,
                                "private":"must not be returned"})
            await db.execute("UPDATE dz_first_party_chat_requests SET failure_evidence=$2::jsonb WHERE request_id=$1",failed_id,failure)
            diagnostic=await db.fetchrow(FAILED_CHAT,failed_id)
            assert diagnostic["failure_category"]=="timeout" and diagnostic["failure_stage"]=="execution"
            assert "private" not in str(diagnostic)
            assert len(await db.fetch(FAILED_CALLBACK_RECEIPTS,failed_id))==1
            failed_events=await db.fetch(FAILED_CALLBACK_EVENTS,failed_id)
            assert len(failed_events)==1 and failed_events[0]["family"]=="other"
            assert "private" not in str(failed_events)
            assert (await db.fetchrow(FAILURE_COVERAGE))["with_failure_evidence"]==1
            assert (await db.fetchrow(FAILURE_GROUPS))["category"]=="timeout"
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,conversation_id,status) VALUES ('other',$1,$2,'accepted')""",rid,cid)
            assert not await db.fetch(CALLBACK_EVENTS,rid)
            assert not await db.fetch(WORKFLOWS,rid)
        finally:
            await db.close()
    asyncio.run(scenario())
