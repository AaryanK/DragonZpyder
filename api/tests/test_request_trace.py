"""Provider-free request trace, privacy and optional disposable DB qualification."""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import pytest

from agent_platform import execution_journal as journal
from agent_platform.request_trace import TRACE_LIMIT, TraceEvents, schema_shape_fingerprint, trace_context
from agent_platform.inference_telemetry import origin_context, tool_operation_id
from agent_platform.run_telemetry import RunTelemetry


def test_trace_is_bounded_redacted_and_never_manufactures_context(monkeypatch):
    from agent_platform import request_trace as t
    monkeypatch.setattr(t,"_span_refs",lambda:(None,None))
    trace=TraceEvents(active=True)
    private="DO-NOT-RETAIN-api-key-123"
    cb=uuid4()
    trace.record("tool_callback","attempted",tool_name=private,callback_id=cb,
                metadata={"message_bytes":42,"private":private,"status":private},
                reason_code=private,exception_kind=private,operation_id=private)
    trace.record("tool_callback","failed",tool_name=private,callback_id=cb,
                reason_code="internal_error",exception_kind="type_error")
    rows=trace.rows()
    assert rows[0]["tool_name"] is None and rows[0]["capability_ref"]==rows[1]["capability_ref"]
    assert rows[0]["callback_ref"]==rows[1]["callback_ref"] and str(cb) not in str(rows)
    assert len({r["event_id"] for r in rows})==2 and rows[0]["operation_id"] is None
    assert rows[0]["trace_id"] is None and rows[0]["span_id"] is None
    assert rows[0]["metadata"]=={"message_bytes":42} and private not in str(rows)
    for _ in range(TRACE_LIMIT+20):
        trace.record("model_context","returned")
    trace.record("scope_final","returned")
    assert len(trace.rows())==TRACE_LIMIT
    assert trace.rows()[-1]["stage"]=="scope_final" and trace.rows()[-1]["metadata"]["omitted"]>0
    # Shape fingerprint deliberately excludes names/defaults/descriptions/enum values.
    def schema(name,secret):
        return [{"type":"function","function":{"name":name,"description":secret,"parameters":{
            "type":"object","properties":{name:{"type":"string","default":secret,"enum":[secret]}},"required":[name]}}}]
    assert schema_shape_fingerprint(schema("one",private))==schema_shape_fingerprint(schema("two","different"))
    assert schema_shape_fingerprint(schema("one",private))!=schema_shape_fingerprint([])
    assert not schema_shape_fingerprint([{}]*129)


def test_actual_workflow_failure_trace_has_correlated_inner_stage_and_callback(monkeypatch,caplog):
    from langchain_core.tools import tool
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_computer_harness

    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","1")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    owner="fixture-user"; request_id=uuid4()
    call_id="call_"+uuid4().hex
    private="INTERNAL-PRIVATE-FIXTURE-TEXT"
    dispatch=[]
    @tool
    async def inspect_workflow(goal_id:str)->dict:
        """Read an owned workflow status."""
        dispatch.append(goal_id)
        raise TypeError(private)
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            return self
    async def run():
        collector=RunTelemetry()
        token=origin_context.set((owner,request_id,None))
        trace_token=trace_context.set(collector.trace)
        try:
            expected=tool_operation_id(call_id)
            model=Model(responses=[AIMessage(content="",tool_calls=[{
                "name":"workflow","args":{"operation":"inspect","kind":"finite","arguments":{"goal_id":private}},
                "id":call_id,"type":"tool_call"}]),AIMessage(content="The request was not completed.")])
            graph=build_computer_harness(model,MemorySaver(),workflow_tools=[inspect_workflow],telemetry=collector)
            await graph.ainvoke({"messages":[("user",private)]},config={
                "configurable":{"thread_id":"trace-workflow-fixture"},"callbacks":[collector]})
            rows=collector.trace.rows()
            inner=[r for r in rows if r["stage"]=="workflow.handler_entered" and r["outcome"]=="failed"]
            assert len(inner)==1
            assert inner[0]["operation_id"]==expected and inner[0]["tool_name"]=="workflow"
            assert inner[0]["reason_code"]=="invalid_arguments" and inner[0]["exception_kind"]=="type_error"
            assert any(r["stage"]=="tool_dispatch" and r["operation_id"]==expected and r["tool_name"]=="workflow" for r in rows)
            calls=collector.snapshot(status="incomplete")["call_observations"]
            assert any(c["kind"]=="tool" and c.get("tool_name")=="workflow" and c.get("operation_id")==expected for c in calls)
            assert dispatch==[private]  # no implicit retry
            assert private not in str(rows) and call_id not in str(rows)
            assert private not in caplog.text
        finally:
            trace_context.reset(trace_token)
            origin_context.reset(token)
    asyncio.run(run())


