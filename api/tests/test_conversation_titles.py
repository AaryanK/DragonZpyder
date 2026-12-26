"""Synthetic title semantics, privacy, bounded inference and persistence fences."""
import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from agent_platform import conversation_titles as titles
from agent_platform.user_context import rename_conversation


def test_fallback_titles_are_semantic_bounded_and_private():
    mail=titles.seed_title("Please check the latest Gmail messages and summarize the unread emails.")
    assert mail.fallback=="Gmail review"
    assert titles.valid_generated_title("Unread Gmail messages",mail)=="Unread Gmail messages"
    workflow=titles.seed_title("Create a recurring workflow to prepare a daily sales summary")
    assert workflow.fallback=="Workflow schedule"
    assert titles.valid_generated_title("Recurring sales workflow",workflow)=="Recurring sales workflow"
    assert titles.seed_title("Hi there!").pending and titles.seed_title("Hola!").pending
    for message in ("My password is huntertwo", "My API key is sk-123456789", "Send mail to myname@example.com"):
        seed=titles.seed_title(message)
        assert seed.semantic_input is None and "huntertwo" not in seed.fallback and "example" not in seed.fallback
    assert titles.seed_title("Как работает автоматизация?").fallback=="Новый вопрос"
    assert titles.valid_generated_title("Unknown unrelated planet",mail) is None
    assert titles.valid_generated_title("Gmail review 123",mail) is None
    assert titles.valid_generated_title("Gmail review with a ridiculous number of words in the title",mail) is None
    started=monotonic()
    for _ in range(100):
        title=titles.seed_title("Create a workflow. "+"x"*11950)
        assert len(title.fallback)<=48 and title.semantic_input is None
    assert monotonic()-started<1.0


class FakeDB:
    def __init__(self):
        self.rows={}
    async def execute(self,query,*args):
        if query.startswith("INSERT INTO"):
            cid,owner,title,*flags=args
            self.rows[cid]={"owner":owner,"title":title,"pending":flags[0] if flags else False,"request":flags[1] if flags else None}
        elif "SET title=$5" in query:
            cid,owner,rid,old,new=args
            row=self.rows[cid]
            if (row["owner"],row["request"],row["title"])==(owner,rid,old):
                row.update(title=new,request=None)
        return "OK"
    async def fetchval(self,query,*args):
        if "information_schema.columns" in query:return True
        if "UPDATE dz_first_party_conversations" in query:
            cid,owner,title,rid=args
            row=self.rows[cid]
            if row["owner"]==owner and row["pending"]:
                row.update(title=title,request=rid,pending=False)
                return cid
            return None
        if "SELECT EXISTS" in query:
            cid,owner,rid,old=args
            row=self.rows[cid]
            return (row["owner"],row["request"],row["title"])==(owner,rid,old)
        raise AssertionError(query)
    async def fetchrow(self,query,*args):
        cid,owner,title=args
        row=self.rows[cid]
        assert "auto_title_pending=false" in query and "auto_title_request_id=NULL" in query
        if row["owner"]!=owner:return None
        row.update(title=title,pending=False,request=None)
        return {"id":cid,"title":title}


