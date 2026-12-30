"""Real PostgreSQL phase receipts, artifact bytes and LangGraph restart recovery.
Model/provider responses are scripted; no external paid calls.
"""
import asyncio
import base64
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID,uuid4,uuid5
import asyncpg
import pytest
from fastapi import HTTPException
from agent_platform import native_workflows as w,artifacts


def test_native_workflow_commits_and_recovers_exact_phase_without_replay(monkeypatch):
    from agent_platform import runtime
    from agent_platform.harness import build_frontier_agent
    from agent_platform.personal_bridge import personal_thread
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner="workflow-test-"+uuid4().hex
    conversation_id,request_id=uuid4(),uuid4()
    goal=w.objective_id(owner,request_id)
    import hashlib
    origin_content="Original downloadable evidence: 42"
    origin_id=uuid5(request_id,hashlib.sha256(origin_content.encode()).hexdigest()+"\x00origin.txt\x00text/plain")
    for key,value in {
        "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED":"1",
        "DRAGONZPYDER_ARTIFACT_KEY_B64":base64.b64encode(os.urandom(32)).decode(),
        "DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND":"postgres",
        "DRAGONZPYDER_AGENT_MODEL_ID":"test/model",
        "DRAGONZPYDER_RUNTIME_ALLOWED_MODELS":"test/model",
        "DRAGONZPYDER_AGENT_QUICKJS_ENABLED":"0",
        "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED":"0",
        "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED":"1",
    }.items():monkeypatch.setenv(key,value)
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:yield db
        finally:await db.close()
    monkeypatch.setattr(w,"_conversation_db",db_factory)
    allowed=True
    async def authority(user,session_hash):
        assert user==owner and session_hash=="synthetic-session-reference"
        if not allowed:raise PermissionError("revoked")
    monkeypatch.setattr(w,"verify_authority",authority)
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):return self
    script=Model(responses=[
        AIMessage(content="",tool_calls=[{"name":"read_file","args":{"file_path":"/workspace/report.md"},"id":"read-origin"}]),
        AIMessage(content="",tool_calls=[{"name":"inspect_attachment","args":{"file_id":str(origin_id)},"id":"inspect-origin"}]),
        AIMessage(content="",tool_calls=[{"name":"create_text_artifact","args":{
            "name":"result.txt","content":"independent bytes","content_type":"text/plain"},"id":"write"}]),
        AIMessage(content="The input report was published."),
    ])
    model_builds=[]
    def model_client(**kwargs):
        assert kwargs["parent_job_id"]==str(goal)
        model_builds.append(kwargs)
        return script if len(model_builds)==1 else Model(responses=[
            AIMessage(content="A paid model must not be called during recovery")])
    monkeypatch.setattr(runtime,"model_client",model_client)
    phases=[
        w.WorkflowPhase(id="prepare",objective="Read the original report and publish a text report",
            required_workspace_paths=["/workspace/report.md"],required_artifact_names=["result.txt"],
            required_input_artifact_names=["origin.txt"]),
        w.WorkflowPhase(id="review",objective="Review the evidence",depends_on=["prepare"],
            expected_answer="Reviewed the persisted report.",wait_after_previous_minutes=1)]
    dispatches=[]
    budgets=[]
    async def dispatch(**kwargs):
        dispatches.append(kwargs)
    async def create_budget(goal_id,ceiling,http):
        budgets.append((goal_id,ceiling))
    async def owned_conversation(db,*,user,conversation_id):
        assert user==owner
    import hatchet_sdk
    monkeypatch.setattr(hatchet_sdk,"Hatchet",lambda:object())
    monkeypatch.setattr(w,"make_native_workflow_task",lambda _:SimpleNamespace(aio_schedule=dispatch))
    monkeypatch.setattr(w,"create_budget",create_budget)
    monkeypatch.setattr(w,"require_gate",lambda:"0.50")
    monkeypatch.setattr(w,"_require_conversation",owned_conversation)
    async def run():
        async with db_factory() as db:
            root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
            await db.execute((root/"20261125_shared_artifacts.sql").read_text())
            await db.execute((root/"20261126_native_workflows.sql").read_text())
        try:
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                await saver.setup()
                origin_budget=await w.admit_origin(owner=owner,request_id=request_id,
                    session_hash="synthetic-session-reference",http=None)
                origin=build_frontier_agent(Model(responses=[
                    AIMessage(content="",tool_calls=[{"name":"write_file","args":{
                        "file_path":"/workspace/report.md","content":"Original evidence: 42"},"id":"draft"}]),
                    AIMessage(content="",tool_calls=[{"name":"create_text_artifact","args":{
                        "name":"origin.txt","content":origin_content,"content_type":"text/plain"},"id":"publish-origin"}]),
                    AIMessage(content="",tool_calls=[{"name":"schedule_workflow","args":{
                        "objective":"Prepare and review a report",
                        "phases":[p.model_dump(mode="json") for p in phases],
                        "start_after_minutes":2},"id":"schedule"}]),
                    AIMessage(content="Scheduled.")]),saver,
                    artifact_tools=artifacts.native_tools(db_factory,owner=owner,allowed_ids=[],run_id=request_id),
                    workflow_tools=w.native_workflow_tools(owner=owner,session_hash="synthetic-session-reference",
                        conversation_id=conversation_id,request_id=request_id,attachment_ids=[],
                        mcp_connection_ids=[],allow_computer=False,http=None,origin_budget=origin_budget))
                origin_result=await origin.ainvoke({"messages":[{"role":"user","content":"Write a report and verify it later"}]},
                    config={"configurable":{"thread_id":personal_thread(owner,str(conversation_id))},"recursion_limit":128})
                assert len(dispatches)==1, [(m.name,m.content) for m in origin_result["messages"] if m.type=="tool"]
                assert dispatches[0]["input"].goal_id==goal
                assert budgets==[(goal,"0.50")]
                async with db_factory() as db:
                    row=await db.fetchrow("SELECT plan,plan_sha256,state FROM dz_native_workflows WHERE goal_id=$1",goal)
                    assert row["state"]=="active"
                    frozen=w.as_json(row["plan"])
                    assert row["plan_sha256"]==w.plan_digest(frozen)
                    plan=w.WorkflowPlan.model_validate(frozen)
                    assert plan.workspace_snapshot.paths==["/workspace/report.md"]
                    assert plan.acceptance_version==2
                    assert plan.attachment_ids==[origin_id]
                    assert plan.origin_artifacts[0].filename=="origin.txt"
                    snapshot=await w.load_workspace(db,owner,plan.workspace_snapshot)
                    assert snapshot["/workspace/report.md"]["content"] in ("Original evidence: 42",["Original evidence: 42"])
                state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver))
                early_start=await w.execute_phase(goal,state)
                assert early_start["reason"]=="timed_phase_wait"
                assert not model_builds
                async with db_factory() as db:
                    # Simulate the original Hatchet due time, not an early wake.
                    await db.execute("UPDATE dz_native_workflows SET scheduled_wake_at=now()-interval '1 second' WHERE goal_id=$1",goal)
                first=await w.execute_phase(goal,state)
                assert first["state"]=="active",first
                status=await w.workflow_status(owner,goal)
                report=status["phase_receipts"][0]["report"]
                assert report["artifacts"] and not report["objective_verified"]
                assert {"read_file","inspect_attachment"}<=set(report["tool_names"])
                assert report["workspace_snapshot"]["paths"]==["/workspace/report.md"]
                async with db_factory() as db:
                    _,raw=await artifacts.get(db,owner=owner,file_id=__import__("uuid").UUID(report["artifacts"][0]["id"]))
                    assert raw==b"independent bytes"
                early=await w.execute_phase(goal,state)
                assert early["state"]=="active" and early["reason"]=="timed_phase_wait"
                assert len(model_builds)==1
                waiting=await w.workflow_status(owner,goal)
                assert waiting["completed_phases"]==1 and waiting["next_timed_phase_at"]
                assert str(goal) not in await w.claim_capacity_waiters(db_factory)
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflow_phases SET created_at=now()-interval '2 minutes' WHERE goal_id=$1 AND sequence=0",goal)
                    await db.execute("UPDATE dz_native_workflows SET capacity_retry_at=now()-interval '1 second' WHERE goal_id=$1",goal)
                assert str(goal) in await w.claim_capacity_waiters(db_factory)
                async with db_factory() as db:
                    await db.execute("UPDATE dz_native_workflows SET state='inflight' WHERE goal_id=$1",goal)
                # Simulate process loss after an exact final checkpoint but
                # BEFORE the phase-receipt transaction. No second execution.
                run_id=uuid5(goal,"phase:1")
                prompt=w.phase_prompt(plan,plan.phases[1],[{"phase_id":"prepare",
                    "answer":report["answer"][:2000],"artifacts":report["artifacts"]}])
                graph=build_frontier_agent(Model(responses=[AIMessage(content="Reviewed the persisted report.")]),saver)
                await graph.ainvoke({"messages":[{"role":"user","content":prompt,"id":str(run_id)}]},
                    config={"configurable":{"thread_id":personal_thread(owner,str(run_id))},"recursion_limit":128})
            # New PostgreSQL saver and graph; recovery cannot rely on memory.
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver2:
                state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver2))
                result=await w.execute_phase(goal,state)
                assert result["state"]=="completed",result
                assert await w.execute_phase(goal,state)=={"goal_id":str(goal),"state":"completed"}
                status=await w.workflow_status(owner,goal)
                assert status["completed_phases"]==2
                assert status["acceptance_verified"] is True
                assert status["objective_verified"] is False
                assert status["phase_receipts"][1]["report"]["recovered_checkpoint"] is True
                assert status["phase_receipts"][1]["report"]["answer"]=="Reviewed the persisted report."
                with pytest.raises(HTTPException) as denied:
                    await w.workflow_status(owner+"-other",goal)
                assert denied.value.status_code==404
                assert len(model_builds)==2
        finally:
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_native_workflow_phases WHERE goal_id=$1",goal)
                await db.execute("DELETE FROM dz_native_workflows WHERE goal_id=$1",goal)
                await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
    asyncio.run(run())