def test_generic_middleware_diagnoses_workflow_discovery_exception(monkeypatch):
    from langchain_core.tools import tool
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_computer_harness
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","1")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",raising=False)
    owner="fixture-owner"; rid=uuid4(); call_id="call_"+uuid4().hex
    @tool
    async def inspect_workflow(goal_id:str)->dict:
        """Read an exact owned workflow."""
        raise AssertionError("Discovery cannot invoke the handler")
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):return self
    attempts=[]
    async def discover():
        attempts.append(1)
        raise TypeError("PRIVATE discovery metadata")
    async def run():
        collector=RunTelemetry()
        a=origin_context.set((owner,rid,None)); b=trace_context.set(collector.trace)
        try:
            expected=tool_operation_id(call_id)
            model=Model(responses=[AIMessage(content="",tool_calls=[{
                "name":"workflow","args":{"operation":"discover","kind":"finite","arguments":{"query":"private"}},
                "id":call_id,"type":"tool_call"}])])
            graph=build_computer_harness(model,MemorySaver(),workflow_tools=[inspect_workflow],
                                        workflow_discover=discover,telemetry=collector)
            try:
                await graph.ainvoke({"messages":[("user","PRIVATE input")]},config={
                    "configurable":{"thread_id":"trace-discovery-fixture"},"callbacks":[collector]})
            except TypeError:
                pass
            rows=collector.trace.rows()
            failed=[r for r in rows if r["operation_id"]==expected and r["stage"]=="tool_dispatch"
                    and r["outcome"] in {"failed","unconfirmed"}]
            assert len(failed)==1 and failed[0]["tool_name"]=="workflow"
            assert failed[0]["reason_code"]=="invalid_arguments" and failed[0]["exception_kind"]=="type_error"
            assert attempts==[1] and "PRIVATE" not in str(rows) and call_id not in str(rows)
        finally:
            trace_context.reset(b); origin_context.reset(a)
    asyncio.run(run())


