"""Synthetic title semantics, privacy, bounded inference and persistence fences."""
import asyncio
import json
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
    assert titles.valid_generated_title("Unknown unrelated planet",mail)=="Unknown unrelated planet"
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
            self.rows[cid]={"owner":owner,"title":title,"pending":flags[0] if flags else False,"request":flags[1] if flags else None,"context":flags[2] if len(flags)>2 else None}
        elif "SET auto_title_pending=false,auto_title_context=NULL" in query:
            cid,owner,previous=args
            row=self.rows[cid]
            if row["owner"]==owner and row["pending"] and row["context"]==previous:
                row.update(pending=False,context=None)
                return "UPDATE 1"
            return "UPDATE 0"
        elif "SET title=$5" in query:
            cid,owner,rid,old,new=args
            row=self.rows[cid]
            if (row["owner"],row["request"],row["title"])==(owner,rid,old):
                row.update(title=new,request=None)
                return "UPDATE 1"
            return "UPDATE 0"
        return "OK"
    async def fetchval(self,query,*args):
        if "information_schema.columns" in query:return True
        if "UPDATE dz_first_party_conversations" in query:
            cid,owner,title,rid,pending,context,previous=args
            row=self.rows[cid]
            if row["owner"]==owner and row["pending"] and row["context"]==previous:
                row.update(title=title,request=rid,pending=pending,context=context)
                return cid
            return None
        if "SELECT EXISTS" in query:
            cid,owner,rid,old=args
            row=self.rows[cid]
            return (row["owner"],row["request"],row["title"])==(owner,rid,old)
        raise AssertionError(query)
    async def fetchrow(self,query,*args):
        if query.startswith("SELECT auto_title_context"):
            cid,owner=args
            row=self.rows[cid]
            return {"auto_title_context":row["context"]} if row["owner"]==owner and row["pending"] else None
        cid,owner,title=args
        row=self.rows[cid]
        assert "auto_title_pending=false" in query and "auto_title_request_id=NULL" in query and "auto_title_context=NULL" in query
        if row["owner"]!=owner:return None
        row.update(title=title,pending=False,request=None,context=None)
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
        assert model.ainvoke.await_args.kwargs=={"max_tokens":titles._TITLE_OUTPUT_TOKENS}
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

@pytest.mark.parametrize("title,expected",[
    ("Why Earth has seasons","Why Earth has seasons"),
    ("The cause of seasons","The cause of seasons"),
    ("Seasonal temperature changes","Seasonal temperature changes"),
    ("Earth’s seasonal changes","Earth's seasonal changes"),
    ("Why Summer and Winter Happen","Why summer and winter happen"),
    ("**Why Earth has seasons**","Why Earth has seasons"),
    ("\"Why we have seasons\"","Why we have seasons"),
    ("John's seasonal changes",None),
    ("Seasons with Alice",None),
    ("Alice on seasons",None),
    ("Secret token 12345",None),
    ("General question",None),
    ("Gmail inbox review","Gmail inbox review"),
])
def test_live_seasons_question_accepts_genuine_concept_not_literal_copy(title,expected):
    # Exact synthetic first question from the post-deployment test. The
    # scientifically correct term "seasons" does not occur verbatim in it.
    question=("Explain to a curious beginner why we experience warmer summers and colder winters, "
        "even though our planet moves closer to and farther from the sun. Give one everyday analogy "
        "in three sentences. No tools.")
    seed=titles.seed_title(question)
    assert seed.fallback=="Why seasons change"
    assert seed.semantic_input and "seasons" not in seed.semantic_input
    assert titles.valid_generated_title(title,seed)==expected


def test_meaningful_native_media_fallback_without_private_attachment_data():
    assert titles.seed_title("Describe the image and identify its marker.").fallback=="Image interpretation"
    combined=titles.seed_title("Analyze the selected image and CSV data.")
    assert combined.fallback=="Image and spreadsheet analysis"
    assert "csv" in combined.semantic_input
    seed=titles.seed_title("Describe the image screenshot.png from my confidential folder")
    assert seed.semantic_input is None and seed.fallback=="Image interpretation"