def test_media_graph_selected_image_and_generation_real_postgres(monkeypatch):
    import httpx
    from uuid import UUID
    from agent_platform.media_tools import MediaRun
    from agent_platform.harness import build_frontier_agent
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage,ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner="media-test-"+uuid4().hex
    rid=uuid4()
    raw=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jVZkAAAAASUVORK5CYII=")
    for key,value in {
        "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED":"1",
        "DRAGONZPYDER_ARTIFACT_KEY_B64":base64.b64encode(os.urandom(32)).decode(),
        "DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND":"postgres",
        "DRAGONZPYDER_AGENT_MEDIA_ENABLED":"1",
        "DRAGONZPYDER_AGENT_USE_GATEWAY":"1",
        "DRAGONZPYDER_AGENT_GATEWAY_BASE_URL":"https://gateway.example.org/internal/agent/v1",
        "DRAGONZPYDER_AGENT_GATEWAY_TOKEN":"synthetic-service-token-"+"x"*40,
        "DRAGONZPYDER_AGENT_VISION_MODEL":"test/vision",
        "DRAGONZPYDER_AGENT_IMAGE_MODEL":"test/image",
        "DRAGONZPYDER_AGENT_QUICKJS_ENABLED":"0",
        "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED":"0",
    }.items():monkeypatch.setenv(key,value)
    for key in ("DRAGONZPYDER_AGENT_TRANSCRIPTION_MODEL","DRAGONZPYDER_AGENT_SPEECH_MODEL"):
        monkeypatch.delenv(key,raising=False)
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:yield db
        finally:await db.close()
    calls=[]
    def provider(req):
        assert req.headers["authorization"].startswith("Bearer synthetic-service-token-")
        body=json.loads(req.content)
        calls.append(body["model"])
        headers={"x-dragonzpyder-audit":"persisted","x-dragonzpyder-request-id":str(uuid4()),
                 "x-dragonzpyder-trace-id":uuid4().hex}
        if body["model"]=="test/vision":
            assert body["messages"][0]["content"][1]["image_url"]["url"]=="data:image/png;base64,"+base64.b64encode(raw).decode()
            return httpx.Response(200,json={"choices":[{"message":{"content":"A tiny image."}}]},headers=headers)
        assert body=={"model":"test/image","prompt":"Draw a small dot","n":1}
        return httpx.Response(200,json={"data":[{"b64_json":base64.b64encode(raw).decode()}]},headers=headers)
    async def authorize():return None
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):return self
    async def run():
        async with db_factory() as db:
            root=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
            await db.execute((root/"20261125_shared_artifacts.sql").read_text())
            await db.execute((root/"20261126_agent_media_attempts.sql").read_text())
            info=await artifacts.put(db,owner=owner,name="input.png",mime="image/png",data=raw)
        try:
            async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
                binding=MediaRun(owner=owner,run_id=rid,allowed_ids=[UUID(info["id"])],
                    db_factory=db_factory,authorize=authorize,http=http)
                with pytest.raises(PermissionError):await binding.selected(str(uuid4()))
                model=Model(responses=[
                    AIMessage(content="",tool_calls=[{"name":"inspect_image","args":{"file_id":info["id"],"question":"Describe"},"id":"vision"}]),
                    AIMessage(content="",tool_calls=[{"name":"generate_image","args":{"prompt":"Draw a small dot"},"id":"image"}]),
                    AIMessage(content="Image inspected and generated."),
                ])
                agent=build_frontier_agent(model,MemorySaver(),media_run=binding)
                state=await agent.ainvoke({"messages":[{"role":"user","content":"Inspect and generate a similar image"}]},
                    config={"configurable":{"thread_id":"media-"+rid.hex},"recursion_limit":128})
                responses=[m for m in state["messages"] if isinstance(m,ToolMessage)]
                assert len(responses)==2 and all(m.status=="success" for m in responses)
                assert "A tiny image." in str(responses[0].content)
                assert base64.b64encode(raw).decode() not in str(responses)
                assert "synthetic-service-token" not in str(state)
                async with db_factory() as db:
                    row=await db.fetchrow("SELECT id FROM dz_agent_artifacts WHERE owner_id=$1 AND run_id=$2",owner,rid)
                    _,stored=await artifacts.get(db,owner=owner,file_id=row["id"])
                    assert stored==raw
                    assert await db.fetchval("SELECT count(*) FROM dz_agent_media_attempts WHERE owner_id=$1 AND run_id=$2 AND state='returned'",owner,rid)==2
                with pytest.raises(PermissionError):
                    await binding.invoke("image",{"prompt":"Draw a small dot","n":1})
                assert calls==["test/vision","test/image"]
        finally:
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_agent_media_attempts WHERE owner_id=$1",owner)
                await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
    asyncio.run(run())

