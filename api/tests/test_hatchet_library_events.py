"""Offline coverage for Hatchet Library events; no live provider calls."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from agent_platform import hatchet_library_events as event
from agent_platform import native_workflows as native
from agent_platform.execution_contract import explicit_library_event_intent,explicit_scheduling_intent


@pytest.mark.parametrize("prompt",[
    "if I get a pdf in my library send me a pptx saying I g0t it",
    "When a PDF arrives in my library, create a PowerPoint presentation",
    "When I upload a PDF in my library, make a PPTX",
])
def test_event_intent(prompt):
    assert explicit_library_event_intent(prompt)
    assert explicit_scheduling_intent(prompt)


@pytest.mark.parametrize("prompt",[
    "Do not watch my library",
    "Explain what happens if I get a PDF in my library",
    'Summarize the quote "if I get a PDF in my library send me a PPTX"',
    "Whenever I upload a PDF in my library, create a PPTX",
    "If I get a PDF in my library, what happens?",
    "Make a PPTX now",
])
def test_event_intent_does_not_grant_ambiguous_or_recurring_work(prompt):
    assert not explicit_library_event_intent(prompt)


def test_pdf_upload_requires_provenance_and_header():
    info={"direction":"upload","filename":"report.PDF","content_type":"application/pdf"}
    assert event.is_pdf_upload(info,b"%PDF-1.7")
    assert not event.is_pdf_upload(info,b"not PDF")
    assert not event.is_pdf_upload({**info,"direction":"generated"},b"%PDF-1.7")
    assert not event.is_pdf_upload({**info,"filename":"report.txt"},b"%PDF-1.7")
    assert not event.is_pdf_upload({**info,"content_type":"application/octet-stream"},b"%PDF-1.7")


def test_outbox_records_opaque_id_and_owner_scoped_query(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    fid=uuid4()
    info={"id":str(fid),"direction":"upload","filename":"report.pdf","content_type":"application/pdf"}
    db=SimpleNamespace(execute=AsyncMock())
    asyncio.run(event.record_upload(db,info,b"%PDF-1.7"))
    sql,only_id=db.execute.await_args.args
    assert only_id==fid
    assert "w.owner_id=a.owner_id" in sql
    assert "w.created_at<=a.created_at" in sql
    assert "ON CONFLICT DO NOTHING" in sql
    asyncio.run(event.record_upload(db,{**info,"direction":"generated"},b"%PDF-1.7"))
    assert db.execute.await_count==1


def test_outbox_push_native_event(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    fid=uuid4()
    db=SimpleNamespace(fetch=AsyncMock(return_value=[{"file_id":fid}]),execute=AsyncMock())
    @asynccontextmanager
    async def factory():
        yield db
    monkeypatch.setattr(native,"_conversation_db",factory)
    import hatchet_sdk
    push=AsyncMock()
    monkeypatch.setattr(hatchet_sdk,"Hatchet",lambda:SimpleNamespace(events=SimpleNamespace(aio_push=push)))
    assert asyncio.run(event.flush_outbox(fid))==1
    push.assert_awaited_once_with(event.EVENT_KEY,{"file_id":str(fid)})
    assert db.execute.await_args.args[1]==fid


def test_event_dispatch_owner_scope_and_atomic_claim(monkeypatch):
    monkeypatch.setattr(event,"ready",lambda:True)
    fid,wid=uuid4(),uuid4()
    plan=native.WorkflowPlan(objective="Create acknowledgement",request_id=uuid4(),conversation_id=uuid4(),
         phases=[native.WorkflowPhase(id="ack",objective="Say hello",expected_answer="hello")])
    now=datetime.now(timezone.utc)
    row={"id":wid,"owner_id":"owner-a","session_hash":"session","plan":native.validate_plan(plan)}
    class DB:
        claimed=False
        async def fetchrow(self,sql,*args):
            assert "JOIN dz_library_event_outbox" in sql
            assert args==(fid,)
            return {"owner_id":"owner-a","created_at":now}
        async def fetch(self,sql,*args):
            assert args==("owner-a",now)
            assert "owner_id=$1" in sql
            # Simulate even a duplicate concurrent delivery reading the same row.
            return [row]
        async def fetchval(self,sql,*args):
            assert "state='active'" in sql
            if self.claimed:
                return None
            self.claimed=True
            return wid
        async def execute(self,sql,*args):
            pass
    db=DB()
    @asynccontextmanager
    async def factory():
        yield db
    monkeypatch.setattr(native,"_conversation_db",factory)
    monkeypatch.setattr(native,"verify_authority",AsyncMock())
    schedule=AsyncMock(return_value={"state":"scheduled"})
    monkeypatch.setattr(native,"schedule",schedule)
    assert asyncio.run(event.dispatch(fid,None))=={"state":"processed","scheduled":1}
    assert asyncio.run(event.dispatch(fid,None))=={"state":"processed","scheduled":0}
    assert schedule.await_count==1
    assert schedule.await_args.kwargs["owner"]=="owner-a"
    assert schedule.await_args.kwargs["plan"].attachment_ids==[]
