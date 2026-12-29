"""Real database concurrency/replay check; no inference or external tool calls."""
import asyncio
import os
from pathlib import Path
from uuid import uuid4
import asyncpg
import pytest
from fastapi import HTTPException
from agent_platform import first_party_chat as native
from agent_platform import workspace_http, workspace_state

DSN=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
pytestmark=pytest.mark.skipif(not DSN,reason="Requires disposable CI PostgreSQL")

def test_real_ledger_reservation_and_uncertain_recovery(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","1")
    async def scenario():
        db=await asyncpg.connect(DSN)
        migration=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_first_party_request_ledger.sql"
        owner="ci-"+str(uuid4())
        rid=uuid4()
        try:
            await db.execute(migration.read_text())
            entered=asyncio.Event()
            release=asyncio.Event()
            executions=[]
            async def fake(payload,request,user,conversation):
                executions.append(user)
                entered.set()
                await release.wait()
                return {"conversation_id":str(conversation),"message":"done"}
            monkeypatch.setattr(native,"_execute_chat",fake)
            payload=native.ChatInput(message="test",request_id=rid)
            first=asyncio.create_task(native._chat_owned(payload,object(),owner))
            await asyncio.wait_for(entered.wait(),5)
            try:
                admission=await db.fetchrow("SELECT response,objective_admission FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,rid)
                import json
                assert admission["response"] is None
                snapshot=json.loads(admission["objective_admission"])
                assert snapshot["root_request_id"]==str(rid) and snapshot["message"]=="test"
                with pytest.raises(HTTPException) as concurrent:
                    await native._chat_owned(payload,object(),owner)
                assert concurrent.value.status_code==409
            finally:
                release.set()
            result=await first
            assert await native._chat_owned(payload,object(),owner)==result
            assert executions==[owner]
            with pytest.raises(HTTPException) as conflict:
                await native._chat_owned(native.ChatInput(message="changed",request_id=rid),object(),owner)
            assert conflict.value.status_code==409
            assert not await db.fetchval("SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2)",owner+"-other",rid)
            unknown=native.ChatInput(message="unknown",request_id=uuid4())
            async def fail(*args):raise RuntimeError("simulated outcome loss")
            monkeypatch.setattr(native,"_execute_chat",fail)
            with pytest.raises(RuntimeError):await native._chat_owned(unknown,object(),owner)
            assert await db.fetchval("SELECT status FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,unknown.request_id)=="uncertain"
            lost=await db.fetchrow("SELECT response,objective_admission FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,unknown.request_id)
            assert lost["response"] is None and json.loads(lost["objective_admission"])["message"]=="unknown"
            with pytest.raises(HTTPException) as replay:await native._chat_owned(unknown,object(),owner)
            assert replay.value.status_code==409
        finally:
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("termination_reason", ["interrupted_execution_recovered", "execution_deadline",
    "inference_provider_unavailable", "inference_output_limit_reached", "inference_invalid_tool_arguments",
    "inference_tool_batch_rejected","artifact_requirements_unmet","research_evidence_missing","execution_requirements_unmet"])
def test_authenticated_recovery_worker_reserves_exactly_one_successor(monkeypatch, termination_reason):
    import json
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from langchain_core.messages import HumanMessage,AIMessage
    from agent_platform import native_workflows
    from agent_platform.foreground_recovery import resume_one,child_id
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","1")
    async def scenario():
        db=await asyncpg.connect(DSN)
        owner="recovery-ci-"+str(uuid4()); root=uuid4(); cid=uuid4(); child=child_id(root)
        migration=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_first_party_request_ledger.sql"
        await db.execute(migration.read_text())
        admission={"root_request_id":str(root),"parent_request_id":None,"message":"Create a report",
            "payload":native.ChatInput(message="Create a report",request_id=root).model_dump(mode="json"),
            "recovery_session_hash":"a"*64}
        response={"status":"incomplete","termination_reason":termination_reason,
            "recovery_blocked":False,"continuation_available":True,"message":"Interrupted",
            "incomplete_resume":{"root_request_id":str(root),"message":admission["message"]}}
        messages=[HumanMessage(content=admission["message"],id=native.checkpoint_turn_id(root),
            response_metadata={"dz_recovery_objective":{k:admission[k] for k in ("root_request_id","parent_request_id","message")}}),
            AIMessage(content="Partial")]
        from langgraph.checkpoint.base import empty_checkpoint
        from agent_platform.execution_contract import personal_thread
        checkpoint=SimpleNamespace(checkpoint={**empty_checkpoint(),"channel_values":{"messages":messages}},
            pending_writes=[],config={"configurable":{"thread_id":personal_thread(owner,str(cid))}})
        req=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(
            _checkpointer=SimpleNamespace(aget_tuple=AsyncMock(return_value=checkpoint))))))
        verify=AsyncMock(); monkeypatch.setattr(native_workflows,"verify_authority",verify)
        monkeypatch.setattr(native,"_require_conversation",AsyncMock())
        calls=[]
        async def execute(payload,request,user,conversation,emit=None,*,recovery_authority=None):
            await recovery_authority()
            calls.append((payload.request_id,payload.resume_incomplete_request_id,user,conversation))
            return {"message":"Recovered report draft","status":"incomplete","termination_reason":"recovery_scope_limited"}
        monkeypatch.setattr(native,"_execute_chat",execute)
        try:
            await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,fingerprint,conversation_id,status,response,objective_admission)
                VALUES($1,$2,$3,$4,'completed',$5::jsonb,$6::jsonb)""",owner,root,"a"*64,cid,json.dumps(response),json.dumps(admission))
            results=await asyncio.gather(resume_one(req),resume_one(req))
            assert sum(r["state"]=="resumed" for r in results)==1
            assert calls==[(child,root,owner,cid)]
            assert (await resume_one(req))["state"]=="idle"
            record=await db.fetchrow("SELECT recovery_child_id,recovery_attempts,recovery_operations,response FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,root)
            assert record["recovery_child_id"]==child and record["recovery_attempts"]==1
            assert json.loads(record["recovery_operations"])["state"]=="safe"
            parent_response=json.loads(record["response"])
            assert parent_response["recovery_successor_request_id"]==str(child) and not parent_response["continuation_available"]
            stored=await db.fetchrow("SELECT status,objective_admission FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,child)
            assert stored["status"]=="completed"
            recovered_admission=json.loads(stored["objective_admission"])
            assert recovered_admission["root_request_id"]==str(root) and recovered_admission["recovery_session_hash"]=="a"*64
            verify.assert_awaited_with(owner,"a"*64)
        finally:
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(scenario())


def test_postgres_recovery_workflow_claim_is_idempotent(monkeypatch):
    import json
    from agent_platform.foreground_recovery import claim_workflow_activation
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    async def scenario():
        db=await asyncpg.connect(DSN)
        owner="workflow-recovery-"+str(uuid4()); root=uuid4(); cid=uuid4()
        migration=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_first_party_request_ledger.sql"
        await db.execute(migration.read_text())
        try:
            await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,fingerprint,
                conversation_id,status) VALUES($1,$2,$3,$4,'accepted')""",owner,root,"a"*64,cid)
            kwargs={"owner":owner,"cid":cid,"root":root,"kind":"finite","target":root,"mode":"create"}
            await claim_workflow_activation(db,**kwargs)
            await claim_workflow_activation(db,**kwargs)
            with pytest.raises(PermissionError):
                await claim_workflow_activation(db,**{**kwargs,"kind":"cron"})
            with pytest.raises(PermissionError):
                await claim_workflow_activation(db,**{**kwargs,"target":uuid4()})
            row=await db.fetchrow("SELECT workflow_recovery_claim FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,root)
            assert json.loads(row["workflow_recovery_claim"])=={"kind":"finite","target":str(root),"mode":"create"}
        finally:
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(scenario())


def test_late_original_failure_evidence_after_checkpoint_recovery(monkeypatch, caplog):
    """Simulate a status poll winning before the separate best-effort failure write."""
    import json
    from agent_platform.run_telemetry import RunTelemetry
    from admin_evidence import FAILED_CHAT, FAILED_CALLBACK_RECEIPTS, DIAGNOSTIC_COVERAGE
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setattr(native,"_failure_evidence_ready",True)
    async def scenario():
        db=await asyncpg.connect(DSN)
        owner="late-failure-"+uuid4().hex
        cid,rid,success=uuid4(),uuid4(),uuid4()
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        # DIAGNOSTIC_COVERAGE unions foreground and native workflow receipts,
        # so provision both real ledger schemas in this disposable database.
        await db.execute((migrations/"20261125_first_party_request_ledger.sql").read_text())
        await db.execute((migrations/"20261126_native_workflows.sql").read_text())
        recovered={"status":"incomplete","termination_reason":"interrupted_execution_recovered",
                   "objective_verified":False,"message":"Recovered checkpoint"}
        normal={"status":"completed","objective_verified":True,"message":"Completed"}
        telemetry=RunTelemetry()
        try:
            await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,fingerprint,conversation_id,status)
                  VALUES($1,$2,$3,$4,'uncertain')""",owner,rid,"a"*64,cid)
            # The recovery write commits before _save_failure_evidence gets its DB connection.
            await db.execute("""UPDATE dz_first_party_chat_requests SET status='completed',response=$3::jsonb
                  WHERE owner_id=$1 AND request_id=$2""",owner,rid,json.dumps(recovered))
            await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,fingerprint,conversation_id,status,response)
                  VALUES($1,$2,$3,$4,'completed',$5::jsonb)""",owner,success,"b"*64,cid,json.dumps(normal))
            capture={"stage":"execution","collector":telemetry}
            async def fail(*args,**kwargs):
                raise TypeError("private payload must never persist")
            monkeypatch.setattr(native,"_invoke_cancellable",fail)
            token=native._failure_capture.set(capture)
            try:
                with pytest.raises(HTTPException) as error:
                    await native._run_checkpointed_turn(object(),"Fixture objective",{},db,owner,rid,None)
            finally:
                native._failure_capture.reset(token)
            assert error.value.status_code==503 and capture["graph_failure_code"]=="invalid_arguments"
            assert capture["graph_failure_kind"]=="type_error"
            assert "private payload" not in caplog.text
            assert str(rid) in caplog.text and "invalid_arguments" in caplog.text
            await native._save_failure_evidence(owner,rid,error.value,capture)
            row=await db.fetchrow("SELECT status,response,failure_evidence FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,rid)
            assert row["status"]=="completed" and json.loads(row["response"])==recovered
            evidence=json.loads(row["failure_evidence"])
            assert evidence["failure_code"]=="invalid_arguments" and evidence["stage"]=="execution"
            assert evidence["failure_kind"]=="type_error"
            assert "private payload" not in row["failure_evidence"]
            diagnostic=await db.fetchrow(FAILED_CHAT,rid)
            assert diagnostic["diagnostic_disposition"]=="recovered_incomplete" and diagnostic["failure_code"]=="invalid_arguments"
            assert diagnostic["failure_kind"]=="type_error"
            assert len(await db.fetch(FAILED_CALLBACK_RECEIPTS,rid))==1
            assert (await db.fetchrow(DIAGNOSTIC_COVERAGE,rid))["retained_receipts"]==1
            # Duplicate late receipts and wrong-owner writes cannot overwrite.
            await native._save_failure_evidence(owner,rid,TimeoutError("private"),{"stage":"execution","collector":telemetry})
            await native._save_failure_evidence("other-"+owner,rid,TimeoutError(),capture)
            assert json.loads(await db.fetchval("SELECT failure_evidence FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,rid))==evidence
            await native._save_failure_evidence(owner,success,TimeoutError(),capture)
            assert await db.fetchval("SELECT failure_evidence FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,success) is None
        finally:
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("with_discovery",[False,True],ids=["direct-create","discover-before-create-web"])
def test_exact_dag_proposal_foreground_stream_postgres(monkeypatch,caplog,with_discovery):
    """Provider-free foreground request with real authority query and persistence.

    Mock only browser session resolution and the gateway HTTP response. The
    native scheduler, request ledger, authorization query, proposal digest,
    PostgreSQL checkpointer, stream callbacks and readiness probe are real.
    """
    import base64
    import json
    import logging
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    import httpx
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import native_workflows as workflows, native_dag, runtime
    from agent_platform import execution_journal, conversation_titles
    from agent_platform.execution_contract import personal_thread
    from identity import http_bridge
    from identity.grants import _secret_digest

    if urlsplit(DSN).path != "/budget_test":
        raise RuntimeError("Refusing foreground integration outside disposable budget_test DB")

    owner="dag-proposal-"+uuid4().hex
    request_id=uuid4()
    fixture_cookie=uuid4().hex
    identity_schema="dag_identity_"+uuid4().hex
    base=Path(__file__).resolve().parents[1]
    for flag in ("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED",
                 "DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_NATIVE_DAG_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED",
                 "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED",
                 "DRAGONZPYDER_AGENT_USE_GATEWAY",
                 "DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",
                 "DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
                 "DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
                 "DRAGONZPYDER_AGENT_MEDIA_ENABLED"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_MAX_USD","0.50")
    monkeypatch.setenv("HATCHET_CLIENT_TOKEN",uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN",uuid4().hex+uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(bytes(range(32))).decode())
    monkeypatch.setenv("DRAGONZPYDER_AGENT_MODEL_ID","openai/gpt-oss-120b")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS","openai/gpt-oss-120b")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.fixture.invalid/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN",uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_OUTPUT_TOKENS","16384")
    monkeypatch.setattr(native,"_failure_evidence_ready",True)
    monkeypatch.setattr(execution_journal,"_ready",False)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    caplog.set_level(logging.INFO,logger="agent_platform.workflow_primitive")

    def phase(ident,tool,args,deps=(),bindings=None,run_if=None):
        return {"id":ident,"objective":"Compute "+ident,"required_artifact_names":[],
                "expected_answer":None,"required_tool_steps":["calculate"],"depends_on":list(deps),
                "wait_after_dependencies_seconds":0,"wait_after_previous_minutes":0,
                "wait_after_previous_seconds":0,"run_if":run_if,
                "tool_chain":{"steps":[{"id":"calculate","tool":tool,"arguments":args,
                    **({"bindings":bindings} if bindings else {})}],
                    "result":{"source":"calculate","path":["result","value"]}}}
    phases=[
        phase("phase_1","workflow_compare",{"left":2,"right":2}),
        phase("phase_2","workflow_sum",{"values":[12,30]},["phase_1"]),
        phase("phase_3","workflow_sum",{"values":[8,9]},["phase_1"]),
        phase("phase_4","workflow_compare",{"operator":"gt"},["phase_2","phase_3"],
            {"left":{"source":"phase:phase_2","path":["output"]},
             "right":{"source":"phase:phase_3","path":["output"]}}),
        phase("phase_5","workflow_value",{"value":True},["phase_1"],
            run_if={"phase_id":"phase_1","path":[],"equals":False}),
    ]
    call={"operation":"create","kind":"finite","arguments":{
        "objective":"Calculate sales 42 and costs 17 and join: sales greater than costs; skip optional branch.",
        "phases":phases,"execution_mode":"dag_v1","start_after_seconds":1}}
    provider_calls=[]
    events=[]
    discover_first=with_discovery
    expected_calls=2 if with_discovery else 1
    discovery_exception_types=[]
    # Reproduce the existing dynamic registry path, not a fake tool list.
    from agent_platform import workflow_chains
    original_discovery=workflow_chains.discovery_tool
    def observed_discovery(*args,**kwargs):
        try:
            return original_discovery(*args,**kwargs)
        except Exception as error:
            discovery_exception_types.append(type(error).__name__)
            raise
    monkeypatch.setattr(workflow_chains,"discovery_tool",observed_discovery)
    # Exact model-facing universal tool call, returned through the production
    # client and protocol; the MockTransport never opens a network connection.
    def response(req):
        body=json.loads(req.content)
        provider_calls.append(body)
        assert req.url.host=="gateway.fixture.invalid"
        if len(provider_calls)==1 or (discover_first and len(provider_calls)==2):
            assert any(t["function"]["name"]=="workflow" for t in body["tools"])
            if discover_first and len(provider_calls)==1:
                # Real model guidance requires discovery before create. The
                # short first tool call is closer to the observed live shape.
                assert any(t["function"]["name"]=="surface_web_describe" for t in body["tools"])
                arguments={"operation":"discover","kind":"finite","arguments":{
                    "query":"workflow_compare workflow_sum workflow_value surface_web_describe"}}
            else:
                if discover_first:
                    receipts=[m for m in body["messages"] if m["role"]=="tool"]
                    assert len(receipts)==1
                    discovery=json.loads(receipts[0]["content"])
                    names=[t["name"] for t in discovery["tools"]]
                    assert len(names)==len(set(names))
                    assert {"workflow_compare","workflow_sum","workflow_value","surface_web_describe"}<=set(names)
                arguments=call
            message={"role":"assistant","content":None,"tool_calls":[{
                "id":"call_"+request_id.hex+"_"+str(len(provider_calls)),"type":"function","function":{
                    "name":"workflow","arguments":json.dumps(arguments)}}]}
            finish="tool_calls"
        else:
            raise AssertionError("Unexpected inference call")
        return httpx.Response(200,json={"id":"chatcmpl-fixture-"+str(len(provider_calls)),
            "object":"chat.completion","created":1800000000,"model":"openai/gpt-oss-120b",
            "choices":[{"index":0,"message":message,"finish_reason":finish}],
            "usage":{"prompt_tokens":100,"completion_tokens":50,"total_tokens":150}})

    forbidden_calls=[]
    async def forbidden(*args,**kwargs):
        forbidden_calls.append(True)
        raise AssertionError("Unapproved proposal cannot reserve budget or schedule execution")
    monkeypatch.setattr(workflows,"schedule",forbidden)
    monkeypatch.setattr(workflows,"create_budget",forbidden)

    # Isolated synthetic identity schema exercises the actual authority query
    # without touching the independent identity service or its production roles.
    @asynccontextmanager
    async def identity_db():
        db=await asyncpg.connect(DSN)
        try:
            await db.execute(f"SET search_path TO {identity_schema}")
            yield db
        finally:
            await db.close()
    monkeypatch.setattr(http_bridge,"_identity_db",identity_db)
    async def owner_from_browser(request,*,changing):
        assert request.cookies["__Host-dz_identity"]==fixture_cookie and changing
        return owner
    monkeypatch.setattr(native,"_owner",owner_from_browser)

    async def scenario():
        nonlocal discover_first
        db=await asyncpg.connect(DSN)
        try:
            migrations=base/"agent_platform/migrations"
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql",
                        "20261125_shared_artifacts.sql","20261126_native_workflows.sql",
                        "20261225_native_dag.sql","20261226_native_dag_execution_intervals.sql"):
                await db.execute((migrations/sql).read_text())
            await execution_journal.prepare(native._conversation_db)
            assert execution_journal._ready is True
            await db.execute(f"CREATE SCHEMA {identity_schema}")
            async with identity_db() as identity:
                for sql in ("schema_staging.sql","schema_native_google_signup.sql","schema_sessions_staging.sql"):
                    await identity.execute((base/"identity"/sql).read_text())
                await identity.execute("""INSERT INTO identity_accounts
                    (subject,email,display_name,source_active,status,identity_origin)
                    VALUES($1,$2,'Synthetic DAG user',true,'active','native_google')""",
                    owner,owner+"@example.test")
                await identity.execute("""INSERT INTO identity_browser_sessions
                    (session_hash,csrf_hash,subject,expires_at) VALUES($1,$2,$3,now()+interval '1 hour')""",
                    _secret_digest(fixture_cookie),_secret_digest(uuid4().hex),owner)
            assert (await native_dag.preview_readiness(db))["enabled"] is True
            await workflows.verify_authority(owner,_secret_digest(fixture_cookie))
            transport=httpx.MockTransport(response)
            with httpx.Client(transport=transport) as sync_http:
                async with httpx.AsyncClient(transport=transport) as async_http:
                    gateway_cls=runtime.ChatOpenAI
                    def local_gateway(**kwargs):
                        return gateway_cls(**kwargs,http_client=sync_http,http_async_client=async_http)
                    monkeypatch.setattr(runtime,"ChatOpenAI",local_gateway)
                    async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                        await saver.setup()
                        request=SimpleNamespace(headers={"x-dz-client-surface":"web"},
                            cookies={"__Host-dz_identity":fixture_cookie},
                            app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),http=async_http)))
                        payload=native.ChatInput(message=(("Review a dependency graph. " if with_discovery else "")+
                            "Prepare proposal only; do not schedule. "+json.dumps(call)),
                            request_id=request_id,mcp_connection_mode="selected_only")
                        try:
                            result=await native._chat_owned(payload,request,owner,events.append)
                        except HTTPException:
                            diagnostic=await db.fetchval("""SELECT failure_evidence FROM dz_first_party_chat_requests
                                WHERE owner_id=$1 AND request_id=$2""",owner,request_id)
                            # Synthetic fixture only: report safe typed receipt fields, not payloads.
                            evidence=json.loads(diagnostic) if diagnostic else {}
                            pytest.fail("Foreground proposal raised: "+str({k:evidence.get(k) for k in
                                ("category","stage","failure_code","failure_kind")})+" discovery_exception_types="+str(discovery_exception_types))
                        assert result["status"]=="incomplete" and result["termination_reason"]=="workflow_confirmation_required"
                        assert result["workflow_draft"]["plan"]["execution_mode"]=="dag_v1"
                        assert len(result["workflow_draft"]["plan"]["phases"])==5
                        from uuid import UUID
                        cid=UUID(result["conversation_id"])
                        row=await db.fetchrow("""SELECT status,workflow_recovery_claim,workflow_recovery_draft,
                            response,foreground_dispatch_started FROM dz_first_party_chat_requests
                            WHERE owner_id=$1 AND request_id=$2""",owner,request_id)
                        assert row["status"]=="completed" and row["foreground_dispatch_started"] is True
                        assert json.loads(row["workflow_recovery_claim"])=={"kind":"finite","target":str(request_id),"mode":"draft"}
                        persisted=json.loads(row["workflow_recovery_draft"])
                        assert persisted==result["workflow_draft"]==json.loads(row["response"])["workflow_draft"]
                        assert native._validate_workflow_draft(persisted,request_id,cid).execution_mode=="dag_v1"
                        assert await db.fetchval("SELECT count(*) FROM dz_native_workflows WHERE owner_id=$1",owner)==0
                        assert not forbidden_calls
                        assert any(e.get("type")=="tool_status" and e.get("name")=="workflow"
                                   and e.get("outcome")=="approval_required" for e in events)
                        # Materialize the actual checkpoint with a reconstructed graph,
                        # never assume raw delta channel_values is a complete state.
                        from agent_platform.harness import build_computer_harness
                        check=build_computer_harness(runtime.model_client(),saver)
                        config={"configurable":{"thread_id":personal_thread(owner,str(cid))}}
                        checkpoint=await check.aget_state(config)
                        receipts=[m for m in checkpoint.values["messages"]
                                  if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="workflow"]
                        assert len(receipts)==expected_calls
                        assert json.loads(receipts[-1].content)["digest"]==persisted["digest"]
                        # The production progress guard stops at unresolved approval,
                        # so no second model call is needed to synthesize a proposal.
                        assert len(provider_calls)==expected_calls
                        journal=await db.fetch("""SELECT event,family,outcome FROM dz_execution_journal
                            WHERE owner_id=$1 AND request_id=$2""",owner,request_id)
                        assert any(r["event"]=="scope_started" for r in journal)
                        assert any(r["event"]=="callback_finished" and r["family"]=="workflow"
                                   and r["outcome"]=="approval_required" for r in journal)
                        assert any(r["event"]=="scope_ended" and r["outcome"]=="scope_returned" for r in journal)
                        markers=[r.getMessage() for r in caplog.records if r.name=="agent_platform.workflow_primitive"]
                        for stage in ("route_entered","schema_validated","observer_returned","handler_entered",
                                      "authority_verified","dag_readiness_verified","plan_validated","draft_persisted",
                                      "draft_prepared","handler_returned"):
                            assert any(f"request_id={request_id}" in m and f"stage={stage} outcome=observed" in m for m in markers),stage
                        if with_discovery:
                            for stage in ("discovery_entered","discovery_candidates_bound","discovery_candidates_merged","discovery_returned"):
                                assert any(f"request_id={request_id}" in m and f"stage={stage} outcome=observed" in m for m in markers),stage
                        assert not discovery_exception_types
                        assert all("Calculate sales" not in m for m in markers)
                        # Stable accepted request identity must never invoke inference twice.
                        replay=await native._chat_owned(payload,request,owner,events.append)
                        assert replay["workflow_draft"]==persisted and len(provider_calls)==expected_calls

                        # Inject a precise synthetic failure between universal
                        # schema validation and actual handler entry. This is NOT
                        # a recreation of the unknown production exception.
                        from agent_platform import workflow_primitive as primitive
                        original=primitive.workflow_primitive
                        def broken_observer(*args,**kwargs):
                            def fail(*_):
                                raise KeyError("private fixture payload")
                            return original(*args,**{**kwargs,"observe":fail})
                        monkeypatch.setattr(primitive,"workflow_primitive",broken_observer)
                        provider_calls.clear()
                        discover_first=False
                        failed_id=uuid4()
                        failed_payload=payload.model_copy(update={"request_id":failed_id})
                        with pytest.raises(HTTPException) as failure:
                            await native._chat_owned(failed_payload,request,owner,events.append)
                        assert failure.value.status_code==503 and len(provider_calls)==1
                        failed_row=await db.fetchrow("""SELECT status,conversation_id,failure_evidence,
                            workflow_recovery_claim,workflow_recovery_draft FROM dz_first_party_chat_requests
                            WHERE owner_id=$1 AND request_id=$2""",owner,failed_id)
                        assert failed_row["status"]=="uncertain" and failed_row["workflow_recovery_claim"] is None
                        assert failed_row["workflow_recovery_draft"] is None
                        failed_evidence=json.loads(failed_row["failure_evidence"])
                        assert failed_evidence["failure_code"]=="internal_error"
                        assert failed_evidence["failure_kind"]=="key_error"
                        assert "private fixture payload" not in failed_row["failure_evidence"] and "private fixture payload" not in caplog.text
                        from admin_evidence import FAILED_CHAT
                        observed=await db.fetchrow(FAILED_CHAT,failed_id)
                        assert observed["failure_kind"]=="key_error" and observed["diagnostic_disposition"]=="uncertain"
                        assert not await db.fetchrow(FAILED_CHAT,request_id)
                        failure_markers=[r.getMessage() for r in caplog.records if r.name=="agent_platform.workflow_primitive" and f"request_id={failed_id}" in r.getMessage()]
                        assert any("stage=schema_validated outcome=raised kind=key_error" in m for m in failure_markers)
                        assert not any("stage=handler_entered" in m for m in failure_markers)
                        assert await db.fetchval("SELECT count(*) FROM dz_native_workflows WHERE owner_id=$1",owner)==0
                        assert not forbidden_calls
                        await saver.adelete_thread(personal_thread(owner,str(cid)))
                        await saver.adelete_thread(personal_thread(owner,str(failed_row["conversation_id"])))
        finally:
            await db.execute("DELETE FROM dz_execution_journal WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_conversations WHERE owner_id=$1",owner)
            await db.execute(f"DROP SCHEMA IF EXISTS {identity_schema} CASCADE")
            await db.close()
    asyncio.run(scenario())


def test_project_request_intent_requires_current_name_or_delegation():
    from agent_platform.personal_projects import project_intent
    vague=project_intent("Add a new project")
    assert vague.native_only and vague.requested_create and not vague.can_create
    delegated=project_intent("Here in my DragonZpyder personal Projects. Choose a sensible name for a temporary QA test project and add it.")
    assert delegated.native_only and delegated.can_create and delegated.permits("Temporary QA Test")
    named=project_intent('Create a project named "Research archive".')
    assert named.can_create and named.permits("Research archive") and not named.permits("Unrelated")
    for text in ("Do not create a project named Secret", "How to create a project named Demo",
                 "Create a GitHub project named Demo","What if I create a project named Demo",
                 "List my personal Projects","Add a new project"):
        assert not project_intent(text).can_create
    assert not project_intent("Create a GitHub project named Demo").native_only


def test_native_platform_projects_chat_and_http_use_same_owner_store(monkeypatch):
    """Actual two-turn reduced foreground graph; synthetic model, real Postgres."""
    import json
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    from uuid import UUID
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.tools import ToolException
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import runtime,conversation_titles
    from agent_platform.execution_contract import personal_thread
    from agent_platform.personal_projects import project_intent,request_project_id,list_owned_projects
    from agent_platform.platform_capabilities import platform_tool,personal_project_bindings

    if urlsplit(DSN).path != "/budget_test":
        raise RuntimeError("Refusing project integration outside disposable budget_test DB")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",
                 "DRAGONZPYDER_AGENT_MEDIA_ENABLED","DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    owner,other="platform-project-"+uuid4().hex,"outsider-"+uuid4().hex
    first_id,second_id,manual_id=uuid4(),uuid4(),uuid4()
    cookie=uuid4().hex
    foreign_project=uuid4()
    model_bindings=[]
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            names={t.name if hasattr(t,"name") else t.get("function",{}).get("name") for t in tools}
            model_bindings.append(names)
            assert "platform" in names and "mcp" not in names
            return self
    def call(operation,capability=None,arguments=None):
        return AIMessage(content="",tool_calls=[{"name":"platform","id":"call_"+uuid4().hex,
            "type":"tool_call","args":{"operation":operation,"capability":capability,"arguments":arguments}}])
    # The first synthetic model deliberately tries an unapproved name. The
    # tool and backend must refuse it even when the model claims success.
    models=[
        Model(responses=[call("discover"),call("invoke","personal.projects.create",{"name":"Unapproved"}),
                         AIMessage(content="Created the project.")]),
        Model(responses=[call("discover"),call("describe","personal.projects.create"),
                         call("invoke","personal.projects.create",{"name":"Temporary QA Test"}),
                         AIMessage(content="The project is ready.")]),
    ]
    selected_models=[]
    def next_model(**kwargs):
        selected_models.append(True)
        return models.pop(0)
    monkeypatch.setattr(runtime,"model_client",next_model)
    mcp_discovery_calls=[]
    class Manager:
        async def list_connections(self,*args):
            mcp_discovery_calls.append(True)
            raise AssertionError("Native project-only turn must not discover unrelated MCP accounts")
    async def browser_owner(request,*,changing):
        return request.fixture_owner
    monkeypatch.setattr(native,"_owner",browser_owner)
    monkeypatch.setattr(workspace_http,"_owner",browser_owner)

    async def run():
        db=await asyncpg.connect(DSN)
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        cid=None
        try:
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql"):
                await db.execute((migrations/sql).read_text())
            await workspace_state.prepare_projects(db)
            await db.execute("INSERT INTO dz_personal_projects(owner_id,id,name) VALUES($1,$2,'Foreign project')",other,foreign_project)
            async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                await saver.setup()
                state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),
                    personal_projects_ready=True,mcp_connections=Manager(),http=None)
                request=SimpleNamespace(headers={"x-dz-client-surface":"web"},
                    cookies={"__Host-dz_identity":cookie},app=SimpleNamespace(state=state),fixture_owner=owner)
                outsider=SimpleNamespace(headers=request.headers,cookies=request.cookies,
                    app=request.app,fixture_owner=other)
                events=[]
                first=native.ChatInput(message="Add a new project",request_id=first_id)
                vague=await native._chat_owned(first,request,owner,events.append)
                cid=UUID(vague["conversation_id"])
                assert vague["status"]=="incomplete" and vague["continuation_available"] is False
                assert "What should I name it?" in vague["message"]
                assert not vague.get("platform_receipts")
                assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",owner)==0
                followup=native.ChatInput(message="Here in my DragonZpyder personal Projects. Choose a sensible name for a temporary QA test project and add it.",
                    request_id=second_id,conversation_id=cid)
                result=await native._chat_owned(followup,request,owner,events.append)
                assert result["status"]=="completed" and result["message"]=="Added Temporary QA Test in your Personal Projects."
                ident=request_project_id(owner,second_id)
                receipt={"capability":"personal.projects.create","effect_certainty":"confirmed",
                         "project_id":str(ident),"name":"Temporary QA Test","created":True}
                assert result["platform_receipts"]==[receipt]
                assert await db.fetchval("SELECT name FROM dz_personal_projects WHERE owner_id=$1 AND id=$2",owner,ident)=="Temporary QA Test"
                stored=await db.fetchval("SELECT response FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,second_id)
                assert json.loads(stored)["platform_receipts"]==[receipt]
                assert any(e.get("family")=="platform" and e.get("outcome")=="admitted"
                           for e in result["execution_telemetry"]["native_capability_admission"])
                assert any(e.get("family")=="platform" and e.get("outcome")=="returned"
                           for e in result["execution_telemetry"]["call_observations"])
                assert all("mcp" not in names for names in model_bindings) and len(selected_models)==2
                assert mcp_discovery_calls==[]
                assert (await native._chat_owned(followup,request,owner))["platform_receipts"]==[receipt]
                assert len(selected_models)==2
                assert await db.fetchval("SELECT count(*) FROM dz_personal_projects WHERE owner_id=$1",owner)==1
                assert (await workspace_http.list_projects(request))["projects"]==[{
                    "id":str(ident),"name":"Temporary QA Test","conversations":[]}]
                assert (await workspace_http.list_projects(outsider))["projects"]==[{
                    "id":str(foreign_project),"name":"Foreign project","conversations":[]}]
                # HTTP create uses shared service and preserves old response shape.
                created=await workspace_http.create_project(workspace_state.ProjectCreate(id=manual_id,name="Manual folder"),request)
                assert created=={"id":str(manual_id),"name":"Manual folder"}
                assert await workspace_http.create_project(workspace_state.ProjectCreate(id=manual_id,name="Manual folder"),request)==created
                with pytest.raises(HTTPException) as conflict:
                    await workspace_http.create_project(workspace_state.ProjectCreate(id=manual_id,name="Changed"),request)
                assert conflict.value.status_code==409
                # Existing exact create ID is idempotent even if model repeats in a
                # single graph. Foreign owner data never enters capability results.
                @asynccontextmanager
                async def factory():
                    con=await asyncpg.connect(DSN)
                    try:yield con
                    finally:await con.close()
                allowed=True
                async def authorize(changing):
                    if not allowed:
                        raise PermissionError("revoked")
                receipts=[]
                bindings=personal_project_bindings(owner=owner,request_id=second_id,db_factory=factory,
                    authorize=authorize,intent=project_intent(followup.message),receipts=receipts)
                tool=platform_tool(bindings,authorize=authorize)
                repeated=await tool.coroutine(operation="invoke",capability="personal.projects.create",
                    arguments={"name":"Temporary QA Test"})
                assert repeated["status"]=="confirmed" and repeated["created"] is False
                different=await tool.coroutine(operation="invoke",capability="personal.projects.create",
                    arguments={"name":"Different"})
                assert different["status"]=="failed"
                listed=await tool.coroutine(operation="invoke",capability="personal.projects.list",arguments={})
                assert {p["name"] for p in listed["projects"]}=={"Temporary QA Test","Manual folder"}
                with pytest.raises(ToolException):
                    await tool.coroutine(operation="invoke",capability="personal.projects.list",arguments={"owner":other})
                with pytest.raises(ToolException):
                    await tool.coroutine(operation="invoke",capability="/v2/personal/projects",arguments={})
                allowed=False
                with pytest.raises(ToolException):
                    await tool.coroutine(operation="invoke",capability="personal.projects.list",arguments={})
                assert len(await list_owned_projects(db,owner))==2
                await saver.adelete_thread(personal_thread(owner,str(cid)))
        finally:
            await db.execute("DELETE FROM dz_personal_projects WHERE owner_id=ANY($1::text[])",[owner,other])
            await db.execute("DELETE FROM dz_execution_journal WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_conversations WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(run())


def test_native_inventory_intent_is_read_only_and_native_by_default():
    from agent_platform.personal_inventory import inventory_intent
    tasks=inventory_intent("Show me my scheduled tasks.")
    files=inventory_intent("Show me my recent files in DragonZpyder.")
    assert tasks.tasks and tasks.native_only and not tasks.files
    assert files.files and files.native_only and not files.tasks
    assert not inventory_intent("Show me my recent files in Google Drive.").relevant
    assert not inventory_intent("Cancel my scheduled tasks.").relevant
    assert not inventory_intent("Download my recent files.").relevant


def test_native_tasks_and_files_chat_uses_owner_metadata_not_external_apps(monkeypatch):
    """Real native ledger, library and foreground graph with synthetic model only."""
    import base64
    import json
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    from uuid import UUID
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import runtime,conversation_titles,artifacts,native_workflows
    from agent_platform import hatchet_cron,hatchet_library_events
    from agent_platform.execution_contract import personal_thread
    from agent_platform.personal_inventory import list_owned_task_metadata

    if urlsplit(DSN).path!="/budget_test":
        raise RuntimeError("Refusing inventories outside disposable budget_test DB")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED",
                 "DRAGONZPYDER_AGENT_USE_GATEWAY","DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED",
                 "DRAGONZPYDER_NATIVE_CRON_ENABLED","DRAGONZPYDER_NATIVE_EVENTS_ENABLED",
                 "DRAGONZPYDER_FIRST_PARTY_GOAL_MANAGEMENT_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED","DRAGONZPYDER_AGENT_MEDIA_ENABLED","DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(bytes(range(32))).decode())
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND","postgres")
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_MAX_USD","0.50")
    monkeypatch.setenv("HATCHET_CLIENT_TOKEN",uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_NATIVE_DURABLE_WORKER_TOKEN",uuid4().hex+uuid4().hex)
    monkeypatch.setattr(hatchet_cron,"_ready",False)
    monkeypatch.setattr(hatchet_library_events,"_ready",False)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    owner,other="inventory-"+uuid4().hex,"foreign-"+uuid4().hex
    task_request,file_request,quota_request,read_request=uuid4(),uuid4(),uuid4(),uuid4()
    mcp_discovery_calls=[]
    class Manager:
        async def list_connections(self,*args):
            mcp_discovery_calls.append(True)
            raise AssertionError("Native inventory must not discover unrelated accounts")
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            names={t.name if hasattr(t,"name") else t.get("function",{}).get("name") for t in tools}
            assert "platform" in names and "mcp" not in names
            return self
    def invoke(capability,args):
        return AIMessage(content="",tool_calls=[{"name":"platform","id":"call_"+uuid4().hex,"type":"tool_call",
            "args":{"operation":"invoke","capability":capability,"arguments":args}}])
    models=[
        Model(responses=[invoke("personal.tasks.list",{}),AIMessage(content="Recorded native task inventory is ready.")]),
        Model(responses=[invoke("personal.files.list",{"limit":1}),AIMessage(content="Recent native Library metadata is ready.")]),
        Model(responses=[invoke("personal.files.usage",{}),AIMessage(content="Native storage capacity is ready.")]),
        Model(responses=[invoke("personal.files.open",{}),AIMessage(content="The selected file was read.")]),
    ]
    monkeypatch.setattr(runtime,"model_client",lambda **kwargs:models.pop(0))
    async def browser_owner(request,*,changing):
        return request.fixture_owner
    monkeypatch.setattr(native,"_owner",browser_owner)
    content_reads=[]
    async def forbidden(*args,**kwargs):
        content_reads.append(True)
        raise AssertionError("Inventory cannot read file contents, stage a workflow or reserve budget")
    real_get=artifacts.get
    monkeypatch.setattr(artifacts,"get",forbidden)
    monkeypatch.setattr(native_workflows,"schedule",forbidden)
    monkeypatch.setattr(native_workflows,"create_budget",forbidden)
    ids=[]
    async def run():
        db=await asyncpg.connect(DSN)
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        try:
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql",
                        "20261121_personal_goal_receipts.sql","20261125_shared_artifacts.sql",
                        "20261126_native_workflows.sql"):
                await db.execute((migrations/sql).read_text())
            await db.execute("ALTER TABLE dz_agent_artifacts ADD COLUMN IF NOT EXISTS editor_source bytea")
            await hatchet_cron.prepare()
            await hatchet_library_events.prepare()
            assert hatchet_cron.ready() and hatchet_library_events.ready()
            for who,title in ((owner,"My scheduled fixture"),(other,"Foreign task fixture")):
                cid,goal,cron,event,rid=uuid4(),uuid4(),uuid4(),uuid4(),uuid4()
                plan=json.dumps({"objective":title+" "+"x"*220,"phases":[{"private_prompt":"NEVER_EXPOSE_PHASE_BODY"}]})
                await db.execute("""INSERT INTO dz_first_party_conversations(id,owner_id,title)
                    VALUES($1,$2,$3)""",cid,who,title)
                await db.execute("""INSERT INTO dz_native_workflows(goal_id,owner_id,session_hash,request_id,conversation_id,
                    plan,plan_sha256,ceiling_usd,state,scheduled_wake_at)
                    VALUES($1,$2,$3,$4,$5,$6::jsonb,$7,'0.10','active',now()+interval '1 hour')""",
                    goal,who,uuid4().hex,rid,cid,plan,"a"*64)
                await db.execute("""INSERT INTO dz_native_crons(id,owner_id,session_hash,request_id,plan,expression,state,max_runs)
                    VALUES($1,$2,$3,$4,$5::jsonb,'0 12 * * *','active',5)""",cron,who,uuid4().hex,rid,plan)
                await db.execute("""INSERT INTO dz_event_subscriptions(id,owner_id,session_hash,request_id,plan,event_type,filters,state,max_runs)
                    VALUES($1,$2,$3,$4,$5::jsonb,'library.file.uploaded','{}'::jsonb,'active',1)""",event,who,uuid4().hex,rid,plan)
                await db.execute("""INSERT INTO dz_personal_mcp_goals(goal_id,user_id,session_id,conversation_id,
                    total_wakes,objective_hash,state) VALUES($1,$2,$3,$4,2,$5,'active')""",
                    str(uuid4()),who,uuid4().hex,str(cid),"b"*64)
            first=await artifacts.put(db,owner=owner,name="Old.txt",mime="text/plain",data=b"PRIVATE_FILE_BYTES_OLD")
            recent=await artifacts.put(db,owner=owner,name="Recent.txt",mime="text/plain",data=b"PRIVATE_FILE_BYTES_NEW")
            await artifacts.put(db,owner=other,name="Foreign.txt",mime="text/plain",data=b"PRIVATE_FILE_BYTES_OTHER")
            await db.execute("UPDATE dz_agent_artifacts SET created_at=now()-interval '1 day' WHERE owner_id=$1 AND id=$2",owner,UUID(first["id"]))
            async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                await saver.setup()
                request=SimpleNamespace(headers={"x-dz-client-surface":"web"},
                    cookies={"__Host-dz_identity":uuid4().hex},fixture_owner=owner,
                    app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),
                        mcp_connections=Manager(),http=None)))
                responses=[]
                for message,rid in (("Show me my scheduled tasks.",task_request),
                                    ("Show me my recent files in DragonZpyder.",file_request),
                                    ("How much storage do I have left?",quota_request),
                                    ("Read my file named Recent.txt",read_request)):
                    if rid==read_request:monkeypatch.setattr(artifacts,"get",real_get)
                    result=await native._chat_owned(native.ChatInput(message=message,request_id=rid),
                        request,owner)
                    responses.append(result)
                    assert result["status"]=="completed"
                    assert any(e.get("family")=="platform" and e.get("outcome")=="admitted"
                               for e in result["execution_telemetry"]["native_capability_admission"])
                    cid=result["conversation_id"]
                    ids.append(cid)
                    # Materialize original PostgreSQL graph state, not raw delta
                    # channel values, to inspect exact owner-facing tool receipts.
                    from agent_platform.harness import build_computer_harness
                    class CheckpointModel(FakeMessagesListChatModel):
                        def bind_tools(self,tools,**kwargs):
                            return self
                    graph=build_computer_harness(CheckpointModel(responses=[AIMessage(content="Checkpoint only")]),saver)
                    checkpoint=await graph.aget_state({"configurable":{"thread_id":personal_thread(owner,cid)}})
                    receipts=[json.loads(m.content) for m in checkpoint.values["messages"]
                        if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="platform"]
                    assert len(receipts)==1
                    raw=json.dumps(receipts[0])
                    if rid!=read_request:assert "PRIVATE_FILE_BYTES" not in raw
                    assert "NEVER_EXPOSE_PHASE_BODY" not in raw
                    assert "Foreign task" not in raw and "Foreign.txt" not in raw
                    if rid==task_request:
                        recorded=receipts[0]
                        assert recorded["coverage"]=="complete"
                        assert set(recorded["sources"])=={"workflows","recurring","events","legacy_goals"}
                        for source in recorded["sources"].values():
                            assert source["status"]=="available" and len(source["items"])==1
                            assert source["items"][0]["state"]=="active" and len(source["items"][0]["title"])<=160
                    elif rid==read_request:
                        assert receipts[0]["text"]=="PRIVATE_FILE_BYTES_NEW"
                        assert "PRIVATE_FILE_BYTES_OTHER" not in raw
                        assert result["platform_receipts"][0]["file"]["id"]==recent["id"]
                        assert "PRIVATE_FILE_BYTES_NEW" not in json.dumps(result["platform_receipts"])
                    elif rid==quota_request:
                        recorded=receipts[0]
                        assert recorded["files"]==2 and recorded["bytes"]==len(b"PRIVATE_FILE_BYTES_OLD")+len(b"PRIVATE_FILE_BYTES_NEW")
                        assert recorded["bytes_remaining"]==recorded["byte_limit"]-recorded["bytes"]
                    else:
                        recorded=receipts[0]
                        assert recorded["metadata_only"] and recorded["next_offset"]==1
                        assert [f["filename"] for f in recorded["files"]]==["Recent.txt"]
                        assert recorded["files"][0]["id"]==recent["id"]
                        assert set(recorded["files"][0])=={"id","filename","content_type","size","direction","created_at","download_path"}
                for cid in ids:
                    await saver.adelete_thread(personal_thread(owner,cid))
            # Explicit source readiness loss is partial/unavailable, not empty.
            monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_GOAL_MANAGEMENT_ENABLED","0")
            monkeypatch.setattr(hatchet_library_events,"_ready",False)
            partial=await list_owned_task_metadata(db,owner)
            assert partial["coverage"]=="partial"
            assert partial["sources"]["legacy_goals"]["status"]=="unavailable"
            assert partial["sources"]["events"]["status"]=="unavailable"
            assert partial["sources"]["workflows"]["status"]=="available"
            assert await db.fetchval("SELECT count(*) FROM dz_native_workflows WHERE owner_id=$1",owner)==1
            assert await db.fetchval("SELECT count(*) FROM dz_native_crons WHERE owner_id=$1",owner)==1
            assert await db.fetchval("SELECT count(*) FROM dz_event_subscriptions WHERE owner_id=$1",owner)==1
            assert mcp_discovery_calls==[] and content_reads==[]
        finally:
            # Synthetic fixture stores only; never delete real user records.
            for table,column in (("dz_event_outbox","owner_id"),("dz_event_subscriptions","owner_id"),
                                 ("dz_native_crons","owner_id"),("dz_native_workflows","owner_id"),
                                 ("dz_personal_mcp_goals","user_id"),("dz_agent_artifacts","owner_id"),
                                 ("dz_execution_journal","owner_id"),("dz_first_party_chat_requests","owner_id"),
                                 ("dz_first_party_conversations","owner_id")):
                if await db.fetchval("SELECT to_regclass($1) IS NOT NULL",table):
                    await db.execute(f"DELETE FROM {table} WHERE {column}=ANY($1::text[])",[owner,other])
            await db.close()
    asyncio.run(run())