def test_capacity_waiter_claim_is_bounded_durable_and_exclusive():
    from contextlib import asynccontextmanager
    from pathlib import Path
    from uuid import uuid4
    from agent_platform.native_workflows import claim_capacity_waiters
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("PostgreSQL integration DSN required")
    schema="dz_wait_"+uuid4().hex
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:yield db
        finally:await db.close()
    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with db_factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_native_workflows.sql").read_text())
                ids=[uuid4() for _ in range(11)]
                for i,gid in enumerate(ids):
                    await db.execute("""INSERT INTO dz_native_workflows
                        (goal_id,owner_id,session_hash,request_id,conversation_id,plan,plan_sha256,ceiling_usd,state,
                        blocked_reason,capacity_wait_since,capacity_retry_at,cancel_requested)
                        VALUES($1,'owner-test','test-reference',$2,$3,'{}'::jsonb,$4,0.50,'active',
                        'sandbox_capacity_wait',now()-interval '1 minute',now()-interval '1 second',$5)""",
                        gid,uuid4(),uuid4(),"0"*64,i==10)
            first,second=await asyncio.gather(claim_capacity_waiters(db_factory),claim_capacity_waiters(db_factory))
            assert len(first)<=8 and len(second)<=8
            assert set(first).isdisjoint(second)
            assert set(first+second)=={str(x) for x in ids[:10]}
            assert await claim_capacity_waiters(db_factory)==[]
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())


def test_restart_maintenance_leases_interrupted_and_due_goals_only():
    """Exercise the real persisted restart-dispatch selection without paid work."""
    from agent_platform.native_workflows import claim_capacity_waiters
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("PostgreSQL integration DSN required")
    schema="dz_restart_workflow_"+uuid4().hex
    @asynccontextmanager
    async def factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:yield db
        finally:await db.close()
    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_native_workflows.sql").read_text())
                await db.execute("ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS scheduled_wake_at timestamptz")
                ids=[uuid4() for _ in range(7)]
                cases=[("inflight",0,30,False,-30),("active",1,30,False,-30),
                       ("active",0,30,False,-30),("active",0,30,False,30),
                       ("inflight",0,1,False,-1),("uncertain",0,30,False,-30),
                       ("active",0,30,True,-30)]
                for gid,(state,seq,age,cancel,offset) in zip(ids,cases):
                    await db.execute("""INSERT INTO dz_native_workflows
                        (goal_id,owner_id,session_hash,request_id,conversation_id,plan,plan_sha256,ceiling_usd,state,
                        next_sequence,updated_at,cancel_requested,scheduled_wake_at)
                        VALUES($1,'owner-test','test-reference',$2,$3,'{}'::jsonb,$4,0.50,$5,
                        $6,now()-make_interval(mins=>$7),$8,now()+make_interval(mins=>$9))""",
                        gid,uuid4(),uuid4(),"0"*64,state,seq,age,cancel,offset)
            first,second=await asyncio.gather(claim_capacity_waiters(factory),claim_capacity_waiters(factory))
            assert set(first).isdisjoint(second)
            assert set(first+second)=={str(x) for x in ids[:3]}
            assert await claim_capacity_waiters(factory)==[]
            async with factory() as db:
                assert await db.fetchval("SELECT state FROM dz_native_workflows WHERE goal_id=$1",ids[0])=="inflight"
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())

