"""Service journal boundary tests, with no external calls or private payloads."""
import asyncio
import hashlib
import hmac
import time
from uuid import uuid4
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from observability import ServiceJournalProcessor
import service_telemetry as st


def test_verified_parent_bound_to_exact_path_and_secret(monkeypatch):
    secret="s"*48
    monkeypatch.setenv("DRAGONZPYDER_ADMIN_TOKEN",secret)
    parent="00-"+uuid4().hex+"-"+uuid4().hex[:16]+"-01"
    stamp=str(int(time.time()))
    path="/v2/personal/chat"
    proof=hmac.new(secret.encode(),f"dz-edge-v1\n{stamp}\nPOST\n{path}\n{parent}".encode(),hashlib.sha256).hexdigest()
    headers={"traceparent":parent,"x-dz-trace-time":stamp,"x-dz-trace-proof":proof}
    assert st.verified_parent(headers,"POST",path)==parent
    assert st.verified_parent(headers,"GET",path) is None
    assert st.verified_parent(headers,"POST",path+"/other") is None
    assert st.verified_parent({"traceparent":parent},"POST",path) is None
    # W3C newer SDKs set the random-trace-ID bit together with sampled (03).
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN",secret)
    worker_parent=parent[:-2]+"03"
    worker_headers={"traceparent":worker_parent,"authorization":"Bearer "+secret}
    assert st.verified_parent(worker_headers,"POST","/internal/agents/native-workflow/wake")==worker_parent
    assert st.verified_parent(worker_headers,"POST",path) is None


def test_metadata_only_and_service_auth_boundaries():
    item=st.event("api",uuid4().hex,uuid4().hex[:16],None,"personal.request.execute","attempted",origin_request_id=uuid4())
    assert st.normalize(item,"api")[10] is not None
    with pytest.raises(ValueError):st.normalize({**item,"payload":"private"},"api")
    with pytest.raises(ValueError):st.normalize({**item,"service":"web"},"web")
    with pytest.raises(ValueError):st.normalize({**item,"duration_ms":float("inf")},"api")
    worker=st.event("worker",uuid4().hex,uuid4().hex[:16],None,"worker.agent","started",origin_request_id=uuid4())
    with pytest.raises(ValueError):st.normalize(worker,"worker")