def test_first_genuine_question_background_agent_summary_and_manual_rename_win(monkeypatch):
    monkeypatch.setattr(titles,"_READY",True)
    async def check():
        db=FakeDB(); owner="fixture-owner"; cid=uuid4(); rid=uuid4()
        @asynccontextmanager
        async def factory():
            yield db
        authorize=AsyncMock()
        # Greeting stays pending but does not make a model call.
        assert not await titles.create(db,owner=owner,conversation_id=cid,seed=titles.seed_title("Hey!"),request_id=uuid4())
        assert db.rows[cid]["pending"]
        seed=titles.seed_title("Check my unread Gmail messages")
        assert not await titles.claim_first_objective(db,owner="other",conversation_id=cid,seed=seed,request_id=rid)
        assert await titles.claim_first_objective(db,owner=owner,conversation_id=cid,seed=seed,request_id=rid)
        assert db.rows[cid]["title"]=="Gmail review"
        assert not await titles.claim_first_objective(db,owner=owner,conversation_id=cid,seed=titles.seed_title("Create workflow"),request_id=uuid4())
        model=SimpleNamespace(ainvoke=AsyncMock(return_value=SimpleNamespace(content="Unread Gmail messages")))
        kwargs={"model":model,"seed":seed,"db_factory":factory,"authorize":authorize,"owner":owner,"conversation_id":cid,"request_id":rid}
        await titles._summarize(**kwargs)
        assert db.rows[cid]["title"]=="Unread Gmail messages"
        messages=model.ainvoke.await_args.args[0]
        assert model.ainvoke.await_args.kwargs=={"max_tokens":96}
        assert len(messages)==2 and messages[-1].content==seed.semantic_input
        assert authorize.await_count==2
        assert not await titles.claim_first_objective(db,owner=owner,conversation_id=cid,seed=titles.seed_title("Review workflow"),request_id=uuid4())

        cid2=uuid4(); rid2=uuid4()
        assert await titles.create(db,owner=owner,conversation_id=cid2,seed=seed,request_id=rid2)
        async def race(*args,**kw):
            # Even an identical manual rename revokes the pending model write.
            await rename_conversation(db,owner=owner,conversation_id=cid2,title=seed.fallback)
            return SimpleNamespace(content="Unread Gmail messages")
        model.ainvoke=AsyncMock(side_effect=race)
        await titles._summarize(**{**kwargs,"conversation_id":cid2,"request_id":rid2})
        assert db.rows[cid2]["title"]==seed.fallback and db.rows[cid2]["request"] is None

        cid3=uuid4()
        assert not await titles.create(db,owner=owner,conversation_id=cid3,seed=titles.seed_title("Hello!"))
        await rename_conversation(db,owner=owner,conversation_id=cid3,title="New chat")
        assert not await titles.claim_first_objective(db,owner=owner,conversation_id=cid3,seed=seed,request_id=uuid4())
        assert db.rows[cid3]["title"]=="New chat"
    asyncio.run(check())


def test_legacy_schema_keeps_safe_title_and_no_followup_mutation(monkeypatch):
    monkeypatch.setattr(titles,"_READY",False)
    async def check():
        db=FakeDB(); cid=uuid4()
        assert not await titles.create(db,owner="owner",conversation_id=cid,seed=titles.seed_title("Create a workflow"),request_id=uuid4())
        assert db.rows[cid]["title"]=="Workflow creation"
        assert not await titles.claim_first_objective(db,owner="owner",conversation_id=cid,seed=titles.seed_title("Read Gmail"),request_id=uuid4())
        assert db.rows[cid]["title"]=="Workflow creation"
    asyncio.run(check())


def test_schedule_is_opportunistic_and_capped_without_awaiting_provider(monkeypatch):
    from agent_platform.gateway_client import BoundedGatewayChatOpenAI
    monkeypatch.setattr(titles,"_READY",True)
    async def check():
        rid=uuid4(); cid=uuid4(); owner="owner"; db=FakeDB(); seed=titles.seed_title("Check unread Gmail messages")
        @asynccontextmanager
        async def factory():
            yield db
        await titles.create(db,owner=owner,conversation_id=cid,seed=seed,request_id=rid)
        release=asyncio.Event()
        started=asyncio.Event()
        async def title_inference(*args,**kwargs):
            started.set()
            await release.wait()
            return SimpleNamespace(content="Unread Gmail messages")
        monkeypatch.setattr(BoundedGatewayChatOpenAI,"ainvoke",title_inference)
        model=BoundedGatewayChatOpenAI(model="test/model",api_key="fixture",max_retries=0,
            default_headers={"X-DZ-Origin-Request":str(rid)},max_tokens=768)
        binding={"model":model,"seed":seed,"db_factory":factory,"authorize":AsyncMock(),"owner":owner,"conversation_id":cid,"request_id":rid}
        assert not titles.schedule(**{**binding,"seed":titles.seed_title("Hi!")})
        assert not titles.schedule(**{**binding,"seed":titles.seed_title("My password is private")})
        monkeypatch.setattr(titles,"_MAX_JOBS",1)
        assert titles.schedule(**binding)
        assert not started.is_set()  # scheduling did not await model work
        await asyncio.wait_for(started.wait(),timeout=2)
        assert db.rows[cid]["title"]=="Gmail review"
        assert not titles.schedule(**binding)
        release.set()
        await asyncio.gather(*list(titles._jobs))
        assert db.rows[cid]["title"]=="Unread Gmail messages"
    asyncio.run(check())