def test_triggered_wake_commits_before_enqueue_and_recovers_lost_ack(monkeypatch):
    """Exercise the real PostgreSQL admission/dispatch boundary, no paid calls."""
    from datetime import datetime,timezone,timedelta
    from unittest.mock import AsyncMock
    import hatchet_sdk
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    owner="triggered-test-"+uuid4().hex
    plans=[w.WorkflowPlan(objective="Return OK",conversation_id=uuid4(),request_id=uuid4(),
        phases=[w.WorkflowPhase(id="one",objective="Return OK",expected_answer="OK")])
        for _ in range(6)]
    # An explicit non-default relative start remains a real delay.
    plans[3]=plans[3].model_copy(update={"start_after_minutes":3})
    plans[5]=plans[5].model_copy(update={"start_after_seconds":10})
    goals=[w.objective_id(owner,p.request_id) for p in plans]
    budgets=[]
    queued=[]
    timed=[]

    @asynccontextmanager
    async def factory():
        db=await asyncpg.connect(dsn)
        try:
            yield db
        finally:
            await db.close()

    async def budget(goal_id,ceiling,http):
        budgets.append(goal_id)
        if goal_id==goals[4]:
            raise RuntimeError("synthetic budget rejection")

    async def enqueue(*,input):
        goal_id=input.goal_id
        queued.append(goal_id)
        assert goal_id in budgets
        # Separate connection models a worker reading immediately. The row
        # must already be committed active, with its recovery timestamp.
        async with factory() as db:
            row=await db.fetchrow("SELECT state,scheduled_wake_at FROM dz_native_workflows WHERE goal_id=$1",goal_id)
            assert row["state"]=="active"
            assert abs((datetime.now(timezone.utc)-row["scheduled_wake_at"]).total_seconds())<10
            if goal_id==goals[0]:
                # Simulate a fast worker claiming the first phase before the
                # enqueue acknowledgment reaches the admission caller.
                await db.execute("UPDATE dz_native_workflows SET state='inflight' WHERE goal_id=$1",goal_id)
        if goal_id==goals[1]:
            raise RuntimeError("synthetic lost Hatchet acknowledgment")
        return object()

    async def timer(*,input,run_at):
        timed.append((input.goal_id,run_at))

    monkeypatch.setattr(w,"_conversation_db",factory)
    monkeypatch.setattr(w,"verify_authority",AsyncMock())
    monkeypatch.setattr(w,"_require_conversation",AsyncMock())
    monkeypatch.setattr(w,"capture_artifact_inputs",AsyncMock(return_value=[]))
    monkeypatch.setattr(w,"require_gate",lambda:"0.50")
    monkeypatch.setattr(w,"create_budget",budget)
    monkeypatch.setattr(hatchet_sdk,"Hatchet",lambda:object())
    monkeypatch.setattr(w,"make_native_workflow_task",lambda _:SimpleNamespace(
        aio_run_no_wait=enqueue,aio_schedule=timer))

    async def run():
        async with factory() as db:
            await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_native_workflows.sql").read_text())
            await db.execute("ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS scheduled_wake_at timestamptz")
        try:
            async def submit(index,**kwargs):
                return await w.schedule(owner=owner,session_hash="test-reference",plan=plans[index],http=None,**kwargs)
            result=await submit(0,trigger_fired=True)
            assert result["state"]=="scheduled" and queued==[goals[0]] and timed==[]
            async with factory() as db:
                assert await db.fetchval("SELECT state FROM dz_native_workflows WHERE goal_id=$1",goals[0])=="inflight"
            assert (await submit(0,trigger_fired=True))["state"]=="inflight"
            assert queued==[goals[0]] and budgets.count(goals[0])==1

            lost=await submit(1,trigger_fired=True)
            assert lost["state"]=="uncertain" and queued==goals[:2]
            async with factory() as db:
                row=await db.fetchrow("SELECT state,scheduled_wake_at FROM dz_native_workflows WHERE goal_id=$1",goals[1])
                assert row["state"]=="active" and row["scheduled_wake_at"] is not None
                await db.execute("""UPDATE dz_native_workflows SET updated_at=now()-interval '21 minutes',
                    scheduled_wake_at=now()-interval '21 minutes' WHERE goal_id=$1""",goals[1])
            assert str(goals[1]) in await w.claim_capacity_waiters(factory)
            assert str(goals[1]) not in await w.claim_capacity_waiters(factory)

            # Ordinary one-shot default and an explicitly non-default delay
            # remain scheduled rather than immediate.
            before=datetime.now(timezone.utc)
            assert (await submit(2))["state"]=="scheduled"
            assert (await submit(3,trigger_fired=True))["state"]=="scheduled"
            assert [gid for gid,_ in timed]==goals[2:4]
            for (_,due),minutes in zip(timed,(1,3)):
                assert before+timedelta(minutes=minutes)<=due
                assert due<datetime.now(timezone.utc)+timedelta(minutes=minutes,seconds=1)
            with pytest.raises(w.WorkflowAdmissionRejected):
                await submit(4,trigger_fired=True)
            assert queued==goals[:2] and len(timed)==2
            async with factory() as db:
                assert await db.fetchval("SELECT state FROM dz_native_workflows WHERE goal_id=$1",goals[4])=="blocked"
            occurred=datetime.now(timezone.utc)
            assert (await submit(5,trigger_fired=True,event_lineage=(uuid4(),),trigger_occurred_at=occurred))["state"]=="scheduled"
            assert timed[-1]==(goals[5],occurred+timedelta(seconds=10))
            async with factory() as db:
                row=await db.fetchrow("SELECT state,scheduled_wake_at FROM dz_native_workflows WHERE goal_id=$1",goals[5])
                assert row["state"]=="active" and row["scheduled_wake_at"]==timed[-1][1]
        finally:
            async with factory() as db:
                await db.execute("DELETE FROM dz_native_workflows WHERE owner_id=$1",owner)
    asyncio.run(run())