def test_title_diagnostics_correlate_outcome_without_prompt_or_title_text(monkeypatch,caplog):
    from agent_platform import execution_journal
    persist=AsyncMock()
    monkeypatch.setattr(execution_journal,"persist_title_observation",persist)
    monkeypatch.setenv("DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED","1")
    monkeypatch.setattr(titles,"_READY",True)
    async def check():
        db=FakeDB(); owner="fixture-owner"; cid=uuid4(); rid=uuid4()
        seed=titles.seed_title("Explain warmer summers and colder winters")
        @asynccontextmanager
        async def factory():
            yield db
        await titles.create(db,owner=owner,conversation_id=cid,seed=seed,request_id=rid)
        model=SimpleNamespace(ainvoke=AsyncMock(return_value=SimpleNamespace(content="Why Earth has seasons")))
        kwargs={"model":model,"seed":seed,"db_factory":factory,"authorize":AsyncMock(),"owner":owner,"conversation_id":cid,"request_id":rid}
        await titles._summarize(**kwargs)
        assert db.rows[cid]["title"]=="Why Earth has seasons"
        observed=persist.await_args.kwargs
        assert observed["request_id"]==rid and observed["owner"]==owner and observed["conversation_id"]==cid
        assert observed["metadata"]["title_outcome"]=="updated"
        assert observed["metadata"]["title_candidate"]=="Why Earth has seasons"
        assert observed["duration_ms"]>=0
        assert f"request_id={rid} outcome=updated reason=committed" in caplog.text
        assert "Why Earth has seasons" not in caplog.text and "warmer summers" not in caplog.text
        cid2=uuid4(); rid2=uuid4()
        await titles.create(db,owner=owner,conversation_id=cid2,seed=seed,request_id=rid2)
        model.ainvoke.return_value=SimpleNamespace(content="Gmail")
        await titles._summarize(**{**kwargs,"conversation_id":cid2,"request_id":rid2})
        assert db.rows[cid2]["title"]==seed.fallback
        assert persist.await_args.kwargs["metadata"]["title_candidate"]=="Gmail"
        assert persist.await_args.kwargs["metadata"]["title_reason"]=="generic_or_length"
        assert f"request_id={rid2} outcome=fallback reason=generic_or_length" in caplog.text
        assert "Gmail" not in caplog.text
        await rename_conversation(db,owner=owner,conversation_id=cid2,title="My title")
        await titles._summarize(**{**kwargs,"conversation_id":cid2,"request_id":rid2})
        assert f"request_id={rid2} outcome=skipped reason=fence_changed" in caplog.text
        assert db.rows[cid2]["title"]=="My title"
    import logging
    with caplog.at_level(logging.INFO,logger=titles.log.name):
        asyncio.run(check())


def test_workflow_builder_title_uses_only_human_objective_and_preserves_privacy():
    graph = {"objective": "Prepare a recurring sales report", "execution_mode": "dag_v1",
             "trigger": {"type": "once", "detail": "after confirmation"},
             "phases": [{"id": "phase_1", "objective": "Compare unrelated values",
                         "tool_chain": {"steps": [{"tool": "workflow_compare", "arguments": {"credential": "private-fixture"}}]}}]}
    raw = titles._WORKFLOW_REQUEST_PREFIX + json.dumps(graph, indent=2)
    seed = titles.seed_title(raw)
    assert seed == titles.seed_title(graph["objective"])
    assert seed.semantic_input and "sales" in seed.semantic_input
    assert "comparison" not in seed.fallback.casefold()
    assert "credential" not in seed.semantic_input and "private fixture" not in seed.semantic_input
    graph["objective"] = "My password is private"
    assert titles.seed_title(titles._WORKFLOW_REQUEST_PREFIX + json.dumps(graph)).semantic_input is None
    invalid = titles.seed_title(titles._WORKFLOW_REQUEST_PREFIX + '{"objective":"secret"')
    assert invalid.fallback == "Workflow proposal" and invalid.semantic_input is None