def test_trace_journal_lost_ack_reuses_event_id_and_denial_is_observation_only(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    monkeypatch.setattr(journal,"_trace_ready",True)
    stored={}
    attempts=[]
    fail_once=True
    class DB:
        @asynccontextmanager
        async def transaction(self):yield
        async def executemany(self,sql,values):
            nonlocal fail_once
            if sql==journal._TRACE_INSERT:
                attempts.append([v[0] for v in values])
                for v in values:
                    assert len(v)==24
                    stored.setdefault(v[0],v)
                if fail_once:
                    fail_once=False
                    raise RuntimeError("lost acknowledgement")
    @asynccontextmanager
    async def connect():yield DB()
    async def run():
        scope=journal.ExecutionJournal(connect,owner="owner",request_id=uuid4())
        scope.collector=RunTelemetry()
        scope.collector.trace_record("request_admission","returned")
        await scope.flush()
        assert not scope.trace_persisted and len(stored)==1
        await scope.flush()
        assert attempts[0]==attempts[1] and len(stored)==1
        assert scope.trace_persisted==set(stored)
        monkeypatch.setattr(journal,"_trace_ready",False)
        scope.collector.trace_record("scope_final","returned")
        await scope.close("scope_returned")
        assert len(stored)==1  # missing/denied optional schema does not affect journal
    asyncio.run(run())


@pytest.mark.skipif(not os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN"),reason="disposable PostgreSQL required")
def test_trace_manual_migration_owner_projection_and_retention(monkeypatch):
    import asyncpg
    from admin_evidence import REQUEST_TRACE_EVENTS
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    schema="trace_fixture_"+uuid4().hex
    owner="trace-owner"; rid=uuid4(); cid=uuid4()
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    for key in ("_ready","_trace_ready","_trace_cleanup_ready"):
        monkeypatch.setattr(journal,key,False)
    @asynccontextmanager
    async def connect():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("SET search_path TO "+schema)
            yield db
        finally:await db.close()
    async def run():
        root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("CREATE SCHEMA "+schema)
            async with connect() as scoped:
                await scoped.execute((root/"20261125_first_party_request_ledger.sql").read_text())
            await journal.prepare(connect)
            assert journal._ready and not journal._trace_ready
            old=journal.ExecutionJournal(connect,owner=owner,request_id=rid)
            old.collector=RunTelemetry()
            old.collector.trace_record("request_admission","returned")
            await old.close("scope_returned")
            async with connect() as scoped:
                assert await scoped.fetchval("SELECT count(*) FROM dz_execution_journal")==2
                migration=(root/"20261226_request_trace.sql").read_text()
                await scoped.execute(migration)
                await scoped.execute(migration)
                await scoped.execute("""INSERT INTO dz_first_party_chat_requests
                    (owner_id,request_id,fingerprint,conversation_id,status)
                    VALUES($1,$2,$3,$4,'accepted')""",owner,rid,"a"*64,cid)
            await journal.prepare(connect)
            assert journal._trace_ready and journal._trace_cleanup_ready
            scope=journal.ExecutionJournal(connect,owner=owner,request_id=rid)
            scope.collector=RunTelemetry()
            scope.collector.trace_record("tool_dispatch","failed",tool_name="workflow",
                operation_id="a"*32,reason_code="invalid_arguments",metadata={"message_bytes":15})
            await scope.flush()
            await scope.flush()
            async with connect() as scoped:
                rows=await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                assert len(rows)==1 and rows[0]["tool_name"]=="workflow"
                assert rows[0]["operation_id"]=="a"*32
                assert json.loads(rows[0]["metadata_json"])=={"message_bytes":15}
                # Defense in depth: an unexpected row can't leak arbitrary
                # producer fields through the admin projection.
                await scoped.execute("""UPDATE dz_request_trace_events SET tool_name='secret-credential',
                    operation_id='secret',metadata='{"private":"secret","message_bytes":15}'::jsonb""")
                rows=await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                assert rows[0]["tool_name"] is None and rows[0]["operation_id"] is None
                assert "secret" not in str(rows[0])
                # Verify computer-only numeric/enum projection and cross-stage rejection.
                await scoped.execute("""UPDATE dz_request_trace_events SET stage='computer_cancel',
                    metadata='{"cancellation_state":"cancelled","cleanup_confirmed":true,"computer_execution_ref":"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee","stdout_bytes":65537,"launch_errno":999999999999,"shell_id":"PRIVATE"}'::jsonb""")
                shell=await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                assert json.loads(shell[0]["metadata_json"])=={
                    "cancellation_state":"cancelled","cleanup_confirmed":True,
                    "computer_execution_ref":"e"*32,"stdout_bytes":65537}
                await scoped.execute("UPDATE dz_request_trace_events SET stage='tool_dispatch'")
                assert json.loads((await scoped.fetch(REQUEST_TRACE_EVENTS,rid))[0]["metadata_json"])=={}
                # Title observation is supplementary, request-fenced and never stores arbitrary title text.
                await scoped.execute("UPDATE dz_first_party_chat_requests SET status='completed',response='{}'::jsonb WHERE owner_id=$1 AND request_id=$2",owner,rid)
                monkeypatch.setenv("DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED","1")
            metadata={"title_outcome":"fallback","title_reason":"generic_or_length",
                "title_candidate_state":"captured","title_candidate":"Gmail",
                "title_fallback":"Customize chat appearance"}
            await journal.persist_title_observation(connect,owner="other-owner",request_id=rid,conversation_id=cid,metadata=metadata,duration_ms=123)
            await journal.persist_title_observation(connect,owner=owner,request_id=rid,conversation_id=uuid4(),metadata=metadata,duration_ms=123)
            await journal.persist_title_observation(connect,owner=owner,request_id=rid,conversation_id=cid,metadata=metadata,duration_ms=123)
            async with connect() as scoped:
                rows=await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                title_rows=[row for row in rows if row["stage"]=="title_generation"]
                assert len(title_rows)==1 and title_rows[0]["duration_ms"]==123
                assert json.loads(title_rows[0]["metadata_json"])==metadata
                await scoped.execute("""UPDATE dz_request_trace_events SET metadata=jsonb_set(metadata,'{title_candidate}','"private-credential"') WHERE stage='title_generation'""")
                rows=await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                title_row=next(row for row in rows if row["stage"]=="title_generation")
                assert "private-credential" not in str(title_row)
                assert json.loads(title_row["metadata_json"])["title_candidate_state"]=="redacted"
                await scoped.execute("""INSERT INTO dz_first_party_chat_requests
                    (owner_id,request_id,fingerprint,conversation_id,status)
                    VALUES('other-owner',$1,$2,$3,'accepted')""",rid,"b"*64,uuid4())
                assert not await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
                await scoped.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id='other-owner'")
                await scoped.execute("UPDATE dz_request_trace_events SET recorded_at=now()-interval '8 days'")
                assert not await scoped.fetch(REQUEST_TRACE_EVENTS,rid)
            await journal.prune_request_traces(connect)
            async with connect() as scoped:
                assert await scoped.fetchval("SELECT count(*) FROM dz_request_trace_events")==0
                assert await scoped.fetchval("SELECT count(*) FROM dz_first_party_chat_requests")==1
                assert await scoped.fetchval("SELECT count(*) FROM dz_execution_journal")>0
        finally:
            await db.execute("DROP SCHEMA "+schema+" CASCADE")
            await db.close()
    asyncio.run(run())


def test_retry_attempt_and_settlement_share_actual_operation_without_replay(monkeypatch):
    import httpx
    from openai import APIStatusError
    from types import SimpleNamespace
    from langchain_core.messages import HumanMessage
    from agent_platform.harness import bounded_inference_recovery
    from agent_platform.gateway_protocol import TOOL_BATCH_CODE
    from agent_platform.inference_telemetry import current_operation_id
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    telemetry=RunTelemetry()
    seen=[]
    class Request:
        model=SimpleNamespace(max_tokens=None)
        model_settings={}
        messages=[HumanMessage(content="PRIVATE model content")]
        def override(self,**kwargs):
            other=Request()
            other.__dict__.update(self.__dict__)
            other.__dict__.update(kwargs)
            return other
    async def handler(request):
        seen.append(current_operation_id())
        if len(seen)<3:
            raise APIStatusError("PRIVATE gateway body",response=httpx.Response(502,
                request=httpx.Request("POST","https://fixture.invalid")),body={
                "type":"dragonzpyder_inference_error","code":TOOL_BATCH_CODE})
        return "fixture result"
    async def run():
        assert await bounded_inference_recovery(telemetry).awrap_model_call(Request(),handler)=="fixture result"
        assert len(seen)==3 and len(set(seen))==1 and seen[0]
        retry=[r for r in telemetry.trace.rows() if r["stage"]=="retry"]
        assert [(r["metadata"]["attempt"],r["outcome"]) for r in retry]==[
            (2,"attempted"),(2,"failed"),(3,"attempted"),(3,"returned")]
        assert all(r["operation_id"]==seen[0] for r in retry)
        assert retry[1]["effect_certainty"]=="not_dispatched" and retry[-1]["effect_certainty"]=="receipt_observed"
        assert "PRIVATE" not in str(retry)
    asyncio.run(run())


def test_integrated_discovery_markers_survive_the_structured_allowlist(monkeypatch):
    from admin_evidence import REQUEST_TRACE_EVENTS
    from agent_platform.inference_telemetry import operation_context
    from agent_platform.workflow_primitive import workflow_trace
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    collector=RunTelemetry()
    origin=origin_context.set(("fixture",uuid4(),None))
    trace=trace_context.set(collector.trace)
    operation=operation_context.set("a"*32)
    stages=("discovery_entered","discovery_candidates_bound","discovery_candidates_merged","discovery_returned")
    try:
        for stage in stages:
            workflow_trace(stage)
        rows=collector.trace.rows()
        assert [r["stage"] for r in rows]==["workflow."+s for s in stages]
        assert all(r["operation_id"]=="a"*32 and r["tool_name"]=="workflow" for r in rows)
        assert all("'workflow."+s+"'" in REQUEST_TRACE_EVENTS for s in stages)
    finally:
        operation_context.reset(operation);trace_context.reset(trace);origin_context.reset(origin)


def test_combined_platform_and_history_telemetry_remain_reviewed(monkeypatch):
    from admin_evidence import REQUEST_TRACE_EVENTS,CALLBACK_EVENTS,CALLBACK_TOOL_FAILURES
    from agent_platform.run_telemetry import tool_family
    from agent_platform.request_trace import fixed_tool
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    collector=RunTelemetry()
    collector.record_native_capability_admission("platform","admitted","explicit_request")
    collector.record_native_capability_admission("history","admitted","relevant_context")
    stages=("history_retrieval","history_candidates_scanned","history_candidates_unavailable","history_coverage_truncated","history_context_exposure")
    for stage in stages:
        collector.record_boundary(stage,"returned",result_count=1)
    rows=collector.trace.rows()
    assert [r["stage"] for r in rows if r["stage"].startswith("history_")]==list(stages)
    admissions=[r for r in rows if r["stage"]=="capability_admission"]
    assert [r["metadata"]["family"] for r in admissions]==["platform","history"]
    for name in ("platform","user_history_search","user_chats_search"):
        assert fixed_tool(name)==tool_family(name)==name
        assert "'"+name+"'" in CALLBACK_EVENTS and "'"+name+"'" in CALLBACK_TOOL_FAILURES
    assert all("'"+stage+"'" in REQUEST_TRACE_EVENTS for stage in stages)
    assert fixed_tool("private-account-id-123") is None


def test_lifecycle_timings_share_clock_and_observation_is_fail_open():
    now=[1_000_000]
    trace=TraceEvents(clock=lambda:now[0],active=True)
    trace.lifecycle("api_ingress","attempted")
    now[0]+=12_000_000
    trace.lifecycle("request_parsed",started=trace.started)
    rows=trace.rows()
    assert rows[0]["offset_ms"]==0
    assert rows[1]["offset_ms"]==rows[1]["duration_ms"]==12
    assert all(row["operation_id"] is None for row in rows)
    trace.lifecycle("arbitrary private stage",started=trace.started)
    assert len(trace.rows())==2
    trace.record=lambda *args,**kwargs: (_ for _ in ()).throw(RuntimeError("storage issue"))
    trace.lifecycle("response_ready")


def test_computer_execution_and_cancellation_receipts_are_distinct_private_evidence(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    telemetry=RunTelemetry()
    execution=str(uuid4())
    operation=uuid4().hex
    private="PRIVATE-SHELL-LABEL-COMMAND-FILE"
    telemetry.record_boundary("computer_execute","failed",operation_id=operation,
        error_code="computer_output_limit",computer_receipt={
            "execution_id":execution,"shell_id":private,"stderr":private,"command":private,
            "stdout_bytes":65537,"stderr_bytes":0,"duration_ms":12.4,
            "output_limit_exceeded":True,"output_budget_bytes":65536,
            "failure_evidence":"supervisor_output_budget","launch_errno":-1,
            "diagnostic_files_checked":False})
    telemetry.record_computer_receipt("computer_cancel","confirmed",
        {"state":"cancelled","cancelled":True,"cleanup_confirmed":True,"execution_id":execution,
         "shell_id":private},operation_id=operation,error_code="computer_shell_cancelled")
    snapshot=telemetry.snapshot(status="incomplete")
    boundaries=snapshot["boundary_events"]
    assert [row["stage"] for row in boundaries]==["computer_execute","computer_cancel"]
    first,last=boundaries
    assert first["stdout_bytes"]==65537 and first["process_duration_ms"]==12
    assert first["failure_evidence"]=="supervisor_output_budget"
    assert last["cancellation_state"]=="cancelled" and last["cleanup_confirmed"] is True
    assert first["computer_execution_ref"]==last["computer_execution_ref"]==execution.replace("-","")
    assert first["operation_id"]==last["operation_id"]==operation
    assert private not in str(boundaries) and "launch_errno" not in first and "diagnostic_files_checked" not in first
    trace=telemetry.trace.rows()
    assert [r["stage"] for r in trace if r["stage"] in {"computer_execute","computer_cancel"}]==["computer_execute","computer_cancel"]
    assert private not in str(trace)
    assert trace[-1]["metadata"]["cleanup_confirmed"] is True

    # An arbitrary other stage cannot introduce the computer-specific fields.
    telemetry.record_boundary("model_context","returned",computer_receipt={"stdout_bytes":1})
    # A direct trace call must also enforce the stage-specific metadata policy.
    telemetry.trace.record("model_context","returned",metadata={"stdout_bytes":1,"computer_execution_ref":execution.replace("-","")})
    assert not telemetry.trace.rows()[-1]["metadata"]