def test_mcp_action_wait_persists_without_running_model_and_blocks_unconfirmed_receipt(monkeypatch):
    from datetime import datetime,timedelta,timezone
    from unittest.mock import AsyncMock
    from agent_platform import mcp_actions,hatchet_library_events,runtime
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    owner="mcp-wait-test-"+uuid4().hex
    aid,cid,rid=uuid4(),uuid4(),uuid4()
    goal=w.objective_id(owner,rid)
    plan=w.WorkflowPlan(objective="Continue after receipt",conversation_id=cid,request_id=rid,
        phases=[w.WorkflowPhase(id="followup",objective="Return OK",expected_answer="OK",wait_for_mcp_action_id=aid)])
    monkeypatch.delenv("DRAGONZPYDER_MCP_WORKFLOW_WAIT_ENABLED",raising=False)
    with pytest.raises(w.WorkflowPlanRejected,match="mcp_action_wait_unavailable"):
        w.validate_plan(plan)
    monkeypatch.setenv("DRAGONZPYDER_MCP_WORKFLOW_WAIT_ENABLED","1")
    frozen=w.validate_plan(plan)
    assert frozen["phases"][0]["wait_for_mcp_action_id"]==str(aid)
    due=datetime.now(timezone.utc)+timedelta(minutes=1)
    check=AsyncMock(side_effect=[{"state":"waiting","next_wake_at":due},{"state":"blocked"}])
    monkeypatch.setattr(mcp_actions,"workflow_wait",check)
    monkeypatch.setattr(w,"verify_authority",AsyncMock())
    monkeypatch.setattr(hatchet_library_events,"ready",lambda:False)
    def fail_model(*args,**kwargs):
        pytest.fail("An uncompleted action must never start inference")
    monkeypatch.setattr(runtime,"model_client",fail_model)
    @asynccontextmanager
    async def factory():
        db=await asyncpg.connect(dsn)
        try:yield db
        finally:await db.close()
    monkeypatch.setattr(w,"_conversation_db",factory)
    async def run():
        async with factory() as db:
            await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_native_workflows.sql").read_text())
            await db.execute("""INSERT INTO dz_native_workflows
                (goal_id,owner_id,session_hash,request_id,conversation_id,plan,plan_sha256,ceiling_usd,state)
                VALUES($1,$2,'test',$3,$4,$5::jsonb,$6,0.5,'active')""",
                goal,owner,rid,cid,json.dumps(frozen),w.plan_digest(frozen))
        try:
            app=SimpleNamespace(mcp_connections=object())
            waiting=await w.execute_phase(goal,app)
            assert waiting["reason"]=="mcp_action_wait" and waiting["next_wake_at"]==due.isoformat()
            async with factory() as db:
                row=await db.fetchrow("SELECT state,next_sequence,blocked_reason,capacity_retry_at FROM dz_native_workflows WHERE goal_id=$1",goal)
                assert row["state"]=="active" and row["next_sequence"]==0
                assert row["blocked_reason"]=="mcp_action_wait" and row["capacity_retry_at"]==due
                await db.execute("UPDATE dz_native_workflows SET capacity_retry_at=now()-interval '1 second' WHERE goal_id=$1",goal)
            assert str(goal) in await w.claim_capacity_waiters(factory)
            assert str(goal) not in await w.claim_capacity_waiters(factory)
            blocked=await w.execute_phase(goal,app)
            assert blocked["state"]=="blocked" and blocked["reason"]=="mcp_action_not_completed"
            assert check.await_count==2
            assert check.await_args.kwargs=={"owner":owner,"conversation_id":cid,"aid":aid}
            async with factory() as db:
                assert await db.fetchval("SELECT count(*) FROM dz_native_workflow_phases WHERE goal_id=$1",goal)==0
        finally:
            async with factory() as db:
                await db.execute("DELETE FROM dz_native_workflows WHERE goal_id=$1",goal)
    asyncio.run(run())


