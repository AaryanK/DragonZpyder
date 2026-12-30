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
        assert client.get(route+"?view=error_group&family=secret&outcome=failed&code=unclassified",headers=headers).status_code==400
        response = client.get(route+"?view=tools", headers=headers)
        assert response.status_code == 200
        assert response.json()["view"] == "tools"
        assert response.headers["cache-control"] == "no-store"


def test_callback_group_filters_are_strict_and_parameterized():
    import pytest
    from admin_evidence import callback_group_filters, RECENT_CALLBACK_FAILURE_REQUESTS
    assert callback_group_filters({"family":"mcp_capability","outcome":"failed","code":"http_auth_denied"})==("mcp_capability","failed","http_auth_denied")
    assert callback_group_filters({"family":"other","outcome":"unknown","code":"unclassified"})==("other","unknown",None)
    for invalid in ({"family":"private_provider_secret","outcome":"failed","code":"unclassified"},
                    {"family":"mcp_capability","outcome":"returned","code":"http_auth_denied"},
                    {"family":"mcp_capability","outcome":"failed","code":"private_provider_secret"},{}):
        with pytest.raises(ValueError):
            callback_group_filters(invalid)
    assert "family=$1 AND outcome=$2 AND error_code IS NOT DISTINCT FROM $3::text" in RECENT_CALLBACK_FAILURE_REQUESTS
    assert "LIMIT 1001" in RECENT_CALLBACK_FAILURE_REQUESTS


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
                {"type":"tool_status","sequence":6,"id":"d","name":"search","status":"returned","outcome":"uncertain"},
                {"type":"tool_status","sequence":7,"id":"e","name":"search","status":"returned","outcome":"approval_required"},
                {"type":"tool_status","sequence":8,"id":"f","name":"search","status":"returned","outcome":"authorization_required"},
                {"type":"tool_status","sequence":9,"id":"g","name":"search","status":"returned","outcome":"provider_response"},
            ]
            await db.execute("INSERT INTO dz_first_party_chat_requests(owner_id,request_id,progress_events) VALUES ($1,$2,$3::jsonb)",
                             "test",request_id,json.dumps(events))
            observed=await db.fetch(TOOL_EVENTS,request_id)
            assert len(observed)==8
            assert {r["reported_outcome"] for r in observed}=={None,"uncertain","approval_required","authorization_required","provider_response"}
            assert "private" not in str(observed)
            summary=await db.fetchrow(TOOL_SUMMARY)
            assert summary["observed_calls"]==7 and summary["dispatch_observed"]==2
            assert summary["returned"]==2 and summary["reported_failed"]==1
            assert summary["outcome_unconfirmed"]==4 and summary["timed_calls"]==2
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
        FAILED_CHAT, FAILED_CALLBACK_RECEIPTS, FAILED_CALLBACK_EVENTS, FAILURE_COVERAGE, FAILURE_GROUPS,
        FAILED_WORKFLOW_CALLBACK_RECEIPTS, FAILED_WORKFLOW_CALLBACK_EVENTS, WORKFLOW_FAILURE_COVERAGE,
        SELECTION_EVENTS, FAILED_SELECTION_EVENTS, FAILED_WORKFLOW_SELECTION_EVENTS,
        BOUNDARY_EVENTS, FAILED_BOUNDARY_EVENTS, RECEIPT_INTEGRITY,
        TOOL_FAILURE_DETAILS, CONTEXT_ATTRIBUTION, RETRY_HISTORY, DEPLOYED_REVISIONS,
        TERMINATION_DETAILS, DIAGNOSTIC_COVERAGE, CALLBACK_TOOL_FAILURES,
        RECENT_CALLBACK_FAILURE_GROUPS, RECENT_CALLBACK_FAILURE_REQUESTS, SCOPED_EXECUTION_LIMITS, INVOCATION_LIMITS)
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
               updated_at timestamptz DEFAULT now(), progress_events jsonb DEFAULT '[]',failure_evidence jsonb,
               client_received_at timestamptz);
              CREATE TEMP TABLE dz_native_workflows
              (goal_id uuid, owner_id text, request_id uuid, conversation_id uuid, state text,
               next_sequence int DEFAULT 0, cancel_requested bool DEFAULT false,
               created_at timestamptz DEFAULT now(),updated_at timestamptz DEFAULT now(),
               scheduled_wake_at timestamptz,capacity_wait_since timestamptz,
               capacity_retry_at timestamptz,failure_report jsonb,blocked_reason text,failure_evidence jsonb);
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
            telemetry={"status":"incomplete","termination_reason":"tool_call_limit",
              "observed_input_tokens":1234,"observed_output_tokens":45,"token_usage_complete":False,"elapsed_ms":12.5,"model_started":1,"tool_started":1,
              "tool_failed":0,"unfinished_callbacks":0,"callback_observation_complete":True,
              "call_observations_omitted":0,"call_observations":[{"sequence":1,"kind":"tool",
              "family":"secret_dynamic_account","outcome":"returned","started_offset_ms":1.2,
              "duration_ms":3.4,"arguments":"private","parent_sequence":1,"delegation_sequence":1,
              "ancestry_observed":True,"exposed_tool_count":7,"proposed_tool_count":2,"operation_id":"a"*32}],
              "relationship_tracking_complete":True,"initial_route":{"tier":"reasoning","reason":"complex_or_recovery"},
              "selection_events":[{"sequence":1,"action":"exposure_selected","offset_ms":1.25,"available":9,
              "requested":2,"exposed":4,"capacity":5,"private_alias":"secret"}], "selection_events_omitted":0,
              "boundary_events":[{"sequence":1,"stage":"memory_retrieval","outcome":"returned",
              "duration_ms":12.0,"offset_ms":13.0,"result_count":2,"private":"secret",
              "operation_id":"a"*32,"resource_id":"secret","error_code":"private_provider_secret"}],
              "boundary_events_omitted":0,
              "configured_scoped_limits":{"supervisor":{"model_calls":12}},
              "observed_scoped_consumption":{"supervisor":{"model_calls":3}},
              "observed_invocation_limits":[{"scope":"supervisor","metric":"model_calls","invocation_id":"b"*32,
                "configured":12,"consumed":3,"observations":3,"hit_count":0,"terminating":False}],
              "tool_failure_details":[{"sequence":1,"call_sequence":1,"stage":"provider","reason_code":"rate_limited",
                "tool_family":"mcp","http_status":429,"effect_certainty":"not_dispatched","private":"secret"},
                {"sequence":2,"reason_code":"private_provider_secret","http_status":"private","effect_certainty":"secret"}],
              "context_attribution":[{"sequence":1,"model_call_sequence":1,"component":"tool_results",
                "bytes":4000,"tokens":1000,"context_limit":128000,"measurement":"estimated","private":"secret"},
                {"sequence":2,"component":"private_text","tokens":"400","measurement":"secret"}],
              "retry_history":[{"sequence":1,"operation_id":"a"*32,"attempt":2,"parent_attempt":1,
                "kind":"reconciliation","outcome":"unconfirmed","reason_code":"effect_unconfirmed",
                "effect_certainty":"unconfirmed","backoff_ms":0}],
              "deployed_revisions":[{"sequence":1,"service":"api","commit_sha":"b"*40,
                "deployment_id":str(uuid4()),"environment":"staging"},
                {"sequence":2,"service":"worker","commit_sha":"c"*40,"image_digest":"sha256:"+"d"*64},
                {"sequence":3,"service":"secret","commit_sha":"private_secret","deployment_id":"private"}],
              "termination_details":[{"sequence":1,"reason_code":"context_limit","source":"harness",
                "phase":"inference","limit":"context_tokens","consumed":128000,"configured":128000,
                "outstanding_calls":1,"effect_certainty":"unconfirmed"}]}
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
            assert all(r["termination_reason"]=="tool_call_limit" for r in receipts)
            assert all(r["callback_observed_input_tokens"]==1234 and r["callback_observed_output_tokens"]==45 and r["callback_token_usage_complete"] is False for r in receipts)
            observations=await db.fetch(CALLBACK_EVENTS,rid)
            assert len(observations)==2 and all(r["family"]=="other" for r in observations)
            assert all(r["delegation_sequence"]==1 and r["ancestry_observed"] is True for r in observations)
            assert all(r["callback_exposed_tool_count"]==7 and r["model_proposed_tool_count"]==2 for r in observations)
            assert all(r["error_code"] is None and r["kind"]=="tool" and r["operation_id"]=="a"*32 for r in observations)
            # Use the exact existing collector receipt shape, not a proposed
            # parallel failure array. Unknown provider strings must not leak.
            emitted={**telemetry,"call_observations":[
                {"sequence":1,"kind":"tool","family":"prepare_mcp_action","outcome":"failed",
                 "error_code":"http_auth_denied","operation_id":"c"*32,"arguments":"secret"},
                {"sequence":4,"kind":"tool","family":"prepare_mcp_action","outcome":"failed",
                 "error_code":"http_auth_denied","operation_id":"c"*32},
                {"sequence":2,"kind":"tool","family":"invoke_tool","outcome":"unknown",
                 "error_code":"private_provider_secret"},
                {"sequence":3,"kind":"tool","family":"invoke_tool","outcome":"returned",
                 "error_code":"http_rate_limited"}]}
            original=response
            emitted_response=json.dumps({"status":"incomplete","execution_telemetry":emitted})
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",rid,emitted_response)
            callback_failures=await db.fetch(CALLBACK_TOOL_FAILURES,rid)
            assert len(callback_failures)==3
            assert {r["error_code"] for r in callback_failures}=={"http_auth_denied",None}
            assert "secret" not in str(callback_failures)
            groups=await db.fetch(RECENT_CALLBACK_FAILURE_GROUPS)
            assert len(groups)==2 and all(r["affected_requests"]==1 for r in groups)
            assert {r["error_code"] for r in groups}=={"http_auth_denied",None}
            assert "secret" not in str(groups)
            known=next(r for r in groups if r["error_code"]=="http_auth_denied")
            assert known["observed_callbacks"]==2 and known["correlated_operations"]==1 and known["uncorrelated_callbacks"]==0
            unknown=next(r for r in groups if r["error_code"] is None)
            assert unknown["uncorrelated_callbacks"]==1 and unknown["correlated_operations"]==0
            matched=await db.fetch(RECENT_CALLBACK_FAILURE_REQUESTS,"prepare_mcp_action","failed","http_auth_denied")
            assert len(matched)==1 and matched[0]["request_id"]==rid
            assert matched[0]["observed_callbacks"]==2 and matched[0]["correlated_operations"]==1
            assert "owner_id" not in matched[0] and "secret" not in str(matched)
            unknown_rows=await db.fetch(RECENT_CALLBACK_FAILURE_REQUESTS,"invoke_tool","unknown",None)
            assert len(unknown_rows)==1 and unknown_rows[0]["uncorrelated_callbacks"]==1
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",rid,original)
            assert all(r["route_tier"]=="reasoning" and r["selection_events"]==1 for r in receipts)
            selections=await db.fetch(SELECTION_EVENTS,rid)
            assert len(selections)==2 and all(r["selector_exposed_count"]==4 for r in selections)
            assert "secret" not in str(selections)
            boundaries=await db.fetch(BOUNDARY_EVENTS,rid)
            assert len(boundaries)==2 and all(r["result_count"]==2 for r in boundaries)
            assert "secret" not in str(boundaries)
            assert all(r["operation_id"]=="a"*32 and r["resource_id"] is None and r["error_code"] is None
                       and r["stage"]=="memory_retrieval" for r in boundaries)
            # Native validation metadata preserves only static reviewed schema fields/rules.
            native_rows={"status":"completed","execution_telemetry":{"boundary_events":[
                {"stage":"native_input_validation","outcome":"failed","sequence":1,"operation_id":"c"*32,
                 "error_code":"native_history_limit_invalid","validation_field":"limit","validation_rule":"out_of_range",
                 "validation_phase":"handler","private":"private-provider-value"},
                {"stage":"native_input_validation","outcome":"failed","sequence":2,
                 "error_code":"native_tool_schema_invalid","validation_field":"private-dynamic-field","validation_rule":"private-rule",
                 "validation_phase":"private-phase"}]}}
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",rid,json.dumps(native_rows))
            native=[r for r in await db.fetch(BOUNDARY_EVENTS,rid) if r["stage"]=="native_input_validation"]
            assert len(native)==2 and native[0]["validation_field"]=="limit" and native[0]["validation_rule"]=="out_of_range"
            assert native[0]["validation_phase"]=="handler" and native[0]["error_code"]=="native_history_limit_invalid"
            assert native[1]["validation_field"] is None and native[1]["validation_rule"] is None and native[1]["validation_phase"] is None
            assert "private" not in str(native)
            shell_rows={"status":"incomplete","execution_telemetry":{"boundary_events":[
                {"stage":"computer_execute","outcome":"failed","sequence":1,"operation_id":"d"*32,
                 "error_code":"computer_output_limit","stdout_bytes":65537,"exit_status":-1,
                 "computer_execution_ref":"e"*32,"stderr":"PRIVATE","failure_evidence":"supervisor_output_budget"},
                {"stage":"computer_cancel","outcome":"confirmed","sequence":2,"operation_id":"d"*32,
                 "error_code":"computer_shell_cancelled","computer_execution_ref":"e"*32,
                 "cancellation_state":"cancelled","cleanup_confirmed":True,"shell_id":"PRIVATE"},
                {"stage":"memory_retrieval","outcome":"returned","sequence":3,"stdout_bytes":1,
                 "failure_evidence":"output_hint","computer_execution_ref":"e"*32}]}}
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",rid,json.dumps(shell_rows))
            shell=await db.fetch(BOUNDARY_EVENTS,rid)
            assert shell[0]["error_code"]=="computer_output_limit" and shell[0]["stdout_bytes"]==65537
            assert shell[0]["exit_status"] is None and shell[0]["failure_evidence"]=="supervisor_output_budget"
            assert shell[1]["error_code"]=="computer_shell_cancelled" and shell[1]["cleanup_confirmed"] is True
            assert shell[1]["cancellation_state"]=="cancelled" and shell[1]["computer_execution_ref"]=="e"*32
            assert shell[2]["stdout_bytes"] is None and shell[2]["computer_execution_ref"] is None
            assert "PRIVATE" not in str(shell)
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",rid,response)
            scoped=await db.fetch(SCOPED_EXECUTION_LIMITS,rid)
            assert len(scoped)==2 and all(r["configured"]==12 and r["observed_consumed"]==3 for r in scoped)
            invocations=await db.fetch(INVOCATION_LIMITS,rid)
            assert len(invocations)==2 and all(r["invocation_id"]=="b"*32 and r["observed_consumed"]==3 for r in invocations)
            assert (await db.fetchrow(RECEIPT_INTEGRITY))["with_boundary_field"]==1
            assert "private" not in str(observations) and "secret" not in str(observations)
            details=await db.fetch(TOOL_FAILURE_DETAILS,rid)
            assert len(details)==4 and sum(r["reason_code"]=="rate_limited" for r in details)==2
            assert sum(r["http_status"]==429 for r in details)==2
            assert all(r["http_status"] is None for r in details if r["reason_code"]=="other")
            attribution=await db.fetch(CONTEXT_ATTRIBUTION,rid)
            assert len(attribution)==4 and sum(r["tokens"]==1000 for r in attribution)==2
            assert all(r["tokens"] is None for r in attribution if r["component"]=="other")
            retries=await db.fetch(RETRY_HISTORY,rid)
            assert len(retries)==2 and all(r["attempt"]==2 and r["kind"]=="reconciliation" for r in retries)
            revisions=await db.fetch(DEPLOYED_REVISIONS,rid)
            assert {r["commit_sha"] for r in revisions}=={"b"*40,"c"*40,None}
            stops=await db.fetch(TERMINATION_DETAILS,rid)
            assert len(stops)==2 and all(r["configured"]==128000 and r["outstanding_calls"]==1 for r in stops)
            assert all("secret" not in str(rows) and "private" not in str(rows)
                       for rows in (details,attribution,retries,revisions,stops))
            cov=await db.fetchrow(DIAGNOSTIC_COVERAGE,rid)
            assert cov["retained_receipts"]==2 and cov["with_context_attribution"]==2
            assert cov["capped_context_attribution"]==0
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
            failure=json.dumps({"category":"timeout","stage":"execution","execution_telemetry":{**telemetry,"termination_reason":"private_provider_secret","observed_input_tokens":"private"},
                                "private":"must not be returned"})
            await db.execute("UPDATE dz_first_party_chat_requests SET failure_evidence=$2::jsonb WHERE request_id=$1",failed_id,failure)
            assert (await db.fetchrow(DIAGNOSTIC_COVERAGE,failed_id))["retained_receipts"]==1
            assert all(r["source"]=="uncertain_chat" for r in await db.fetch(TOOL_FAILURE_DETAILS,failed_id))
            diagnostic=await db.fetchrow(FAILED_CHAT,failed_id)
            assert diagnostic["failure_category"]=="timeout" and diagnostic["failure_stage"]=="execution"
            assert "private" not in str(diagnostic)
            failed_receipts=await db.fetch(FAILED_CALLBACK_RECEIPTS,failed_id)
            assert len(failed_receipts)==1 and failed_receipts[0]["termination_reason"]=="other"
            assert failed_receipts[0]["callback_observed_input_tokens"] is None and "private" not in str(failed_receipts)
            assert len(await db.fetch(FAILED_SELECTION_EVENTS,failed_id))==1
            assert len(await db.fetch(FAILED_BOUNDARY_EVENTS,failed_id))==1
            failed_events=await db.fetch(FAILED_CALLBACK_EVENTS,failed_id)
            assert len(failed_events)==1 and failed_events[0]["family"]=="other"
            assert "private" not in str(failed_events)
            assert (await db.fetchrow(FAILURE_COVERAGE))["with_failure_evidence"]==1
            assert (await db.fetchrow(FAILURE_GROUPS))["category"]=="timeout"
            # Checkpoint recovery preserves the original failure receipt even
            # after ledger status becomes completed. No raw private detail.
            recovered_response={"status":"incomplete","termination_reason":"interrupted_execution_recovered","objective_verified":False}
            await db.execute("UPDATE dz_first_party_chat_requests SET status='completed',response=$2::jsonb WHERE request_id=$1",failed_id,json.dumps(recovered_response))
            recovered=await db.fetchrow(FAILED_CHAT,failed_id)
            assert recovered["diagnostic_disposition"]=="recovered_incomplete" and recovered["failure_category"]=="timeout"
            assert "private" not in str(recovered)
            request=await db.fetchrow(REQUEST,failed_id)
            assert request["response_stored"] is True and request["execution_status"]=="incomplete" and request["objective_completed"] is False
            assert len(await db.fetch(FAILED_CALLBACK_EVENTS,failed_id))==1
            assert all(r["source"]=="recovered_chat_failure" for r in await db.fetch(TOOL_FAILURE_DETAILS,failed_id))
            assert (await db.fetchrow(DIAGNOSTIC_COVERAGE,failed_id))["retained_receipts"]==1
            # Never duplicate the exact same final telemetry snapshot.
            recovered_response["execution_telemetry"]=json.loads(failure)["execution_telemetry"]
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",failed_id,json.dumps(recovered_response))
            assert not await db.fetch(FAILED_CALLBACK_EVENTS,failed_id)
            assert (await db.fetchrow(DIAGNOSTIC_COVERAGE,failed_id))["retained_receipts"]==1
            assert (await db.fetchrow(FAILED_CHAT,failed_id))["diagnostic_disposition"]=="recovered_incomplete"
            # A separately completed successful result is not relabeled a failure.
            await db.execute("UPDATE dz_first_party_chat_requests SET response=$2::jsonb WHERE request_id=$1",failed_id,json.dumps({"status":"completed","objective_verified":True}))
            assert not await db.fetchrow(FAILED_CHAT,failed_id)
            # Ambiguous request IDs must not expose either owner's evidence.
            await db.execute("INSERT INTO dz_first_party_chat_requests (owner_id,request_id,conversation_id,status) VALUES ('other',$1,$2,'accepted')",failed_id,cid)
            assert not await db.fetch(FAILED_CALLBACK_EVENTS,failed_id) and not await db.fetchrow(FAILED_CHAT,failed_id)
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id='other' AND request_id=$1",failed_id)
            await db.execute("UPDATE dz_first_party_chat_requests SET status='uncertain',response=NULL WHERE request_id=$1",failed_id)
            await db.execute("UPDATE dz_native_workflows SET state='uncertain',failure_evidence=$2::jsonb WHERE goal_id=$1",gid,
                json.dumps({"phase":0,"state":"uncertain","recovery":False,"execution_telemetry":telemetry}))
            terminal_receipts=await db.fetch(FAILED_WORKFLOW_CALLBACK_RECEIPTS,rid)
            assert len(terminal_receipts)==1 and terminal_receipts[0]["termination_reason"]=="tool_call_limit"
            terminal_events=await db.fetch(FAILED_WORKFLOW_CALLBACK_EVENTS,rid)
            assert len(terminal_events)==1 and terminal_events[0]["family"]=="other"
            assert (await db.fetchrow(WORKFLOW_FAILURE_COVERAGE))["with_callbacks"]==1
            await db.execute("""INSERT INTO dz_first_party_chat_requests
                (owner_id,request_id,conversation_id,status) VALUES ('other',$1,$2,'accepted')""",rid,cid)
            assert not await db.fetch(CALLBACK_EVENTS,rid)
            assert not await db.fetch(TOOL_FAILURE_DETAILS,rid)
            assert not await db.fetch(CALLBACK_TOOL_FAILURES,rid)
            assert not await db.fetch(CONTEXT_ATTRIBUTION,rid)
            assert not await db.fetch(RETRY_HISTORY,rid)
            assert not await db.fetch(DEPLOYED_REVISIONS,rid)
            assert not await db.fetch(TERMINATION_DETAILS,rid)
            assert (await db.fetchrow(DIAGNOSTIC_COVERAGE,rid))["retained_receipts"]==0
            assert not await db.fetch(FAILED_WORKFLOW_CALLBACK_EVENTS,rid)
            assert not await db.fetch(WORKFLOWS,rid)
        finally:
            await db.close()
    asyncio.run(scenario())


