"""Offline common event layer tests; live Hatchet qualification is separate."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import json

import pytest
from fastapi import HTTPException

from agent_platform import hatchet_library_events as event
from agent_platform import native_workflows as native
from agent_platform import event_registry as registry
from agent_platform.execution_contract import explicit_library_event_intent


def test_old_pdf_intent_does_not_activate_directly():
    from agent_platform.first_party_chat import ChatInput,_automatic_durable_requested
    prompt="if I get a pdf in my library send me a pptx saying I g0t it"
    assert explicit_library_event_intent(prompt)
    assert not _automatic_durable_requested(ChatInput(message=prompt,request_id=uuid4()))


def test_catalogue_and_typed_filters():
    events={x["type"] for x in registry.discover()}
    assert {"library.file.uploaded","library.file.generated","library.file.deleted","memory.created","memory.deleted","chat.request.completed","workflow.completed","workflow.failed"}<=events
    assert registry.discover("nonexistent") == []
    data={"content_type":"application/pdf","size":101,"pdf_header":True}
    filters=[{"field":"content_type","op":"eq","value":"application/pdf"},
             {"field":"size","op":"gt","value":100},{"field":"pdf_header","op":"eq","value":True}]
    assert registry.matches("library.file.uploaded",data,filters)
    assert not registry.matches("library.file.uploaded",{**data,"pdf_header":False},filters)
    for bad in ([{"field":"owner_id","op":"eq","value":"other"}],
                [{"field":"size","op":"gt","value":True}],
                [{"field":"content_type","op":"gt","value":"pdf"}]):
        with pytest.raises(ValueError):
            registry.validate_filters("library.file.uploaded",bad)
    with pytest.raises(ValueError):
        registry.validate_data("library.file.uploaded",{**data,"secret":"no"})
    with pytest.raises(ValueError):
        registry.validate_filters("identity.password.changed",[])


def test_confirmation_bound_to_literal_user_command():
    sid=uuid4()
    assert event.confirmation_id("confirm event workflow "+str(sid))==sid
    for text in ["Do not confirm event workflow "+str(sid),'"confirm event workflow '+str(sid)+'"',
                 "Explain confirm event workflow "+str(sid),"confirm event workflow invalid"]:
        assert event.confirmation_id(text) is None


def test_publisher_scopes_event_by_owner_and_type(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    fid=uuid4()
    info={"id":str(fid),"direction":"upload","filename":"private.pdf","content_type":"application/pdf","size":123}
    db=SimpleNamespace(execute=AsyncMock(),fetchval=AsyncMock())
    asyncio.run(event.record_upload(db,info,b"%PDF-1.7",owner="owner-a"))
    sql,eid,owner,kind,subject,data,lineage=db.fetchval.await_args.args
    assert lineage==[]
    assert owner=="owner-a" and kind=="library.file.uploaded" and subject==fid
    assert eid==event.event_identity(owner,kind,subject)
    assert eid!=event.event_identity("owner-b",kind,subject)
    assert json.loads(data)=={"content_type":"application/pdf","size":123,"pdf_header":True}
    assert "owner_id=$2" in sql and "event_type=$3" in sql and "state='active'" in sql
    assert "ON CONFLICT DO NOTHING" in sql
    asyncio.run(event.record_upload(db,{**info,"direction":"generated"},b"%PDF-1.7",owner=owner))
    assert db.fetchval.await_count==1
    asyncio.run(event.record_generated(db,{**info,"direction":"generated"},owner=owner))
    assert db.fetchval.await_args.args[3]=="library.file.generated"


def test_appearance_event_occurrences_and_privacy(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    db=SimpleNamespace(execute=AsyncMock(),fetchval=AsyncMock())
    async def run():
        await event.record_appearance_change(db,owner="owner-a",revision=1)
        first=db.fetchval.await_args.args
        assert first[2:4]==("owner-a","user.session.surface.ui.changed")
        assert json.loads(first[-2])=={"revision":1}
        await event.record_appearance_change(db,owner="owner-a",revision=1)
        assert db.fetchval.await_args.args[1]==first[1]
        await event.record_appearance_change(db,owner="owner-a",revision=2)
        second=db.fetchval.await_args.args
        assert second[1]!=first[1] and second[4]==first[4]
        await event.record_appearance_change(db,owner="owner-b",revision=1)
        assert db.fetchval.await_args.args[1]!=first[1]
        assert db.fetchval.await_args.args[4]!=first[4]
        with pytest.raises(ValueError):
            await event.record_appearance_change(db,owner="owner-a",revision=True)
    asyncio.run(run())
    assert registry.discover("appearance")[0]["type"]=="user.session.surface.ui.changed"
    assert registry.matches("user.session.surface.ui.changed",{"revision":2},
                            [{"field":"revision","op":"gte","value":2}])


@pytest.mark.parametrize("lost_ack",[False,True])
def test_outbox_dispatches_existing_typed_native_event_task(monkeypatch,caplog,lost_ack):
    monkeypatch.setattr(event,"ready",lambda:True)
    eid=uuid4()
    db=SimpleNamespace(fetch=AsyncMock(return_value=[{"event_id":eid}]),execute=AsyncMock())
    @asynccontextmanager
    async def factory():
        yield db
    monkeypatch.setattr(native,"_conversation_db",factory)
    import hatchet_sdk
    submit=AsyncMock(side_effect=RuntimeError("synthetic secret-bearing SDK failure") if lost_ack else None)
    class FakeHatchet:
        def task(self, **config):
            assert config["name"]=="dragonzpyder-native-event"
            assert config["input_validator"] is event.EventWake
            assert config["on_events"]==[event.EVENT_KEY]  # Existing ingress compatibility.
            return lambda _: SimpleNamespace(aio_run_no_wait=submit)
    monkeypatch.setattr(hatchet_sdk,"Hatchet",FakeHatchet)
    assert asyncio.run(event.flush_outbox(eid))==(0 if lost_ack else 1)
    submit.assert_awaited_once_with(input=event.EventWake(event_id=eid))
    assert "NOT dispatch_done" in db.fetch.await_args.args[0]
    if lost_ack:
        db.execute.assert_not_awaited()  # No send receipt; durable retry remains due.
        assert str(eid) in caplog.text and "RuntimeError" in caplog.text
        assert "synthetic secret-bearing SDK failure" not in caplog.text
    else:
        assert "SET sent_at=now()" in db.execute.await_args.args[0]
        assert db.execute.await_args.args[1]==eid


def test_dispatch_filters_owner_scope_and_atomic_claim(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    eid,wid=uuid4(),uuid4()
    plan=native.WorkflowPlan(objective="Create acknowledgement",request_id=uuid4(),conversation_id=uuid4(),
         phases=[native.WorkflowPhase(id="ack",objective="Say hello",expected_answer="hello")])
    now=datetime.now(timezone.utc)
    kind="library.file.uploaded"
    row={"id":wid,"owner_id":"owner-a","session_hash":"session","plan":native.validate_plan(plan),
         "filters":[{"field":"pdf_header","op":"eq","value":True}],"include_event_file":False,"expires_at":None}
    class DB:
        claimed=False
        is_pdf=False
        lineage=[]
        async def fetchrow(self,sql,*args):
            assert "dz_event_outbox" in sql and args==(eid,)
            return {"owner_id":"owner-a","created_at":now,"event_type":kind,"subject":eid,"event_lineage":self.lineage,
                    "data":{"content_type":"application/pdf","size":123,"pdf_header":self.is_pdf}}
        async def fetch(self,sql,*args):
            assert args==("owner-a",kind,now)
            assert "owner_id=$1" in sql and "state='active'" in sql and "activated_at<=$3" in sql
            return [row]
        async def fetchval(self,sql,*args):
            assert "state='active'" in sql and args[-1]=="owner-a"
            if self.claimed:
                return None
            self.claimed=True
            return wid
        async def execute(self,sql,*args):
            pass
        @asynccontextmanager
        async def transaction(self):
            yield
    db=DB()
    @asynccontextmanager
    async def factory():
        yield db
    monkeypatch.setattr(native,"_conversation_db",factory)
    monkeypatch.setattr(native,"verify_authority",AsyncMock())
    schedule=AsyncMock(return_value={"state":"scheduled"})
    monkeypatch.setattr(native,"schedule",schedule)
    assert asyncio.run(event.dispatch(eid,None))=={"state":"processed","scheduled":0}
    schedule.assert_not_awaited()
    db.is_pdf=True
    db.lineage=[wid]
    assert asyncio.run(event.dispatch(eid,None))=={"state":"processed","scheduled":0}
    schedule.assert_not_awaited()
    db.lineage=[]
    assert asyncio.run(event.dispatch(eid,None))=={"state":"processed","scheduled":1}
    assert asyncio.run(event.dispatch(eid,None))=={"state":"processed","scheduled":0}
    assert schedule.await_count==1
    assert schedule.await_args.kwargs["owner"]=="owner-a"
    assert schedule.await_args.kwargs["trigger_fired"] is True
    assert schedule.await_args.kwargs["trigger_grant_kind"]=="event"
    assert schedule.await_args.kwargs["event_lineage"]==(wid,)
    assert schedule.await_args.kwargs["plan"].attachment_ids==[]
    # A separate confirmed subscription may grant only the actual event file.
    from agent_platform import artifacts
    monkeypatch.setattr(artifacts,"get",AsyncMock(return_value=({"direction":"upload","filename":"actual.pdf"},b"%PDF-1.7")))
    row["include_event_file"]=True
    row["id"]=uuid4()
    db.claimed=False
    assert asyncio.run(event.dispatch(eid,None))=={"state":"processed","scheduled":1}
    scoped=schedule.await_args.kwargs["plan"]
    assert scoped.attachment_ids==[eid]
    assert scoped.event_file_inspection is True
    assert schedule.await_args.kwargs["trigger_occurred_at"]==now
    assert scoped.phases[0].required_input_artifact_names==["actual.pdf"]
    assert artifacts.get.await_args.kwargs=={"owner":"owner-a","file_id":eid}


def test_confirmation_cannot_activate_other_owners_draft(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    monkeypatch.setattr(native,"require_gate",lambda:"0.10")
    monkeypatch.setattr(native,"verify_authority",AsyncMock())
    sid=uuid4()
    class DB:
        @asynccontextmanager
        async def transaction(self):
            yield
        async def execute(self,*args):
            pass
        async def fetchrow(self,sql,*args):
            assert "owner_id=$2" in sql
            assert args[0]==sid and args[1]=="owner-b"
            return None
    @asynccontextmanager
    async def factory():
        yield DB()
    monkeypatch.setattr(native,"_conversation_db",factory)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(event.confirm(owner="owner-b",session_hash="session",subscription_id=sid))
    assert exc.value.status_code==409


def test_discovery_is_not_activation_authority():
    kwargs={"owner":"owner-a","session_hash":"session","conversation_id":uuid4(),"request_id":uuid4()}
    sid=uuid4()
    normal={t.name for t in event.tools(**kwargs,message="When a PDF arrives, create a presentation")}
    confirmed={t.name for t in event.tools(**kwargs,message="confirm event workflow "+str(sid))}
    assert normal=={"discover_events","prepare_event_workflow"}
    assert confirmed=={"discover_events","confirm_event_workflow"}

def test_event_tool_respects_shared_workflow_claim(monkeypatch):
    from langchain_core.tools import ToolException
    draft=AsyncMock()
    confirm=AsyncMock()
    monkeypatch.setattr(event,"create_draft",draft)
    monkeypatch.setattr(event,"confirm",confirm)
    calls=[]
    def deny(kind):
        calls.append(kind)
        raise ToolException("Another workflow type already claimed")
    kwargs={"owner":"owner-a","session_hash":"session","conversation_id":uuid4(),"request_id":uuid4(),"claim":deny}
    async def run():
        tools={t.name:t for t in event.tools(**kwargs,message="When I upload a file, say hello")}
        await tools["prepare_event_workflow"].ainvoke({"event_type":"library.file.uploaded","filters":[],
            "objective":"Say hello","phases":[{"id":"ack","objective":"Say hello","expected_answer":"hello","required_artifact_names":[]}]})
        tools={t.name:t for t in event.tools(**kwargs,message="confirm event workflow "+str(uuid4()))}
        await tools["confirm_event_workflow"].ainvoke({})
    asyncio.run(run())
    assert calls==["event","event"]
    draft.assert_not_awaited()
    confirm.assert_not_awaited()


def test_event_draft_is_approval_not_activation():
    from langchain_core.messages import ToolMessage
    from agent_platform.tool_outcomes import tool_outcome,unresolved_external_control
    msg=ToolMessage(name="prepare_event_workflow",tool_call_id="draft",content='{"state":"draft"}')
    assert tool_outcome(msg)=="approval_required"
    assert unresolved_external_control([msg])=="external_approval_required"


def test_seconds_and_binary_inspection_receipt():
    from langchain_core.messages import AIMessage, ToolMessage
    phase=native.WorkflowPhase(id="one",objective="Read PDF",expected_answer="OK")
    plan=native.WorkflowPlan(objective="Read PDF",request_id=uuid4(),conversation_id=uuid4(),
        phases=[phase],start_after_seconds=10)
    assert native.relative_start_seconds(plan)==10
    with pytest.raises(native.WorkflowPlanRejected):
        native.relative_start_seconds(plan.model_copy(update={"start_after_minutes":2}))
    assert native.phase_wait_seconds(phase.model_copy(update={"wait_after_previous_seconds":10}))==10
    fid=str(uuid4())
    digest="a"*64
    call=AIMessage(content="",tool_calls=[{"name":"computer_inspect_attachment","args":{"file_id":fid},"id":"read","type":"tool_call"}])
    def receipt(**changes):
        body={"status":"extracted","attachment_id":fid,"source_sha256":digest,"extraction":{"text":"document"}}
        body.update(changes)
        return ToolMessage(content=json.dumps(body),name="computer_inspect_attachment",tool_call_id="read")
    assert native.required_artifacts_observed([call,receipt()],{fid:digest})
    assert not native.required_artifacts_observed([call,receipt(source_sha256="b"*64)],{fid:digest})
    assert not native.required_artifacts_observed([call,receipt(extraction={"text":""})],{fid:digest})


def test_native_event_worker_receipt(monkeypatch):
    from typing import get_type_hints
    from pydantic import TypeAdapter
    task = event.make_event_task(SimpleNamespace(task=lambda **kwargs: lambda fn: fn))
    adapter = TypeAdapter(get_type_hints(task)["return"])
    monkeypatch.setattr(native, "_worker_endpoint", lambda: ("https://test.invalid/native-workflow/wake", "test"))
    client = AsyncMock()
    client.__aenter__.return_value = client
    monkeypatch.setattr(event.httpx, "AsyncClient", lambda **kwargs: client)

    def invoke(payload):
        client.post.return_value = SimpleNamespace(status_code=200, content=json.dumps(payload).encode())
        return asyncio.run(task(event.EventWake(event_id=uuid4()), None))

    valid = {"state": "processed", "scheduled": 2}
    assert adapter.dump_python(invoke(valid), warnings="error") == valid
    assert invoke({"state": "unknown_event"}).scheduled == 0
    for invalid in [dict(valid, scheduled=-1), dict(valid, scheduled=True), dict(valid, secret="private"), {}]:
        with pytest.raises(RuntimeError, match="Invalid native event receipt"):
            invoke(invalid)