def test_workspace_saved_state_real_postgres_concurrency_and_workflow_readback():
    from agent_platform import workspace_state
    from agent_platform.workflow_chains import ToolChain,execute_chain
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    schema="workspace_test_"+uuid4().hex
    owner="owner-"+uuid4().hex
    cid,other,rid=uuid4(),uuid4(),uuid4()
    path,digest="0.1","a"*64
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:
            await db.execute('SET search_path TO "'+schema+'"')
            yield db
        finally:
            await db.close()
    async def authorize():
        pass
    async def run():
        root=await asyncpg.connect(dsn)
        try:
            await root.execute('CREATE SCHEMA "'+schema+'"')
            async with db_factory() as db:
                await db.execute("""CREATE TABLE dz_first_party_conversations(id uuid PRIMARY KEY,owner_id text NOT NULL);
                    CREATE TABLE dz_first_party_chat_requests(owner_id text,conversation_id uuid,request_id uuid,status text);""")
                await workspace_state.prepare_conversation_layouts(db)
                await workspace_state.prepare_workspace_values(db)
                await db.execute("INSERT INTO dz_first_party_conversations VALUES($1,$2),($3,$2)",cid,owner,other)
                await db.execute("INSERT INTO dz_first_party_chat_requests VALUES($1,$2,$3,'completed')",owner,cid,rid)
                initial=await workspace_state._write_workspace_values(db,owner,cid,rid,path,digest,
                    workspace_state.WorkspaceValuesPatch(expected_revision=0,values=["1","2"]))
                assert initial=={"revision":1,"values":["1","2"]}
                import hashlib,json
                raw=json.dumps({"version":7,"type":"workspace_sheet","title":"Stable object","items":[{"label":"A","value":1},{"label":"B","value":2}]},separators=(",",":"))
                object_digest=hashlib.sha256(raw.encode()).hexdigest()
                await workspace_state._write_workspace_values(db,owner,cid,rid,"0.2",object_digest,
                    workspace_state.WorkspaceValuesPatch(expected_revision=0,values=["1","2"],schema_json=raw))
                object_key=await workspace_state._workspace_value_key(db,owner,cid,rid,"0.2",object_digest)
                object_id=workspace_state._workspace_object_id(object_key)
                saved=await workspace_state._read_workspace_object(db,owner,cid,object_id)
                assert saved["schema_json"]==raw and saved["values"]==["1","2"]
                await workspace_state._write_workspace_values(db,owner,cid,rid,"0.2",object_digest,
                    workspace_state.WorkspaceValuesPatch(expected_revision=1,values=["3","4"]))
                assert (await workspace_state._read_workspace_object(db,owner,cid,object_id))["values"]==["3","4"]
                items=[{"request_id":rid,"path":path,"digest":digest,"expected_revision":1,"values":["8","9"]},
                       {"request_id":rid,"path":"0.2","digest":object_digest,"expected_revision":1,"values":["6","7"]}]
                # The second target is stale; the first write must roll back.
                with pytest.raises(HTTPException) as exc:
                    await workspace_state._write_workspace_batch(db,owner,cid,workspace_state.WorkspaceBatchPatch(datasets=items))
                assert exc.value.status_code==409
                first_key=await workspace_state._workspace_value_key(db,owner,cid,rid,path,digest)
                assert await workspace_state._read_workspace_values(db,first_key)==initial
                # A successful batch updates both, including a no-op first value.
                items[0]["values"]=["1","2"];items[1]["expected_revision"]=2
                receipt=await workspace_state._write_workspace_batch(db,owner,cid,workspace_state.WorkspaceBatchPatch(datasets=items))
                assert [x["values"] for x in receipt["datasets"]]==[["1","2"],["6","7"]]
                assert (await workspace_state._read_workspace_object(db,owner,cid,object_id))["revision"]==3
                with pytest.raises(HTTPException):
                    await workspace_state._read_workspace_object(db,owner,other,object_id)
                with pytest.raises(HTTPException):
                    await workspace_state._read_workspace_object(db,"other-owner",cid,object_id)
                layout={"panels":[{"id":"chat","size":2},{"id":"work","size":3}]}
                await workspace_state._write_conversation_desk(db,owner,cid,workspace_state.ConversationLayoutPatch(expected_revision=0,layout=layout))
            async def concurrent(values):
                async with db_factory() as db:
                    return await workspace_state._write_workspace_values(db,owner,cid,rid,path,digest,
                        workspace_state.WorkspaceValuesPatch(expected_revision=1,values=values))
            outcomes=await asyncio.gather(concurrent(["3","4"]),concurrent(["5","6"]),return_exceptions=True)
            assert sum(isinstance(x,dict) for x in outcomes)==1
            assert sum(isinstance(x,HTTPException) and x.status_code==409 for x in outcomes)==1
            async with db_factory() as db:
                key=await workspace_state._workspace_value_key(db,owner,cid,rid,path,digest)
                assert (await workspace_state._read_workspace_values(db,key))["revision"]==2
                assert (await workspace_state._read_conversation_desk(db,owner,cid))["layout"]==layout
                assert (await workspace_state._read_conversation_desk(db,owner,other))["layout"] is None
                mixed={"panels":[{"id":"chat","size":2},{"id":"c_first","size":2},{"id":"c_second","size":2}],
                    "bindings":[{"id":"c_first","request_id":str(rid),"widget_index":0,"component_id":"c_widget"},
                                {"id":"c_second","request_id":str(uuid4()),"widget_index":0,"component_id":"c_widget"}]}
                with pytest.raises(HTTPException) as exc:
                    await workspace_state._write_conversation_desk(db,owner,cid,workspace_state.ConversationLayoutPatch(expected_revision=1,layout=mixed))
                assert exc.value.status_code==404
                assert (await workspace_state._read_conversation_desk(db,owner,cid))["layout"]==layout
                for user,conv in (("other-owner",cid),(owner,other)):
                    with pytest.raises(HTTPException) as exc:
                        await workspace_state._workspace_value_key(db,user,conv,rid,path,digest)
                    assert exc.value.status_code==404
            target={"request_id":str(rid),"path":path,"digest":digest}
            chain=ToolChain.model_validate({"steps":[{"id":"read","tool":"workspace_values_get","arguments":target},
                {"id":"data","tool":"workflow_value","arguments":{"value":[12,34]}},
                {"id":"write","tool":"workspace_values_update","arguments":target,
                 "bindings":{"expected_revision":{"source":"read","path":["result","revision"]},
                             "values":{"source":"data","path":["result","value"]}}}],
                "result":{"source":"write","path":["result","values"]}})
            bound=workspace_state.workspace_value_tools(owner=owner,conversation_id=cid,db_factory=db_factory,authorize=authorize,durable=True)
            result=await execute_chain(chain,tools=bound,dependencies={},origin={},authorize=authorize,allow_computer=False)
            assert result["output"]==["12","34"]
            layout_chain=ToolChain.model_validate({"steps":[{"id":"read","tool":"workspace_layout_get","arguments":{}},
                {"id":"write","tool":"workspace_layout_update","arguments":{"layout":{"panels":[{"id":"chat","size":1},{"id":"files","size":3}]}},
                 "bindings":{"expected_revision":{"source":"read","path":["result","revision"]}}}],
                "result":{"source":"write","path":["result","revision"]}})
            layout_tools=workspace_state.workspace_layout_tools(owner=owner,conversation_id=cid,db_factory=db_factory,authorize=authorize,durable=True)
            layout_result=await execute_chain(layout_chain,tools=layout_tools,dependencies={},origin={},authorize=authorize,allow_computer=False)
            assert layout_result["output"]==2
            async with db_factory() as db:
                key=await workspace_state._workspace_value_key(db,owner,cid,rid,path,digest)
                assert await workspace_state._read_workspace_values(db,key)=={"revision":3,"values":["12","34"]}
                with pytest.raises(HTTPException) as exc:
                    await workspace_state._write_workspace_values(db,owner,cid,rid,path,digest,
                        workspace_state.WorkspaceValuesPatch(expected_revision=3,values=["0","1"],value_kind="toggle"))
                assert exc.value.status_code==409
                # The budget workbench is four exact conversation-bound scalar
                # datasets, saved in the existing all-or-nothing CAS transaction.
                labels=["Salary","Rent","Groceries"]+[""]*13
                kinds=["income","expense","expense"]+["hidden"]*13
                planned=["1500","700","250"]+["0"]*13
                scenario=["1500","700","300"]+["0"]*13
                budget=[]
                for i,(name,kind,values) in enumerate((("labels","text",labels),("types","text",kinds),
                                                        ("plan","numeric",planned),("scenario","numeric",scenario))):
                    schema_json=json.dumps({"version":7,"type":"workspace_sheet","title":"Monthly budget "+name,
                        **({"value_kind":"text"} if kind=="text" else {}),
                        "items":[{"label":"Budget row "+str(j+1).zfill(2),"value":v if kind=="text" else int(v)}
                                 for j,v in enumerate(values)]},separators=(",",":"))
                    budget.append({"request_id":rid,"path":"1."+str(i),
                        "digest":hashlib.sha256(schema_json.encode()).hexdigest(),"expected_revision":0,
                        "values":values,"value_kind":kind,"schema_json":schema_json})
                saved_budget=await workspace_state._write_workspace_batch(db,owner,cid,workspace_state.WorkspaceBatchPatch(datasets=budget))
                assert len(saved_budget["datasets"])==4
                assert all(item["revision"]==1 for item in saved_budget["datasets"])
                for item in budget:item["expected_revision"]=1
                budget[2]["values"]=["1500","700","300"]+["0"]*13
                # A stale unchanged scenario is a fence on the entire composite save.
                budget[3]["expected_revision"]=0
                with pytest.raises(HTTPException) as conflict:
                    await workspace_state._write_workspace_batch(db,owner,cid,workspace_state.WorkspaceBatchPatch(datasets=budget))
                assert conflict.value.status_code==409
                budget_key=await workspace_state._workspace_value_key(db,owner,cid,rid,"1.2",budget[2]["digest"])
                assert await workspace_state._read_workspace_values(db,budget_key)=={"revision":1,"values":planned}
                budget[3]["expected_revision"]=1
                saved_budget=await workspace_state._write_workspace_batch(db,owner,cid,workspace_state.WorkspaceBatchPatch(datasets=budget))
                assert [item["revision"] for item in saved_budget["datasets"]]==[1,1,2,1]
                assert await workspace_state._read_workspace_values(db,budget_key)=={"revision":2,"values":budget[2]["values"]}
                for outsider,conversation in (("other-owner",cid),(owner,other)):
                    with pytest.raises(HTTPException) as denied:
                        await workspace_state._workspace_value_key(db,outsider,conversation,rid,"1.2",budget[2]["digest"])
                    assert denied.value.status_code==404
        finally:
            await root.execute('DROP SCHEMA IF EXISTS "'+schema+'" CASCADE')
            await root.close()
    asyncio.run(run())