def test_native_navigation_appearance_foreground_graph_ledger(monkeypatch):
    """Exercise natural requests through the real owner-bound chat and checkpoints."""
    import json
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    from uuid import UUID
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import runtime,conversation_titles,product_appearance
    from agent_platform.execution_contract import personal_thread

    if urlsplit(DSN).path!="/budget_test":
        raise RuntimeError("Requires disposable budget_test")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",
                 "DRAGONZPYDER_AGENT_MEDIA_ENABLED","DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    owner,other=("native-ui-"+uuid4().hex,"foreign-ui-"+uuid4().hex)

    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            names={t.name if hasattr(t,"name") else t.get("function",{}).get("name") for t in tools}
            assert "platform" in names and "mcp" not in names and "computer_shell" not in names
            return self
    def invoke(capability):
        return AIMessage(content="",tool_calls=[{"name":"platform","id":"call_"+uuid4().hex,"type":"tool_call",
            "args":{"operation":"invoke","capability":capability,"arguments":{}}}])
    models=[Model(responses=[invoke("personal.surface.open"),AIMessage(content="Navigating.")]),
            Model(responses=[invoke("personal.appearance.preview"),AIMessage(content="Here is the editor.")])]
    monkeypatch.setattr(runtime,"model_client",lambda **kwargs:models.pop(0))
    async def auth(request,*,changing):return request.fixture_owner
    monkeypatch.setattr(native,"_owner",auth)

    class Manager:
        async def list_connections(self,*args):
            raise AssertionError("Native surface must not discover unrelated external accounts")

    async def run():
        db=await asyncpg.connect(DSN)
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        cids=[]
        try:
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql"):
                await db.execute((migrations/sql).read_text())
            await product_appearance.prepare_appearance(db)
            for who,theme in ((owner,"dark"),(other,"light")):
                await product_appearance.update_appearance(db,owner=who,payload=product_appearance.AppearanceInput(
                    expected_revision=0,patch=product_appearance.AppearancePatch(theme=theme,accent="#123abc" if who==other else "#008000")))
            async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                await saver.setup()
                request=SimpleNamespace(headers={"x-dz-client-surface":"web"},cookies={"__Host-dz_identity":uuid4().hex},
                    fixture_owner=owner,app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),
                        personal_appearance_ready=True,mcp_connections=Manager(),http=None)))
                for prompt,kind in (("Take me to my settings","personal.surface.open"),
                                    ("modify my appearance","personal.appearance.preview")):
                    rid=uuid4();payload=native.ChatInput(message=prompt,request_id=rid)
                    result=await native._chat_owned(payload,request,owner)
                    cid=UUID(result["conversation_id"]);cids.append(cid)
                    assert result["status"]=="completed" and result["objective_verified"] is False
                    assert result["model_route"]=="native_direct"
                    assert result["execution_telemetry"]["model_returned"]==0 and result["execution_telemetry"]["tool_returned"]==1
                    receipt=result["platform_receipts"][0]
                    assert receipt["capability"]==kind and receipt["request_id"]==str(rid)
                    assert receipt["effect_certainty"]=="not_applicable"
                    if kind=="personal.surface.open":
                        assert receipt["target"]=="settings" and receipt["status"]=="navigation_requested"
                    else:
                        assert '"appearance_editor"' in result["message"]
                        assert receipt["status"]=="preview_available"
                    assert not result["capability_selection"]["computer_bound"]
                    assert any(e.get("family")=="platform" and e.get("outcome")=="admitted"
                               for e in result["execution_telemetry"]["native_capability_admission"])
                    stored=await db.fetchval("SELECT response FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,rid)
                    assert json.loads(stored)["platform_receipts"]==[receipt]
                    assert (await native._chat_owned(payload,request,owner))["platform_receipts"]==[receipt]
                    from agent_platform.harness import build_computer_harness
                    class CheckpointModel(FakeMessagesListChatModel):
                        def bind_tools(self,tools,**kwargs):return self
                    graph=build_computer_harness(CheckpointModel(responses=[AIMessage(content="checkpoint")]),saver)
                    snapshot=await graph.aget_state({"configurable":{"thread_id":personal_thread(owner,str(cid))}})
                    calls=[json.loads(m.content) for m in snapshot.values["messages"] if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="platform"]
                    assert len(calls)==1 and "#123abc" not in json.dumps(calls)
                    if kind=="personal.appearance.preview":assert calls[0]["preferences"]["accent"]=="#008000"
                assert not models
                for cid in cids:await saver.adelete_thread(personal_thread(owner,str(cid)))
            assert (await product_appearance.get_appearance(db,owner=owner))["revision"]==1
        finally:
            await db.execute("DELETE FROM dz_personal_appearance WHERE owner_id=ANY($1::text[])",[owner,other])
            await db.execute("DELETE FROM dz_execution_journal WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_chat_requests WHERE owner_id=$1",owner)
            await db.execute("DELETE FROM dz_first_party_conversations WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(run())


def test_natural_capability_overview_real_checkpoint_and_owner_consent(monkeypatch):
    import json
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    from uuid import UUID
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import runtime,conversation_titles,memory,mcp_connections
    from agent_platform.execution_contract import personal_thread
    if urlsplit(DSN).path!="/budget_test":raise RuntimeError("Requires disposable budget_test")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED","DRAGONZPYDER_IDENTITY_HTTP_ENABLED","DRAGONZPYDER_AGENTS_ENABLED",
                 "DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED","DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",
                 "DRAGONZPYDER_AGENT_MEDIA_ENABLED","DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setattr(conversation_titles,"_READY",False)
    monkeypatch.setattr(mcp_connections,"require_gate",lambda:None)
    monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:{p:SimpleNamespace(requested_scopes=()) for p in ("google-gmail","github")})
    owner,other="capabilities-"+uuid4().hex,"foreign-capabilities-"+uuid4().hex
    reads=[];cids=[]
    class Manager:
        async def list_connections(self,who):
            reads.append(who)
            assert who in (owner,other)
            return [{"provider_id":"google-gmail" if who==owner else "github","connection_id":"PRIVATE-ALIAS-"+who,
                     "label":"PRIVATE-LABEL-"+who,"status":"active","scopes":[],"automatic_chat":True,
                     "encrypted_tokens":"PRIVATE-SECRET-"+who}]
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            names={t.name if hasattr(t,"name") else t.get("function",{}).get("name") for t in tools}
            assert "platform" in names and "computer_shell" not in names and "search_apps" not in names
            return self
    models=[Model(responses=[AIMessage(content="UNEXPECTED PROVIDER INFERENCE")]) for _ in range(2)]
    monkeypatch.setattr(runtime,"model_client",lambda **kwargs:models.pop(0))
    async def auth(request,*,changing):return request.fixture_owner
    monkeypatch.setattr(native,"_owner",auth)
    async def run():
        db=await asyncpg.connect(DSN)
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        try:
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql"):
                await db.execute((migrations/sql).read_text())
            await memory.prepare_native_memory(db)
            for who,recall in ((owner,True),(other,False)):
                await memory.update_memory_settings(db,owner=who,expected_revision=0,recall_enabled=recall,
                    suggestions_enabled=False,history_enabled=recall)
            async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                await saver.setup()
                for who in (owner,other):
                    request=SimpleNamespace(headers={"x-dz-client-surface":"web"},
                        cookies={"__Host-dz_identity":uuid4().hex},fixture_owner=who,
                        app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),
                            personal_memory_ready=True,personal_projects_ready=True,personal_appearance_ready=True,
                            mcp_connections=Manager(),http=None)))
                    payload=native.ChatInput(message="what all can you do?",request_id=uuid4())
                    result=await native._chat_owned(payload,request,who)
                    cid=UUID(result["conversation_id"]);cids.append((who,cid))
                    assert result["status"]=="completed" and result["model_route"]=="native_direct"
                    assert result["execution_telemetry"]["model_returned"]==0 and result["execution_telemetry"]["tool_returned"]==1
                    assert not result["capability_selection"]["computer_bound"]
                    assert "Personal Projects" in result["message"] and "Connected apps" in result["message"]
                    assert "Gmail" in result["message"] if who==owner else "GitHub" in result["message"]
                    assert "GitHub" not in result["message"] if who==owner else "Gmail" not in result["message"]
                    assert "PRIVATE-" not in result["message"] and "UNEXPECTED PROVIDER INFERENCE" not in result["message"]
                    assert ("Previous conversations** (Available to request)" in result["message"]) is (who==owner)
                    from agent_platform.harness import build_computer_harness
                    class CheckpointModel(FakeMessagesListChatModel):
                        def bind_tools(self,tools,**kwargs):return self
                    graph=build_computer_harness(CheckpointModel(responses=[AIMessage(content="checkpoint only")]),saver)
                    snapshot=await graph.aget_state({"configurable":{"thread_id":personal_thread(who,str(cid))}})
                    receipts=[json.loads(m.content) for m in snapshot.values["messages"] if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="platform"]
                    assert len(receipts)==1 and receipts[0]["capability"]=="personal.capabilities.overview"
                    assert "PRIVATE-" not in json.dumps(receipts)
                    assert (await native._chat_owned(payload,request,who))["message"]==result["message"]
                assert reads==[owner,other] and not models
                for who,cid in cids:await saver.adelete_thread(personal_thread(who,str(cid)))
            assert await db.fetchval("SELECT count(*) FROM dz_personal_memory_settings WHERE owner_id=ANY($1::text[])",[owner,other])==2
        finally:
            for table in ("dz_personal_memory_settings","dz_execution_journal","dz_first_party_chat_requests","dz_first_party_conversations"):
                await db.execute(f"DELETE FROM {table} WHERE owner_id=ANY($1::text[])",[owner,other])
            await db.close()
    asyncio.run(run())