def test_actual_otel_span_and_checkpoint(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    rows=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    provider=TracerProvider(sampler=ALWAYS_ON)
    provider.add_span_processor(ServiceJournalProcessor("api"))
    tracer=provider.get_tracer("test")
    with tracer.start_as_current_span("personal.request.execute") as span:
        ctx=span.get_span_context()
        st.checkpoint("personal.request.execute","attempted",origin_request_id=uuid4())
        with tracer.start_as_current_span("artifact.read"):
            pass
    assert [r["stage"] for r in rows]==["started","attempted","started","finished","finished"]
    assert rows[0]["span_id"]==rows[1]["span_id"]==f"{ctx.span_id:016x}"
    assert rows[2]["parent_span_id"]==rows[0]["span_id"]
    assert all(r["trace_id"]==f"{ctx.trace_id:032x}" for r in rows)
    for row in rows:st.normalize(row,"api")
    provider.shutdown()


def test_asgi_stream_observations(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    rows=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    provider=TracerProvider(sampler=ALWAYS_ON)
    provider.add_span_processor(ServiceJournalProcessor("api"))
    monkeypatch.setattr(trace,"get_tracer",provider.get_tracer)
    async def app(scope,receive,send):
        await send({"type":"http.response.start","status":200,"headers":[]})
        await send({"type":"http.response.body","body":b"private","more_body":True})
        await send({"type":"http.response.body","body":b"","more_body":False})
    async def send(message):pass
    async def receive():return {"type":"http.request"}
    asyncio.run(st.ServiceTraceMiddleware(app)({"type":"http","path":"/v2/personal/chat","method":"POST","headers":[]},receive,send))
    assert [r["stage"] for r in rows]==["started","headers","first_body","body_finished","finished"]
    assert len({r["trace_id"] for r in rows})==1
    assert "private" not in str(rows)
    provider.shutdown()

def test_postgres_journal_goal_link_and_deduplication():
    import os
    import asyncpg
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("Requires disposable CI PostgreSQL")
    async def scenario():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("CREATE TEMP TABLE dz_first_party_chat_requests(owner_id text, request_id uuid)")
            await db.execute("CREATE TEMP TABLE dz_native_workflows(owner_id text, request_id uuid, goal_id uuid)")
            # Isolate all journal DDL and records to this connection.
            await db.execute(st.SCHEMA.replace("CREATE TABLE IF NOT EXISTS","CREATE TEMP TABLE IF NOT EXISTS"))
            req,goal=uuid4(),uuid4()
            await db.execute("INSERT INTO dz_first_party_chat_requests VALUES('fixture',$1)",req)
            await db.execute("INSERT INTO dz_native_workflows VALUES('fixture',$1,$2)",req,goal)
            trace1,trace2,foreign=uuid4().hex,uuid4().hex,uuid4().hex
            events=[
              st.event("api",trace1,uuid4().hex[:16],None,"personal.request.execute","attempted",origin_request_id=req),
              st.event("worker",trace2,uuid4().hex[:16],None,"worker.workflow.wake","finished",goal_id=goal),
              st.event("api",trace2,uuid4().hex[:16],None,"api.workflow.dag.node","finished",goal_id=goal),
              st.event("worker",foreign,uuid4().hex[:16],None,"worker.workflow.wake","finished",goal_id=uuid4()),
            ]
            values=[st.normalize(x,x["service"]) for x in events]
            await db.executemany(st.INSERT,values+values)
            assert len(await db.fetch(st.TRACE,trace2))==2
            assert {x["trace_id"] for x in await db.fetch(st.REQUEST,req)}=={trace1,trace2}
            assert len(await db.fetch(st.GROUPS))==3
            snapshot=st.health_snapshot()
            await db.execute("INSERT INTO dz_service_trace_health(service,epoch,observed_at,metrics) VALUES($1,$2,$3,$4::jsonb)",*st.normalize_health(snapshot,"worker"))
            summary={row["service"]:row for row in await db.fetch(st.HEALTH_SUMMARY)}
            assert summary["worker"]["fresh_reporters"]==1
            assert summary["computer"]["fresh_reporters"]==0 and summary["computer"]["observed"] is None
            assert len(await db.fetch(st.HEALTH_ROWS))==1
            assert len(await db.fetch(st.INCIDENTS))==2
            assert not await db.fetch(st.GAPS)
            await db.execute("INSERT INTO dz_first_party_chat_requests VALUES('different-owner',$1)",req)
            assert not await db.fetch(st.REQUEST,req)
        finally:await db.close()
    asyncio.run(scenario())


def test_optional_hooks_allow_sdk_free_runtime(monkeypatch):
    import sys
    from service_trace_hooks import traced_operation,outbound_trace_headers
    monkeypatch.setitem(sys.modules,"observability",None)
    @traced_operation("mcp.invoke")
    async def execute():
        return "unchanged"
    assert asyncio.run(execute())=="unchanged"
    assert outbound_trace_headers()=={}


def test_producer_health_is_bounded_and_typed():
    h=st.health_snapshot()
    assert st.normalize_health(h,"worker")[0]=="worker"
    with pytest.raises(ValueError):
        st.normalize_health({**h,"metrics":{**h["metrics"],"password":"secret"}},"web")
    with pytest.raises(ValueError):
        st.normalize_health({**h,"metrics":{**h["metrics"],"pending":True}},"api")
    with pytest.raises(ValueError):st.normalize_health(h,"computer")


def test_dag_trace_attempt_projection_requires_trusted_goal_and_fixed_reference():
    item=st.event("api",uuid4().hex,uuid4().hex[:16],None,"api.workflow.dag.node","finished",
        goal_id=uuid4(),attempt_ref="att_"+uuid4().hex,phase_sequence=1)
    assert st.normalize(item,"api")[-2:]==(item["attempt_ref"],1)
    with pytest.raises(ValueError):st.normalize({**item,"goal_id":None},"api")
    with pytest.raises(ValueError):st.normalize({**item,"attempt_ref":str(uuid4())},"api")
    legacy={k:v for k,v in item.items() if k not in ("attempt_ref","phase_sequence")}
    assert st.normalize(legacy,"api")[-2:]==(None,None)


def test_computer_health_does_not_admit_arbitrary_process_names():
    metrics={key:None for key in st.RESOURCE_KEYS}
    metrics["process_scan_complete"]=False
    metrics["startup"]={"namespace_network":{"ms":10,"ok":True}}
    metrics["external_export"]={"configured":False,"inflight":False,"queued":0,"accepted":0,"failed":0,"dropped":0,"pending":0}
    metrics["largest_visible_processes"]=[{"family":"python3","rss":12345,"descendant":True}]
    item={**st.health_snapshot(),"metrics":metrics}
    assert st.normalize_health(item,"computer")[0]=="computer"
    metrics["largest_visible_processes"]=[{"family":"user command","rss":12345,"descendant":True}]
    with pytest.raises(ValueError):st.normalize_health(item,"computer")

def test_repeated_voice_measurements_use_distinct_span_ids(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    rows=[]
    monkeypatch.setattr(st,"enqueue",rows.append)
    provider=TracerProvider(sampler=ALWAYS_ON)
    with provider.get_tracer("test").start_as_current_span("http.voice") as parent:
        st.measurement("voice.audio_client_scheduled","recorded",duration_ms=5)
        st.measurement("voice.audio_client_scheduled","recorded",duration_ms=12)
        assert {r["parent_span_id"] for r in rows}=={f"{parent.get_span_context().span_id:016x}"}
    assert len({r["span_id"] for r in rows})==2
    for row in rows:st.normalize(row,"api")
    provider.shutdown()


def test_computer_owner_group_metrics_allow_exact_versioned_schema_only():
    metrics={key:None for key in st.RESOURCE_KEYS}
    metrics["process_scan_complete"]=False
    metrics["startup"]={}
    metrics["external_export"]={"configured":False,"inflight":False,"queued":0,"accepted":0,"failed":0,"dropped":0,"pending":0}
    metrics["largest_visible_processes"]=[]
    item={**st.health_snapshot(),"metrics":metrics}
    # Preserve backward compatibility with an older runner's exact schema.
    assert st.normalize_health(item,"computer")[0]=="computer"
    fields={"active_roots_observed":2,"owner_groups_observed":1,"largest_owner_rss_sum":1234,
            "largest_owner_process_count":3,"largest_owner_cpu_ticks":8}
    assert st.normalize_health({**item,"metrics":{**metrics,**fields}},"computer")[0]=="computer"
    for bad in [{"owner_groups_observed":1}, {**fields,"owner_id":"PRIVATE"},
                {**fields,"largest_owner_rss_sum":-1},{**fields,"largest_owner_cpu_ticks":True}]:
        with pytest.raises(ValueError):
            st.normalize_health({**item,"metrics":{**metrics,**bad}},"computer")


def test_computer_v2_profiles_and_cache_advice_are_fixed_and_backward_compatible():
    metrics={key:None for key in st.RESOURCE_KEYS|st.OWNER_GROUP_KEYS}
    metrics["process_scan_complete"]=False
    metrics["startup"]={"fresh_guest_isolation":{"ms":30,"ok":True}}
    metrics["external_export"]={"configured":False,"inflight":False,"queued":0,"accepted":0,"failed":0,"dropped":0,"pending":0}
    metrics["largest_visible_processes"]=[{"family":"blender","rss":500,"descendant":True}]
    item={**st.health_snapshot(),"metrics":metrics}
    assert st.normalize_health(item,"computer")[0]=="computer"
    profile={k:1 for k in st.WORKLOAD_COUNTERS|st.WORKLOAD_DELTAS}
    profile.update(ok=True,cleanup=True,file_delta_bytes=-10,peak_rss_sum_bytes=None)
    advice={"app":"chromium","outcome":"accepted","requested_bytes":64*1024*1024,"file_cache_delta_bytes":-60*1024*1024}
    extended={**metrics,"active_file":7,"cpu_usec":30,"io_read_bytes":20,"io_write_bytes":None,
              "latest_workloads":{"python.exec":profile},"latest_cache_advice":advice}
    assert st.normalize_health({**item,"metrics":extended},"computer")[0]=="computer"
    for bad in ({**extended,"latest_workloads":{"secret command":profile}},
                {**extended,"latest_workloads":{"python.exec":{**profile,"stdout":"private"}}},
                {**extended,"latest_workloads":{"python.exec":{**profile,"cpu_usec":-1}}},
                {**extended,"latest_cache_advice":{**advice,"app":"/workspace/private"}},
                {**extended,"latest_cache_advice":{**advice,"requested_bytes":64*1024*1024+1}}):
        with pytest.raises(ValueError):st.normalize_health({**item,"metrics":bad},"computer")