def test_recurring_event_delivery_cap_deduplication_and_owner_scope(monkeypatch):
    from agent_platform import hatchet_library_events as events
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner="event-test-"+uuid4().hex
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try: yield db
        finally: await db.close()
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_EVENTS_ENABLED","1")
    monkeypatch.setattr(w,"enabled",lambda:True)
    monkeypatch.setattr(events,"_ready",False)
    monkeypatch.setattr(w,"_conversation_db",db_factory)
    monkeypatch.setattr(w,"require_gate",lambda:"0.10")
    from unittest.mock import AsyncMock
    authority=AsyncMock()
    monkeypatch.setattr(w,"verify_authority",authority)
    monkeypatch.setattr(w,"_require_conversation",AsyncMock())
    schedule=AsyncMock(return_value={"state":"scheduled"})
    monkeypatch.setattr(w,"schedule",schedule)

    async def run():
        await events.prepare()
        assert events.ready()
        plan=w.WorkflowPlan(objective="Acknowledge PDFs",request_id=uuid4(),conversation_id=uuid4(),
            phases=[w.WorkflowPhase(id="ack",objective="Acknowledge upload",expected_answer="Received")])
        sid=w.objective_id(owner,plan.request_id)
        try:
            args=dict(owner=owner,session_hash="session",plan=plan,event_type="library.file.uploaded",filters=[])
            draft=await events.create_draft(**args,max_runs=2)
            assert draft["state"]=="draft" and draft["max_runs"]==2
            with pytest.raises(HTTPException) as conflict:
                await events.create_draft(**args,max_runs=3)
            assert conflict.value.status_code==409
            await events.confirm(owner=owner,session_hash="session",subscription_id=sid)
            data={"content_type":"application/pdf","size":120,"pdf_header":True}
            async with db_factory() as db:
                async with db.transaction():
                    assert await events.publish(db,owner=owner+"-other",event_type="library.file.uploaded",subject=uuid4(),data=data) is None
                    ids=[await events.publish(db,owner=owner,event_type="library.file.uploaded",subject=uuid4(),data=data) for _ in range(3)]
            assert all(ids)
            # Duplicate wakes racing with a distinct occurrence must consume exactly two slots.
            await asyncio.gather(*(events.dispatch(eid,None) for eid in [ids[0],ids[0],ids[1],ids[2]]))
            receipt=await events.status(owner,sid)
            assert receipt["claimed_runs"]==2 and receipt["state"]=="scheduled"
            assert len(receipt["deliveries"])==2
            assert schedule.await_count==2
            assert len({c.kwargs["plan"].request_id for c in schedule.await_args_list})==2
            assert all(c.kwargs["owner"]==owner for c in schedule.await_args_list)
            assert (await events.dispatch(ids[2],None))["scheduled"]==0
            with pytest.raises(HTTPException) as denied:
                await events.status(owner+"-other",sid)
            assert denied.value.status_code==404
            # All six unbounded subscriptions see a fresh external occurrence.
            schedule.reset_mock()
            for _ in range(6):
                new_plan=plan.model_copy(update={"request_id":uuid4()})
                draft=await events.create_draft(**{**args,"plan":new_plan},max_runs=None,days=None)
                confirmed=await events.confirm(owner=owner,session_hash="session",subscription_id=UUID(draft["subscription_id"]))
                assert confirmed["expires_at"] is None and confirmed["max_runs"] is None
            async with db_factory() as db:
                async with db.transaction():
                    eid=await events.publish(db,owner=owner,event_type="library.file.uploaded",subject=uuid4(),data=data)
            assert (await events.dispatch(eid,None))["scheduled"]==6
            assert (await events.dispatch(eid,None))["scheduled"]==0
            assert schedule.await_count==6
        finally:
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_event_subscriptions WHERE owner_id=$1",owner)
                await db.execute("DELETE FROM dz_event_outbox WHERE owner_id=$1",owner)
    asyncio.run(run())



def test_cron_observation_keys_are_scoped_and_recovery_idempotent(monkeypatch):
    from agent_platform import hatchet_cron as cron
    dsn=os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner="cron-test-"+uuid4().hex
    cid,first,second=uuid4(),uuid4(),uuid4()
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try: yield db
        finally: await db.close()
    monkeypatch.setattr(cron,"enabled",lambda:True)
    monkeypatch.setattr(cron,"_ready",False)
    monkeypatch.setattr(w,"_conversation_db",db_factory)
    from identity import http_bridge
    revoked=False
    @asynccontextmanager
    async def identity_db():
        async with db_factory() as db:
            await db.execute("CREATE TEMP TABLE identity_browser_sessions(session_hash text,subject text,revoked_at timestamptz,expires_at timestamptz)")
            await db.execute("CREATE TEMP TABLE identity_accounts(subject text,status text,source_active boolean)")
            await db.execute("INSERT INTO identity_browser_sessions VALUES('synthetic',$1,CASE WHEN $2 THEN now() ELSE NULL END,now()-interval '1 day')",owner,revoked)
            await db.execute("INSERT INTO identity_accounts VALUES($1,'active',true)",owner)
            yield db
    monkeypatch.setattr(http_bridge,"_identity_db",identity_db)

    async def run():
        nonlocal revoked
        await cron.prepare()
        assert cron.ready()
        async with db_factory() as db:
            try:
                await db.execute("""INSERT INTO dz_native_crons
                    (id,owner_id,session_hash,request_id,plan,expression,state,expires_at,max_runs)
                    VALUES($1,$2,'synthetic',$3,'{}','0 * * * *','active',now()+interval '1 hour',2)""",cid,owner,uuid4())
                for goal in (first,second):
                    await db.execute("""INSERT INTO dz_native_cron_runs(cron_id,run_id,state,goal_id)
                        VALUES($1,$2,'scheduled',$3)""",cid,uuid4(),goal)
                # The parent grant must be an exact claimed no-expiry occurrence.
                with pytest.raises(PermissionError):
                    await w.verify_authority(owner,"synthetic")
                with pytest.raises(PermissionError):
                    await w.verify_trigger_grant(owner,first,"synthetic","cron")
                await db.execute("UPDATE dz_native_crons SET expires_at=NULL WHERE id=$1",cid)
                await w.verify_trigger_grant(owner,first,"synthetic","cron")
                with pytest.raises(PermissionError):
                    await w.verify_trigger_grant(owner+"-other",first,"synthetic","cron")
                revoked=True
                with pytest.raises(PermissionError):
                    await w.verify_trigger_grant(owner,first,"synthetic","cron")
                revoked=False
                await db.execute("UPDATE dz_native_crons SET state='cancelled' WHERE id=$1",cid)
                with pytest.raises(PermissionError):
                    await w.verify_trigger_grant(owner,first,"synthetic","cron")
                await db.execute("UPDATE dz_native_crons SET state='active' WHERE id=$1",cid)
                assert await cron.claim_observation(db,owner=owner,goal_id=first,key="message-1")
                assert await cron.claim_observation(db,owner=owner,goal_id=first,key="message-1")
                assert not await cron.claim_observation(db,owner=owner,goal_id=second,key="message-1")
                assert await cron.claim_observation(db,owner=owner,goal_id=second,key="message-2")
                rows=await db.fetch("SELECT key_digest,goal_id FROM dz_native_cron_observations WHERE cron_id=$1",cid)
                assert len(rows)==2 and {r["goal_id"] for r in rows}=={first,second}
                assert all(len(r["key_digest"])==64 for r in rows)
                with pytest.raises(PermissionError):
                    await cron.claim_observation(db,owner=owner+"-other",goal_id=first,key="message-3")
            finally:
                await db.execute("DELETE FROM dz_native_cron_runs WHERE cron_id=$1",cid)
                await db.execute("DELETE FROM dz_native_crons WHERE id=$1",cid)
    asyncio.run(run())