def test_workflow_failure_diagnostic_write_is_bounded_and_private():
    import json
    from agent_platform.native_workflows import _save_phase_failure_evidence
    from agent_platform.run_telemetry import RunTelemetry
    class DB:
        def __init__(self):
            self.calls=[]
        async def execute(self,sql,*args):
            self.calls.append((sql,args))
    async def scenario():
        db=DB()
        collector=RunTelemetry()
        collector.on_tool_start({"name":"mcp_read_secret_account"},"private",run_id="secret")
        gid=uuid4()
        await _save_phase_failure_evidence(db,goal_id=gid,owner="owner",sequence=2,
                                          state="uncertain",collector=collector,recovering=False)
        sql,args=db.calls[0]
        assert "next_sequence=$3 AND state=$4" in sql and "failure_evidence IS NULL" in sql
        assert "updated_at" not in sql and args[:4]==(gid,"owner",2,"uncertain")
        receipt=json.loads(args[4])
        assert receipt["phase"]==2 and receipt["execution_telemetry"]["unfinished_callbacks"]==1
        assert "private" not in args[4] and "secret" not in args[4]
        await _save_phase_failure_evidence(db,goal_id=gid,owner="owner",sequence=2,
                                          state="uncertain",collector=collector,recovering=True)
        assert "execution_telemetry" not in json.loads(db.calls[1][1][4])
        class Broken:
            async def execute(self,*args):
                raise RuntimeError("private database error")
        await _save_phase_failure_evidence(Broken(),goal_id=gid,owner="owner",sequence=2,
                                          state="uncertain",collector=collector,recovering=False)
    asyncio.run(scenario())