def test_selected_library_email_attachment_does_not_wake_computer_or_read_bytes(monkeypatch):
    """Natural selected-file email request on the actual checkpointed chat path."""
    import base64,json
    from types import SimpleNamespace
    from urllib.parse import urlsplit
    from uuid import UUID
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from agent_platform import runtime,conversation_titles,artifacts,mcp_managed_catalog,mcp_connections,mcp_actions,computer
    from agent_platform.google_workspace_mcp import endpoint,ISSUER
    from agent_platform.execution_contract import personal_thread
    if urlsplit(DSN).path!="/budget_test":raise RuntimeError("Requires disposable budget_test")
    for flag in ("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS",
                 "DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED","DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED",
                 "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED"):
        monkeypatch.setenv(flag,"1")
    for flag in ("DRAGONZPYDER_AGENT_MEDIA_ENABLED","DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED",
                 "DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY"):
        monkeypatch.setenv(flag,"0")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_DATABASE_URL",DSN)
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_GRANT_HASH_KEY",uuid4().hex+uuid4().hex)
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(bytes(range(32))).decode())
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND","postgres")
    monkeypatch.setattr(conversation_titles,"_READY",False)
    owner,other="mail-selected-"+uuid4().hex,"other-mail-"+uuid4().hex
    gmail,people="c"+"a"*30,"c"+"b"*30
    def provider(kind,ident,reads,approvals=()):
        return SimpleNamespace(provider_id=ident,mcp_url=endpoint(kind),issuer=ISSUER,sdk_mode="sdk_auto",readonly_tools=frozenset(reads),
            scheduled_tools=frozenset(),requested_scopes=(),approval_tools=approvals,resource_uris=frozenset(),prompt_names=frozenset(),description=ident)
    providers={"googlegmail":provider("gmail","googlegmail",["get_message"],(("send_message",()),)),
               "googlepeople":provider("people","googlepeople",["search_contacts"])}
    monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:providers)
    monkeypatch.setattr(mcp_managed_catalog,"reviewed_providers",lambda:providers)
    monkeypatch.setattr(mcp_connections,"require_gate",lambda:None)
    monkeypatch.setattr(mcp_actions,"action_enabled",lambda:True)
    class Manager:
        async def list_connections(self,who):
            assert who==owner
            return [{"connection_id":alias,"provider_id":kind,"status":"active","automatic_chat":True,
                "scopes":[],"label":"Private fixture"} for alias,kind in ((gmail,"googlegmail"),(people,"googlepeople"))]
    seen=[]
    def forbidden_transport(*args,**kw):
        seen.append("computer");raise AssertionError("Attachment-only send must not construct Computer transport")
    monkeypatch.setattr(computer.ScopedComputerTransport,"from_environment",classmethod(forbidden_transport))
    async def forbidden_read(*args,**kw):
        seen.append("file-content");raise AssertionError("Attachment-only send must not read the file")
    monkeypatch.setattr(artifacts,"get",forbidden_read)
    monkeypatch.setattr(artifacts,"direct_selected_text",forbidden_read)
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):
            names={t.name if hasattr(t,"name") else t.get("function",{}).get("name") for t in tools}
            assert "mcp" in names and "computer_shell" not in names and "inspect_attachment" not in names
            mcp=next(t for t in tools if getattr(t,"name",None)=="mcp")
            assert "search_contacts" in mcp.description and "confirm the intended email address" in mcp.description
            return self
    monkeypatch.setattr(runtime,"model_client",lambda **kwargs:Model(responses=[AIMessage(content="Please confirm the intended email address first. Nothing was sent.")]))
    async def auth(request,*,changing):return request.fixture_owner
    monkeypatch.setattr(native,"_owner",auth)
    async def run():
        db=await asyncpg.connect(DSN)
        migrations=Path(__file__).resolve().parents[1]/"agent_platform/migrations"
        try:
            for sql in ("20261122_first_party_chat.sql","20261125_first_party_request_ledger.sql","20261125_shared_artifacts.sql"):
                await db.execute((migrations/sql).read_text())
            await db.execute("ALTER TABLE dz_agent_artifacts ADD COLUMN IF NOT EXISTS editor_source bytea")
            own=await artifacts.put(db,owner=owner,name="fixture.txt",mime="text/plain",data=b"PRIVATE_FILE_BODY_123")
            foreign=await artifacts.put(db,owner=other,name="foreign.txt",mime="text/plain",data=b"PRIVATE_OTHER_BODY_456")
            async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
                await saver.setup()
                request=SimpleNamespace(headers={"x-dz-client-surface":"web"},cookies={"__Host-dz_identity":uuid4().hex},
                    fixture_owner=owner,app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=saver),
                        mcp_connections=Manager(),http=None)))
                prompt="Please email this file to my dad. Let me review it before you send."
                with pytest.raises(HTTPException) as failure:
                    await native._chat_owned(native.ChatInput(message=prompt,request_id=uuid4(),attachment_ids=[UUID(foreign["id"])]),request,owner)
                assert failure.value.status_code==404
                result=await native._chat_owned(native.ChatInput(message=prompt,request_id=uuid4(),attachment_ids=[UUID(own["id"])]),request,owner)
                assert result["execution_telemetry"]["model_returned"]==1
                assert not result["capability_selection"]["computer_bound"]
                assert "Nothing was sent" in result["message"]
                assert "PRIVATE_FILE_BODY" not in json.dumps(result) and "PRIVATE_OTHER_BODY" not in json.dumps(result)
                assert seen==[]
                from agent_platform.harness import build_computer_harness
                class CheckpointModel(FakeMessagesListChatModel):
                    def bind_tools(self,tools,**kwargs):return self
                graph=build_computer_harness(CheckpointModel(responses=[AIMessage(content="checkpoint")]),saver)
                cid=result["conversation_id"]
                snapshot=await graph.aget_state({"configurable":{"thread_id":personal_thread(owner,cid)}})
                content=str(snapshot.values["messages"])
                assert "fixture.txt" in content and "PRIVATE_FILE_BODY" not in content and "PRIVATE_OTHER_BODY" not in content
                await saver.adelete_thread(personal_thread(owner,cid))
        finally:
            for table in ("dz_agent_artifacts","dz_execution_journal","dz_first_party_chat_requests","dz_first_party_conversations"):
                await db.execute(f"DELETE FROM {table} WHERE owner_id=ANY($1::text[])",[owner,other])
            await db.close()
    asyncio.run(run())