def test_native_http_observation_existing_outbox_postgres(monkeypatch):
    """Actual indexed conditional insert, post-confirm visibility and owner isolation."""
    from unittest.mock import AsyncMock
    from fastapi import FastAPI
    from agent_platform import native_api_events as http_events, hatchet_library_events as events
    dsn = os.environ["DRAGONZPYDER_BUDGET_TEST_DSN"]
    owner = "http-event-test-" + uuid4().hex
    app = FastAPI()

    @app.post("/v2/personal/future-project")
    async def create():
        return {}

    kind = "api.post:/v2/personal/future-project"
    @asynccontextmanager
    async def db_factory():
        db = await asyncpg.connect(dsn)
        try:
            yield db
        finally:
            await db.close()

    monkeypatch.setenv("DRAGONZPYDER_NATIVE_EVENTS_ENABLED", "1")
    monkeypatch.setattr(w, "enabled", lambda: True)
    monkeypatch.setattr(w, "_conversation_db", db_factory)
    monkeypatch.setattr(w, "require_gate", lambda: "0.10")
    monkeypatch.setattr(w, "verify_authority", AsyncMock())
    monkeypatch.setattr(w, "_require_conversation", AsyncMock())
    monkeypatch.setattr(events, "_ready", False)
    wake = AsyncMock()
    monkeypatch.setattr(events, "flush_outbox", wake)
    scheduled = AsyncMock(return_value={"state": "scheduled"})
    monkeypatch.setattr(w, "schedule", scheduled)

    async def run():
        await events.prepare()
        await http_events.start(app.routes, dsn)
        assert http_events._pool is not None
        try:
            # No subscription and an inert draft must create neither row nor wake.
            await http_events.emit(owner, kind, 200)
            plan = w.WorkflowPlan(objective="Acknowledge project request",
                request_id=uuid4(), conversation_id=uuid4(), phases=[
                    w.WorkflowPhase(id="ack", objective="Acknowledge", expected_answer="Received")])
            draft = await events.create_draft(owner=owner, session_hash="synthetic-session",
                plan=plan, event_type=kind, filters=[], max_runs=None, days=None)
            await http_events.emit(owner, kind, 200)
            assert wake.await_count == 0
            sid = UUID(draft["subscription_id"])
            await events.confirm(owner=owner, session_hash="synthetic-session", subscription_id=sid)
            # The same already-open pool must see confirmation immediately.
            # Exercise bounded parallel batches, including a nonmatching owner.
            for _ in range(10):
                await asyncio.gather(*(
                    http_events.emit(owner if i % 2 == 0 else owner+"-other", kind, 201)
                    for i in range(20)
                ))
            assert wake.await_count == 100
            async with db_factory() as db:
                rows = await db.fetch("SELECT * FROM dz_event_outbox WHERE owner_id LIKE $1", owner+"%")
            assert len(rows) == 100
            assert all(row["owner_id"] == owner and row["event_type"] == kind
                       and w.as_json(row["data"]) == {"status_code": 201} for row in rows)
            event_id = rows[0]["event_id"]
            await events.dispatch(event_id, None)
            await events.dispatch(event_id, None)
            assert scheduled.await_count == 1
            await events.cancel_owned(owner, sid)
            await http_events.emit(owner, kind, 201)
            assert wake.await_count == 100
            context={"request":{"name":"Physics"},"response":{"id":str(uuid4()),"name":"Physics"}}
            # No context capture or persistence without a confirmed context grant.
            contextual=plan.model_copy(update={"request_id":uuid4(),"include_event_context":True,"start_after_seconds":10})
            draft=await events.create_draft(owner=owner,session_hash="synthetic-session",
                plan=contextual,event_type=kind,filters=[],max_runs=1,days=None)
            assert not await http_events.context_requested(owner,kind)
            await events.confirm(owner=owner,session_hash="synthetic-session",subscription_id=UUID(draft["subscription_id"]))
            assert await http_events.context_requested(owner,kind)
            assert not await http_events.context_requested(owner+"-other",kind)
            await http_events.emit(owner,kind,201,context)
            async with db_factory() as db:
                event=await db.fetchrow("SELECT * FROM dz_event_outbox WHERE owner_id=$1 AND data ? 'context'",owner)
                assert w.as_json(event["data"])["context"]==context
            await events.dispatch(event["event_id"],None)
            actual=scheduled.await_args.kwargs
            assert actual["plan"].event_context=={"event_type":kind,"data":{"status_code":201,"context":context}}
            assert actual["plan"].start_after_seconds==10
            assert actual["trigger_occurred_at"]==event["created_at"]
            async with db_factory() as db:
                assert not await db.fetchval("SELECT data ? 'context' FROM dz_event_outbox WHERE event_id=$1",event["event_id"])

        finally:
            await http_events.close()
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_event_subscriptions WHERE owner_id=$1", owner)
                await db.execute("DELETE FROM dz_event_outbox WHERE owner_id LIKE $1", owner+"%")
    asyncio.run(run())
