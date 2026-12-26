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
        async with db_factory() as db:
            await db.execute((root/"20261125_shared_artifacts.sql").read_text())
            await db.execute((root/"20261126_native_workflows.sql").read_text())
            # Additive migration is idempotent, and existing serial plan is not changed.
            await db.execute((root/"20261225_native_dag.sql").read_text())
            await db.execute((root/"20261225_native_dag.sql").read_text())
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as http:
                async def submit(phases):
                    payload={"objective":"Test parallel nodes","phases":phases,"execution_mode":"dag_v1",
                        "conversation_id":str(uuid4()),"request_id":str(uuid4()),"start_after_seconds":1}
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
                assert {n["phase_id"] for n in done["node_states"] if n["state"]=="skipped"}=={"skip","skip_child"}
                assert done["phase_receipts"][-1]["report"]["chain_output"] is True
                assert all(n["attempts"]==1 for n in done["node_states"] if n["state"]=="completed")
                assert (await wake(goal))["state"]=="completed"
                current_owner="other-user"
                assert (await http.get("/v2/personal/workflows/"+goal)).status_code==404
                assert (await http.post("/v2/personal/workflows/"+goal+"/cancel")).json()["state"]=="not_cancellable"
                current_owner=owner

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
            async with db_factory() as db:
                for table in ("dz_native_workflow_node_attempts","dz_native_workflow_nodes","dz_native_workflow_phases"):
                    await db.execute(f"DELETE FROM {table} WHERE goal_id IN (SELECT goal_id FROM dz_native_workflows WHERE owner_id=ANY($1::text[]))",list(owners))
                await db.execute("DELETE FROM dz_native_workflows WHERE owner_id=ANY($1::text[])",list(owners))
    asyncio.run(run())