@pytest.mark.parametrize("question,generated,expected",[
    ("What do you know about DragonZpyder from our previous conversations?","DragonZpyder Memory Overview","DragonZpyder memory overview"),
    ("What do you remember about lighthouse experiments?","Lighthouse Memory Recall","Lighthouse memory recall"),
    ("Add a new project","New Project Setup","New project setup"),
    ("Add a new project","Create a New Project","Create a new project"),
    ("Add a new project","Project Creation Request","Project creation request"),
    ("What do you know about DragonZpyder from our previous conversations?","Recall DragonZpyder Discussions","Recall DragonZpyder discussions"),
    ("How can I improve a sourdough starter?","Sourdough Starter Care","Sourdough starter care"),
    ("Объясни создание проекта","Как создать проект","Как создать проект"),
    ("Quiero crear un proyecto para estudiar astronomía","Proyecto de astronomía","Proyecto de astronomía"),
    ("أريد إنشاء مشروع جديد للتعلم","مشروع جديد للتعلم","مشروع جديد للتعلم"),
    ("म नयाँ परियोजना बनाउन चाहन्छु","नयाँ परियोजना","नयाँ परियोजना"),
    ("请创建一个项目","项目创建","项目创建"),
])
def test_general_semantic_title_accepts_grounded_benign_title_in_many_languages(question,generated,expected):
    seed=titles.seed_title(question)
    assert seed.semantic_input
    assert titles.valid_generated_title(generated,seed)==expected


def test_privacy_and_ungrounded_names_preserved():
    for question in ("My password is huntertwo","My name is Alice","Мой пароль секрет","我的密码是123456","Mi contraseña es private","كلمة المرور سرية"):
        seed=titles.seed_title(question)
        assert seed.semantic_input is None and not seed.refinable
    seed=titles.seed_title("What do you know about DragonZpyder from our previous conversations?")
    assert titles.valid_generated_title("Alice on DragonZpyder",seed) is None
    assert titles.valid_generated_title("DragonZpyder with Alice",seed) is None
    assert titles.valid_generated_title("Unknown unrelated topic",seed)=="Unknown unrelated topic"
    assert titles.valid_generated_title("Gateway token 1234",seed) is None
    assert "alice" not in (titles.seed_title("Discuss Alice's project").semantic_input or "")


def test_refinement_exactly_once_and_manual_rename_fence(monkeypatch):
    monkeypatch.setattr(titles,"_READY",True)
    async def check():
        db=FakeDB(); owner="fixture-owner"; cid=uuid4(); rid=uuid4()
        @asynccontextmanager
        async def factory(): yield db
        seed=titles.seed_title("Add a new project")
        assert seed.refinable and seed.fallback=="Project creation"
        assert await titles.create(db,owner=owner,conversation_id=cid,seed=seed,request_id=rid)
        assert db.rows[cid]["pending"] and db.rows[cid]["context"]==seed.semantic_input
        first=SimpleNamespace(ainvoke=AsyncMock(return_value=SimpleNamespace(content="Project setup")))
        binding={"db_factory":factory,"authorize":AsyncMock(),"owner":owner,"conversation_id":cid}
        await titles._summarize(model=first,seed=seed,request_id=rid,**binding)
        assert db.rows[cid]["title"]=="Project setup" and db.rows[cid]["pending"]
        follow=uuid4()
        assert not await titles.claim_first_objective(db,owner="wrong",conversation_id=cid,seed=titles.seed_title("For our sales dashboard"),request_id=follow)
        refined=await titles.claim_first_objective(db,owner=owner,conversation_id=cid,seed=titles.seed_title("For our sales dashboard"),request_id=follow)
        assert refined.semantic_input=="add a new project; for our sales dashboard"
        assert not db.rows[cid]["pending"] and db.rows[cid]["context"] is None
        second=SimpleNamespace(ainvoke=AsyncMock(return_value=SimpleNamespace(content="Sales dashboard project")))
        await titles._summarize(model=second,seed=refined,request_id=follow,**binding)
        assert db.rows[cid]["title"]=="Sales dashboard project"
        assert not await titles.claim_first_objective(db,owner=owner,conversation_id=cid,seed=titles.seed_title("For another dashboard"),request_id=uuid4())
        for prompt in ("Why does the Moon orbit Earth?","My password is private"):
            other,original_rid=uuid4(),uuid4()
            await titles.create(db,owner=owner,conversation_id=other,seed=seed,request_id=original_rid)
            assert not await titles.claim_first_objective(db,owner=owner,conversation_id=other,seed=titles.seed_title(prompt),request_id=uuid4())
            assert db.rows[other]["title"]==seed.fallback and db.rows[other]["context"] is None and not db.rows[other]["pending"]
        manual,manual_rid=uuid4(),uuid4()
        await titles.create(db,owner=owner,conversation_id=manual,seed=seed,request_id=manual_rid)
        await rename_conversation(db,owner=owner,conversation_id=manual,title="My manual title")
        assert not await titles.claim_first_objective(db,owner=owner,conversation_id=manual,seed=titles.seed_title("For sales dashboard"),request_id=uuid4())
        await titles._summarize(model=first,seed=seed,request_id=manual_rid,**{**binding,"conversation_id":manual})
        assert db.rows[manual]["title"]=="My manual title" and db.rows[manual]["context"] is None
    asyncio.run(check())