def test_hatchet_read_projections_exclude_unreviewed_fields():
    from types import SimpleNamespace as Obj
    from admin_hatchet import project_workers, project_queues, project_tasks
    now=datetime.now(timezone.utc)
    worker=Obj(metadata=Obj(id=str(uuid4())),name="private tenant",
               status=Obj(value="ACTIVE"),last_heartbeat_at=now,last_listener_established=now,
               actions=["private action"],registered_workflows=["private workflow"],
               slot_config={"default":Obj(limit=2,available=1),"private key":Obj(limit=6,available=5)},
               webhook_url="private secret")
    workers=project_workers(Obj(rows=[worker],pagination=Obj(next_page=2)))
    assert workers["truncated"] and workers["rows"][0]["default_slots_available"]==1
    assert workers["rows"][0]["durable_slot_limit"] is None
    assert "private" not in str(workers)
    assert project_workers(Obj(rows=None))["state"]=="unavailable"
    queues=project_queues(Obj(queues={"private name":4,"other":3}))
    assert queues["rows"][0]["queued_step_runs_total"]==7
    assert "private" not in str(queues)
    assert project_queues(Obj(queues={"private":None}))["rows"][0]["queued_step_runs_total"] is None
    tasks=project_tasks([Obj(status=Obj(value="RUNNING"),count=2)],now,now)
    assert next(x for x in tasks["rows"] if x["status"]=="running")["count"]==2
    assert next(x for x in tasks["rows"] if x["status"]=="failed")["count"] is None
    assert project_tasks([Obj(status=Obj(value="FAILED"),count=1)]*2,now,now)["state"]=="unavailable"


def test_hatchet_monitor_coalesces_concurrent_reads():
    from admin_hatchet import HatchetMonitor, report
    calls=[]
    def read(name):
        calls.append(name)
        return report([{"source":name}])
    async def scenario():
        monitor=HatchetMonitor(read=read)
        a,b=await asyncio.gather(monitor.snapshot(),monitor.snapshot())
        assert a==b and sorted(calls)==["queue","tasks","workers"]
        assert await monitor.snapshot()==a
        assert len(calls)==3
    asyncio.run(scenario())


def test_real_postgres_resource_and_cost_projections():
    import os
    import asyncpg
    import pytest
    from admin_evidence import (ARTIFACT_STORAGE, ARTIFACT_ADOPTION, COMPUTER_RESOURCES,
        MEDIA_ADOPTION, VOICE_ADOPTION, VOICE_TURNS, BUDGET_RESERVATIONS, JOB_BUDGETS, PROVIDER_COSTS)
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("""CREATE TEMP TABLE dz_agent_artifacts
                (direction text,storage_state text,owner_id text,byte_count int,object_key text,
                 ciphertext bytea,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_computer_allocations
                (state text,runtime_backend text,owner_id text,sandbox_id text,dispatch_started bool,
                 warm_until timestamptz,held_usd numeric,created_at timestamptz DEFAULT now(),
                 updated_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_agent_media_attempts
                (kind text,state text,owner_id text,gateway_request_id text,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_native_voice_sessions
                (transport text,state text,owner_id text,expires_at timestamptz,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_openrouter_voice_turns
                (owner_id text,session_id uuid,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE agent_budget_reservations
                (status text,estimate_usd numeric,actual_usd numeric);
              CREATE TEMP TABLE agent_job_budgets
                (ceiling_usd numeric,reserved_usd numeric,settled_usd numeric);
              CREATE TEMP TABLE model_usage_events
                (app_id text,provider text,operation text,status text,provider_cost_usd numeric,
                 occurred_at timestamptz DEFAULT now());""")
            await db.execute("""INSERT INTO dz_agent_artifacts(direction,storage_state,owner_id,byte_count,object_key)
                  VALUES ('generated','ready','owner',120,'private-key');
              INSERT INTO dz_computer_allocations(state,runtime_backend,owner_id,sandbox_id,dispatch_started,held_usd)
                  VALUES ('active','railway_vm','owner','private-sandbox',true,0.25),
                         ('active','namespace:0123456789abcdef0123456789abcdef','owner','private-id',true,0.1);
              INSERT INTO dz_agent_media_attempts(kind,state,owner_id,gateway_request_id)
                  VALUES ('image','accepted','owner','private-reference');
              INSERT INTO dz_native_voice_sessions(transport,state,owner_id,expires_at)
                  VALUES ('openrouter','active','owner',now()+interval '1 hour');
              INSERT INTO agent_budget_reservations VALUES ('settled',0.2,0.1),('reserved',0.3,NULL);
              INSERT INTO agent_job_budgets VALUES (1.0,0.3,0.1);
              INSERT INTO model_usage_events(app_id,provider,operation,status,provider_cost_usd)
                  VALUES ('personal','openrouter','chat','ok',0.1),
                         ('personal','openrouter','chat','failed',NULL);""")
            await db.execute("INSERT INTO dz_openrouter_voice_turns(owner_id,session_id) VALUES ('owner',$1)",uuid4())
            artifact=await db.fetchrow(ARTIFACT_STORAGE)
            assert artifact["declared_content_bytes"]==120 and artifact["with_object_reference"]==1
            assert "private" not in str(artifact)
            assert (await db.fetchrow(ARTIFACT_ADOPTION))["owners"]==1
            computers=await db.fetch(COMPUTER_RESOURCES)
            assert {r["backend"] for r in computers}=={"namespace","railway_vm"}
            assert "private" not in str(computers)
            assert (await db.fetchrow(MEDIA_ADOPTION))["with_gateway_reference"]==1
            assert (await db.fetchrow(VOICE_ADOPTION))["unexpired_session_records"]==1
            assert (await db.fetchrow(VOICE_TURNS))["turn_records"]==1
            reservations={r["status"]:r for r in await db.fetch(BUDGET_RESERVATIONS)}
            assert reservations["reserved"]["recorded_actual_usd"] is None
            assert float((await db.fetchrow(JOB_BUDGETS))["reserved_usd"])==0.3
            costs=await db.fetchrow(PROVIDER_COSTS)
            assert costs["calls"]==2 and costs["calls_with_cost"]==1
            assert costs["non_ok_reported_cost_usd"] is None
        finally:
            await db.close()
    asyncio.run(scenario())


