"""Real database concurrency/replay check; no inference or external tool calls."""
import asyncio
import os
from pathlib import Path
from uuid import uuid4
import asyncpg
import pytest
from fastapi import HTTPException
from agent_platform import first_party_chat as native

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
        checkpoint=SimpleNamespace(checkpoint={"channel_values":{"messages":messages}})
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
            assert "private payload" not in caplog.text
            assert str(rid) in caplog.text and "invalid_arguments" in caplog.text
            await native._save_failure_evidence(owner,rid,error.value,capture)
            row=await db.fetchrow("SELECT status,response,failure_evidence FROM dz_first_party_chat_requests WHERE owner_id=$1 AND request_id=$2",owner,rid)
            assert row["status"]=="completed" and json.loads(row["response"])==recovered
            evidence=json.loads(row["failure_evidence"])
            assert evidence["failure_code"]=="invalid_arguments" and evidence["stage"]=="execution"
            assert "private payload" not in row["failure_evidence"]
            diagnostic=await db.fetchrow(FAILED_CHAT,rid)
            assert diagnostic["diagnostic_disposition"]=="recovered_incomplete" and diagnostic["failure_code"]=="invalid_arguments"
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
