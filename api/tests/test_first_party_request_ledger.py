"""No paid inference: simulate concurrent retry, replay and failed execution."""
import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from agent_platform import first_party_chat as native


class LedgerDB:
    def __init__(self):
        self.rows = {}

    async def fetchval(self, query, owner, rid, fingerprint, conversation, response=None):
        key = (owner, rid)
        if key in self.rows:
            return None
        self.rows[key] = dict(request_id=rid, fingerprint=fingerprint,
                              conversation_id=conversation, status="accepted", response=None, objective_admission=response)
        return rid

    async def fetchrow(self, query, owner, rid, *scope):
        if "dz_native_crons" in query or "dz_native_workflows" in query:
            return None
        return self.rows.get((owner, rid))

    async def execute(self, query, owner, rid, *args):
        row = self.rows[(owner, rid)]
        if "SET failure_evidence=" in query:
            if row["status"]=="uncertain" and row.get("failure_evidence") is None:
                row["failure_evidence"]=args[0]
        elif "status='completed'" in query:
            row.update(status="completed", response=args[0])
        else:
            row.update(status="uncertain")


@pytest.fixture
def ledger(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED", "1")
    db = LedgerDB()
    @asynccontextmanager
    async def connection():
        yield db
    monkeypatch.setattr(native, "_conversation_db", connection)
    monkeypatch.setattr(native, "_owner", AsyncMock(return_value="owner-a"))
    return db


def test_replay_conflict_and_owner_scope(ledger, monkeypatch):
    async def scenario():
        execution = AsyncMock(return_value={"message": "ok"})
        monkeypatch.setattr(native, "_execute_chat", execution)
        rid = uuid4()
        payload = native.ChatInput(message="hello", request_id=rid)
        first = await native.chat(payload, object())
        assert await native.chat(payload, object()) == first
        assert execution.await_count == 1
        with pytest.raises(HTTPException) as conflict:
            await native.chat(native.ChatInput(message="different", request_id=rid), object())
        assert conflict.value.status_code == 409
        assert (await native.request_status(rid, object()))["response"] == first
        monkeypatch.setattr(native, "_owner", AsyncMock(return_value="owner-b"))
        with pytest.raises(HTTPException) as unknown:
            await native.request_status(rid, object())
        assert unknown.value.status_code == 404
    asyncio.run(scenario())


def test_concurrent_and_uncertain_are_never_reexecuted(ledger, monkeypatch):
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        async def execute(*args):
            entered.set()
            await release.wait()
            raise RuntimeError("unknown external outcome")
        invocation = AsyncMock(side_effect=execute)
        monkeypatch.setattr(native, "_execute_chat", invocation)
        rid = uuid4()
        payload = native.ChatInput(message="hello", request_id=rid)
        first = asyncio.create_task(native.chat(payload, object()))
        await entered.wait()
        with pytest.raises(HTTPException) as concurrent:
            await native.chat(payload, object())
        assert concurrent.value.status_code == 409
        release.set()
        with pytest.raises(RuntimeError):
            await first
        assert (await native.request_status(rid, object()))["status"] == "uncertain"
        with pytest.raises(HTTPException) as retry:
            await native.chat(payload, object())
        assert retry.value.status_code == 409
        assert invocation.await_count == 1
    asyncio.run(scenario())


def test_computer_opt_in_binds_durable_request_fingerprint():
    from agent_platform.first_party_chat import ChatInput,_fingerprint
    from uuid import uuid4
    rid=uuid4()
    legacy=ChatInput(message="compute",request_id=rid)
    consent=ChatInput(message="compute",request_id=rid,allow_computer=True)
    assert _fingerprint(legacy)!=_fingerprint(consent)
    assert _fingerprint(legacy)==_fingerprint(ChatInput(message="compute",request_id=rid,allow_computer=False))


def test_automatic_capability_selection_is_bound_to_request_identity():
    from agent_platform.first_party_chat import ChatInput,_fingerprint
    rid=uuid4()
    legacy=ChatInput(message="Generate a chart",request_id=rid)
    auto=ChatInput(message="Generate a chart",request_id=rid,automatic_tools=True)
    assert _fingerprint(legacy)!=_fingerprint(auto)
    assert not legacy.automatic_tools and auto.automatic_tools


@pytest.mark.parametrize("prompt,expected",[
    ("Schedule a workflow to say hello in two minutes",True),
    ("Please remind me in 5 minutes",True),
    ("yo remind me in like 2 mins to check my github",True),
    ("hey, please do not schedule a workflow",False),
    ("yo explain how to schedule a workflow",False),
    ("In 2 minutes, say hello",True),
    ("Create a workflow to research this tomorrow",True),
    ("Create a recurring workflow that runs every morning at 8 AM",True),
    ("Set up a recurring task",True),
    ("when its 1:25 PM in nepal make a pdf ab0ut nepal",True),
    ("When it's 1:25 PM in Nepal, make a PDF about Nepal",True),
    ("At 16:00 UTC, generate a PDF",True),
    ("Tomorrow morning, send me a summary",True),
    ("Make a PDF about Nepal at 1:25 PM Nepal time",True),
    ("Make a PDF in 3 minutes",True),
    ("Make a PDF about Nepal now",False),
    ("What time is 1:25 PM in Nepal?",False),
    ("When the price changes, what happens?",False),
    ("Do not make a PDF at 1:25 PM",False),
    ('Summarize this quote: "At 1:25 PM, make a PDF"',False),
    ("Create a task to summarize this now",False),
    ("Explain how to schedule a workflow",False),
    ("Please do not schedule a workflow",False),
    ("Schedule a workflow only as an example",False),
    ('Summarize the quote "schedule a workflow"',False),
    ("What workflows exist?",False),
])
def test_automatic_durable_intent_is_explicit(prompt,expected):
    payload=native.ChatInput(message=prompt,request_id=uuid4())
    assert native._automatic_durable_requested(payload) is expected
    assert native._automatic_durable_requested(payload.model_copy(update={"automatic_tools":True})) is expected
    assert not native._automatic_durable_requested(payload,authority=object())
    assert not native._automatic_durable_requested(payload.model_copy(update={"interaction_modality":"voice"}))
    assert not native._automatic_durable_requested(payload.model_copy(update={"request_id":None}))


def test_automatic_schedule_reuses_exact_request_identity(ledger,monkeypatch):
    from agent_platform import native_workflows
    monkeypatch.setattr(native_workflows,"enabled",lambda:True)
    async def scenario():
        execution=AsyncMock(return_value={"message":"receipt"})
        monkeypatch.setattr(native,"_execute_chat",execution)
        payload=native.ChatInput(message="Schedule a workflow to say hello",request_id=uuid4())
        fingerprint=native._fingerprint(payload)
        result=await native.chat(payload,object())
        assert not execution.await_args.args[0].allow_durable
        assert not payload.allow_durable
        assert ledger.rows[("owner-a",payload.request_id)]["fingerprint"]==fingerprint
        assert await native.chat(payload,object())==result
        assert execution.await_count==1
    asyncio.run(scenario())


def test_explicit_legacy_flag_fails_closed_when_gate_disabled(ledger,monkeypatch):
    from agent_platform import native_workflows
    monkeypatch.setattr(native_workflows,"enabled",lambda:False)
    execution=AsyncMock()
    monkeypatch.setattr(native,"_execute_chat",execution)
    payload=native.ChatInput(message="Schedule a workflow",request_id=uuid4(),allow_durable=True)
    with pytest.raises(HTTPException) as error:
        asyncio.run(native.chat(payload,object()))
    assert error.value.status_code==503
    execution.assert_not_awaited()
    assert not ledger.rows



def test_server_automatic_tools_ignore_client_flag():
    payload=native.ChatInput(message="Compute a result",request_id=uuid4())
    assert native._server_automatic_tools(payload)
    assert native._server_automatic_tools(payload.model_copy(update={"automatic_tools":True}))
    assert not native._server_automatic_tools(payload,authority=object())
    assert not native._server_automatic_tools(payload.model_copy(update={"request_id":None}))


def test_legacy_first_party_request_gets_server_identity(ledger,monkeypatch):
    from agent_platform import native_workflows
    monkeypatch.setattr(native_workflows,"enabled",lambda:True)
    execution=AsyncMock(return_value={"message":"receipt"})
    monkeypatch.setattr(native,"_execute_chat",execution)
    payload=native.ChatInput(message="Create a workflow to say hello")
    result=asyncio.run(native.chat(payload,object()))
    effective=execution.await_args.args[0]
    assert effective.request_id is not None
    assert not effective.allow_durable
    assert native._server_automatic_tools(effective)
    assert result["request_id"]==str(effective.request_id)
    assert ledger.rows[("owner-a",effective.request_id)]["fingerprint"]==native._fingerprint(payload)
    assert payload.request_id is None


@pytest.mark.parametrize("prompt",[
    "Send me a message containing exactly DZ-TEST-C two minutes from now",
    "In two minutes, say hello",
    "Every two minutes, send me a message",
    "Explain how to schedule a workflow",
    "Do not schedule a workflow",
    "hy there",
])
def test_model_discovery_never_requires_timing_phrase_or_eager_scheduler(ledger,monkeypatch,prompt):
    from agent_platform import native_workflows
    monkeypatch.setattr(native_workflows,"enabled",lambda:False)
    execution=AsyncMock(return_value={"message":"receipt"})
    monkeypatch.setattr(native,"_execute_chat",execution)
    payload=native.ChatInput(message=prompt,request_id=uuid4())
    asyncio.run(native.chat(payload,object()))
    assert execution.await_count==1
    assert execution.await_args.args[0].message==prompt
    assert not execution.await_args.args[0].allow_durable


def test_exact_user_confirmation_is_not_prompt_pattern_admission():
    ident=uuid4()
    assert native._workflow_command("confirm workflow "+str(ident),"confirm")==ident
    assert native._workflow_command("cancel workflow "+str(ident),"cancel")==ident
    for message in ["do not confirm workflow "+str(ident),
                    '"confirm workflow '+str(ident)+'"',
                    "Explain confirm workflow "+str(ident),
                    "confirm workflow "+str(ident)+" and another",
                    "confirm workflow invalid"]:
        assert native._workflow_command(message,"confirm") is None


def test_workflow_draft_digest_scope_and_expiry():
    from copy import deepcopy
    from datetime import datetime,timezone,timedelta
    from agent_platform import native_workflows as engine
    rid,cid=uuid4(),uuid4()
    plan=engine.WorkflowPlan(objective="Return test",conversation_id=cid,request_id=rid,
        phases=[engine.WorkflowPhase(id="one",objective="Return DZ",expected_answer="DZ")])
    draft=native._make_workflow_draft("finite",plan)
    assert native._validate_workflow_draft(draft,rid,cid)==plan
    text=native._workflow_draft_message(draft)
    assert "nothing has been scheduled" in text
    assert "confirm workflow "+str(rid) in text
    assert "start_after_confirmation_minutes" in text
    for wrong in [uuid4(),None]:
        with pytest.raises(ValueError):
            native._validate_workflow_draft(draft,rid,wrong)
    altered=deepcopy(draft)
    altered["plan"]["objective"]="Unexpected additional action"
    with pytest.raises(ValueError,match="integrity"):
        native._validate_workflow_draft(altered,rid,cid)
    expired=deepcopy(draft)
    expired["expires_at"]=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    expired["digest"]=engine.plan_digest({k:v for k,v in expired.items() if k!="digest"})
    with pytest.raises(ValueError,match="expired"):
        native._validate_workflow_draft(expired,rid,cid)


def test_cron_draft_preserves_explicit_limits_and_unbounded_scope():
    from agent_platform import native_workflows as engine
    rid,cid=uuid4(),uuid4()
    plan=engine.WorkflowPlan(objective="Return test",conversation_id=cid,request_id=rid,
        phases=[engine.WorkflowPhase(id="one",objective="Return DZ",expected_answer="DZ")])
    cron={"expression_utc":"*/2 * * * *","max_runs":3,"days":1}
    draft=native._make_workflow_draft("cron",plan,cron)
    assert native._validate_workflow_draft(draft,rid,cid)==plan
    assert draft["cron"]==cron
    unlimited={**cron,"max_runs":None,"days":None}
    assert native._make_workflow_draft("cron",plan,unlimited)["cron"]==unlimited
    assert native._make_workflow_draft("cron",plan,{**cron,"max_runs":100})["cron"]["max_runs"]==100
    with pytest.raises(ValueError):
        native._make_workflow_draft("cron",plan,{**cron,"max_runs":0})
    with pytest.raises(ValueError):
        native._make_workflow_draft("cron",plan.model_copy(update={"allow_computer":True}),cron)


def test_unmatched_natural_language_can_prepare_without_budget_or_dispatch(monkeypatch):
    from types import SimpleNamespace
    from agent_platform import native_workflows as engine
    rid,cid=uuid4(),uuid4()
    monkeypatch.setattr(engine,"require_gate",lambda:"0.10")
    monkeypatch.setattr(engine,"verify_authority",AsyncMock())
    schedule=AsyncMock()
    budget=AsyncMock()
    monkeypatch.setattr(engine,"schedule",schedule)
    monkeypatch.setattr(engine,"create_budget",budget)
    prepare=AsyncMock(return_value={"status":"waiting_for_approval"})
    tools=engine.native_workflow_tools(owner="owner-a",session_hash="synthetic",
        conversation_id=cid,request_id=rid,attachment_ids=[],mcp_connection_ids=[],
        allow_computer=False,http=None,dispatch_allowed=False,prepare_draft=prepare)
    schedule_tool=next(t for t in tools if t.name=="schedule_workflow")
    budget.assert_not_awaited()
    result=asyncio.run(schedule_tool.coroutine(objective="Return DZ after two minutes",
        phases=[engine.DispatchPhase(id="one",objective="Return DZ",
                                     expected_answer="DZ",required_artifact_names=[])],
        runtime=SimpleNamespace(state={}),start_after_minutes=2))
    assert result["status"]=="waiting_for_approval"
    prepare.assert_awaited_once()
    assert prepare.await_args.args[0]=="finite"
    assert prepare.await_args.args[1].request_id==rid
    assert prepare.await_args.args[1].start_after_minutes==2
    schedule.assert_not_awaited()
    budget.assert_not_awaited()


def test_cron_candidate_can_prepare_without_regex_grant(monkeypatch):
    from agent_platform import native_workflows as engine
    from agent_platform import hatchet_cron as cron
    monkeypatch.setattr(cron,"require_ready",lambda:None)
    monkeypatch.setattr(engine,"verify_authority",AsyncMock())
    create=AsyncMock()
    monkeypatch.setattr(cron,"create",create)
    prepare=AsyncMock(return_value={"status":"waiting_for_approval"})
    tools=cron.tools(owner="owner-a",session_hash="synthetic",
        conversation_id=uuid4(),request_id=uuid4(),grant=None,prepare_draft=prepare)
    candidate=next(t for t in tools if t.name=="schedule_cron_workflow")
    result=asyncio.run(candidate.coroutine(objective="Return DZ every two minutes",
        phases=[engine.DispatchPhase(id="one",objective="Return DZ",
                                     expected_answer="DZ",required_artifact_names=[])],
        expression_utc="*/2 * * * *",max_runs=3,days=1))
    assert result["status"]=="waiting_for_approval"
    assert prepare.await_args.kwargs["cron"]=={"expression_utc":"*/2 * * * *","max_runs":3,"days":1}
    create.assert_not_awaited()


def test_workflow_receipts_are_projected_by_owner_and_conversation():
    from datetime import datetime, timezone
    from agent_platform import native_workflows as engine
    from agent_platform import workflow_conversation as delivery

    async def scenario():
        owner, conversation, goal = "owner-a", uuid4(), uuid4()
        report = {"answer": "PULSE-OK", "artifacts": [], "acceptance_verified": True}
        def record(sequence, digest):
            return dict(goal_id=goal, sequence=sequence, phase_id="run",
                        report=report, report_sha256=digest, state="completed",
                        objective="Pulse", created_at=datetime.now(timezone.utc))
        db = AsyncMock()
        phase_rows = [record(2, "invalid"), record(1, engine.plan_digest(report)),
                      record(0, engine.plan_digest(report))]
        db.fetch.side_effect = [phase_rows, [], phase_rows, []]
        first = await delivery.results(db, owner, conversation)
        second = await delivery.results(db, owner, conversation)
        assert [x["content"] for x in first] == ["PULSE-OK", "PULSE-OK"]
        assert [x["id"] for x in first] == [x["id"] for x in second]
        assert first[0]["id"] != first[1]["id"]
        assert all(x["conversation_id"] == str(conversation) for x in first)
        sql, scoped_owner, scoped_conversation, bound = db.fetch.await_args_list[0].args
        assert "w.owner_id=$1 AND w.conversation_id=$2" in sql
        assert (scoped_owner, scoped_conversation, bound) == (owner, conversation, 100)
        context = delivery.context_messages(first)
        assert all(x["role"] == "assistant" for x in context)
        assert [x["id"] for x in context] == [x["id"] for x in first]

    asyncio.run(scenario())


def test_scheduling_reconciliation_reports_evidence_without_replaying_or_completing():
    from agent_platform import workflow_conversation as delivery

    async def scenario():
        owner, conversation, request_id, cron = "owner-a", uuid4(), uuid4(), uuid4()
        db = AsyncMock()
        db.fetchrow.return_value = dict(id=cron, state="exhausted", provider_id=str(uuid4()),
                                        claimed_runs=3, max_runs=3)
        evidence = await delivery.scheduling_receipt(db, owner, conversation, request_id)
        assert evidence == {"kind": "cron", "id": str(cron), "state": "exhausted",
                            "claimed_runs": 3, "max_runs": 3}
        sql, *args = db.fetchrow.await_args.args
        assert "provider_id IS NOT NULL" in sql
        assert args == [owner, request_id, str(conversation)]
        db.execute.assert_not_awaited()
        db.fetchrow.side_effect = [None, None]
        assert await delivery.scheduling_receipt(db, owner, conversation, request_id) is None

    asyncio.run(scenario())


def test_workflow_failure_is_projected_in_original_conversation():
    from datetime import datetime, timezone
    from agent_platform import workflow_conversation as delivery

    async def scenario():
        owner, conversation, goal = "owner-a", uuid4(), uuid4()
        failure = dict(goal_id=goal, next_sequence=1, state="uncertain",
                       blocked_reason="chain_tool_timeout", updated_at=datetime.now(timezone.utc),
                       objective="Pulse", failure_report=None)
        db = AsyncMock()
        db.fetch.side_effect = [[], [failure], [], [failure]]
        first = await delivery.results(db, owner, conversation)
        second = await delivery.results(db, owner, conversation)
        assert len(first) == 1 and first == second
        item = first[0]
        assert item["conversation_id"] == str(conversation)
        assert item["id"] == f"workflow-result:{goal}:failure:1"
        assert item["acceptance_verified"] is False
        assert item["error_code"] == "chain_tool_timeout"
        assert "may have taken effect" in item["content"]
        sql, *args = db.fetch.await_args_list[1].args
        assert "owner_id=$1 AND conversation_id=$2" in sql
        assert args == [owner, conversation, 100]
        assert delivery.context_messages(first)[0]["role"] == "assistant"

    asyncio.run(scenario())


def test_failure_report_fallback_is_durable_without_model_authority():
    import json
    from agent_platform import workflow_conversation as delivery

    async def scenario():
        db = AsyncMock()
        goal = uuid4()
        await delivery.store_failure_reply(db, goal_id=goal, owner="owner-a",
            state="blocked", reason="chain_tool_arguments_invalid", sequence=0,
            step_id="parse", tool_name="workflow_sum", can_generate=False)
        db.execute.assert_awaited_once()
        sql, *args = db.execute.await_args.args
        assert args[:3] == [goal, "owner-a", "blocked"]
        report = json.loads(args[3])
        assert report["model_generated"] is False
        assert "parse (workflow_sum)" in report["content"]
        assert "did not complete" in report["content"]

    asyncio.run(scenario())


def test_failed_request_preserves_safe_diagnostics_and_replay_fence(ledger,monkeypatch):
    import json
    from agent_platform.run_telemetry import RunTelemetry
    from langchain_core.messages import ToolMessage
    monkeypatch.setattr(native,"_failure_evidence_ready",True)
    async def execution(*args):
        capture=native._failure_capture.get()
        collector=RunTelemetry()
        capture["collector"]=collector
        collector.on_tool_start({"name":"web_search"},"secret arguments",run_id="a")
        collector.on_tool_end(ToolMessage(name="web_search",tool_call_id="a",content="private content"),run_id="a")
        raise TimeoutError("private upstream message")
    invocation=AsyncMock(side_effect=execution)
    monkeypatch.setattr(native,"_execute_chat",invocation)
    async def scenario():
        rid=uuid4()
        payload=native.ChatInput(message="hello",request_id=rid)
        with pytest.raises(TimeoutError,match="private upstream message"):
            await native.chat(payload,object())
        row=ledger.rows["owner-a",rid]
        assert row["status"]=="uncertain" and row["response"] is None
        assert row["objective_admission"] is not None
        evidence=json.loads(row["failure_evidence"])
        assert evidence["category"]=="timeout" and evidence["stage"]=="execution"
        assert evidence["execution_telemetry"]["tool_started"]==1
        assert "private" not in str(evidence) and "secret" not in str(evidence)
        assert native._failure_capture.get() is None
        with pytest.raises(HTTPException) as retry:
            await native.chat(payload,object())
        assert retry.value.status_code==409 and invocation.await_count==1
        public=await native.request_status(rid,object())
        assert "failure_evidence" not in public
    asyncio.run(scenario())


def test_failure_evidence_write_error_does_not_mask_original(ledger,monkeypatch):
    monkeypatch.setattr(native,"_failure_evidence_ready",True)
    original=ledger.execute
    async def failing(query,*args):
        if "SET failure_evidence=" in query:
            raise RuntimeError("telemetry unavailable")
        return await original(query,*args)
    monkeypatch.setattr(ledger,"execute",failing)
    monkeypatch.setattr(native,"_execute_chat",AsyncMock(side_effect=TimeoutError("original")))
    async def scenario():
        rid=uuid4()
        with pytest.raises(TimeoutError,match="original"):
            await native.chat(native.ChatInput(message="hello",request_id=rid),object())
        assert ledger.rows["owner-a",rid]["status"]=="uncertain"
        assert native._failure_capture.get() is None
    asyncio.run(scenario())


def test_browser_ack_is_owner_scoped_completed_and_idempotent(ledger,monkeypatch):
    from datetime import datetime, timezone
    received=datetime.now(timezone.utc)
    async def scenario():
        rid=uuid4()
        calls=[]
        async def update(sql,owner,request_id,*args):
            assert "owner_id=$1 AND request_id=$2 AND status='completed'" in sql
            if args:
                assert "client_delivery_metrics=coalesce" in sql
                assert json.loads(args[0])=={"first_event_ms":5,"first_delta_ms":12,"result_received_ms":25,"applied_ms":30,"visible_at_apply":True}
            assert "coalesce(client_received_at,now())" in sql
            assert "updated_at" not in sql
            calls.append((owner,request_id))
            return received if owner=="owner-a" and request_id==rid else None
        monkeypatch.setattr(ledger,"fetchval",update)
        assert await native.acknowledge_delivery(rid,object())=={"recorded":True}
        assert await native.acknowledge_delivery(rid,object())=={"recorded":True}
        import json
        assert await native.acknowledge_delivery(rid,object(),native.DeliveryMetrics(first_event_ms=5,first_delta_ms=12,result_received_ms=25,applied_ms=30,visible_at_apply=True))=={"recorded":True}
        assert len(calls)==3
        with pytest.raises(HTTPException) as invalid:
            await native.acknowledge_delivery(rid,object(),native.DeliveryMetrics(first_delta_ms=40,applied_ms=30))
        assert invalid.value.status_code==422
        with pytest.raises(HTTPException) as invalid_result:
            await native.acknowledge_delivery(rid,object(),native.DeliveryMetrics(first_event_ms=20,result_received_ms=10,applied_ms=30))
        assert invalid_result.value.status_code==422
        assert native._owner.await_args.kwargs["changing"] is True
        monkeypatch.setattr(native,"_owner",AsyncMock(return_value="owner-b"))
        with pytest.raises(HTTPException) as wrong_owner:
            await native.acknowledge_delivery(rid,object())
        assert wrong_owner.value.status_code==404
    asyncio.run(scenario())


def test_crash_recovery_checkpoint_is_exact_and_latest():
    from uuid import uuid4
    from langchain_core.messages import HumanMessage,AIMessage
    from agent_platform.first_party_chat import checkpoint_turn_id,recoverable_checkpoint_turn
    rid=uuid4()
    turn=HumanMessage(content="Create a report",id=checkpoint_turn_id(rid))
    state={"messages":[HumanMessage(content="Old"),turn,AIMessage(content="Partial result")]}
    assert recoverable_checkpoint_turn(state,rid)["messages"][0]==turn
    assert recoverable_checkpoint_turn(state,uuid4()) is None
    assert recoverable_checkpoint_turn({"messages":[*state["messages"],HumanMessage(content="New")]},rid) is None
    assert recoverable_checkpoint_turn({"messages":[turn,turn]},rid) is None


def test_foreground_contract_keeps_router_aliases_and_worker_imports():
    from agent_platform import first_party_chat, foreground_recovery, foreground_request_contract

    for name in ("_ledger_response", "admitted_objective", "admission_recovery_fields",
                 "checkpoint_turn_id", "recoverable_checkpoint_turn",
                 "checkpoint_recovery_objective", "checkpoint_video_quality"):
        assert getattr(first_party_chat, name) is getattr(foreground_request_contract, name)
    for name in ("admission_recovery_fields", "recoverable_checkpoint_turn", "checkpoint_recovery_objective"):
        assert getattr(foreground_recovery, name) is getattr(foreground_request_contract, name)


def test_incomplete_receipt_continuation_restores_exact_request():
    from uuid import uuid4
    from agent_platform.first_party_chat import _restore_ledger_answers
    rid=uuid4()
    rows=[{"role":"user","content":"Work","_history_turn_id":"turn"}]
    receipts=[{"request_id":rid,"history_turn_id":"turn","message":"Recovered",
               "response_status":"incomplete","recovery_requires_reconciliation":"true"}]
    restored=_restore_ledger_answers(rows,receipts)
    assert restored[-1]["widget_request_id"]==str(rid)
    assert restored[-1]["continuation_available"] is True
    assert restored[-1]["recovery_requires_reconciliation"] is True


def test_recovery_maintenance_leases_candidates_and_never_dispatches(monkeypatch):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from uuid import uuid4
    from agent_platform import first_party_chat as chat
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","1")
    rid,cid=uuid4(),uuid4()
    row={"owner_id":"owner","request_id":rid,"conversation_id":cid,"status":"uncertain","cancel_requested":False}
    calls=[]
    class DB:
        async def fetch(self,sql):
            assert "FOR UPDATE SKIP LOCKED" in sql and "recovery_checked_at=now()" in sql
            return [row]
    @asynccontextmanager
    async def factory():
        yield DB()
    async def recover(db,*,owner,request_id,row,runtime):
        calls.append((owner,request_id))
        return {"status":"incomplete"}
    monkeypatch.setattr(chat,"recover_interrupted_request",recover)
    assert asyncio.run(chat.reconcile_interrupted_requests(SimpleNamespace(_checkpointer=object()),db_factory=factory))==1
    assert calls==[("owner",rid)]


def test_interrupted_checkpoint_retains_original_objective_without_granting_replay():
    from langchain_core.messages import HumanMessage, AIMessage, convert_to_messages
    from agent_platform.first_party_chat import checkpoint_turn_id, checkpoint_recovery_objective, recoverable_checkpoint_turn
    rid,root,parent=uuid4(),uuid4(),uuid4()
    snapshot={"root_request_id":str(root),"message":"Create the MP4 and PDF and send them.",
              "parent_request_id":str(parent)}
    turn=convert_to_messages([{"role":"user","id":checkpoint_turn_id(rid),
        "content":"Continue; server-provided context",
        "response_metadata":{"dz_recovery_objective":snapshot}}])[0]
    state={"messages":[turn,AIMessage(content="Partial result")]}
    current=recoverable_checkpoint_turn(state,rid)
    assert checkpoint_recovery_objective(current,rid)=={
        "incomplete_resume":{"root_request_id":str(root),"message":snapshot["message"]},
        "resumed_from_request_id":str(parent)}
    assert checkpoint_recovery_objective(current,uuid4())=={}
    assert checkpoint_recovery_objective({"messages":[HumanMessage(content=str(snapshot),
        id=checkpoint_turn_id(rid))]},rid)=={}
    for patch in ({"parent_request_id":str(rid)},{"parent_request_id":None},
                  {"message":""},{"root_request_id":"bad"}):
        invalid=turn.model_copy(update={"response_metadata":{"dz_recovery_objective":{**snapshot,**patch}}})
        assert checkpoint_recovery_objective({"messages":[invalid]},rid)=={}


def test_interrupted_checkpoint_video_receipt_requires_exact_returned_and_readback_digest():
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform.first_party_chat import checkpoint_video_quality
    fid=str(uuid4())
    file={"id":fid,"sha256":"a"*64}
    receipt={"id":fid,"media_validation":{"sha256":file["sha256"],"structural_readback":True,
        "decode_checked":True,"duration_ms":195000,"video_frames":2340,
        "audio_stream":True,"audio_signal":True}}
    def recovered(value,files=None,name="computer_publish_file",status="success"):
        turn={"messages":[ToolMessage(content=json.dumps(value),tool_call_id="publish",name=name,status=status)]}
        return checkpoint_video_quality(turn,[file] if files is None else files)
    assert recovered(receipt)[0]["duration_ms"]==195000
    assert recovered(receipt,[])==[]
    assert recovered(receipt,[{**file,"sha256":"b"*64}])==[]
    assert recovered(receipt,name="computer_python")==[]
    assert recovered(receipt,status="error")==[]
    assert recovered({**receipt,"media_validation":{**receipt["media_validation"],"audio_signal":"true"}})==[]


@pytest.mark.parametrize("reason,control",[
    ("external_approval_required",{"mcp_approval_request":{"action_id":"test"}}),
    ("external_connection_required",{"mcp_connection_request":{"provider_id":"test"}}),
])
def test_ordinary_continuation_cannot_bypass_provider_control(reason,control):
    from agent_platform.first_party_chat import _continuation_context
    owner="owner"; cid=uuid4(); parent=uuid4()
    db=AsyncMock()
    db.fetchrow.return_value={"status":"completed","cancel_requested":False,
        "response":{"status":"incomplete","termination_reason":reason,**control}}
    with pytest.raises(HTTPException) as blocked:
        asyncio.run(_continuation_context(db,owner=owner,conversation_id=cid,previous_id=parent,selected=[]))
    assert blocked.value.status_code==409
    db.fetch.assert_not_awaited()


def test_recovered_artifact_quality_survives_delivery_only_continuation():
    from agent_platform.first_party_chat import reconciled_artifact_quality
    fid=str(uuid4()); digest="a"*64
    recovered={"id":fid,"sha256":digest}
    quality={fid:{"sha256":digest,"decode_checked":True,"video_frames":100}}
    assert reconciled_artifact_quality([recovered,recovered],quality)==[{"id":fid,**quality[fid]}]
    assert reconciled_artifact_quality([{**recovered,"sha256":"b"*64}],quality)==[]
    assert reconciled_artifact_quality([],quality)==[]


def test_objective_admission_is_original_and_private():
    from agent_platform.first_party_chat import admitted_objective, admission_recovery_fields, _ledger_response
    root,child=uuid4(),uuid4()
    objective=admitted_objective(root,"Create a report and send it")
    next_objective=admitted_objective(child,"Continue",parent=root,previous={"objective_admission":objective})
    assert next_objective=={**objective,"parent_request_id":str(root)}
    assert admission_recovery_fields(next_objective,child)["incomplete_resume"]=={"root_request_id":str(root),"message":objective["message"]}
    assert admission_recovery_fields(objective,child)=={}
    assert admitted_objective(child,"Continue",parent=root,previous={}) is None
    ledger={"request_id":child,"conversation_id":uuid4(),"status":"completed","response":{"message":"ok","objective_admission":next_objective}}
    assert _ledger_response(ledger)["response"]=={"message":"ok"}


def test_missing_checkpoint_recovery_is_not_permission_to_dispatch():
    from agent_platform.first_party_chat import _continuation_context
    db=AsyncMock()
    db.fetchrow.return_value={"status":"completed","cancel_requested":False,
        "response":{"status":"incomplete","recovery_blocked":True}}
    with pytest.raises(HTTPException) as blocked:
        asyncio.run(_continuation_context(db,owner="owner",conversation_id=uuid4(),previous_id=uuid4(),selected=[]))
    assert blocked.value.status_code==409
    db.fetch.assert_not_awaited()


def test_artifact_delivery_links_exact_readback_digests():
    from agent_platform.execution_contract import artifact_delivery_evidence
    req={"format":"pdf"}
    file={"id":str(uuid4()),"filename":"report.pdf","sha256":"a"*64}
    report=artifact_delivery_evidence([req],[file,file,{"id":"bad","filename":"draft.pdf","sha256":"bad"}])
    assert report["bindings"]==[{"requirement":req,"artifacts":[{"id":file["id"],"sha256":file["sha256"]}]}]
    assert artifact_delivery_evidence([req],[])["missing"]==[req]


def test_foreground_recovery_exact_operations_and_stable_successor():
    from langchain_core.messages import HumanMessage,AIMessage,ToolMessage
    from agent_platform.foreground_recovery import exact_operations,child_id
    parent=uuid4()
    call={"name":"read_file","args":{"file_path":"/workspace/a"},"id":"call-one"}
    ai=AIMessage(content="",tool_calls=[call])
    result=ToolMessage(content="text",name="read_file",tool_call_id="call-one",status="success")
    assert exact_operations([HumanMessage(content="work"),ai,result])[0][3]==result
    assert exact_operations([HumanMessage(content="work"),ai])[0][3] is None
    with pytest.raises(ValueError):exact_operations([HumanMessage(content="work"),ai,result,result])
    with pytest.raises(ValueError):exact_operations([HumanMessage(content="work"),ai,ToolMessage(content="x",name="other",tool_call_id="call-one")])
    assert child_id(parent)==child_id(parent) and child_id(parent)!=child_id(uuid4())


def test_foreground_recovery_blocks_unknown_and_external_writes(monkeypatch):
    from langchain_core.messages import HumanMessage,AIMessage,ToolMessage
    from agent_platform.foreground_recovery import reconcile_operations
    parent,root,cid=uuid4(),uuid4(),uuid4()
    db=AsyncMock(); authorize=AsyncMock()
    async def check(name,receipt=None):
        messages=[HumanMessage(content="work"),AIMessage(content="",tool_calls=[{"name":name,"args":{},"id":"one"}])]
        if receipt is not None:messages.append(receipt)
        return await reconcile_operations(db,owner="owner",parent=parent,root=root,cid=cid,current={"messages":messages},authorize=authorize)
    assert asyncio.run(check("read_file"))["state"]=="safe"
    assert asyncio.run(check("prepare_mcp_action"))["state"]=="blocked"
    assert asyncio.run(check("computer_shell"))["state"]=="blocked"
    returned=ToolMessage(content="{}",name="invoke_tool",tool_call_id="one",status="success")
    assert asyncio.run(check("invoke_tool",returned))["state"]=="blocked"


def test_foreground_recovery_rejects_capability_expansion_before_admission():
    from agent_platform.first_party_chat import _chat_owned,ChatInput
    from agent_platform.foreground_recovery import child_id
    parent=uuid4(); authorize=AsyncMock()
    payload=ChatInput(message="work",conversation_id=uuid4(),request_id=child_id(parent),resume_incomplete_request_id=parent,allow_computer=True)
    with pytest.raises(HTTPException) as denied:asyncio.run(_chat_owned(payload,object(),"owner",recovery_authority=authorize))
    assert denied.value.status_code==403
    authorize.assert_not_awaited()


def test_recovery_mcp_exact_identity_never_reissues_mutation():
    from agent_platform.foreground_recovery import prior_action_decision
    payload={"connection_id":"a","policy":{"tool":"send"},"arguments":{"to":"recipient"}}
    done={"state":"completed"}; uncertain={"state":"executing"}
    assert prior_action_decision(payload,[(done,payload)])==("reuse",done)
    assert prior_action_decision(payload,[(uncertain,payload)])[0]=="blocked"
    different={**payload,"arguments":{"to":"other"}}
    assert prior_action_decision(different,[(done,payload)])[0]=="review"
    assert prior_action_decision(different,[(uncertain,payload)])[0]=="blocked"
    assert prior_action_decision(payload,[])[0]=="new"


def test_recovery_workspace_receipt_is_bound_to_plan_and_verification_context():
    from agent_platform.foreground_recovery import prior_action_decision
    done={"state":"completed"}
    original={"connection_id":"a","policy":{"tool":"create"},"arguments":{"name":"Report"},
              "operation_key":"workspace-create","workspace_plan_digest":"a"*64}
    assert prior_action_decision(original,[(done,original)])==("reuse",done)
    changed={**original,"workspace_plan_digest":"b"*64}
    assert prior_action_decision(changed,[(done,original)])[0]=="review"
    populate={**original,"operation_key":"workspace-populate","arguments":{"id":"doc"}}
    assert prior_action_decision(populate,[(done,original)])[0]=="new"
    assert prior_action_decision({**populate,"workspace_plan_digest":"b"*64},
                                 [(done,original)])[0]=="review"
    read={"connection_id":"a","policy":{"tool":"export","provider_read":True},
          "arguments":{"id":"doc"},"workspace_read_context":"c"*64,
          "workspace_preview_run_id":"run-one"}
    assert prior_action_decision(read,[(done,read)],provider_read=True)==("reuse",done)
    for changed_read in ({**read,"workspace_read_context":"d"*64},
                         {**read,"workspace_preview_run_id":"run-two"}):
        assert prior_action_decision(changed_read,[(done,read)],provider_read=True)==("new",None)


def test_recovery_capability_scope_uses_server_snapshot_only():
    from agent_platform.foreground_recovery import frozen_scope
    root=uuid4()
    scope=frozen_scope({"payload":{"allow_computer":True,"allow_media":True}},root,[root])
    assert not scope["computer"] and not scope["media"] and not scope["selected"]
    scope=frozen_scope({"recovery_scope":{"selected":["a"],"automatic":["a","b"],
        "public":["p"],"computer":True,"media":True,"computer_isolated":True}},root,[root])
    assert scope["selected"]==["a"] and scope["automatic"]==["b"]
    assert scope["computer"] and scope["media"] and scope["computer_isolated"]


def test_recovery_waits_for_confirmed_isolated_computer_cleanup():
    from langchain_core.messages import HumanMessage,AIMessage,ToolMessage
    from agent_platform.foreground_recovery import reconcile_operations,frozen_scope
    parent=uuid4(); cid=uuid4()
    scope=frozen_scope({"recovery_scope":{"computer":True,"computer_isolated":True}},parent,[parent])
    messages=[HumanMessage(content="work"),AIMessage(content="",tool_calls=[
        {"name":"computer_shell","args":{"command":"pwd"},"id":"one"}]),
        ToolMessage(content='{"ok":true}',name="computer_shell",tool_call_id="one",status="success")]
    db=AsyncMock()
    async def run(state):
        db.fetch.return_value=[{"state":state}]
        return await reconcile_operations(db,owner="owner",parent=parent,root=parent,cid=cid,
            current={"messages":messages},authorize=AsyncMock(),scope=scope)
    assert asyncio.run(run("uncertain"))["state"]=="waiting"
    assert asyncio.run(run("destroyed"))["state"]=="safe"


def test_recovery_artifact_access_is_exact_owner_run_and_lineage():
    from agent_platform import artifacts
    from agent_platform.foreground_recovery import active_scope
    owner="owner"; parent=uuid4(); child=uuid4(); cid=uuid4(); fid=uuid4()
    db=AsyncMock()
    async def check(sql,*args):
        if "JOIN dz_first_party_chat_requests p" not in sql:return False
        assert args==(owner,fid,child,cid,[parent])
        return True
    db.fetchval.side_effect=check
    async def exercise():
        token=active_scope.set({"owner":owner,"successor":str(child),"conversation_id":str(cid),"origins":[str(parent)]})
        try:
            await artifacts.require_run_artifact(db,owner=owner,file_id=fid,selected_ids=[],run_id=child)
            with pytest.raises(PermissionError):
                await artifacts.require_run_artifact(db,owner="other",file_id=fid,selected_ids=[],run_id=child)
            with pytest.raises(PermissionError):
                await artifacts.require_run_artifact(db,owner=owner,file_id=fid,selected_ids=[],run_id=uuid4())
        finally:active_scope.reset(token)
    asyncio.run(exercise())


def test_recovery_connection_control_only_adds_exact_authorized_account():
    from agent_platform.foreground_recovery import verify_connection_control,frozen_scope
    root=uuid4(); scope=frozen_scope({},root,[root])
    manager=AsyncMock()
    manager.list_connections.return_value=[{"provider_id":"gmail","connection_id":"a","status":"active","automatic_chat":True},
        {"provider_id":"github","connection_id":"b","status":"active","automatic_chat":True}]
    assert asyncio.run(verify_connection_control(manager,"owner",{"provider_id":"gmail","mode":"connect"},scope))
    assert scope["automatic"]==["a"]
    assert not asyncio.run(verify_connection_control(manager,"owner",{"provider_id":"github","mode":"enable","connection_id":"wrong"},scope))
    assert scope["automatic"]==["a"]


def test_interrupted_native_quality_is_digest_bound():
    import json
    from langchain_core.messages import ToolMessage
    from agent_platform.first_party_chat import checkpoint_video_quality
    fid=str(uuid4()); sha="a"*64
    quality={"format":"docx","structural_readback":True,"sha256":sha,"words":300,"tables":2,"semantic_verified":True}
    result={"id":fid,"sha256":sha,"quality_evidence":quality}
    message=ToolMessage(content=json.dumps(result),name="create_document_artifact",tool_call_id="one",status="success")
    recovered=checkpoint_video_quality({"messages":[message]},[{"id":fid,"sha256":sha}])
    assert recovered[0]["words"]==300 and recovered[0]["tables"]==2 and recovered[0]["semantic_verified"] is False
    assert checkpoint_video_quality({"messages":[message]},[{"id":fid,"sha256":"b"*64}])==[]


def test_personal_filesystem_recovery_distinguishes_cleanup_return_and_effect():
    from agent_platform.foreground_recovery import personal_process_identity,personal_process_state
    backend="namespace:"+"a"*32
    args={"path":"report.txt","content":"hello"}
    identity=personal_process_identity("computer_write_file",args)
    assert identity and identity!=personal_process_identity("computer_write_file",{**args,"content":"changed"})
    assert personal_process_identity("computer_shell",{"command":"pwd"}) is not None
    assert personal_process_identity("computer_publish_file",{}) is None
    row={"runtime_backend":backend,"state":"destroyed","dispatch_started":True,
        "foreground_return_sha256":None,"foreground_effect_sha256":None,"foreground_readonly":False}
    assert personal_process_state([row],backend)=="blocked"
    assert personal_process_state([{**row,"state":"uncertain"}],backend)=="waiting"
    assert personal_process_state([{**row,"foreground_readonly":True}],backend)=="safe"
    assert personal_process_state([{**row,"foreground_effect_sha256":"a"*64}],backend)=="safe"
    assert personal_process_state([{**row,"foreground_return_sha256":"b"*64}],backend)=="safe"
    assert personal_process_state([{**row,"foreground_return_sha256":"b"*64}],"other")=="blocked"


def test_personal_filesystem_scope_never_inferred_from_client_flags():
    from agent_platform.foreground_recovery import frozen_scope
    root=uuid4()
    scope=frozen_scope({"payload":{"allow_computer":True,"allow_durable":True}},root,[root])
    assert not scope["computer_persistent"] and not scope["durable"]
    scope=frozen_scope({"recovery_scope":{"computer":True,"computer_persistent":True,
        "computer_backend":"namespace:"+"a"*32,"durable":True}},root,[root])
    assert scope["computer_persistent"] and scope["durable"]
    assert scope["computer_backend"]=="namespace:"+"a"*32


def test_recovery_workflow_claim_is_exact_and_single_kind():
    from agent_platform.foreground_recovery import claim_workflow_activation
    import json
    root,cid=uuid4(),uuid4()
    db=AsyncMock()
    db.fetchval.return_value=root
    async def run():
        await claim_workflow_activation(db,owner="owner",cid=cid,root=root,
            kind="finite",target=root,mode="create")
        args=db.fetchval.await_args.args
        assert args[1:4]==("owner",root,cid)
        assert json.loads(args[4])=={"kind":"finite","target":str(root),"mode":"create"}
        db.fetchval.return_value=None
        with pytest.raises(PermissionError):
            await claim_workflow_activation(db,owner="owner",cid=cid,root=root,
                kind="cron",target=root,mode="create")
    asyncio.run(run())


@pytest.mark.parametrize("kind,observed,expected",[
    ("finite","active","settled"),("cron","active","settled"),("event","draft","settled"),
    ("finite","uncertain","blocked"),("cron","preparing","blocked"),("event","revoked","blocked"),
    ("finite",None,"not_dispatched"),("cron",None,"not_dispatched")])
def test_recovery_reads_scheduler_ledger_without_redispatch(kind,observed,expected):
    from agent_platform.foreground_recovery import workflow_recovery_state
    from agent_platform.native_workflows import objective_id
    root,cid=uuid4(),uuid4()
    db=AsyncMock()
    claim={"kind":kind,"target":str(root),"mode":"draft" if kind=="event" else "create"}
    db.fetch.return_value=[{"workflow_recovery_claim":claim,"workflow_recovery_draft":None}]
    db.fetchval.return_value=True
    db.fetchrow.return_value={"state":observed,"plan":{"conversation_id":str(cid)}} if observed else None
    result=asyncio.run(workflow_recovery_state(db,owner="owner",cid=cid,root=root,origins=[root]))
    assert result["state"]==expected
    assert db.fetchrow.await_args.args[1:]==("owner",objective_id("owner",root))
    db.execute.assert_not_awaited()


def test_recovery_workflow_requires_original_conversation():
    from agent_platform.foreground_recovery import workflow_recovery_state
    root,cid=uuid4(),uuid4()
    db=AsyncMock()
    db.fetch.return_value=[{"workflow_recovery_claim":{"kind":"event","target":str(root),"mode":"draft"},
        "workflow_recovery_draft":None}]
    db.fetchval.return_value=True
    db.fetchrow.return_value={"state":"active","plan":{"conversation_id":str(uuid4())}}
    assert asyncio.run(workflow_recovery_state(db,owner="owner",cid=cid,root=root,origins=[root]))["state"]=="blocked"


def test_admitted_request_trace_preserves_scope_and_no_replay(ledger,monkeypatch):
    from agent_platform import execution_journal as journal
    from agent_platform.request_trace import trace_context
    monkeypatch.setenv("DRAGONZPYDER_STRUCTURED_TRACE_ENABLED","1")
    captured=[]
    class Scope:
        collector=None
        async def close(self,outcome):
            captured.extend(self.collector.trace.rows())
    async def begin(*args,**kwargs):
        return Scope()
    monkeypatch.setattr(journal,"begin",begin)
    invocations=[]
    async def execute(payload,*args,**kwargs):
        collector=native._failure_capture.get()["collector"]
        assert trace_context.get() is collector.trace
        collector.trace_record("representation_prepared","returned",metadata={"message_bytes":17})
        invocations.append(payload.request_id)
        return {"status":"completed","answer":"Fixture answer","objective_verified":False}
    monkeypatch.setattr(native,"_execute_chat",execute)
    async def run():
        rid=uuid4()
        payload=native.ChatInput(message="PRIVATE TRACE INPUT",request_id=rid)
        from types import SimpleNamespace
        from agent_platform.request_trace import TraceEvents
        ingress=TraceEvents()
        ingress.lifecycle("api_ingress","attempted")
        await native.chat(payload,SimpleNamespace(state=SimpleNamespace(dz_ingress_trace=ingress)))
        await native.chat(payload,object()) # durable readback, no second dispatch
        assert invocations==[rid] and trace_context.get() is None
        assert [row["stage"] for row in captured]==[
            "api_ingress","request_parsed","request_authentication","request_preflight","request_ledger_reservation","journal_initialization",
            "request_admission","representation_prepared","objective_outcome","ledger_persistence","response_ready","scope_final"]
        assert all(row["duration_ms"] is not None for row in captured if row["stage"] in {"request_authentication","request_preflight","request_ledger_reservation","journal_initialization","ledger_persistence"})
        assert captured[8]["metadata"]=={"status":"completed","objective_verified":False}
        assert "PRIVATE TRACE INPUT" not in str(captured)
    asyncio.run(run())
