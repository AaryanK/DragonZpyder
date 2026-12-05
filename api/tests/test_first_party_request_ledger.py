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

    async def fetchval(self, query, owner, rid, fingerprint, conversation):
        key = (owner, rid)
        if key in self.rows:
            return None
        self.rows[key] = dict(request_id=rid, fingerprint=fingerprint,
                              conversation_id=conversation, status="accepted", response=None)
        return rid

    async def fetchrow(self, query, owner, rid):
        return self.rows.get((owner, rid))

    async def execute(self, query, owner, rid, *args):
        row = self.rows[(owner, rid)]
        if "status='completed'" in query:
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
        assert execution.await_args.args[0].allow_durable
        assert not payload.allow_durable
        assert ledger.rows[("owner-a",payload.request_id)]["fingerprint"]==fingerprint
        assert await native.chat(payload,object())==result
        assert execution.await_count==1
    asyncio.run(scenario())


def test_automatic_schedule_fails_closed_when_gate_disabled(ledger,monkeypatch):
    from agent_platform import native_workflows
    monkeypatch.setattr(native_workflows,"enabled",lambda:False)
    execution=AsyncMock()
    monkeypatch.setattr(native,"_execute_chat",execution)
    payload=native.ChatInput(message="Schedule a workflow",request_id=uuid4())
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
    assert effective.allow_durable
    assert native._server_automatic_tools(effective)
    assert result["request_id"]==str(effective.request_id)
    assert ledger.rows[("owner-a",effective.request_id)]["fingerprint"]==native._fingerprint(payload)
    assert payload.request_id is None