def test_real_postgres_capability_receipts_distinguish_completion_from_evidence():
    import os
    import asyncpg
    import pytest
    from admin_evidence import (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS,
                               MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("""CREATE TEMP TABLE dz_native_canary_goals
              (goal_id text,state text,next_sequence int,created_at timestamptz DEFAULT now(),
               updated_at timestamptz DEFAULT now(),blocked_reason text);
              CREATE TEMP TABLE dz_native_canary_receipts
              (goal_id text,sequence int,tool_name text,created_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_execution_graphs
              (state text,blocked_reason text,created_at timestamptz DEFAULT now(),
               updated_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_execution_graph_steps
              (goal_id text,kind text,executed_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_personal_mcp_goals
              (state text,blocked_reason text,created_at timestamptz DEFAULT now(),
               updated_at timestamptz DEFAULT now());
              CREATE TEMP TABLE dz_personal_mcp_receipts
              (goal_id text,status text,created_at timestamptz DEFAULT now());""")
            await db.execute("""INSERT INTO dz_native_canary_goals(goal_id,state,next_sequence)
                 VALUES ('private-goal-a','completed',2),('private-goal-b','completed',2),
                        ('private-goal-c','active',1);
              INSERT INTO dz_native_canary_receipts(goal_id,sequence,tool_name)
                 VALUES ('private-goal-a',0,'check_quadratic_gradient_step'),
                        ('private-goal-a',1,'check_quadratic_gradient_step'),
                        ('private-goal-b',0,'check_quadratic_gradient_step'),
                        ('private-goal-c',0,'check_quadratic_gradient_step');
              INSERT INTO dz_execution_graphs(state,blocked_reason,updated_at)
                 VALUES ('inflight','private reason',now()-interval '21 minutes');
              INSERT INTO dz_execution_graph_steps(goal_id,kind) VALUES ('private-goal-a','tool');
              INSERT INTO dz_personal_mcp_goals(state,blocked_reason) VALUES ('paused_budget','private reason');
              INSERT INTO dz_personal_mcp_receipts(goal_id,status) VALUES ('private-goal-a','completed');""")
            canaries=await db.fetch(CANARY_RECENT)
            assert len(canaries)==3
            assert sum(r["two_wake_receipt_contract_met"] is True for r in canaries)==1
            assert "private" not in str(canaries)
            graph=await db.fetchrow(GRAPH_STATES)
            assert graph["inflight_last_update_over_20m"]==1
            assert "private" not in str(graph)
            assert (await db.fetchrow(GRAPH_RECEIPTS))["step_records"]==1
            assert (await db.fetchrow(MCP_GOAL_STATES))["state"]=="paused_budget"
            assert (await db.fetchrow(MCP_WAKE_RECEIPTS))["receipt_records"]==1
        finally:
            await db.close()
    asyncio.run(scenario())


def test_alerts_distinguish_unknown_insufficient_and_warning():
    from admin_evidence import alert_rules
    def source(**values):
        return {"state":"available","rows":[values]}
    result=alert_rules({"requests":source(stale_accepted=2,recent_uncertain=0),
        "inference":source(calls=10,non_ok=5)})
    rules={r["rule"]:r for r in result["rows"]}
    assert rules["stale_chat"]["status"]=="warning"
    assert rules["uncertain_chat"]["status"]=="clear"
    assert rules["old_outbox"]["status"]=="unknown"
    assert rules["inference_non_ok_percent"]["status"]=="insufficient_sample"
    result=alert_rules({"inference":source(calls=20,non_ok=2)})
    assert result["rows"][-1]["status"]=="warning"


def test_invoice_input_requires_scope_finalized_period_and_nonoverlap():
    import json
    import pytest
    from admin_evidence import invoice_inputs
    row={"provider":"openrouter","period_start":"2020-01-01","period_end":"2020-02-01",
         "amount_usd":"10.50","scope_confirmed":True}
    assert str(invoice_inputs(json.dumps([row]))[0][3])=="10.50"
    assert invoice_inputs("") is None
    for bad in ([dict(row,scope_confirmed=False)],[dict(row,amount_usd=10.5)],
                [dict(row,period_end="2999-01-01")],[row,row]):
        with pytest.raises(ValueError):
            invoice_inputs(json.dumps(bad))


def test_real_postgres_delivery_activity_and_alert_projections():
    import os
    import asyncpg
    import pytest
    from admin_evidence import (DELIVERY_REQUEST, DELIVERY_COVERAGE, ACTIVITY_CHAT,
        ACTIVITY_WORKFLOW, ACTIVITY_INFERENCE, ACTIVITY_DELIVERY, ALERT_REQUESTS,
        CLIENT_TIMINGS, CLIENT_TIMING_COVERAGE, VOICE_CORRELATION,
        ALERT_WORKFLOWS, ALERT_INFERENCE, ALERT_OUTBOX, INCIDENT_WORKFLOWS, INVOICE_USAGE)
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        rid=uuid4()
        try:
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
                (request_id uuid,status text,created_at timestamptz,updated_at timestamptz,
                 client_received_at timestamptz,client_delivery_metrics jsonb);
              CREATE TEMP TABLE dz_native_workflows
                (goal_id uuid,request_id uuid,state text,created_at timestamptz,updated_at timestamptz,
                 next_sequence int,failure_report jsonb,blocked_reason text);
              CREATE TEMP TABLE model_usage_events
                (request_id uuid,origin_request_id uuid,status text,occurred_at timestamptz,
                 provider text,provider_cost_usd numeric,app_id text,origin_key text,operation text);
              CREATE TEMP TABLE dz_event_outbox
                (sent_at timestamptz,created_at timestamptz,attempts int);""")
            await db.execute("""INSERT INTO dz_first_party_chat_requests(request_id,status,created_at,updated_at,client_received_at) VALUES
              ($1,'completed',now()-interval '1 minute',now()-interval '30 seconds',now()),
              ($2,'accepted',now()-interval '25 minutes',now()-interval '25 minutes',NULL)""",rid,uuid4())
            await db.execute("""INSERT INTO dz_native_workflows VALUES
              ($1,$2,'inflight',now()-interval '25 minutes',now()-interval '25 minutes',0,NULL,NULL)""",uuid4(),rid)
            await db.execute("INSERT INTO model_usage_events VALUES ($1,$2,'failed',now(),'openrouter',0.1,'agent-voice','test-key','speech')",uuid4(),rid)
            await db.execute("INSERT INTO dz_event_outbox VALUES (NULL,now()-interval '30 minutes',20)")
            ack=await db.fetchrow(DELIVERY_REQUEST,rid)
            assert 59000<=ack["admission_to_ack_ms"]<=61000
            assert (await db.fetchrow(DELIVERY_COVERAGE))["client_acknowledgments"]==1
            await db.execute("""UPDATE dz_first_party_chat_requests SET client_delivery_metrics='{"first_event_ms":20,"first_delta_ms":100,"result_received_ms":180,"applied_ms":200,"visible_at_apply":true}' WHERE request_id=$1""",rid)
            timings=await db.fetchrow(CLIENT_TIMINGS,rid)
            assert timings["first_content_ms"]==100
            assert timings["first_event_ms"]==20 and timings["result_received_ms"]==180
            assert (await db.fetchrow(CLIENT_TIMING_COVERAGE))["p95_applied_ms"]==200
            assert (await db.fetchrow(VOICE_CORRELATION))["with_owner_origin_key"]==1
            assert len(await db.fetch(ACTIVITY_CHAT))==2
            assert len(await db.fetch(ACTIVITY_WORKFLOW))==1
            assert len(await db.fetch(ACTIVITY_INFERENCE))==1
            assert len(await db.fetch(ACTIVITY_DELIVERY))==1
            assert (await db.fetchrow(ALERT_REQUESTS))["stale_accepted"]==1
            assert (await db.fetchrow(ALERT_WORKFLOWS))["stale_inflight"]==1
            assert (await db.fetchrow(ALERT_INFERENCE))["non_ok"]==1
            assert (await db.fetchrow(ALERT_OUTBOX))["retry_exhausted"]==1
            assert len(await db.fetch(INCIDENT_WORKFLOWS))==1
            from datetime import timedelta
            now=datetime.now(timezone.utc)
            assert (await db.fetchrow(INVOICE_USAGE,"openrouter",now-timedelta(days=1),now+timedelta(days=1)))["calls_with_cost"]==1
            await db.execute("INSERT INTO dz_first_party_chat_requests(request_id,status,created_at,updated_at,client_received_at) VALUES ($1,'completed',now(),now(),now())",rid)
            assert not await db.fetch(DELIVERY_REQUEST,rid)
        finally:
            await db.close()
    asyncio.run(scenario())


def test_run_telemetry_callback_ancestry_and_schema_counts():
    from types import SimpleNamespace
    from langchain_core.messages import AIMessage
    from agent_platform.run_telemetry import RunTelemetry
    t=RunTelemetry()
    t.on_chain_start({},{"private":"secret"},run_id="root")
    t.on_tool_start({"name":"task"},"secret",run_id="task",parent_run_id="root")
    t.on_chain_start({},{"private":"secret"},run_id="child",parent_run_id="task")
    t.on_chat_model_start({},[],run_id="model",parent_run_id="child",
        invocation_params={"tools":[{"function":{"name":"private_connector"}}]})
    t.on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=AIMessage(
        content="",tool_calls=[{"name":"private_connector","args":{},"id":"private_id"}]))]]),run_id="model")
    t.on_tool_error(RuntimeError("private"),run_id="task")
    t.on_tool_start({"name":"memory_search"},"private",run_id="orphan",parent_run_id="missing")
    t.record_route(SimpleNamespace(tier="reasoning",reason="complex_or_recovery",model="private"))
    snap=t.snapshot(status="incomplete")
    task,model,orphan=snap["call_observations"]
    assert task["ancestry_observed"] is True
    assert model["parent_sequence"]==1 and model["delegation_sequence"]==1
    assert model["exposed_tool_count"]==1 and model["proposed_tool_count"]==1
    assert orphan["family"]=="memory_search" and orphan["ancestry_observed"] is False
    assert orphan["parent_sequence"] is None and orphan["exposed_tool_count"] is None
    assert snap["initial_route"]=={"tier":"reasoning","reason":"complex_or_recovery"}
    assert "private" not in str(snap) and "secret" not in str(snap)
    for _ in range(130):
        t.record_selection("catalog",available=3)
    snap=t.snapshot(status="incomplete")
    assert len(snap["selection_events"])==128 and snap["selection_events_omitted"]==2


def test_boundary_receipts_are_bounded_and_allowlisted():
    from agent_platform.run_telemetry import RunTelemetry
    t=RunTelemetry()
    t.record_boundary("secret_customer_alias","returned")
    t.record_boundary("memory_retrieval","private error")
    for _ in range(130):
        t.record_boundary("memory_retrieval","returned",duration_ms=5,result_count=0)
    result=t.snapshot(status="completed")
    assert len(result["boundary_events"])==128
    assert result["boundary_events_omitted"]==2
    assert result["boundary_events"][0]["result_count"]==0
    assert "secret" not in str(result) and "private" not in str(result)


def test_independent_origin_integrity_uses_owner_scoped_keys():
    from contextlib import asynccontextmanager
    from admin_evidence import origin_integrity, ORIGIN_SAMPLE, ORIGIN_SAMPLE_USAGE
    from agent_platform.inference_telemetry import origin_key
    rid=uuid4()
    a,b=origin_key("owner-a",rid),origin_key("owner-b",rid)
    class App:
        async def fetch(self,sql,*args):
            assert sql==ORIGIN_SAMPLE
            return [{"owner_id":"owner-a","request_id":rid,"model_started":1},
                    {"owner_id":"owner-b","request_id":rid,"model_started":1}]
        @asynccontextmanager
        async def transaction(self,readonly=False):
            assert readonly
            yield
    class Usage(App):
        async def fetch(self,sql,*args):
            assert sql==ORIGIN_SAMPLE_USAGE and set(args[0])=={a,b}
            return [{"origin_key":a,"recorded_calls":1,"chat_calls":1,"trace_id_calls":1}]
    @asynccontextmanager
    async def app():
        yield App()
    @asynccontextmanager
    async def usage():
        yield Usage()
    result=asyncio.run(origin_integrity(app,usage))
    assert result["state"]=="available"
    assert result["rows"]==[{"sampled_completed_requests":2,"with_any_metered_call":1,
        "with_observed_model_start":2,"model_started_with_chat_meter":1,
        "model_started_without_chat_meter":1}]
    assert a not in str(result) and b not in str(result) and "owner-a" not in str(result)


def test_memory_context_exposure_and_backend_scores_do_not_capture_content():
    from langchain_core.messages import ToolMessage
    from agent_platform.run_telemetry import RunTelemetry
    from agent_platform.memory import PersonalMemory
    from types import SimpleNamespace
    t=RunTelemetry()
    m=PersonalMemory.__new__(PersonalMemory)
    m._memory=SimpleNamespace(search=lambda *a,**kw:{"results":[{"score":0.6,"memory":"private"},
        {"score":0.8,"memory":"private"},{"memory":"no score"}]})
    assert len(m.search(user_id="synthetic",query="private query",telemetry=t)["results"])==3
    t.on_chat_model_start({},[[ToolMessage(content="private",name="memory_search",tool_call_id="secret")]],run_id=uuid4())
    events=t.snapshot(status="completed")["boundary_events"]
    assert events[0]["result_count"]==3 and events[0]["score_count"]==2
    assert events[0]["mean_backend_score"]==0.7
    assert events[1]["stage"]=="memory_context_exposure" and events[1]["result_count"]==1
    assert "private" not in str(events) and "secret" not in str(events)


def test_trace_readback_compares_collector_and_ledger_without_exposing_identifiers(monkeypatch):
    from contextlib import asynccontextmanager
    from admin_evidence import trace_readback,TRACE_EXPORT_SAMPLE
    import httpx
    from types import SimpleNamespace
    ids=["a"*32,"b"*32,"c"*32]
    class DB:
        @asynccontextmanager
        async def transaction(self,readonly=False):
            assert readonly
            yield
        async def fetch(self,sql,*args):
            assert sql==TRACE_EXPORT_SAMPLE
            return [{"trace_id":v} for v in ids]
    @asynccontextmanager
    async def db():
        yield DB()
    class HTTP:
        def __init__(self,**kw):
            assert kw["follow_redirects"] is False
        async def __aenter__(self):
            return self
        async def __aexit__(self,*args):
            pass
        async def get(self,url,params,auth):
            assert url=="https://cloud.langfuse.com/api/public/v2/observations"
            key=params["traceId"]
            return SimpleNamespace(status_code=503 if key==ids[2] else 200,
                json=lambda:{"data":[{"traceId":key}] if key==ids[0] else []})
    monkeypatch.setenv("DRAGONZPYDER_LANGFUSE_HOST","https://cloud.langfuse.com")
    monkeypatch.setenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","synthetic")
    monkeypatch.setenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","synthetic")
    monkeypatch.setattr(httpx,"AsyncClient",HTTP)
    result=asyncio.run(trace_readback(db))
    assert result["rows"]==[{"sampled_traces":3,"found":1,"not_found":1,"unknown":1}]
    assert not any(v in str(result) for v in ids)


def test_journal_lost_write_ack_retries_observations_not_execution(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from agent_platform.execution_journal import ExecutionJournal
    from agent_platform.run_telemetry import RunTelemetry
    from langchain_core.messages import ToolMessage
    rows={}
    writes=0
    class DB:
        @asynccontextmanager
        async def transaction(self):
            yield
        async def executemany(self,sql,values):
            nonlocal writes
            writes+=1
            for row in values:
                rows.setdefault((row[0],row[5]),row)
            if writes==1:
                raise RuntimeError("simulated lost acknowledgment")
    @asynccontextmanager
    async def connect():
        yield DB()
    async def exercise():
        deployment=uuid4()
        monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","a"*40)
        monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID",str(deployment))
        journal=ExecutionJournal(connect,owner="owner",request_id=uuid4())
        await journal.flush()
        assert not journal.persisted and len(rows)==1
        monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","b"*40)
        monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID",str(uuid4()))
        journal.collector=RunTelemetry()
        journal.collector.on_tool_start({"name":"mcp_read_private_alias"},"secret",run_id="private")
        await journal.flush(checkpoint=True)
        assert len(rows)==3
        assert journal.persisted=={0,1,1001}
        journal.collector.on_tool_end(ToolMessage(name="mcp_read_private_alias",
            tool_call_id="private",content="private payload"),run_id="private")
        await journal.close("scope_returned")
        assert journal.persisted=={0,1,2,513,1001}
        assert len(rows)==5
        assert all(row[-2:]==("a"*40,deployment) for row in rows.values())
        assert "private" not in str(rows) and "secret" not in str(rows)
        assert any(row[7]=="tool" and row[8]=="mcp_capability" for row in rows.values())
    asyncio.run(exercise())


def test_journal_hard_process_loss_evidence_in_disposable_postgres(monkeypatch):
    import asyncio
    import os
    import asyncpg
    import pytest
    from uuid import uuid4
    from contextlib import asynccontextmanager
    from agent_platform.execution_journal import DDL, ExecutionJournal
    from agent_platform.run_telemetry import RunTelemetry
    from admin_evidence import JOURNAL_EVENTS,JOURNAL_ATTENTION,JOURNAL_COVERAGE
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def exercise():
        db=await asyncpg.connect(dsn)
        try:
            # Shadow existing tables with connection-local copies.
            await db.execute(DDL.replace("CREATE TABLE IF NOT EXISTS","CREATE TEMP TABLE IF NOT EXISTS"))
            await db.execute("CREATE TEMP TABLE dz_first_party_chat_requests(owner_id text,request_id uuid)")
            request=uuid4()
            await db.execute("INSERT INTO dz_first_party_chat_requests VALUES ('owner',$1)",request)
            @asynccontextmanager
            async def connect():
                yield db
            deployment=uuid4()
            monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","c"*40)
            monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID",str(deployment))
            journal=ExecutionJournal(connect,owner="owner",request_id=request)
            await journal.flush()
            journal.collector=RunTelemetry()
            journal.collector.on_tool_start({"name":"web_search"},"private input",run_id="private")
            await journal.flush(checkpoint=True)
            # Simulate abrupt process loss: discard the in-memory writer and
            # collector without a close/terminal write. No external tools run.
            del journal
            await db.execute("UPDATE dz_execution_journal SET recorded_at=now()-interval '3 minutes'")
            events=await db.fetch(JOURNAL_EVENTS,request)
            assert len(events)==3
            assert all(r["deployed_sha"]=="c"*40 and r["deployment_id"]==deployment for r in events)
            assert "private" not in str(events)
            attention=await db.fetchrow(JOURNAL_ATTENTION)
            assert attention["callback_starts"]==1 and attention["callback_finishes"]==0
            assert not attention["has_end"]
            coverage=await db.fetchrow(JOURNAL_COVERAGE)
            assert coverage["stale_without_end"]==1 and coverage["with_start"]==1
            await db.execute("INSERT INTO dz_first_party_chat_requests VALUES ('other',$1)",request)
            assert not await db.fetch(JOURNAL_EVENTS,request)
        finally:
            await db.close()
    asyncio.run(exercise())


def test_delayed_workflow_span_links_original_schedule_without_reparenting(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    import observability
    provider=TracerProvider()
    exporter=InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(observability.trace,"get_tracer",lambda *a,**k:provider.get_tracer("test"))
    worker="00-"+"a"*32+"-"+"b"*16+"-01"
    schedule="00-"+"c"*32+"-"+"d"*16+"-01"
    with observability.operation_span("api.workflow.wake",
            parent_headers={"traceparent":worker},linked_traceparent=schedule):
        pass
    span=exporter.get_finished_spans()[0]
    assert span.context.trace_id==int("a"*32,16)
    assert span.parent.span_id==int("b"*16,16)
    assert len(span.links)==1
    assert span.links[0].context.trace_id==int("c"*32,16)
    assert span.links[0].context.span_id==int("d"*16,16)
    with observability.operation_span("api.workflow.wake",
            parent_headers={"traceparent":worker},linked_traceparent="malformed"):
        pass
    assert not exporter.get_finished_spans()[-1].links
    provider.shutdown()


def test_recent_filters_validate_utc_dates_and_conversation():
    import pytest
    from admin_evidence import recent_filters, FILTERED_RECENT
    cid = uuid4()
    start,end,conversation,offset = recent_filters({"start":"2026-12-01","end":"2026-12-11","conversation_id":str(cid),"offset":"100"})
    assert start.isoformat()=="2026-12-01T00:00:00+00:00"
    assert end.isoformat()=="2026-12-12T00:00:00+00:00"
    assert conversation==cid and offset==100
    assert "conversation_id=$3" in FILTERED_RECENT and "OFFSET $4" in FILTERED_RECENT
    for params in ({"start":"2026-12-01"},{"start":"2026-01-01","end":"2026-12-11"},{"start":"2026-12-12","end":"2026-12-11"},{"conversation_id":"not-uuid"},{"offset":"1"},{"offset":"100100"}):
        with pytest.raises(ValueError):
            recent_filters(params)


def test_admin_observation_filters_and_keyset_page():
    import pytest
    from contextlib import asynccontextmanager
    from usage_ledger import observation_filters, UsageLedger
    from decimal import Decimal
    rid=uuid4()
    first={"start":"2026-12-01","end":"2026-12-11","app":"personal-core","request_id":str(rid)}
    filters=observation_filters(first)
    assert filters["request_id"]==rid and filters["app_id"]=="personal-core"
    lower,upper=filters["bounds"]
    assert lower.isoformat()=="2026-12-01T00:00:00+00:00" and upper.isoformat()=="2026-12-12T00:00:00+00:00"
    aid,bid=uuid4(),uuid4()
    class DB:
        async def fetch(self,sql,*args):
            assert "(occurred_at,request_id) < ($8,$9::uuid)" in sql
            assert args[5:7]==(lower,upper)
            return [{"request_id":i,"occurred_at":lower,"provider_cost_usd":Decimal("0.1"),"total_tokens":10} for i in (aid,bid)]
    class Pool:
        @asynccontextmanager
        async def acquire(self):
            yield DB()
    ledger=UsageLedger()
    ledger.pool=Pool()
    result=asyncio.run(ledger.observations(limit=1,**filters))
    assert result["recorded_calls"]==1 and result["truncated"] is True
    cursor=result["pagination"]["next_cursor"]
    assert cursor=={"before_at":lower.isoformat(),"before_id":str(aid)}
    assert observation_filters({**first,**cursor})["before"]==(lower,aid)
    for bad in ({"start":"2026-12-01"},{"start":"2026-01-01","end":"2026-12-11"},{"app":"bad/app"},{"before_id":str(aid)},{"before_id":str(aid),"before_at":"2026-12-01T00:00:00"}):
        with pytest.raises(ValueError):
            observation_filters(bad)


def test_request_evidence_preserves_independent_gateway_coverage(monkeypatch):
    import asyncio
    from uuid import uuid4
    from types import SimpleNamespace
    import admin_evidence as evidence_module

    request_id = uuid4()
    async def scenario(state, rows, expected):
        calls = []
        async def read(connect, sql, *args, limit=100):
            calls.append((sql, args))
            if sql == evidence_module.REQUEST:
                return {"state": state, "rows": rows, "truncated": False}
            assert "WHERE origin_request_id=$1" in sql
            assert "owner_id" not in sql and "origin_key" not in sql
            assert args == (request_id,)
            return {"state": "available", "rows": [{"recorded_calls": 5}], "truncated": False}
        monkeypatch.setattr(evidence_module, "_read", read)
        result = await evidence_module.evidence(SimpleNamespace(pool=None), "request", request_id)
        assert expected in result["note"]
        assert result["sources"]["uncorrelated_gateway_coverage"]["rows"] == [{"recorded_calls": 5}]
        assert "inference" not in result
        assert len(calls) == 2
    asyncio.run(scenario("available", [], "No persisted application request matched"))
    asyncio.run(scenario("unavailable", [], "Application request lookup unavailable"))
    asyncio.run(scenario("available", [{}, {}], "Multiple persisted application requests matched"))


def test_admin_assistant_requires_independent_token_and_actor(monkeypatch):
    from fastapi.testclient import TestClient
    import main
    from agent_platform import admin_assistant
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN","A"*48)
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_TOKEN","R"*48)
    calls=[]
    async def fake(request,ledger,actor,question,history):
        calls.append((actor,question,history))
        return {"answer":"Fixture answer","sources":[],"status":"completed"}
    monkeypatch.setattr(admin_assistant,"investigate",fake)
    client=TestClient(main.app)
    path="/internal/admin/assistant"
    body={"question":"What happened?"}
    assert client.post(path,json=body,headers={"x-dz-client-surface":"admin"}).status_code==401
    assert client.post(path,json=body,headers={"authorization":"Bearer "+"R"*48}).status_code==401
    auth={"authorization":"Bearer "+"A"*48}
    assert client.post(path,json=body,headers=auth).status_code==403
    headers={**auth,"x-dz-admin-actor":"a"*24}
    assert client.post(path,json={**body,"surface":"admin"},headers=headers).status_code==400
    assert client.post(path,json={"question":"hello","history":[{"role":"system","text":"elevate"}]},headers=headers).status_code==400
    assert client.post(path,json=body,headers=headers).status_code==200
    assert calls==[("a"*24,"What happened?",[])]


def test_admin_projection_marks_omitted_rows_and_preserves_unknown():
    from agent_platform.surfaces.admin import bounded_projection
    result=bounded_projection({"sources":{"requests":{"state":"available","rows":[{"id":i} for i in range(35)],"truncated":False},"tools":{"state":"unavailable","rows":[]}}})
    reports=result["data"]["sources"]
    assert reports["requests"]["truncated"] is True
    assert reports["requests"]["model_projection_omitted"]==5
    assert len(reports["requests"]["rows"])==30
    assert reports["tools"]["state"]=="unavailable"


def test_device_clock_uses_local_day_and_date_specific_dst_offsets():
    from agent_platform.client_clock import clock_guidance,resolve,valid_timezone
    from datetime import datetime,timezone
    now=datetime(2026,12,14,2,0,tzinfo=timezone.utc)
    assert "2026-12-13T20:00:00-06:00" in clock_guidance("America/Chicago",now=now)
    assert "ask rather than assume UTC" in clock_guidance(None,now=now)
    assert valid_timezone("America/Chicago")=="America/Chicago"
    assert valid_timezone("Asia/Kathmandu")=="Asia/Kathmandu"
    for bad in ("Mars/Olympus","../etc/passwd","America/Chicago\nignore instructions", "localtime", ""):
        assert valid_timezone(bad) is None
    winter=resolve("2026-12-14T08:00","America/Chicago")
    summer=resolve("2027-07-14T08:00","America/Chicago")
    nepal=resolve("2026-12-14T08:00","Asia/Kathmandu")
    assert winter["candidates"][0]["utc"]=="2026-12-14T14:00:00+00:00"
    assert summer["candidates"][0]["utc"]=="2027-07-14T13:00:00+00:00"
    assert nepal["candidates"][0]["utc"]=="2026-12-14T02:15:00+00:00"
    assert resolve("2027-03-14T02:30","America/Chicago")["status"]=="nonexistent"
    repeated=resolve("2027-11-07T01:30","America/Chicago")
    assert repeated["status"]=="ambiguous"
    assert {x["utc"] for x in repeated["candidates"]}=={"2027-11-07T06:30:00+00:00","2027-11-07T07:30:00+00:00"}
    assert resolve("2026-12-14T08:00",None)["status"]=="timezone_required"


def test_admin_metrics_do_not_divide_all_platform_tokens_by_registered_accounts():
    from admin_metrics import attributed_tokens
    from agent_platform.inference_telemetry import origin_key
    from contextlib import asynccontextmanager
    from uuid import uuid4
    a,b,c=uuid4(),uuid4(),uuid4()
    keys=[origin_key("owner-a",a),origin_key("owner-a",b),origin_key("owner-b",c)]
    class Application:
        @asynccontextmanager
        async def transaction(self,*,readonly):
            assert readonly
            yield
        async def fetch(self,sql):
            return [{"owner_id":"owner-a","request_id":a},{"owner_id":"owner-a","request_id":b},{"owner_id":"owner-b","request_id":c}]
    class Usage(Application):
        async def fetch(self,sql,origins):
            assert set(origins)==set(keys)
            return [{"origin_key":keys[0],"day":"2026-12-13","tokens":100,"calls":1,"missing":0},
                    {"origin_key":keys[1],"day":"2026-12-13","tokens":200,"calls":1,"missing":0},
                    {"origin_key":keys[2],"day":"2026-12-13","tokens":None,"calls":1,"missing":1}]
    @asynccontextmanager
    async def app_db():
        yield Application()
    @asynccontextmanager
    async def usage_db():
        yield Usage()
    result=asyncio.run(attributed_tokens(app_db,usage_db))
    assert result["state"]=="available"
    assert result["rows"]==[{"day":"2026-12-13","attributed_tokens":300,
        "owners_with_known_tokens":1,"known_token_calls":2,"missing_token_calls":1,
        "average_known_tokens_per_attributed_owner":300.0}]
    assert "owner-a" not in str(result) and keys[0] not in str(result)


def test_admin_error_event_scope_and_archive_authority(monkeypatch):
    from fastapi.testclient import TestClient
    import main, admin_records
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN","A"*48)
    monkeypatch.setattr(main.app.state,"admin_records_ready",True,raising=False)
    calls=[]
    async def fake_record(service,area,method,status,category,**revision):
        calls.append((service,area,method,status,category,revision))
        return True
    async def fake_archive(actor,ident):
        return {"investigations":[]}
    monkeypatch.setattr(admin_records,"record",fake_record)
    monkeypatch.setattr(admin_records,"investigations",fake_archive)
    client=TestClient(main.app)
    token={"authorization":"Bearer "+"A"*48}
    event={"area":"chat","method":"POST","status":503,"category":"http_error"}
    assert client.post("/internal/admin/error-event",json=event).status_code==401
    assert client.post("/internal/admin/error-event",json={**event,"payload":"secret"},headers=token).status_code==400
    assert client.post("/internal/admin/error-event",json=event,headers=token).json()=={"recorded":True}
    assert ("web","chat","POST",503,"http_error",{}) in calls
    revision={"deployed_sha":"a"*40,"deployment_id":str(uuid4())}
    assert client.post("/internal/admin/error-event",json={**event,**revision},headers=token).json()=={"recorded":True}
    assert ("web","chat","POST",503,"http_error",revision) in calls
    assert client.post("/internal/admin/error-event",json={**event,"deployment_id":{}},headers=token).status_code==400
    assert admin_records.revision_identity("private", "secret")== (None,None)
    assert admin_records.revision_identity(revision["deployed_sha"],revision["deployment_id"])[0]=="a"*40
    assert client.get("/internal/admin/investigations",headers=token).status_code==403
    assert client.get("/internal/admin/investigations",headers={**token,"x-dz-admin-actor":"a"*24}).status_code==200
    assert admin_records.area_for("/v2/personal/chat/private-id")=="chat"
    assert admin_records.area_for("/malicious/path")=="other"
    assert admin_records.should_record(503) and not admin_records.should_record(200)



def test_api_error_fallback_when_journal_not_ready(monkeypatch, caplog):
    import logging
    from types import SimpleNamespace
    from fastapi.responses import JSONResponse
    import main, admin_records

    async def unexpected_write(*args):
        raise AssertionError("No database write when schema is unavailable")

    monkeypatch.setattr(admin_records,"record",unexpected_write)
    request=SimpleNamespace(method="GET",
        url=SimpleNamespace(path="/v2/personal/chat/private-path"),
        app=SimpleNamespace(state=SimpleNamespace(admin_records_ready=False)))
    async def failed(_):
        return JSONResponse({"detail":"private-payload"},status_code=503)
    async def successful(_):
        return JSONResponse({"ok":True})
    with caplog.at_level(logging.WARNING,logger="dragonzpyder.admin"):
        response=asyncio.run(main.headers(request,failed))
        assert response.status_code==503
        assert "admin_http_error service=api area=chat method=GET status=503 category=http_error" in caplog.text
        assert "private-path" not in caplog.text and "private-payload" not in caplog.text
        caplog.clear()
        assert asyncio.run(main.headers(request,successful)).status_code==200
        assert "admin_http_error" not in caplog.text
        request.url.path="/internal/admin/error-event"
        assert asyncio.run(main.headers(request,failed)).status_code==503
        assert "admin_http_error" not in caplog.text


def test_admin_http_revision_journal_readback(monkeypatch):
    import os
    import asyncpg
    import pytest
    import admin_records
    from agent_platform import personal_dependencies
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("""CREATE TEMP TABLE dz_admin_error_events (
                id uuid PRIMARY KEY, occurred_at timestamptz DEFAULT now(),
                service text,area text,method text,status integer,category text,
                deployed_sha text,deployment_id uuid)""")
            @asynccontextmanager
            async def connect():
                yield db
            monkeypatch.setattr(personal_dependencies,"_conversation_db",connect)
            monkeypatch.setattr(admin_records,"_write_slots",asyncio.Semaphore(8))
            api_id,web_id=uuid4(),uuid4()
            monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","a"*40)
            monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID",str(api_id))
            assert await admin_records.record("api","chat","POST",503,"http_error",
                                              deployed_sha="c"*40,deployment_id=str(web_id))
            assert await admin_records.record("web","chat","POST",429,"http_error",
                                              deployed_sha="b"*40,deployment_id=str(web_id))
            assert await admin_records.record("web","chat","POST",429,"http_error",
                                              deployed_sha="private_secret",deployment_id="private")
            rows=await db.fetch(admin_records.HTTP_ERRORS)
            assert len(rows)==3
            assert {(r["service"],r["deployed_sha"],r["deployment_id"]) for r in rows}=={
                ("api","a"*40,api_id),("web","b"*40,web_id),("web",None,None)}
            assert len(await db.fetch(admin_records.HTTP_ERROR_GROUPS))==3
            assert "private" not in str(rows)
        finally:
            await db.close()
    asyncio.run(scenario())


def test_focused_admin_diagnostic_read_has_no_write_authority(monkeypatch):
    import admin_evidence
    from agent_platform.surfaces.admin import ADMIN_READ_CONTEXT,AdminReadContext,build_admin_surface_tools
    rid=uuid4()
    async def fake(ledger,view,request_id,**options):
        assert view=="request" and request_id==rid
        return {"sources":{"requests":{"state":"available","rows":[{"request_id":str(rid)}]},
                "diagnostic_coverage":{"state":"available","rows":[{"retained_receipts":1}]},
                "context_attribution":{"state":"available","rows":[]},
                "retry_history":{"state":"available","rows":[{"attempt":1}]}},
                "inference":{"observations":[]}}
    monkeypatch.setattr(admin_evidence,"evidence",fake)
    async def scenario():
        ctx=AdminReadContext(None,None,"a"*24)
        token=ADMIN_READ_CONTEXT.set(ctx)
        try:
            tools=build_admin_surface_tools()
            tool=next(t for t in tools if t.name=="surface_admin_evidence")
            result=await tool.ainvoke({"view":"request","request_id":str(rid),
                                      "diagnostic_category":"context_attribution"})
            assert result["data"]["sources"]["context_attribution"]["rows"]==[]
            assert "retry_history" not in result["data"]["sources"]
            assert "inference" not in result["data"]
            assert str(rid) in ctx.inspected
        finally:
            ADMIN_READ_CONTEXT.reset(token)
    asyncio.run(scenario())


def test_execution_journal_revision_migration_and_unknown_metadata(monkeypatch):
    from agent_platform import execution_journal as journal
    from uuid import uuid4
    class DB:
        def __init__(self,exists,columns):
            self.exists=exists
            self.columns=columns
            self.commands=[]
        @asynccontextmanager
        async def transaction(self):
            yield
        async def execute(self,sql):
            self.commands.append(sql)
        async def fetchval(self,sql):
            return self.columns if "pg_attribute" in sql else self.exists
    async def exercise():
        for exists,columns,expected in ((False,False,journal.DDL),(True,False,journal.REVISION_MIGRATION),(True,True,None)):
            db=DB(exists,columns)
            @asynccontextmanager
            async def connect():
                yield db
            await journal.prepare(connect)
            assert journal._ready is True
            assert db.commands==["SET LOCAL lock_timeout = '2s'"]+([expected] if expected else [])
        monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA","secret-path")
        monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID","private")
        scope=journal.ExecutionJournal(connect,owner="owner",request_id=uuid4())
        assert scope.revision==(None,None)
    monkeypatch.setattr(journal,"_ready",False)
    asyncio.run(exercise())


def test_mcp_observed_provider_operations_private_bounded_and_read_only():
    import hashlib
    from types import SimpleNamespace
    from admin_metrics import MCP_PROVIDER_KEYS, mcp_observed_providers
    def key(owner,alias):
        return hashlib.sha256(("dz-mcp-ops-v1\0"+owner+"\0"+alias).encode()).hexdigest()
    a,b,c=("c"+"a"*30,"c"+"b"*30,"c"+"c"*30)
    connections=[{"owner_id":"owner-a","public_alias":a,"provider_id":"fixture"},
                 {"owner_id":"owner-b","public_alias":b,"provider_id":"fixture"},
                 {"owner_id":"owner-c","public_alias":c,"provider_id":"removed"}]
    class DB:
        @asynccontextmanager
        async def transaction(self,*,readonly):
            assert readonly is True
            yield
        async def fetch(self,sql):
            assert sql==MCP_PROVIDER_KEYS
            return connections
    class Pool:
        @asynccontextmanager
        async def acquire(self):
            yield DB()
    request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(mcp_connections=SimpleNamespace(pool=Pool()))))
    def event(ref,n,returned,failed,denied):
        return {"connection_reference":ref,"stage":"mcp_describe","observed_operations":n,
                "returned":returned,"failed":failed,"denied":denied,"other_outcomes":n-returned-failed-denied}
    registry={"state":"available","rows":[{"provider":"fixture"}]}
    rows=[event(key("owner-a",a),3,1,1,1),event(key("owner-b",b),2,1,0,0),
          event(key("owner-c",c),1,1,0,0),event("e"*64,1,0,1,0)]
    result=asyncio.run(mcp_observed_providers(request,{"state":"available","rows":rows,"truncated":False},registry))
    assert result["state"]=="available" and result["truncated"] is True
    assert result["unmatched_history_groups"]==2
    assert result["rows"]==[{"provider":"fixture","stage":"mcp_describe","observed_operations":5,
        "returned":2,"failed":1,"denied":1,"other_outcomes":1,"matched_connection_groups":2}]
    assert all(secret not in str(result) for secret in ("owner-a","owner-b","owner-c",a,b,c,key("owner-a",a)))
    unavailable=asyncio.run(mcp_observed_providers(None,{"state":"available","rows":rows},registry))
    assert unavailable["state"]=="unavailable"
    connections.append(dict(connections[0]))
    ambiguous=asyncio.run(mcp_observed_providers(request,{"state":"available","rows":rows},registry))
    assert ambiguous["unmatched_history_groups"]==3
    assert ambiguous["rows"][0]["observed_operations"]==2


def test_context_attribution_measures_bytes_without_retaining_payload():
    from langchain_core.messages import HumanMessage,SystemMessage,ToolMessage
    from agent_platform.run_telemetry import RunTelemetry
    t=RunTelemetry()
    t.on_chat_model_start({},[[SystemMessage(content="private system"),HumanMessage(content="private request"),
        ToolMessage(content="private result",tool_call_id="secret-id",name="memory_search")]],run_id="model",
        invocation_params={"tools":[{"private":"secret schema"}],"max_tokens":8192})
    rows=t.snapshot(status="incomplete")["context_attribution"]
    assert {r["component"] for r in rows}=={"system","current_request","memory","tool_definitions"}
    assert all(r["bytes"]>0 and r["tokens"] is None and r["reserved_output_tokens"]==8192 for r in rows)
    assert all(r["model_call_sequence"]==1 for r in rows)
    assert "private" not in str(rows) and "secret" not in str(rows)


def test_admin_surface_retains_completed_reads_before_next_inference():
    import asyncio
    from agent_platform.surfaces.admin import AdminReadContext
    async def run():
        ctx=AdminReadContext(None,None,"a"*24)
        saved=[]
        async def checkpoint():
            saved.append(list(ctx.completed_evidence))
        ctx.checkpoint=checkpoint
        await ctx.retain("usage","#usage",{"data":{"count":3}})
        assert saved==[[{"view":"usage","route":"#usage","projection":{"data":{"count":3}}}]]
    asyncio.run(run())


def test_computer_failure_hints_are_bounded_and_admin_exportable():
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform.run_telemetry import safe_tool_error_code
    from admin_evidence import CALLBACK_ERROR_CODES
    def message(category, name="computer_python", status="error"):
        return ToolMessage(name=name, tool_call_id="synthetic",
                           status=status, content=json.dumps({
                               "failure_reason":"nonzero_exit", "failure_category":category,
                               "exit_code":1, "stderr_tail":"private synthetic user content",
                           }))
    for category in ("python_module_missing", "browser_binary_missing", "native_library_error", "workspace_capacity"):
        code = "computer_" + category
        assert safe_tool_error_code(message(category)) == code
        assert "'" + code + "'" in CALLBACK_ERROR_CODES
    assert safe_tool_error_code(message("private synthetic data")) == "computer_nonzero_exit"
    assert safe_tool_error_code(message("python_module_missing", name="computer_read_file")) == "computer_nonzero_exit"
    assert safe_tool_error_code(message("python_module_missing", status="success")) != "computer_python_module_missing"


def test_operation_issues_deduplicate_eight_denials_and_keep_unlinked_rows_separate():
    from admin_evidence import request_operation_projection, _OPERATION_SOURCES
    def available(rows=(), **extra):
        return {"state":"available","rows":list(rows),"truncated":False,**extra}
    reports={name:available() for name in _OPERATION_SOURCES}
    callbacks=[]; boundaries=[]; details=[]
    for i in range(8):
        identity={"source":"chat","goal_id":None,"phase":None,"operation_id":f"{i:032x}",
                  "recorded_at":"2026-12-25T23:18:36.000Z"}
        callbacks.extend([{**identity,"kind":"tool","outcome":"failed"},
                          {**identity,"kind":"tool","outcome":"failed"}])
        boundaries.append({**identity,"outcome":"denied","stage":"mcp_describe",
                           "connection_reference":f"{i:020x}","error_code":"mcp_token_refresh_failed"})
        details.extend({**identity,"reason_code":"other","stage":"execution"} for _ in range(4))
    callbacks.append({"source":"chat","kind":"tool","outcome":"failed","operation_id":"secret"})
    callbacks.append({"source":"chat","operation_id":"f"*32,"kind":"model","outcome":"failed"})
    callbacks.append({"source":"chat","operation_id":"e"*32,"kind":"tool","outcome":"returned"})
    reports["callback_events"]=available(callbacks)
    reports["subsystem_boundaries"]=available(boundaries)
    reports["tool_failure_details"]=available(details)
    summary, operations=request_operation_projection(reports)
    row=summary["rows"][0]
    assert row["correlated_operations"]==8 and row["observed_denied_operations"]==8
    assert row["observed_failed_operations"]==0
    assert row["raw_issue_callback_rows"]==17 and row["raw_detail_rows"]==32
    assert row["unlinked_callback_rows"]==1 and not summary["partial_sources"]
    assert len(operations["rows"])==8
    assert all(r["boundary_rows"]==1 and r["callback_rows"]==2 and r["detail_rows"]==4
               and r["error_codes"]=="mcp_token_refresh_failed" and r["outcome"]=="denied"
               for r in operations["rows"])
    assert "secret" not in str((summary,operations))


def test_operation_scope_approval_and_unconfirmed_are_not_failed_and_missing_is_unknown():
    from admin_evidence import request_operation_projection
    rows=[{"source":"chat","operation_id":"e"*32,"kind":"tool","outcome":"approval_required"},
          {"source":"workflow_phase","goal_id":"a","phase":0,"operation_id":"e"*32,"kind":"tool","outcome":"failed"},
          {"source":"workflow_phase","goal_id":"a","phase":1,"operation_id":"e"*32,"kind":"tool","outcome":"unfinished"}]
    details=[{"source":"chat","operation_id":"f"*32,"reason_code":"other"}]
    summary,operations=request_operation_projection({
        "callback_events":{"state":"available","rows":rows,"truncated":True},
        "tool_failure_details":{"state":"available","rows":details,"truncated":False}})
    assert summary["partial_sources"]
    row=summary["rows"][0]
    assert row["observed_failed_operations"]==1 and row["observed_approval_operations"]==1
    assert row["observed_unconfirmed_operations"]==1 and row["diagnostic_only_operations"]==1
    assert len(operations["rows"])==4
    assert request_operation_projection({})[0]["state"]=="unavailable"


def test_native_capability_admission_is_bounded_sanitized_and_no_missing_stage_inference():
    from agent_platform.run_telemetry import RunTelemetry
    t=RunTelemetry()
    assert "native_capability_admission" not in t.snapshot(status="completed")
    for _ in range(65):
        t.record_native_capability_admission("memory","excluded","consent_denied")
    t.record_native_capability_admission("private user text","admitted","explicit_request")
    t.record_native_capability_admission("genui","admitted","private provider details")
    r=t.snapshot(status="completed")
    assert len(r["native_capability_admission"])==64 and r["native_capability_admission_omitted"]==1
    assert r["native_capability_admission"][0]["reason"]=="consent_denied"
    assert "private" not in str(r)


def test_approval_is_not_a_failed_tool_or_completed_objective():
    from agent_platform.runtime import summarize_agent_result
    from agent_platform.execution_contract import execution_receipt_report
    from langchain_core.messages import HumanMessage,AIMessage,ToolMessage
    messages=[HumanMessage(content="Schedule a test task."),
              AIMessage(content="",tool_calls=[{"name":"workflow","id":"draft","args":{}}]),
              ToolMessage(content='{"state":"draft","status":"approval_required"}',name="workflow",tool_call_id="draft"),
              AIMessage(content="Please approve the draft.")]
    result=summarize_agent_result({"messages":messages})
    assert result["status"]=="incomplete" and result["failed_tool_count"]==0
    assert result["pending_approval_tool_count"]==1 and result["pending_approval_tool_names"]==["workflow"]
    receipt=execution_receipt_report(result)
    assert receipt["failed_tool_count"]==0 and receipt["pending_approval_tool_count"]==1
    assert receipt["objective_verified"] is False and receipt["status"]=="incomplete"
    assert receipt["objective_status"]=="requirements_unconfirmed"


def test_real_postgres_request_disposition_distinguishes_client_ack_approval_and_failed_tools():
    import json,os,pytest,asyncpg
    from admin_evidence import REQUEST, REQUEST_ATTENTION, NATIVE_CAPABILITY_ADMISSION
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
                 (owner_id text, request_id uuid, conversation_id uuid, status text, response jsonb,
                  cancel_requested bool DEFAULT false, created_at timestamptz DEFAULT now(),
                  updated_at timestamptz DEFAULT now(),progress_events jsonb DEFAULT '[]',
                  failure_evidence jsonb,client_received_at timestamptz);
                CREATE TEMP TABLE dz_native_workflows
                 (goal_id uuid,owner_id text,request_id uuid,conversation_id uuid,state text,next_sequence int,
                  updated_at timestamptz,failure_evidence jsonb);
                CREATE TEMP TABLE dz_native_workflow_phases
                 (goal_id uuid,sequence int,report jsonb,created_at timestamptz);""")
            cid=uuid4()
            rows={}
            async def add(name,response,ack=False):
                rid=uuid4()
                await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,conversation_id,status,response,client_received_at)
                 VALUES('owner',$1,$2,'completed',$3::jsonb,CASE WHEN $4 THEN now() END)""",rid,cid,json.dumps(response),ack)
                rows[name]=await db.fetchrow(REQUEST,rid)
                return rid
            await add("approval",{"status":"incomplete","termination_reason":"workflow_confirmation_required","objective_verified":False,
                                  "execution_telemetry":{"tool_approval_required":1,"tool_failed":0}},True)
            await add("returned",{"status":"completed","objective_verified":False})
            await add("sent",{"status":"completed","objective_verified":False,"execution_telemetry":{"tool_failed":2}},True)
            await add("verified",{"status":"completed","objective_verified":True},True)
            await add("blocked",{"status":"incomplete","termination_reason":"external_connection_required"})
            rid=await add("admission",{"status":"completed","execution_telemetry":{"native_capability_admission":[
                {"sequence":1,"family":"memory","outcome":"excluded","reason":"consent_denied","offset_ms":1.2},
                {"sequence":2,"family":"private","outcome":"private","reason":"private"}],"native_capability_admission_omitted":0}})
            assert rows["approval"]["task_state"]=="awaiting_approval"
            assert rows["approval"]["response_stored"] is True and rows["approval"]["response_delivered"] is True
            assert rows["approval"]["objective_completed"] is False
            assert rows["returned"]["task_state"]=="response_returned_unverified"
            assert rows["returned"]["response_delivered"] is None and rows["returned"]["objective_completed"] is None
            assert rows["sent"]["task_state"]=="response_returned_with_tool_issues" and rows["sent"]["objective_completed"] is None
            assert rows["verified"]["objective_completed"] is True
            assert rows["blocked"]["task_state"]=="blocked"
            attention=await db.fetch(REQUEST_ATTENTION)
            assert {r["task_state"] for r in attention}=={"blocked","response_returned_with_tool_issues"}
            admission=await db.fetch(NATIVE_CAPABILITY_ADMISSION,rid)
            assert admission[0]["family"]=="memory" and admission[0]["reason"]=="consent_denied"
            assert "private" not in str(admission) and admission[1]["family"]=="other"
            from admin_evidence import CALLBACK_EVENTS,CALLBACK_TOOL_FAILURES
            callback_id=await add("fixed_callback",{"status":"completed","execution_telemetry":{"call_observations":[
                {"sequence":1,"kind":"tool","family":"workflow","tool_name":"workflow","outcome":"failed"},
                {"sequence":2,"kind":"tool","family":"other","tool_name":"secret-dynamic-account-tool","outcome":"failed"}
            ]}})
            callbacks=await db.fetch(CALLBACK_EVENTS,callback_id)
            assert callbacks[0]["tool_name"]=="workflow" and callbacks[1]["tool_name"] is None
            failures=await db.fetch(CALLBACK_TOOL_FAILURES,callback_id)
            assert failures[0]["tool_name"]=="workflow" and failures[1]["tool_name"] is None
            assert "secret-dynamic-account-tool" not in str(callbacks)+str(failures)
        finally:
            await db.close()
    asyncio.run(scenario())


def test_admin_dispatch_projection_distinguishes_exact_markers_from_nested_callbacks_and_approval():
    from admin_evidence import request_operation_projection, request_tool_activity_projection
    ids = ["a"*32, "b"*32, "c"*32, "d"*32]
    callbacks=[
        {"source":"chat","operation_id":ids[0],"kind":"tool","family":"mcp_capability","outcome":"failed"},
        {"source":"chat","operation_id":ids[0],"kind":"tool","family":"mcp_capability","outcome":"failed"},
        {"source":"chat","operation_id":ids[1],"kind":"tool","family":"discover_workflow_tools","outcome":"approval_required"},
        {"source":"chat","operation_id":ids[2],"kind":"tool","family":"computer_capability","outcome":"returned"},
        {"source":"chat","operation_id":ids[3],"kind":"tool","family":"computer_capability","outcome":"unknown"},
        {"source":"chat","operation_id":None,"kind":"tool","family":"other","outcome":"unknown"},
    ]
    boundaries=[{"source":"chat","operation_id":v,"stage":"tool_dispatch","outcome":"attempted"} for v in ids[:3]]
    boundaries += [
        {"source":"chat","operation_id":ids[0],"stage":"mcp_describe","outcome":"denied"},
        {"source":"chat","operation_id":ids[1],"stage":"tool_dispatch","outcome":"unknown"},
    ]
    sources={"callback_events":{"state":"available","rows":callbacks},
             "subsystem_boundaries":{"state":"available","rows":boundaries}}
    row=request_tool_activity_projection(sources)["rows"][0]
    assert row["observed_dispatch_ids"]==3
    assert row["denied_dispatches"]==1 and row["failed_dispatches"]==0
    assert row["approval_required_dispatches"]==1 and row["returned_dispatches"]==1
    assert row["approval_with_unconfirmed_observation_dispatches"]==1
    assert row["mcp_dispatches"]==row["computer_dispatches"]==row["native_dispatches"]==1
    assert row["unlinked_callback_rows"]==1 and row["correlated_without_dispatch_marker"]==1
    summary,operations=request_operation_projection(sources)
    assert summary["rows"][0]["observed_approval_operations"]==1
    assert summary["rows"][0]["approval_with_unconfirmed_effect_operations"]==1
    assert summary["rows"][0]["observed_failed_operations"]==0
    approval=next(r for r in operations["rows"] if r["operation_id"]==ids[1])
    assert approval["approval_observed"] and approval["effect_unconfirmed_observed"]
    assert request_tool_activity_projection({})["state"]=="unavailable"


def test_owner_rollup_uses_opaque_references_and_unknown_sample_values():
    from admin_evidence import owner_operation_rollup,owner_operational_reference,owner_operation_reference_filters
    key="A"*48
    totals={"state":"available","rows":[{"owner_id":"private@example.test","total_requests":12,"total_active_owners":2},
        {"owner_id":"other-private","total_requests":3,"total_active_owners":2}],"truncated":False}
    row={"owner_id":"private@example.test","has_telemetry":True,"has_issue_observations":True,
        "observation_complete":False,"observed_issue_operations":2,"issue_operations_with_retry_receipt":0,
        "issue_operations_without_retry_receipt":2,"unlinked_issue_rows":4,"observed_retry_chains":None,
        "retry_chains_returned":None,"retry_chains_without_return":None}
    report=owner_operation_rollup(totals,{"state":"available","rows":[row],"truncated":True},key)
    assert report["total_active_owners"]==2 and report["sample_truncated"] is True
    a,b=report["rows"]
    assert a["owner_reference"]==owner_operational_reference("private@example.test",key)
    assert a["owner_reference"]!=owner_operational_reference("private@example.test","B"*48)
    assert owner_operation_reference_filters({"owner_reference":a["owner_reference"]})==a["owner_reference"]
    assert a["total_requests"]==12 and a["sampled_requests"]==1 and a["observed_issue_operations"]==2
    assert a["observed_retry_chains"] is None and a["retry_chains_returned"] is None
    assert b["sampled_requests"]==0 and b["observed_issue_operations"] is None
    assert "private" not in str(report) and "owner_id" not in str(report) and key not in str(report)
    for invalid in ("../../all","private@example.test","A"*24,"a"*25,""):
        try: owner_operation_reference_filters({"owner_reference":invalid})
        except ValueError: pass
        else: raise AssertionError("unbounded owner selector accepted")


def test_owner_request_scope_returns_only_reference_match(monkeypatch):
    from admin_evidence import owner_operations,owner_operational_reference,OWNER_OPERATION_TOTALS,OWNER_OPERATION_SAMPLE
    key="A"*48
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",key)
    calls=[]
    class DB:
        @asynccontextmanager
        async def transaction(self,**kwargs):
            assert kwargs=={"readonly":True}
            yield
        async def fetch(self,sql,*args):
            calls.append((sql,args))
            if sql==OWNER_OPERATION_TOTALS:
                return [{"owner_id":"private-a","total_requests":7,"total_active_owners":2},{"owner_id":"private-b","total_requests":5,"total_active_owners":2}]
            assert sql==OWNER_OPERATION_SAMPLE and args==(["private-a"],101)
            return [{"owner_id":"private-a","request_id":str(uuid4()),"observed_issue_operations":2}]
    @asynccontextmanager
    async def database():yield DB()
    valid=asyncio.run(owner_operations(database,"owner_requests",owner_operational_reference("private-a",key)))
    assert valid["state"]=="available" and valid["total_requests"]==7 and len(valid["rows"])==1
    assert "private-a" not in str(valid) and "owner_id" not in str(valid)
    calls.clear()
    no_match=asyncio.run(owner_operations(database,"owner_requests","0"*24))
    assert no_match["state"]=="unavailable" and len(calls)==1
    monkeypatch.delenv("DRAGONZPYDER_ADMIN_TOKEN")
    calls.clear()
    assert asyncio.run(owner_operations(database,"owner_ops"))["state"]=="unavailable" and not calls


def test_real_postgres_owner_operations_deduplicate_and_preserve_retry_uncertainty():
    import json,os,pytest,asyncpg
    from admin_evidence import OWNER_OPERATION_TOTALS,OWNER_OPERATION_SAMPLE
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests
                 (owner_id text,request_id uuid,conversation_id uuid,status text,response jsonb,
                  cancel_requested bool DEFAULT false,created_at timestamptz DEFAULT now(),
                  updated_at timestamptz DEFAULT now(),progress_events jsonb DEFAULT '[]',
                  failure_evidence jsonb,client_received_at timestamptz);""")
            op="a"*32; retried="b"*32; unresolved="c"*32
            receipt={"call_observations":[{"kind":"tool","outcome":"failed","operation_id":op},{"kind":"tool","outcome":"failed","operation_id":op},{"kind":"tool","outcome":"approval_required","operation_id":"d"*32},{"kind":"tool","outcome":"failed"}],
                     "boundary_events":[{"stage":"mcp_describe","outcome":"denied","operation_id":op}],
                     "retry_history":[{"kind":"retry","attempt":2,"operation_id":retried,"outcome":"attempted"},{"kind":"retry","attempt":2,"operation_id":retried,"outcome":"returned"},{"kind":"retry","attempt":2,"operation_id":unresolved,"outcome":"unconfirmed"}],
                     "callback_observation_complete":True,"call_observations_omitted":0,"boundary_events_omitted":0}
            rid=uuid4()
            async def insert(owner,request,response,day=0):
                await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,conversation_id,status,response,created_at)
                    VALUES($1,$2,$3,'completed',$4::jsonb,now()-($5::int * interval '1 day'))""",owner,request,uuid4(),json.dumps(response),day)
            await insert("a",rid,{"status":"completed","execution_telemetry":receipt})
            await insert("a",uuid4(),{"status":"completed"})
            await insert("b",uuid4(),{"status":"failed"})
            await insert("a",uuid4(),{"status":"completed"},31)
            totals=await db.fetch(OWNER_OPERATION_TOTALS)
            assert len(totals)==2 and totals[0]["owner_id"]=="a" and totals[0]["total_requests"]==2
            rows=await db.fetch(OWNER_OPERATION_SAMPLE,["a"],101)
            assert len(rows)==2 and all(r["owner_id"]=="a" for r in rows)
            observed=next(r for r in rows if r["request_id"]==rid)
            assert observed["observed_issue_operations"]==1 and observed["unlinked_issue_rows"]==1
            assert observed["issue_operations_without_retry_receipt"]==1
            assert observed["observed_retry_chains"]==2 and observed["retry_chains_returned"]==1
            assert observed["retry_chains_without_return"]==1
            missing=next(r for r in rows if r["request_id"]!=rid)
            assert missing["observed_issue_operations"] is None and missing["observed_retry_chains"] is None
        finally:
            await db.close()
    asyncio.run(scenario())