def test_fresh_metered_title_client_uses_actual_gateway_payload(monkeypatch):
    import httpx
    from agent_platform.gateway_client import BoundedGatewayChatOpenAI
    monkeypatch.setattr(titles,"_READY",True)
    async def check():
        owner="fixture-owner";cid=uuid4();rid=uuid4();db=FakeDB()
        @asynccontextmanager
        async def factory():yield db
        seed=titles.seed_title("What do you know about DragonZpyder from our previous conversations?")
        await titles.create(db,owner=owner,conversation_id=cid,seed=seed,request_id=rid)
        captured=[]
        def gateway(request):
            captured.append((json.loads(request.content),request.headers))
            return httpx.Response(200,json={"id":"chatcmpl-fixture","object":"chat.completion","created":1,"model":"fixture/title-model","choices":[{"index":0,"message":{"role":"assistant","content":"DragonZpyder Memory Overview"},"finish_reason":"stop"}],"usage":{"prompt_tokens":40,"completion_tokens":5,"total_tokens":45}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(gateway),trust_env=False) as client:
            original=SimpleNamespace(ainvoke=AsyncMock(side_effect=AssertionError("must not reuse original model")))
            def fresh():
                return BoundedGatewayChatOpenAI(model="fixture/title-model",base_url="https://fixture.example/internal/agent/v1",api_key="fixture",max_retries=0,max_tokens=768,disable_streaming=True,http_async_client=client,default_headers={"X-DZ-Origin-Request":str(rid)})
            await titles._summarize(model=original,seed=seed,db_factory=factory,authorize=AsyncMock(),owner=owner,conversation_id=cid,request_id=rid,client_factory=fresh)
        assert db.rows[cid]["title"]=="DragonZpyder memory overview"
        assert len(captured)==1 and original.ainvoke.await_count==0
        payload,headers=captured[0]
        assert payload.get("max_completion_tokens",payload.get("max_tokens"))==titles._TITLE_OUTPUT_TOKENS
        assert "tools" not in payload and len(payload["messages"])==2
        assert payload["messages"][-1]["content"]==seed.semantic_input
        assert headers["x-dz-origin-request"]==str(rid)
    asyncio.run(check())


def test_real_postgres_legacy_title_upgrade_and_owner_refinement(monkeypatch):
    import os
    dsn=os.getenv("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("Requires disposable CI PostgreSQL")
    import asyncpg
    monkeypatch.setattr(titles,"_READY",False)
    async def check():
        db=await asyncpg.connect(dsn)
        schema="title_fixture_"+uuid4().hex
        try:
            await db.execute(f'CREATE SCHEMA "{schema}"; SET search_path TO "{schema}"')
            await db.execute("""CREATE TABLE dz_first_party_conversations(id uuid PRIMARY KEY,owner_id text NOT NULL,
                title text NOT NULL,auto_title_pending boolean NOT NULL DEFAULT false,auto_title_request_id uuid)""")
            legacy=uuid4()
            await db.execute("INSERT INTO dz_first_party_conversations(id,owner_id,title) VALUES($1,$2,$3)",legacy,"owner","Historic manual title")
            @asynccontextmanager
            async def factory():yield db
            await titles.prepare(factory)
            assert titles._READY and await titles.refinement_schema_available(db)
            assert not await titles.claim_first_objective(db,owner="owner",conversation_id=legacy,seed=titles.seed_title("New project"),request_id=uuid4())
            cid=uuid4();rid=uuid4()
            seed=titles.seed_title("Add a new project")
            assert await titles.create(db,owner="owner",conversation_id=cid,seed=seed,request_id=rid)
            assert (await db.fetchrow("SELECT auto_title_pending,auto_title_context FROM dz_first_party_conversations WHERE id=$1",cid))["auto_title_context"]==seed.semantic_input
            assert not await titles.claim_first_objective(db,owner="other",conversation_id=cid,seed=titles.seed_title("For sales dashboard"),request_id=uuid4())
            refined=await titles.claim_first_objective(db,owner="owner",conversation_id=cid,seed=titles.seed_title("For sales dashboard"),request_id=uuid4())
            assert refined and refined.semantic_input=="add a new project; for sales dashboard"
            row=await db.fetchrow("SELECT auto_title_pending,auto_title_context FROM dz_first_party_conversations WHERE id=$1",cid)
            assert row["auto_title_pending"] is False and row["auto_title_context"] is None
            await rename_conversation(db,owner="owner",conversation_id=cid,title="Owner manual title")
            row=await db.fetchrow("SELECT title,auto_title_request_id,auto_title_context FROM dz_first_party_conversations WHERE id=$1",cid)
            assert row["title"]=="Owner manual title" and row["auto_title_request_id"] is None and row["auto_title_context"] is None
            assert not await titles.claim_first_objective(db,owner="owner",conversation_id=cid,seed=titles.seed_title("For another report"),request_id=uuid4())
        finally:
            await db.execute(f'SET search_path TO public; DROP SCHEMA "{schema}" CASCADE')
            await db.close()
    asyncio.run(check())


def test_short_appearance_title_and_bounded_evidence(monkeypatch):
    seed=titles.seed_title("Can you change my UI and the fonts to be different and a beautiful one?")
    assert seed.fallback=="Customize chat appearance"
    assert titles.valid_generated_title("Beautiful Typography Design",seed)=="Beautiful typography design"
    assert titles.valid_generated_title("Customize Fonts",seed)=="Customize fonts"
    assert titles.valid_generated_title("Typography",seed) is None
    assert titles.valid_generated_title("One two three four five six seven eight",seed) is None
    monkeypatch.delenv("DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED",raising=False)
    assert titles.title_trace_metadata(outcome="updated",reason="committed",seed=seed,candidate="Customize Chat Appearance")["title_candidate_state"]=="disabled"
    monkeypatch.setenv("DRAGONZPYDER_TITLE_TRACE_CANDIDATE_ENABLED","1")
    captured=titles.title_trace_metadata(outcome="updated",reason="committed",seed=seed,candidate="Customize Chat Appearance")
    assert captured["title_candidate"]=="Customize Chat Appearance"
    assert captured["title_fallback"]==seed.fallback
    for candidate in ("Sony Liv","Alice","password secret","sk-123456789","Some unfamiliar words","person@example.com"):
        meta=titles.title_trace_metadata(outcome="fallback",reason="unsafe_shape",seed=seed,candidate=candidate)
        assert meta["title_candidate_state"]=="redacted"
        assert "title_candidate" not in meta
    assert titles.title_trace_metadata(outcome="fallback",reason="unknown-private-output",seed=seed) is None
