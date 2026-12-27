"""Real disposable PostgreSQL + ASGI workflow routes; no paid calls."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from fastapi import FastAPI

from agent_platform import native_dag as d, native_workflows as w
from test_mcp_connections import manager, connect, FakeTool


def phase(id, *, deps=(), tool="workflow_value", args=None, bindings=None, run_if=None):
    return {"id":id,"objective":"Evaluate "+id,"depends_on":list(deps),
            "required_tool_steps":["calculate"],"expected_answer":None,"required_artifact_names":[],
            "run_if":run_if,
            "tool_chain":{"steps":[{"id":"calculate","tool":tool,"arguments":args or {"value":True},
                                   "bindings":bindings or {}}],
                          "result":{"source":"calculate","path":["result","value"]}}}


def test_dag_validation():
    def plan(phases, **extra):
        return w.WorkflowPlan(objective="graph",execution_mode="dag_v1",phases=phases,
                              conversation_id=uuid4(),request_id=uuid4(),**extra)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
        root=phase("root",tool="workflow_compare",args={"left":1,"right":1})
        branch=phase("branch",deps=["root"],run_if={"phase_id":"root","path":[],"equals":True})
        assert w.validate_plan(plan([root,branch]))["execution_mode"]=="dag_v1"
        with pytest.raises(w.WorkflowPlanRejected,match="invalid_phase_dependencies"):
            w.validate_plan(plan([branch,root]))
        with pytest.raises(w.WorkflowPlanRejected,match="dag_condition_requires_boolean_parent_output"):
            w.validate_plan(plan([phase("root"),branch]))
        with pytest.raises(w.WorkflowPlanRejected,match="dag_preview_pure_only"):
            w.validate_plan(plan([phase("root",tool="web_search",args={"query":"x"})]))
        with pytest.raises(w.WorkflowPlanRejected,match="dag_preview_pure_only"):
            w.validate_plan(plan([root],allow_computer=True))
        serial=plan([root]).model_copy(update={"execution_mode":"serial"})
        frozen=w.validate_plan(serial)
        assert "execution_mode" not in frozen
        assert "run_if" not in frozen["phases"][0]
        assert "wait_after_dependencies_seconds" not in frozen["phases"][0]
        mp.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","0")
        with pytest.raises(w.WorkflowPlanRejected,match="dag_preview_disabled"):
            w.validate_plan(plan([root]))
        assert w.validate_plan(serial)==frozen


def test_dag_native_routes_parallel_recovery_and_cancel(monkeypatch):
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner="dag-"+uuid4().hex
    schema="dag_fixture_"+uuid4().hex
    current_owner=owner
    second_owner="dag-"+uuid4().hex
    third_owner="dag-"+uuid4().hex
    owners={owner,second_owner,third_owner}
    allowed=True
    token="test-native-worker-"+"x"*40
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND","postgres")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",__import__("base64").b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN",token)
    monkeypatch.setenv("HATCHET_CLIENT_TOKEN","fixture-only")
    monkeypatch.setattr(w,"require_gate",lambda:"0.50")
    monkeypatch.setattr(w,"enabled",lambda:True)
    monkeypatch.setattr(w,"session_reference",lambda _: "disposable-session")

    async def actor(request,changing=False):
        return current_owner
    async def authority(user,session):
        assert session=="disposable-session"
        if user not in owners or not allowed:
            raise PermissionError("revoked")
    async def conversation(db,*,user,conversation_id):
        assert user in owners
    async def budget(goal,ceiling,http):
        budgeted.append(goal)
    async def dispatch(**kw):
        dispatched.append(kw)
    budgeted=[]
    dispatched=[]
    monkeypatch.setattr(w,"_owner",actor)
    monkeypatch.setattr(w,"verify_authority",authority)
    monkeypatch.setattr(w,"_require_conversation",conversation)
    monkeypatch.setattr(w,"create_budget",budget)
    monkeypatch.setattr(w,"make_native_workflow_task",lambda _:SimpleNamespace(aio_schedule=dispatch))
    import hatchet_sdk
    monkeypatch.setattr(hatchet_sdk,"Hatchet",lambda:object())
    app=FastAPI()
    app.include_router(w.router)
    app.state.http=None
    headers={"Authorization":"Bearer "+token}
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute("SET search_path TO "+schema)
            yield db
        finally:
            await db.close()
    monkeypatch.setattr(w,"_conversation_db",db_factory)
    original=d.execute_chain
    started={}
    finished={}
    barrier=asyncio.Event()
    released=asyncio.Event()
    hold=False
    overlap=False
    attempts={}
    retry_test=False

    async def instrument(chain,**kw):
        nonlocal overlap
        arg=chain.steps[0].arguments
        value=arg.get("value")
        if value in ("left","right"):
            started[value]=datetime.now(timezone.utc)
            if len(started)==2:
                barrier.set()
                overlap=True
            await asyncio.wait_for(barrier.wait(), timeout=10)
            if hold:
                await released.wait()
        if value=="retry" and retry_test:
            attempts[value]=attempts.get(value,0)+1
            if attempts[value]==1:
                raise TimeoutError()
        result=await original(chain,**kw)
        if value in ("left","right"):
            finished[value]=datetime.now(timezone.utc)
        return result
    monkeypatch.setattr(d,"execute_chain",instrument)

    async def run():
        nonlocal current_owner, hold, retry_test, allowed
        root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute("CREATE SCHEMA "+schema)
        finally:
            await admin.close()
        async with db_factory() as db:
            await db.execute((root/"20261125_shared_artifacts.sql").read_text())
            await db.execute((root/"20261126_native_workflows.sql").read_text())
            assert (await d.preview_readiness(db))["reason"]=="dag_ledger_missing"
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as http:
                async def submit(phases, **extra):
                    payload={"objective":"Test parallel nodes","phases":phases,"execution_mode":"dag_v1",
                        "conversation_id":str(uuid4()),"request_id":str(uuid4()),"start_after_seconds":1,**extra}
                    response=await http.post("/v2/personal/workflows",json=payload)
                    assert response.status_code==200,response.text
                    goal=response.json()["goal_id"]
                    assert response.json()["state"]=="scheduled"
                    assert goal==str(dispatched[-1]["input"].goal_id)==str(budgeted[-1])
                    # Force due instant in disposable fixture, not sleep or a production mutation.
                    async with db_factory() as db:
                        await db.execute("UPDATE dz_native_workflows SET scheduled_wake_at=now()-interval '1 second' WHERE goal_id=$1::text::uuid",goal)
                    return goal,payload
                async def wake(goal):
                    r=await http.post("/internal/agents/native-workflow/wake",json={"goal_id":goal},headers=headers)
                    assert r.status_code==200,r.text
                    return r.json()
                async def status(goal):
                    r=await http.get("/v2/personal/workflows/"+goal)
                    assert r.status_code==200,r.text
                    return r.json()
                # Production flag remains disabled in default configuration;
                # an explicit opt-in with missing ledger cannot create budget or wake.
                payload={"objective":"Preflight only","phases":[phase("root")],"execution_mode":"dag_v1",
                    "conversation_id":str(uuid4()),"request_id":str(uuid4()),"start_after_seconds":1}
                missing=await http.post("/v2/personal/workflows",json=payload)
                assert missing.status_code==503 and "dag_ledger_missing" in missing.text
                assert not budgeted and not dispatched
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","0")
                disabled=await d.prepare_dag_schema()
                assert disabled=={"enabled":False,"reason":"dag_preview_disabled"}
                async with db_factory() as db:
                    assert await db.fetchval("SELECT to_regclass('dz_native_workflow_nodes')") is None
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
                # Fresh production opt-in creates only the reviewed DAG tables.
                assert await d.prepare_dag_schema()=={"enabled":True,"reason":None}
                # In this disposable empty schema, restore prior ledger shape
                # to separately exercise additive upgrade and idempotency.
                async with db_factory() as db:
                    await db.execute("ALTER TABLE dz_native_workflow_node_attempts DROP COLUMN execution_started_at, DROP COLUMN execution_finished_at")
                    assert (await d.preview_readiness(db))["reason"]=="dag_attempt_intervals_missing"
                assert await d.prepare_dag_schema()=={"enabled":True,"reason":None}
                assert await d.prepare_dag_schema()=={"enabled":True,"reason":None}
                @asynccontextmanager
                async def denied_db():
                    raise PermissionError("disposable denied schema")
                    yield
                monkeypatch.setattr(w,"_conversation_db",denied_db)
                try:
                    assert await d.prepare_dag_schema()=={"enabled":False,"reason":"dag_schema_prepare_failed"}
                finally:
                    monkeypatch.setattr(w,"_conversation_db",db_factory)
                assert (await http.get("/v2/personal/workflows")).json()["durable_dag_preview_enabled"] is True
                # A reported readiness reason is fixed, not raw DB/credential data.
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN","")
                assert (await http.get("/v2/personal/workflows")).json()["durable_dag_preview_reason"]=="dag_worker_auth_unavailable"
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN",token)
                phases=[phase("root",tool="workflow_compare",args={"left":1,"right":1}),
                        phase("left",deps=["root"],args={"value":"left"}),
                        phase("right",deps=["root"],args={"value":"right"}),
                        phase("join",deps=["left","right"],tool="workflow_compare",args={"operator":"ne"},
                              bindings={"left":{"source":"phase:left","path":["output"]},
                                        "right":{"source":"phase:right","path":["output"]}}),
                        phase("skip",deps=["root"],run_if={"phase_id":"root","path":[],"equals":False}),
                        phase("skip_child",deps=["skip"])]
                goal,payload=await submit(phases)
                before=len(dispatched)
                duplicate=await http.post("/v2/personal/workflows",json=payload)
                assert duplicate.status_code==200 and duplicate.json()["goal_id"]==goal and len(dispatched)==before
                assert (await http.post("/internal/agents/native-workflow/wake",json={"goal_id":goal})).status_code==403
                await wake(goal) # root
                hold=True
                running=asyncio.create_task(wake(goal))
                await asyncio.wait_for(barrier.wait(),timeout=10)
                live=await status(goal)
                assert {n["phase_id"] for n in live["node_states"] if n["state"]=="running"}=={"left","right"}
                assert next(n for n in live["node_states"] if n["phase_id"]=="join")["state"]=="pending"
                # Duplicate wake while leases held, no extra claim.
                assert (await wake(goal))["reason"]=="timed_phase_wait"
                released.set()
                await running
                hold=False
                assert overlap and max(started.values())<=min(finished.values())
                await wake(goal) # join
                assert (await wake(goal))["state"]=="completed"
                done=await status(goal)
                assert (await http.get("/v2/personal/workflows")).json()["durable_dag_preview_enabled"] is True
                assert done["durable_dag_preview_enabled"] is True
                assert done["execution_mode"]=="dag_v1"
                assert done["completed_phases"]==4 and len(done["phase_receipts"])==4
                listed=next(item for item in (await http.get("/v2/personal/workflows")).json()["workflows"] if item["goal_id"]==goal)
                assert listed["node_status_counts"]=={"completed":4,"skipped":2}
                assert listed["settled_nodes"]==6 and listed["total_phases"]==6 and listed["completed_phases"]==4
                assert {n["phase_id"] for n in done["node_states"] if n["state"]=="skipped"}=={"skip","skip_child"}
                assert done["phase_receipts"][-1]["report"]["chain_output"] is True
                assert all(n["attempts"]==1 for n in done["node_states"] if n["state"]=="completed")
                attempts_out={a["phase_id"]:a for a in done["node_attempts"]}
                assert len(attempts_out)==4 and len({a["attempt_ref"] for a in attempts_out.values()})==4
                assert all("attempt_id" not in a and "lease_until" not in a for a in done["node_attempts"])
                # Verify the actual persisted phase/attempt projection, including
                # parallel intervals and dependency sequence edges, not a mock.
                import service_telemetry as st
                trace_id=uuid4().hex
                async with db_factory() as db:
                    await db.execute(st.SCHEMA)
                    row=st.event("api",trace_id,uuid4().hex[:16],None,"api.workflow.dag.wave","finished",goal_id=UUID(goal))
                    await db.execute(st.INSERT,*st.normalize(row,"api"))
                    projected=await db.fetch(st.DAG_ATTEMPTS,trace_id)
                assert len(projected)==6
                assert projected[3]["dependency_sequences"]=="1,2"
                assert projected[3]["attempt_ref"]==attempts_out["join"]["attempt_ref"]
                assert projected[4]["state"]=="skipped" and projected[5]["state"]=="skipped"
                assert max(projected[i]["execution_started_at"] for i in (1,2))<min(projected[i]["execution_finished_at"] for i in (1,2))
                assert all("attempt_id" not in row for row in projected)
                intervals=[attempts_out[p] for p in ("left","right")]
                assert max(datetime.fromisoformat(a["execution_started_at"]) for a in intervals)<min(datetime.fromisoformat(a["execution_finished_at"]) for a in intervals)
                assert datetime.fromisoformat(attempts_out["join"]["execution_started_at"])>=max(datetime.fromisoformat(a["execution_finished_at"]) for a in intervals)
                for a in intervals:
                    assert datetime.fromisoformat(a["claimed_at"])<=datetime.fromisoformat(a["execution_started_at"])<=datetime.fromisoformat(a["execution_finished_at"])<=datetime.fromisoformat(a["settled_at"])
                assert (await wake(goal))["state"]=="completed"
                # Same join shape, different observed values. Both inputs must be
                # resolved from actual committed parent receipts, not prompt literals.
                for income,expenses,expected in [(1500,950,550),(1705,1019,686)]:
                    arithmetic=[phase("income",args={"value":income}),phase("expenses",args={"value":expenses}),
                        phase("balance",deps=["income","expenses"],tool="workflow_arithmetic",
                            args={"operator":"subtract"},bindings={
                                "left":{"source":"phase:income","path":["output"]},
                                "right":{"source":"phase:expenses","path":["output"]}})]
                    budget,_=await submit(arithmetic)
                    await wake(budget)
                    await wake(budget)
                    assert (await wake(budget))["state"]=="completed"
                    assert (await status(budget))["phase_receipts"][-1]["report"]["chain_output"]==expected
                # Real reviewed native platform write/read uses shared Personal
                # Projects service rather than raw model-selected HTTP/SQL.
                from agent_platform.first_party_chat import prepare_projects
                from agent_platform.platform_capabilities import dag_platform_descriptors
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_PLATFORM_ENABLED","1")
                app.state.personal_projects_ready=True
                async with db_factory() as db:
                    await prepare_projects(db)
                desc=dag_platform_descriptors()
                def native_phase(id,tool,cap,args,deps=()):
                    node=phase(id,deps=deps,tool=tool,args={"capability":cap,
                        "descriptor_sha256":desc[cap]["descriptor_sha256"],"arguments":args})
                    node["tool_chain"]["result"]["path"]=["result"]
                    return node
                create=native_phase("create","workflow_platform_write","personal.projects.create",{"name":"DAG fixture"})
                listed=native_phase("list","workflow_platform_read","personal.projects.list",{},["create"])
                project_goal,_=await submit([create,listed])
                await wake(project_goal)
                await wake(project_goal)
                assert (await wake(project_goal))["state"]=="completed"
                project_receipts=(await status(project_goal))["phase_receipts"]
                project_id=UUID(project_receipts[0]["report"]["chain_output"]["project_id"])
                assert project_receipts[0]["report"]["chain_output"]["effect_certainty"]=="confirmed"
                assert project_receipts[1]["report"]["chain_output"]["projects"]==[{"id":str(project_id),"name":"DAG fixture"}]
                assert (await wake(project_goal))["state"]=="completed" # no duplicate project
                async with db_factory() as db:
                    assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",owner)==1
                    assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",second_owner)==0
                cancelled_write,_=await submit([create])
                _,write_claims=await d.claim_wave(UUID(cancelled_write))
                assert (await http.post("/v2/personal/workflows/"+cancelled_write+"/cancel")).json()["state"]=="cancelled"
                await d._run_node(UUID(cancelled_write),write_claims[0],app.state)
                async with db_factory() as db:
                    assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",owner)==1
                monkeypatch.delenv("DRAGONZPYDER_NATIVE_DAG_PLATFORM_ENABLED")
                # Existing media provider adapter with actual encrypted MP3
                # metadata handoff; a synthetic gateway returns bytes/transcript.
                import json,base64
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ARTIFACTS_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_MEDIA_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_MEDIA_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.fixture/internal/agent/v1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN","fixture-token-"*4)
                monkeypatch.setenv("DRAGONZPYDER_AGENT_SPEECH_MODEL","test/speech")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_TRANSCRIPTION_MODEL","test/transcript")
                fake_mp3=b"ID3"+bytes(range(32))
                media_calls=[]
                def media_provider(req):
                    payload=json.loads(req.content)
                    media_calls.append(payload["model"])
                    headers={"x-dragonzpyder-audit":"persisted","x-dragonzpyder-request-id":str(uuid4()),
                             "x-dragonzpyder-trace-id":uuid4().hex}
                    if payload["model"]=="test/speech":
                        assert payload["input"]=="Fixture text"
                        return httpx.Response(200,content=fake_mp3,headers={**headers,"content-type":"audio/mpeg"})
                    assert payload["input_audio"]["data"]==base64.b64encode(fake_mp3).decode()
                    return httpx.Response(200,json={"text":"Fixture transcript"},headers=headers)
                async with httpx.AsyncClient(transport=httpx.MockTransport(media_provider)) as media_http:
                    app.state.http=media_http
                    async with db_factory() as db:
                        await db.execute((root/"20261126_agent_media_attempts.sql").read_text())
                    speech=phase("speech",tool="generate_speech",args={"text":"Fixture text"})
                    speech["required_artifact_names"]=["generated-speech.mp3"]
                    speech["tool_chain"]["result"]["path"]=["result","artifact"]
                    transcribe=phase("transcribe",deps=["speech"],tool="transcribe_audio",args={"unused":0},
                        bindings={"file_id":{"source":"phase:speech","path":["output","id"]}})
                    transcribe["tool_chain"]["steps"][0]["arguments"]={}
                    transcribe["required_input_artifact_names"]=["generated-speech.mp3"]
                    transcribe["tool_chain"]["result"]["path"]=["result","transcript"]
                    media_goal,_=await submit([speech,transcribe],allow_media=True)
                    await wake(media_goal)
                    await wake(media_goal)
                    assert (await wake(media_goal))["state"]=="completed"
                    media_receipts=(await status(media_goal))["phase_receipts"]
                    assert media_receipts[0]["report"]["artifacts"][0]["filename"]=="generated-speech.mp3"
                    assert media_receipts[1]["report"]["chain_output"]=="Fixture transcript"
                    assert media_calls==["test/speech","test/transcript"]
                    # Same goal can have distinct node run IDs. Seed reserved
                    # prior attempts so the overall workflow quota is exhausted,
                    # even though the newly claimed transcription node has zero.
                    cap_goal,_=await submit([speech,transcribe],allow_media=True)
                    await wake(cap_goal)
                    _,cap_claims=await d.claim_wave(UUID(cap_goal))
                    assert len(cap_claims)==1
                    async with db_factory() as db:
                        prior=await db.fetchval("SELECT attempt_id FROM dz_native_workflow_node_attempts WHERE goal_id=$1 AND phase_id='speech'",UUID(cap_goal))
                        for _ in range(3):
                            await db.execute("""INSERT INTO dz_agent_media_attempts(owner_id,run_id,operation_id,kind,request_sha256,state)
                                VALUES($1,$2,$3,'speech',$4,'reserved')""",owner,prior,uuid4(),"0"*64)
                    await d._run_node(UUID(cap_goal),cap_claims[0],app.state)
                    assert (await wake(cap_goal))["state"]=="blocked"
                    assert media_calls==["test/speech","test/transcript","test/speech"]
                    assert len((await status(cap_goal))["phase_receipts"])==1
                    app.state.http=None
                for key in ("DRAGONZPYDER_NATIVE_DAG_MEDIA_ENABLED","DRAGONZPYDER_NATIVE_DAG_ARTIFACTS_ENABLED","DRAGONZPYDER_AGENT_MEDIA_ENABLED"):
                    monkeypatch.delenv(key)
                # Metered model path uses a synthetic gateway adapter in this
                # disposable fixture; the scheduler consumes persisted data and
                # no inference is allowed after gate revocation.
                from agent_platform import runtime
                from langchain_core.messages import AIMessage
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_INFERENCE_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")
                monkeypatch.setenv("DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED","1")
                inference_calls=[]
                class FakeInference:
                    async def ainvoke(self,messages,config=None):
                        import json
                        value=json.loads(messages[1].content)["data"]
                        inference_calls.append(value)
                        return AIMessage(content=str(value*2),response_metadata={"finish_reason":"stop"})
                monkeypatch.setattr(runtime,"model_client",lambda **kwargs: FakeInference())
                inf=phase("infer",deps=["input"],tool="workflow_inference",args={"instruction":"Double the value"},
                    bindings={"data":{"source":"phase:input","path":["output"]}})
                inf_goal,_=await submit([phase("input",args={"value":37}),inf])
                await wake(inf_goal)
                await wake(inf_goal)
                assert (await wake(inf_goal))["state"]=="completed"
                assert (await status(inf_goal))["phase_receipts"][-1]["report"]["chain_output"]=="74"
                assert inference_calls==[37]
                monkeypatch.delenv("DRAGONZPYDER_NATIVE_DAG_INFERENCE_ENABLED")
                # Publish an actual encrypted artifact, then inspect exactly that
                # declared parent's persisted output in a different leased node.
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ARTIFACTS_ENABLED","1")
                publish=phase("publish",tool="create_text_artifact",args={"name":"report.txt","content":"durable fixture"})
                publish["required_artifact_names"]=["report.txt"]
                publish["tool_chain"]["result"]["path"]=["result"]
                inspect=phase("inspect",deps=["publish"],tool="inspect_attachment",args={"offset":0},
                    bindings={"file_id":{"source":"phase:publish","path":["output","id"]}})
                inspect["required_input_artifact_names"]=["report.txt"]
                inspect["tool_chain"]["result"]["path"]=["result","text"]
                files,_=await submit([publish,inspect])
                await wake(files)
                await wake(files)
                assert (await wake(files))["state"]=="completed"
                manifest=(await status(files))["phase_receipts"]
                assert manifest[0]["report"]["artifacts"][0]["filename"]=="report.txt"
                assert manifest[1]["report"]["chain_output"]=="durable fixture"
                async with db_factory() as db:
                    from agent_platform import artifacts
                    fid=UUID(manifest[0]["report"]["artifacts"][0]["id"])
                    assert (await artifacts.get(db,owner=owner,file_id=fid))[1]==b"durable fixture"
                    from fastapi import HTTPException
                    with pytest.raises(HTTPException) as denied:
                        await artifacts.get(db,owner=second_owner,file_id=fid)
                    assert denied.value.status_code==404
                monkeypatch.delenv("DRAGONZPYDER_NATIVE_DAG_ARTIFACTS_ENABLED")
                # A real reviewed native read uses the same authenticated route and ledger,
                # not a mock of the DAG executor. Non-pure expired attempts cannot replay.
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
                count=phase("count",tool="workflow_state_count",args={"resource":"uploads"})
                count["tool_chain"]["result"]["path"]=["result","count"]
                mixed,_=await submit([count])
                await wake(mixed)
                assert (await wake(mixed))["state"]=="completed"
                observed=await status(mixed)
                assert observed["node_states"][0]["state"]=="completed"
                assert observed["phase_receipts"][0]["report"]["chain_output"]==0
                # Simulate worker loss after a mixed claim. No retry of any nonpure node.
                lost,_=await submit([count])
                _,lost_claims=await d.claim_wave(UUID(lost))
                assert len(lost_claims)==1
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflow_nodes SET lease_until=now()-interval '1 second' WHERE goal_id=$1::text::uuid",lost)
                assert (await wake(lost))["state"]=="blocked"
                expired=await status(lost)
                assert expired["node_states"][0]["attempts"]==1
                assert expired["node_states"][0]["error_code"]=="dag_effect_outcome_unconfirmed"
                await d._run_node(UUID(lost),lost_claims[0],app.state)
                assert not (await status(lost))["phase_receipts"]
                monkeypatch.delenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED")
                # Rollback prevents new DAG work, but preserves existing receipts.
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","0")
                historical=await status(goal)
                assert historical["durable_dag_preview_reason"]=="dag_preview_disabled" and len(historical["node_attempts"])==4
                retained=next(item for item in (await http.get("/v2/personal/workflows")).json()["workflows"] if item["goal_id"]==goal)
                assert retained["node_status_counts"]=={"completed":4,"skipped":2} and retained["settled_nodes"]==6
                rejected=await http.post("/v2/personal/workflows",json={**payload,"request_id":str(uuid4())})
                assert rejected.status_code==503 and "dag_preview_disabled" in rejected.text
                monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
                current_owner="other-user"
                assert (await http.get("/v2/personal/workflows/"+goal)).status_code==404
                assert all(item["goal_id"]!=goal for item in (await http.get("/v2/personal/workflows")).json()["workflows"])
                assert (await http.post("/v2/personal/workflows/"+goal+"/cancel")).json()["state"]=="not_cancellable"
                current_owner=owner

                # Small, independently known numerical smoke plan mirrored in the
                # rollout instructions. No provider or metered inference calls.
                numeric,_=await submit([
                    phase("root",tool="workflow_compare",args={"left":2,"right":2}),
                    phase("sales",deps=["root"],tool="workflow_sum",args={"values":[12,30]}),
                    phase("costs",deps=["root"],tool="workflow_sum",args={"values":[8,9]}),
                    phase("join",deps=["sales","costs"],tool="workflow_compare",args={"operator":"gt"},
                        bindings={"left":{"source":"phase:sales","path":["output"]},
                                  "right":{"source":"phase:costs","path":["output"]}}),
                    phase("skip",deps=["root"],run_if={"phase_id":"root","path":[],"equals":False})])
                for _ in range(3):
                    await wake(numeric)
                assert (await wake(numeric))["state"]=="completed"
                numeric_state=await status(numeric)
                assert {r["phase_id"]:r["report"]["chain_output"] for r in numeric_state["phase_receipts"]}=={"root":True,"sales":42,"costs":17,"join":True}
                assert next(n for n in numeric_state["node_states"] if n["phase_id"]=="skip")["state"]=="skipped"
                assert len(numeric_state["node_attempts"])==4 and numeric_state["objective_verified"] is False

                failure,_=await submit([phase("broken",tool="workflow_assert",args={"condition":False}),
                                         phase("independent",args={"value":"survives"}),
                                         phase("dependent",deps=["broken"])])
                await wake(failure)
                assert (await wake(failure))["state"]=="blocked"
                state=await status(failure)
                assert {n["phase_id"]:n["state"] for n in state["node_states"]}=={
                    "broken":"failed","independent":"completed","dependent":"blocked"}
                assert len(state["phase_receipts"])==1

                # Lost wake/lease before dispatch is retryable only because tools
                # in this preview cannot affect external systems.
                expired,_=await submit([phase("recovered",args={"value":"recover"})])
                _,claims=await d.claim_wave(UUID(expired))
                assert len(claims)==1
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflow_nodes SET lease_until=now()-interval '1 second' WHERE goal_id=$1::text::uuid",expired)
                await wake(expired)
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflow_nodes SET due_at=now()-interval '1 second' WHERE goal_id=$1::text::uuid",expired)
                await wake(expired)
                await d._run_node(UUID(expired),claims[0]) # stale lease token cannot commit
                assert (await wake(expired))["state"]=="completed"
                state=await status(expired)
                assert len(state["phase_receipts"])==1 and state["node_states"][0]["attempts"]==2
                assert [a["state"] for a in state["node_attempts"]]==["expired","completed"]
                assert state["node_attempts"][0]["execution_started_at"] is None
                assert state["node_attempts"][1]["execution_started_at"] is not None

                # Force a successful commit *between* receipt read and node read.
                # Repeatable-read status must preserve the earlier coherent snapshot.
                snapshot,_=await submit([phase("snapshot",args={"value":"coherent"})])
                _,snapshot_claims=await d.claim_wave(UUID(snapshot))
                original_nodes=d.public_nodes
                async def commit_between(db,target):
                    await d._run_node(UUID(snapshot),snapshot_claims[0])
                    return await original_nodes(db,target)
                monkeypatch.setattr(d,"public_nodes",commit_between)
                try:
                    mid=await status(snapshot)
                finally:
                    monkeypatch.setattr(d,"public_nodes",original_nodes)
                assert mid["completed_phases"]==0 and not mid["phase_receipts"]
                assert mid["node_states"][0]["state"]=="running" and mid["node_attempts"][0]["state"]=="running"
                settled=await status(snapshot)
                assert settled["completed_phases"]==1 and len(settled["phase_receipts"])==1
                assert settled["node_states"][0]["state"]=="completed" and settled["node_attempts"][0]["state"]=="completed"
                assert (await wake(snapshot))["state"]=="completed"

                retry_test=True
                retry,_=await submit([phase("retry",args={"value":"retry"})])
                # First attempt timeout, second attempt after bounded backoff.
                await wake(retry)
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflow_nodes SET due_at=now()-interval '1 second' WHERE goal_id=$1::text::uuid",retry)
                await wake(retry)
                assert (await wake(retry))["state"]=="completed"
                assert attempts["retry"]==2

                cancelled,_=await submit([phase("cancelled",args={"value":"never committed"})])
                _,claims=await d.claim_wave(UUID(cancelled))
                assert len(claims)==1
                assert (await http.post("/v2/personal/workflows/"+cancelled+"/cancel")).json()["state"]=="cancelled"
                await d._run_node(UUID(cancelled),claims[0])
                assert (await wake(cancelled))["state"]=="cancelled"
                state=await status(cancelled)
                assert state["node_states"][0]["state"]=="cancelled" and not state["phase_receipts"]

                # The per-owner and global admission checks apply across
                # independent goals, not just nodes of one graph.
                first,_=await submit([phase("one"),phase("two")])
                _,first_claims=await d.claim_wave(UUID(first))
                assert len(first_claims)==2
                same,_=await submit([phase("three")])
                _,same_claims=await d.claim_wave(UUID(same))
                assert not same_claims
                current_owner=second_owner
                second,_=await submit([phase("one"),phase("two")])
                _,second_claims=await d.claim_wave(UUID(second))
                assert len(second_claims)==2
                current_owner=third_owner
                third,_=await submit([phase("one")])
                _,third_claims=await d.claim_wave(UUID(third))
                assert not third_claims
                await http.post("/v2/personal/workflows/"+third+"/cancel")
                current_owner=second_owner
                await http.post("/v2/personal/workflows/"+second+"/cancel")
                current_owner=owner
                await http.post("/v2/personal/workflows/"+first+"/cancel")
                await http.post("/v2/personal/workflows/"+same+"/cancel")

                # Delay after latest dependency receipt, and no early dispatch.
                delayed=phase("delayed",deps=["root"])
                delayed["wait_after_dependencies_seconds"]=1
                timer,_=await submit([phase("root"),delayed])
                await wake(timer)
                waiting=await wake(timer)
                assert waiting["reason"]=="timed_phase_wait"
                assert (await status(timer))["node_states"][1]["attempts"]==0
                await asyncio.sleep(1.05)
                await wake(timer)
                assert (await wake(timer))["state"]=="completed"

                # Cancellation while the real execution coroutine is in flight,
                # not only before dispatch. Both late completions lose their token.
                started.clear()
                finished.clear()
                barrier.clear()
                released.clear()
                hold=True
                live_cancel,_=await submit([phase("left",args={"value":"left"}),phase("right",args={"value":"right"})])
                running=asyncio.create_task(wake(live_cancel))
                await asyncio.wait_for(barrier.wait(),timeout=10)
                assert (await http.post("/v2/personal/workflows/"+live_cancel+"/cancel")).json()["state"]=="cancelled"
                released.set()
                await running
                hold=False
                assert not (await status(live_cancel))["phase_receipts"]

                revoked,_=await submit([phase("revoked")])
                allowed=False
                assert (await wake(revoked))["state"]=="blocked"
                assert not (await status(revoked))["phase_receipts"]
                allowed=True
        finally:
            admin=await asyncpg.connect(dsn)
            try:
                await admin.execute("DROP SCHEMA "+schema+" CASCADE")
            finally:
                await admin.close()
    asyncio.run(run())

def test_mixed_dag_real_broker_fork_join_and_owner_isolation(manager,monkeypatch):
    """Use real managed MCP catalog + broker + chain executor with fake OAuth/SDK only."""
    from agent_platform.mcp_broker import schema_digest
    manager_obj,_=manager
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
    started=set()
    barrier=asyncio.Event()
    class Remote(FakeTool):
        async def ainvoke(self,args):
            started.add(args["q"])
            if len(started)==2:
                barrier.set()
            await asyncio.wait_for(barrier.wait(),3)
            return {"records":[args["q"]]}
    async def sdk(grants,max_tools=1):
        grant=grants[0]
        return [Remote(grant.provider_id+"_lookup",grant.headers["Authorization"][7:])]
    monkeypatch.setattr("agent_platform.mcp_managed_catalog.discover_granted_mcp_tools",sdk)
    async def run():
        _,left=await connect(manager_obj,provider="archive")
        _,right=await connect(manager_obj,provider="library")
        # Unreviewed foreground-only schema is not a duplicate workflow
        # binding; discover a separately scheduled, still authorization-bound
        # schema without invoking either provider.
        from langchain_core.tools import tool
        from agent_platform.mcp_managed_catalog import managed_catalog_tools,MCP_READ_WORKFLOW_CONTRACTS
        from agent_platform.workflow_chains import merge_discovery_candidates,discovery_tool
        @tool
        def describe_tool(provider_id:str,tool_name:str)->dict:
            """Foreground-only schema."""
            raise AssertionError("Schema discovery must not invoke foreground tool")
        scheduled=await managed_catalog_tools(manager=manager_obj,owner="owner-one",
            selected_account_ids=[left,right],scheduled=True)
        merged=merge_discovery_candidates(d.workflow_mcp_schema_candidates([describe_tool]),
            [t for t in scheduled if t.name in MCP_READ_WORKFLOW_CONTRACTS])
        catalog=await discovery_tool(merged).ainvoke({"query":""})
        assert {"describe_tool","invoke_tool"}<={item["name"] for item in catalog["tools"]}
        assert not started
        sha=schema_digest(Remote("unused","unused").args_schema)
        def read(id,alias):
            node=phase(id,tool="invoke_tool",args={"provider_id":alias,"tool_name":"lookup",
                "arguments":{"q":id},"schema_sha256":sha})
            node["tool_chain"]["result"]["path"]=["result","result","records",0]
            return node
        plan=w.WorkflowPlan(objective="Read two sources",execution_mode="dag_v1",
            phases=[read("left",left),read("right",right)],
            conversation_id=uuid4(),request_id=uuid4(),mcp_connection_ids=[left,right])
        frozen=w.validate_plan(plan)
        assert set(frozen["capability_contracts"])=={"invoke_tool"}
        allowed=True
        async def authorize():
            if not allowed:
                raise PermissionError("revoked")
        row={"owner_id":"owner-one"}
        app=SimpleNamespace(mcp_connections=manager_obj)
        results=await asyncio.gather(*(d.execute_mixed_chain(plan,row,p,uuid4(),uuid4(),{},authorize,app)
                                      for p in plan.phases))
        assert [r["output"] for r in results]==["left","right"]
        assert started=={"left","right"}
        compare=phase("compare",deps=["left","right"],tool="workflow_compare",args={"operator":"ne"},
            bindings={"left":{"source":"phase:left","path":["output"]},"right":{"source":"phase:right","path":["output"]}})
        joined=await d.execute_chain(w.WorkflowPhase.model_validate(compare).tool_chain,tools=[],
            dependencies={p.id:{"output":result["output"],"answer":result["answer"],"artifacts":[]}
                          for p,result in zip(plan.phases,results)},origin={},authorize=authorize,allow_computer=False)
        assert joined["output"] is True
        # The same alias cannot be rebound for another owner.
        with pytest.raises(PermissionError):
            await d.execute_mixed_chain(plan,{"owner_id":"owner-other"},plan.phases[0],uuid4(),uuid4(),{},authorize,app)
        allowed=False
        with pytest.raises(PermissionError):
            await d.execute_mixed_chain(plan,row,plan.phases[0],uuid4(),uuid4(),{},authorize,app)
        with pytest.raises(w.WorkflowPlanRejected,match="dag_mcp_exact_account_selection_required"):
            w.validate_plan(plan.model_copy(update={"mcp_connection_ids":[left]}))
        allowed=True
        assert await manager_obj.disconnect("owner-one",left)
        with pytest.raises(PermissionError):
            await d.execute_mixed_chain(plan,row,plan.phases[0],uuid4(),uuid4(),{},authorize,app)
    asyncio.run(run())

def test_numeric_join_and_json_handoff():
    async def authorize(): pass
    async def run():
        for a,b in ((1500,950),(1705,1019)):
            p=phase("balance",deps=["income","expenses"],tool="workflow_arithmetic",
                args={"operator":"subtract"},bindings={"left":{"source":"phase:income","path":["output"]},
                                                       "right":{"source":"phase:expenses","path":["output"]}})
            chain=w.WorkflowPhase.model_validate(p).tool_chain
            out=await d.execute_chain(chain,tools=[],dependencies={"income":{"output":a},"expenses":{"output":b}},
                origin={},authorize=authorize,allow_computer=False)
            assert out["output"]==a-b
        p=phase("parse",tool="workflow_json_parse",args={"text":'{"value":686}'})
        out=await d.execute_chain(w.WorkflowPhase.model_validate(p).tool_chain,tools=[],dependencies={},
            origin={},authorize=authorize,allow_computer=False)
        assert out["output"]=={"value":686}
    asyncio.run(run())

def test_mixed_computer_join_and_exact_action_fixture(monkeypatch):
    """Real ComputerRun and action/broker binding; isolated synthetic transports only."""
    import json
    from agent_platform import computer, computer_admission, mcp_actions, mcp_connections, google_workspace_mcp
    from agent_platform.mcp_broker import McpGrant,tool_alias
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_COMPUTER_ENABLED","1")
    allocations={}
    finished=set()
    code='import json; print(json.dumps({"title":"Fixture","body":json.load(open("left.json"))+" "+json.load(open("right.json"))}))'
    class Transport:
        backend="railway_vm"
        personal_files=True
        isolated_workspace=False
        async def create(self,*,scope,**kw):
            assert scope.principal_id=="owner-one" and self.personal_files is False and self.isolated_workspace is True
            key=scope.client_session_id
            assert key not in allocations
            allocations[key]={}
            return {"id":key}
        async def execute_authorized(self,*,sandbox_id,scope,tool_id,args):
            assert sandbox_id==scope.client_session_id and sandbox_id not in finished
            files=allocations[sandbox_id]
            if tool_id=="files.write":
                files[args["path"]]=args["content"]
                return {"ok":True}
            assert tool_id=="python.exec" and args["code"]==code
            # Fixed fixture runner: return the actual values passed to its private files.
            return {"ok":True,"exit_code":0,"stdout":json.dumps({"title":"Fixture",
                "body":json.loads(files["left.json"])+" "+json.loads(files["right.json"])})}
        async def destroy_authorized(self,sandbox_id,*,scope):
            assert scope.client_session_id==sandbox_id
            finished.add(sandbox_id)
            return {"destroyed":True}
    class Admission:
        def __init__(self,db_factory,*,scope,run_id,policy):
            assert scope.client_session_id==str(run_id)
        async def reserve(self): pass
        async def mark_dispatched(self): pass
        async def allocated(self,_): pass
        async def finish(self,**kw): assert kw["confirmed"]
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_environment",lambda:Transport())
    monkeypatch.setattr(computer_admission.ComputerAdmissionPolicy,"from_environment",lambda:object())
    monkeypatch.setattr(computer_admission,"ComputerAdmission",Admission)
    alias="c"+"1"*30
    name="create_document"
    calls=[]
    class Docs:
        name=tool_alias(alias,"create_document")
        description="Create a private document"
        args_schema={"type":"object","properties":{"title":{"type":"string"},"body":{"type":"string"}},
                     "required":["title","body"],"additionalProperties":False}
        async def ainvoke(self,args):
            calls.append(args)
            return {"id":"private-fixture-doc","title":args["title"]}
    docs=Docs()
    record={"connection_id":alias,"provider_id":"fixture_docs","label":"Private fixture","scopes":["docs.write"],"status":"active"}
    policy={"provider":"fixture_docs","tool":name,"required_scopes":["docs.write"]}
    identity=mcp_actions.workflow_action_identity(record,policy,docs)
    grant=McpGrant(alias,"https://example.com/mcp",frozenset({"example.com"}),{},
                   frozenset({name}),"sdk_auto")
    async def resolve(manager,owner,account,tool,*,dynamic):
        assert owner=="owner-one" and account==alias and tool==name and dynamic is False
        return record,policy,grant,docs
    monkeypatch.setattr(mcp_actions,"resolve",resolve)
    providers={"fixture_docs":SimpleNamespace(provider_id="fixture_docs",
        issuer="https://example.com",mcp_url="https://example.com/mcp",scheduled_tools=frozenset())}
    monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:providers)
    class Manager:
        current=record
        async def list_connections(self,owner):
            assert owner=="owner-one"
            return [self.current]
    def ref(source,path):return {"source":source,"path":path}
    a=phase("left",args={"value":"gmail"})
    b=phase("right",args={"value":"calendar"})
    compute={"id":"analyse","objective":"Analyse exact parent data in private Computer","depends_on":["left","right"],
        "required_tool_steps":["python"],"tool_chain":{"steps":[
            {"id":"left_json","tool":"workflow_json","bindings":{"value":ref("phase:left",["output"])}},
            {"id":"right_json","tool":"workflow_json","bindings":{"value":ref("phase:right",["output"])}},
            {"id":"left_file","tool":"computer_write_file","arguments":{"path":"left.json"},"bindings":{"content":ref("left_json",["result","value"])}},
            {"id":"right_file","tool":"computer_write_file","arguments":{"path":"right.json"},"bindings":{"content":ref("right_json",["result","value"])}},
            {"id":"python","tool":"computer_python","arguments":{"code":code}},
            {"id":"parse","tool":"workflow_json_parse","bindings":{"text":ref("python",["result","stdout"])}}
        ],"result":ref("parse",["result","value"])}}
    action=phase("document",deps=["analyse"],tool="invoke_workflow_mcp_action",
        args={"provider_id":alias,"tool_name":name,**identity},bindings={"arguments":ref("phase:analyse",["output"])})
    action["tool_chain"]["result"]["path"]=["result"]
    p=w.WorkflowPlan(objective="Read then analyse then create private document",execution_mode="dag_v1",
        phases=[a,b,compute,action],mcp_connection_ids=[alias],allow_computer=True,
        conversation_id=uuid4(),request_id=uuid4())
    assert w.validate_plan(p)["capability_contracts"]["computer_python"]
    # Exact action must follow all earlier branches, through declared transitive edges.
    invalid=p.phases[-1].model_copy(update={"depends_on":["left"]})
    with pytest.raises(w.WorkflowPlanRejected,match="dag_write_requires_ordering"):
        w.validate_plan(p.model_copy(update={"phases":[*p.phases[:-1],invalid]}))
    async def authorize():pass
    async def run():
        row={"owner_id":"owner-one"}
        app=SimpleNamespace(mcp_connections=Manager())
        outputs=[]
        for left,right in [("gmail","calendar"),("different mail","different calendar")]:
            token=uuid4()
            result=await d.execute_mixed_chain(p,row,p.phases[2],token,uuid4(),
                {"left":{"output":left},"right":{"output":right}},authorize,app)
            assert str(token) in finished
            assert result["output"]=={"title":"Fixture","body":left+" "+right}
            outputs.append(result["output"])
        assert len(allocations)==2
        assert len({files["left.json"] for files in allocations.values()})==2
        result=await d.execute_mixed_chain(p,row,p.phases[3],uuid4(),uuid4(),
            {"analyse":{"output":outputs[-1]}},authorize,app)
        assert result["output"]["receipt"]["status"]=="completed"
        assert result["output"]["effect_verified"] is False
        assert calls==[outputs[-1]]
        # Changing an immutable schema hash denies before the provider sees an invocation.
        altered=p.phases[3].model_copy(deep=True)
        altered.tool_chain.steps[0].arguments["schema_sha256"]="0"*64
        with pytest.raises(d.ChainOutcomeUnconfirmed):
            await d.execute_mixed_chain(p,row,altered,uuid4(),uuid4(),
                {"analyse":{"output":outputs[-1]}},authorize,app)
        assert len(calls)==1
        # Exact Google alias must be denied before the existing action resolver
        # or provider can dispatch; neither a frozen action nor a new grant
        # silently qualifies provider-private Docs writes.
        providers["googledocs"]=SimpleNamespace(provider_id="googledocs",
            issuer=google_workspace_mcp.ISSUER,mcp_url=google_workspace_mcp.endpoint("docs"))
        app.mcp_connections.current=dict(record,provider_id="googledocs")
        with pytest.raises(PermissionError,match="private effect contract"):
            await d.execute_mixed_chain(p,row,p.phases[3],uuid4(),uuid4(),
                {"analyse":{"output":outputs[-1]}},authorize,app)
        app.mcp_connections.current=dict(record,status="revoked")
        with pytest.raises(PermissionError,match="unavailable or revoked"):
            await d.execute_mixed_chain(p,row,p.phases[3],uuid4(),uuid4(),
                {"analyse":{"output":outputs[-1]}},authorize,app)
        assert len(calls)==1
    asyncio.run(run())

def test_bounded_metered_inference_only_gateway_no_model_tools(monkeypatch):
    from langchain_core.messages import AIMessage
    from agent_platform import runtime
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_INFERENCE_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED","1")
    goal=uuid4()
    calls=[]
    class Model:
        async def ainvoke(self,messages,config=None):
            import json
            payload=json.loads(messages[1].content)
            assert payload["instruction"]=="Compute a short answer"
            calls.append(payload["data"])
            return AIMessage(content="Observed "+str(payload["data"]),response_metadata={"finish_reason":"stop"})
    def model_client(*,parent_job_id):
        assert parent_job_id==str(goal)
        return Model()
    monkeypatch.setattr(runtime,"model_client",model_client)
    a=phase("input",args={"value":37})
    b=phase("infer",deps=["input"],tool="workflow_inference",args={"instruction":"Compute a short answer"},
        bindings={"data":{"source":"phase:input","path":["output"]}})
    plan=w.WorkflowPlan(objective="Summarize a result",execution_mode="dag_v1",phases=[a,b],
        conversation_id=uuid4(),request_id=uuid4())
    assert w.validate_plan(plan)["capability_contracts"]["workflow_inference"]
    with pytest.raises(w.WorkflowPlanRejected,match="dag_inference_requires_dag_mode"):
        w.validate_plan(plan.model_copy(update={"execution_mode":"serial"}))
    async def authorize(): pass
    async def run():
        result=await d.execute_mixed_chain(plan,{"owner_id":"owner-one"},plan.phases[1],uuid4(),goal,
            {"input":{"output":37}},authorize,SimpleNamespace())
        assert result["output"]=="Observed 37" and calls==[37]
        monkeypatch.setenv("DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED","0")
        with pytest.raises(w.WorkflowPlanRejected,match="dag_inference_unavailable"):
            w.validate_plan(plan)
        with pytest.raises(d.ChainOutcomeUnconfirmed):
            await d.execute_mixed_chain(plan,{"owner_id":"owner-one"},plan.phases[1],uuid4(),goal,
                {"input":{"output":37}},authorize,SimpleNamespace())
        assert calls==[37]
    asyncio.run(run())

def test_auto_mcp_accounts_are_exact_proposal_candidates_never_durable_authority(monkeypatch):
    from agent_platform.mcp_managed_catalog import automatic_chat_accounts
    from langchain_core.tools import ToolException
    from unittest.mock import AsyncMock
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
    one,two,other=("c"+x*30 for x in ("1","2","3"))
    providers={"gmail":SimpleNamespace(scheduled_tools={"list"},requested_scopes={"mail.read"}),
               "calendar":SimpleNamespace(scheduled_tools={"events"},requested_scopes={"calendar.read"})}
    rows=[{"connection_id":one,"provider_id":"gmail","status":"active","automatic_chat":True,"scopes":["mail.read"]},
          {"connection_id":two,"provider_id":"calendar","status":"active","automatic_chat":True,"scopes":["calendar.read"]}]
    def inventory(records,selected=(),selected_only=False):
        auto=automatic_chat_accounts(records,selected,providers,selected_only=selected_only)
        return d.proposal_mcp_inventory(records,selected,auto,providers)
    inv=inventory(rows)
    assert set(inv)=={one,two}
    phases=[phase("mail",tool="invoke_tool",args={"provider_id":one,"tool_name":"list","schema_sha256":"a"*64,"arguments":{}}),
            phase("calendar",tool="invoke_tool",args={"provider_id":two,"tool_name":"events","schema_sha256":"b"*64,"arguments":{}})]
    phases=[w.DispatchPhase.model_validate(p) for p in phases]
    assert d.reviewed_proposal_accounts(phases,[],inv)==sorted([one,two])
    assert d.reviewed_proposal_accounts(phases[:1],[],inv)==[one]
    ambiguous=rows+[dict(rows[0],connection_id=other)]
    assert set(inventory(ambiguous))=={two}
    for current in (inventory(ambiguous),inventory([dict(rows[0],status="revoked"),rows[1]]),inventory(rows,selected_only=True),inventory(rows,[two])):
        with pytest.raises(w.WorkflowPlanRejected,match="dag_mcp_exact_account_selection_required"):
            d.reviewed_proposal_accounts(phases,[],current)
    with pytest.raises(w.WorkflowPlanRejected,match="dag_mcp_exact_account_selection_required"):
        d.reviewed_proposal_accounts(phases,[one],inv)
    not_scheduled=phases[0].model_copy(deep=True)
    not_scheduled.tool_chain.steps[0].arguments["tool_name"]="delete"
    with pytest.raises(w.WorkflowPlanRejected,match="dag_mcp_tool_not_scheduled"):
        d.reviewed_proposal_accounts([not_scheduled],[],inv)
    # Exercise the real native proposal tool handler, not a direct plan insert.
    # Its only outcome is an inert review card; no schedule, write or budget call.
    monkeypatch.setattr(w,"require_gate",lambda:"0.50")
    monkeypatch.setattr(w,"verify_authority",AsyncMock())
    dispatched=AsyncMock(side_effect=AssertionError("No workflow dispatch before confirmation"))
    monkeypatch.setattr(w,"schedule",dispatched)
    @asynccontextmanager
    async def db():yield None
    monkeypatch.setattr(w,"_conversation_db",db)
    monkeypatch.setattr(d,"preview_readiness",AsyncMock(return_value={"enabled":True,"reason":None}))
    drafts=[]
    current=inv
    async def accounts():return current
    async def prepare(kind,plan):
        drafts.append(plan)
        return {"status":"waiting_for_approval"}
    def tool():
        return next(t for t in w.native_workflow_tools(owner="owner-one",session_hash="fixture",
            conversation_id=uuid4(),request_id=uuid4(),attachment_ids=[],mcp_connection_ids=[],
            allow_computer=False,http=None,prepare_draft=prepare,draft_mcp_accounts=accounts)
            if t.name=="schedule_workflow")
    async def exercise():
        nonlocal current
        out=await tool().coroutine(objective="Read my Gmail and Calendar in parallel",phases=phases,runtime=None,
            execution_mode="dag_v1")
        assert out["status"]=="waiting_for_approval" and len(drafts)==1
        assert drafts[0].mcp_connection_ids==[one,two] and dispatched.await_count==0
        current=inventory(ambiguous)
        with pytest.raises(ToolException,match="dag_mcp_exact_account_selection_required"):
            await tool().coroutine(objective="Read my Gmail and Calendar",phases=phases,runtime=None,
                execution_mode="dag_v1")
        assert len(drafts)==1 and dispatched.await_count==0
        # A unique opted-in Docs account may be selected in an exact action
        # draft, but an automatic read opt-in is not permission to run it.
        docs_alias="c"+"4"*30
        current={**inv,docs_alias:frozenset()}
        action=phase("document",deps=["mail","calendar"],tool="invoke_workflow_mcp_action",
            args={"provider_id":docs_alias,"tool_name":"create_document","schema_sha256":"1"*64,
                  "policy_sha256":"2"*64,"description_sha256":"3"*64,"account_sha256":"4"*64,
                  "dynamic":False,"arguments":{"title":"Private QA fixture"}})
        action["tool_chain"]["result"]["path"]=["result"]
        out=await tool().coroutine(objective="Read my Gmail and Calendar, then make a private document",
            phases=[*phases,w.DispatchPhase.model_validate(action)],runtime=None,execution_mode="dag_v1")
        assert out["status"]=="waiting_for_approval"
        assert drafts[-1].mcp_connection_ids==[one,two,docs_alias]
        assert dispatched.await_count==0
    asyncio.run(exercise())

def test_versioned_native_platform_dag_descriptor_and_exact_stable_identity(monkeypatch):
    from agent_platform import platform_capabilities as platform,personal_projects
    from unittest.mock import AsyncMock
    from langchain_core.tools import ToolException
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_MIXED_DAG_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DAG_PLATFORM_ENABLED","1")
    desc=platform.dag_platform_descriptors()
    assert desc["personal.projects.create"]["version"]==1
    node=phase("create",tool="workflow_platform_write",args={"capability":"personal.projects.create",
        "descriptor_sha256":desc["personal.projects.create"]["descriptor_sha256"],"arguments":{"name":"QA project"}})
    node["tool_chain"]["result"]["path"]=["result"]
    plan=w.WorkflowPlan(objective="Create an exact private project",execution_mode="dag_v1",phases=[node],
        conversation_id=uuid4(),request_id=uuid4())
    assert w.validate_plan(plan)["capability_contracts"]["workflow_platform_write"]
    invalid=plan.phases[0].model_copy(deep=True)
    invalid.tool_chain.steps[0].arguments["descriptor_sha256"]="0"*64
    with pytest.raises(w.WorkflowPlanRejected,match="dag_platform_descriptor_invalid"):
        w.validate_plan(plan.model_copy(update={"phases":[invalid]}))
    with pytest.raises(w.WorkflowPlanRejected,match="dag_platform_requires_dag_mode"):
        w.validate_plan(plan.model_copy(update={"execution_mode":"serial"}))
    created={}
    async def create(db,owner,ident,name,*,authorize):
        await authorize()
        assert owner=="owner-one"
        fresh=ident not in created
        created[ident]=name
        return {"id":str(ident),"name":name,"created":fresh}
    monkeypatch.setattr(personal_projects,"create_owned_project",create)
    @asynccontextmanager
    async def db():yield None
    monkeypatch.setattr(w,"_conversation_db",db)
    async def authorize():pass
    async def run():
        goal=uuid4()
        row={"owner_id":"owner-one"}
        app=SimpleNamespace(personal_projects_ready=True)
        monkeypatch.setattr(w,"require_gate",lambda:"0.50")
        monkeypatch.setattr(w,"verify_authority",AsyncMock())
        monkeypatch.setattr(d,"preview_readiness",AsyncMock(return_value={"enabled":True,"reason":None}))
        schedule=AsyncMock(side_effect=AssertionError("No write before exact approval"))
        monkeypatch.setattr(w,"schedule",schedule)
        approved_drafts=[]
        async def prepare(kind,p):
            approved_drafts.append(p)
            return {"status":"waiting_for_approval"}
        tool=next(t for t in w.native_workflow_tools(owner="owner-one",session_hash="fixture",conversation_id=uuid4(),
            request_id=uuid4(),attachment_ids=[],mcp_connection_ids=[],allow_computer=False,http=None,prepare_draft=prepare)
            if t.name=="schedule_workflow")
        await tool.coroutine(objective="Create a private project",phases=[w.DispatchPhase.model_validate(node)],runtime=None,execution_mode="dag_v1")
        assert len(approved_drafts)==1 and not created and schedule.await_count==0
        result=await d.execute_mixed_chain(plan,row,plan.phases[0],uuid4(),goal,{},authorize,app)
        assert result["output"]["effect_certainty"]=="confirmed"
        # Stable target across attempt identity changes; actual executor never
        # replays the write, but its reconciliation identity is deterministic.
        repeat=await d.execute_mixed_chain(plan,row,plan.phases[0],uuid4(),goal,{},authorize,app)
        assert repeat["output"]["project_id"]==result["output"]["project_id"] and len(created)==1
        async def revoked():raise PermissionError("revoked")
        with pytest.raises(PermissionError):
            await d.execute_mixed_chain(plan,row,plan.phases[0],uuid4(),goal,{},revoked,app)
        assert len(created)==1
    asyncio.run(run())

def test_dag_media_aggregate_allowance_denies_before_provider_dispatch(monkeypatch):
    from agent_platform import media_tools,artifacts
    from unittest.mock import AsyncMock
    monkeypatch.setenv("DRAGONZPYDER_AGENT_MEDIA_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.fixture/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN","fixture-token-"*4)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SPEECH_MODEL","test/speech")
    monkeypatch.setattr(artifacts,"enabled",lambda:True)
    monkeypatch.setattr(artifacts,"require_capacity",AsyncMock())
    goal,token=uuid4(),uuid4()
    active=True
    executed=[]
    http=SimpleNamespace(post=AsyncMock(side_effect=AssertionError("Paid provider must not be called")))
    class DB:
        @asynccontextmanager
        async def transaction(self):yield
        async def execute(self,sql,*args):
            assert "pg_advisory_xact_lock" in sql
        async def fetchrow(self,sql,*args):
            assert args==("owner-one",token,"speech")
            return {"run_calls":0,"daily_calls":4}
        async def fetchval(self,sql,*args):
            executed.append((sql,args))
            if "SELECT EXISTS" in sql:
                assert args==(goal,"owner-one",token)
                return active
            if "count(*)" in sql:
                assert args==(goal,"owner-one")
                assert "dz_native_workflow_node_attempts" in sql
                return 4
            raise AssertionError("No media reservation beyond aggregate allowance")
    @asynccontextmanager
    async def db():yield DB()
    async def auth():pass
    async def run():
        nonlocal active
        def binding():
            return media_tools.MediaRun(owner="owner-one",run_id=token,allowed_ids=[],db_factory=db,
                authorize=auth,http=http,durable_goal_id=goal,durable_expected_names=["generated-speech.mp3"])
        with pytest.raises(media_tools.MediaAdmissionDenied,match="run_call_allowance_exhausted"):
            await binding().invoke("speech",{"input":"fixture","response_format":"mp3"})
        assert http.post.await_count==0 and len(executed)==2
        active=False
        with pytest.raises(PermissionError,match="lease unavailable"):
            await binding().invoke("speech",{"input":"fixture","response_format":"mp3"})
        assert http.post.await_count==0
    asyncio.run(run())
