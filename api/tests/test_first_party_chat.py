"""First-party chat must never accept caller-selected identity or silently
enter an Operly runtime. No model, external OAuth, or PostgreSQL is used here.
"""
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import first_party_chat as native, personal_dependencies
from main import app


def test_native_chat_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", raising=False)
    with TestClient(app) as client:
        assert client.get("/v2/personal/status").json()["web_cutover_enabled"] is False
        assert client.get("/v2/personal/conversations").status_code == 404
        assert client.post("/v2/personal/chat", json={"message": "hello"}).status_code == 404


def test_search_advertisement_requires_native_chat(monkeypatch):
    for name in ("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", "DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "DRAGONZPYDER_AGENTS_ENABLED"):
        monkeypatch.setenv(name, "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "1")
    assert asyncio.run(native.status())["web_search_enabled"] is True
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", "0")
    assert asyncio.run(native.status())["web_search_enabled"] is False


def test_body_cannot_supply_user_or_service_credentials():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        native.ChatInput(message="hello", user_id="another-user")
    with pytest.raises(ValidationError):
        native.ChatInput(message="hello", mcp_access_token="forged")


def test_changing_origin_rejected_before_identity_db(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENTS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", "https://api.dragonzpyder.xyz")
    request = SimpleNamespace(headers={"origin": "https://evil.example", "x-dz-csrf": "x"},
                              cookies={"__Host-dz_identity": "session"})
    with pytest.raises(HTTPException) as err:
        asyncio.run(native._owner(request, changing=True))
    assert err.value.status_code == 403


def test_user_is_resolved_from_first_party_session_not_prompt(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENTS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_IDENTITY_ISSUER", "https://api.dragonzpyder.xyz")
    @asynccontextmanager
    async def identity_db():
        yield object()
    resolve = AsyncMock(return_value="identity-owned-subject")
    monkeypatch.setattr(personal_dependencies, "_identity_db", identity_db)
    monkeypatch.setattr(personal_dependencies, "resolve_browser_session", resolve)
    request = SimpleNamespace(
        headers={"origin": "https://api.dragonzpyder.xyz", "x-dz-csrf": "csrf"},
        cookies={"__Host-dz_identity": "opaque-session"},
    )
    result = asyncio.run(native._owner(request, changing=True))
    assert result == "identity-owned-subject"
    assert resolve.await_args.kwargs == {
        "secret": "opaque-session", "csrf": "csrf", "require_csrf": True,
    }


def test_conversation_owner_check_rejects_other_user_without_disclosure():
    class DB:
        async def fetchrow(self, query, *args):
            assert "owner_id=$2" in query
            assert args[1] == "current-user"
            return None
    with pytest.raises(HTTPException) as err:
        asyncio.run(native._require_conversation(
            DB(), user="current-user", conversation_id=uuid4()))
    assert err.value.status_code == 404
    assert err.value.detail == "Conversation not found"


def test_identity_session_independent_of_native_chat_gate(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED", raising=False)
    monkeypatch.setattr(native, "_identity_enabled", lambda: None)
    @asynccontextmanager
    async def identity_db():
        yield object()
    monkeypatch.setattr(native, "_identity_db", identity_db)
    resolver = AsyncMock(return_value="active-identity")
    monkeypatch.setattr(native, "resolve_browser_session", resolver)
    request = SimpleNamespace(cookies={"__Host-dz_identity":"opaque"})
    result = asyncio.run(native.session(request))
    assert result["authenticated"] is True
    assert result["native_chat_enabled"] is False
    assert result["voice_enabled"] is False
    resolver.assert_awaited_once()

def test_history_filters_internal_messages_and_restores_owner_outputs(monkeypatch):
    from agent_platform import runtime
    cid,aid=uuid4(),uuid4()
    class DB:
        async def fetch(self,query,owner,conversation,*bounds):
            assert owner=="owner-a" and conversation==cid
            if "dz_native_workflow_phases" in query or "AS failure_report" in query:
                assert bounds == (100,)
                return []
            if "AS source_hashes" in query:
                return []
            assert "a.owner_id=r.owner_id" in query and "a.storage_state='ready'" in query
            return [dict(id=aid,filename="report.pdf",content_type="application/pdf",
                         byte_count=1234,sha256="a"*64,direction="generated")]
    opened=[]
    @asynccontextmanager
    async def db():
        opened.append(DB())
        yield opened[-1]
    monkeypatch.setattr(native,"_conversation_db",db)
    monkeypatch.setattr(native,"_owner",AsyncMock(return_value="owner-a"))
    monkeypatch.setattr(native,"_require_conversation",AsyncMock())
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED","1")
    rows=[SimpleNamespace(type="human",content="Create report"),
          SimpleNamespace(type="ai",content="Working",tool_calls=[{"name":"create_document_artifact"}]),
          SimpleNamespace(type="ai",content=""),
          SimpleNamespace(type="ai",content="Report created.")]
    checkpoint=AsyncMock(return_value={"messages":rows})
    monkeypatch.setattr(runtime,"read_personal_checkpoint",checkpoint)
    request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=object()))))
    result=asyncio.run(native.messages(cid,request))
    assert result["messages"]==[{"role":"user","content":"Create report"},{"role":"assistant","content":"Report created."}]
    assert result["artifacts_available"] is True
    assert result["artifacts"][0]["id"]==str(aid)
    assert result["workflow_results"] == []
    assert len(opened)==2  # ownership, then ledger and workflow projections
    checkpoint.assert_awaited_once_with(request.app.state.agent_runtime._checkpointer,owner="owner-a",conversation_id=cid,live=True)


def test_history_projection_retains_first_party_compatibility_names():
    from agent_platform import chat_history_projection

    for name in ("_restore_ledger_answers", "_attach_history_progress",
                 "_attach_history_artifacts", "_attach_history_source_evidence"):
        assert getattr(native, name) is getattr(chat_history_projection, name)


def test_source_evidence_history_requires_unique_answer_and_receipt():
    hash_value = "a"*64
    rows = [{"role":"assistant","content":"unique"},{"role":"assistant","content":"repeat"},{"role":"assistant","content":"repeat"},{"role":"assistant","content":"ambiguous"},{"role":"user","content":"unique"}]
    source = {hash_value:"direct_read"}
    evidence = [{"message":"unique","source_hashes":source},{"message":"repeat","source_hashes":source},{"message":"ambiguous","source_hashes":source},{"message":"ambiguous","source_hashes":None}]
    native._attach_history_source_evidence(rows,evidence)
    assert rows[0]["source_hashes"] == source
    assert all("source_hashes" not in row for row in rows[1:])


def test_widget_receipt_identity_requires_unique_exact_history_match():
    unique, duplicate, ambiguous = uuid4(), uuid4(), uuid4()
    rows = [{"role":"assistant","content":"unique"},{"role":"assistant","content":"repeat"},
            {"role":"assistant","content":"repeat"},{"role":"assistant","content":"ambiguous"},
            {"role":"user","content":"unique"},{"role":"assistant","content":"bad id"}]
    receipts = [{"message":"unique","request_id":unique,"source_hashes":None},
                {"message":"repeat","request_id":duplicate,"source_hashes":None},
                {"message":"ambiguous","request_id":ambiguous,"source_hashes":None},
                {"message":"ambiguous","request_id":uuid4(),"source_hashes":None},
                {"message":"bad id","request_id":"not a uuid","source_hashes":None}]
    native._attach_history_source_evidence(rows,receipts)
    assert rows[0]["widget_request_id"] == str(unique)
    assert all("widget_request_id" not in row for row in rows[1:])


def test_widget_execution_receipts_restore_only_bounded_unique_metadata():
    rows = [{"role":"assistant","content":"unique"},{"role":"assistant","content":"repeat"},
            {"role":"assistant","content":"repeat"},{"role":"assistant","content":"invalid"}]
    receipt = {"tool_names":["mcp_fixture_read","<invalid>"],"failed_tool_count":1,
               "failed_tool_names":["read_file"],"status":"incomplete","objective_verified":False,
               "raw_result":"private", "arguments":{"private":True}}
    records = [{"message":"unique","request_id":uuid4(),"source_hashes":None,"execution_receipts":receipt},
               {"message":"repeat","request_id":uuid4(),"source_hashes":None,"execution_receipts":receipt},
               {"message":"invalid","request_id":uuid4(),"source_hashes":None,
                "execution_receipts":{**receipt,"objective_verified":True}}]
    native._attach_history_source_evidence(rows,records)
    assert rows[0]["execution_receipts"] == {
        "tool_names":["mcp_fixture_read"],"failed_tool_names":["read_file"],
        "failed_tool_count":1,"status":"incomplete","objective_verified":False}
    assert all("execution_receipts" not in row for row in rows[1:])


def test_history_restores_committed_recovery_without_replaying_or_guessing_turn():
    first,second,third=map(str,(uuid4(),uuid4(),uuid4()))
    rid1,rid2,legacy=uuid4(),uuid4(),uuid4()
    rows=[{"role":"user","content":"first","_history_turn_id":first},
          {"role":"assistant","content":"unfinished draft","_history_turn_id":first},
          {"role":"user","content":"second","_history_turn_id":second},
          {"role":"user","content":"third","_history_turn_id":third},
          {"role":"assistant","content":"normal","_history_turn_id":third}]
    receipts=[{"request_id":rid1,"history_turn_id":first,"message":"Final first","response_status":"completed"},
              {"request_id":rid2,"history_turn_id":second,"message":"Provider unavailable","response_status":"incomplete"},
              {"request_id":legacy,"message":"Legacy recovered","response_status":"incomplete"}]
    restored=native._restore_ledger_answers(rows,receipts)
    assert [row["content"] for row in restored]==["first","Final first","second","Provider unavailable","third","normal","Legacy recovered"]
    assert restored[1]["widget_request_id"]==str(rid1)
    assert restored[3]["widget_request_id"]==str(rid2)
    assert restored[-1]["recovered_response"] is True
    assert restored[-1]["widget_request_id"]==str(legacy)


def test_history_artifacts_require_exact_committed_request_and_ready_owner_output():
    rid,other,aid,foreign=uuid4(),uuid4(),uuid4(),uuid4()
    rows=[{"role":"assistant","content":"report","widget_request_id":str(rid)},{"role":"assistant","content":"other","widget_request_id":str(other)},{"role":"assistant","content":"unassociated"}]
    output={"id":str(aid),"filename":"report.html","size":20}
    evidence=[{"request_id":rid,"response_artifacts":[{"id":str(aid),"filename":"forged.html"},{"id":str(foreign)}]},{"request_id":other,"response_artifacts":[{"id":str(foreign)}]}]
    native._attach_history_artifacts(rows,evidence,[output])
    assert rows[0]["artifacts"]==[output]
    assert all("artifacts" not in row for row in rows[1:])
    duplicate=[{"role":"assistant","widget_request_id":str(rid)},{"role":"assistant","widget_request_id":str(rid)}]
    native._attach_history_artifacts(duplicate,evidence,[output])
    assert all("artifacts" not in row for row in duplicate)


def test_history_artifact_projection_preserves_order_and_exact_digest_ambiguity():
    rid,first,second,third=map(str,(uuid4(),uuid4(),uuid4(),uuid4()))
    outputs=[{"id":aid,"sha256":"digest"} for aid in (first,second,third)]
    rows=[{"role":"assistant","widget_request_id":rid}]
    evidence=[{"request_id":UUID(rid),"response_artifacts":[
        {"id":second,"sha256":"wrong","delivery_state":"draft_or_unconfirmed"},
        {"id":first,"sha256":"digest","delivery_state":"verified_revision"},
        {"id":second,"sha256":"digest","delivery_state":"verified_revision"},
        {"id":third,"sha256":"wrong","delivery_state":"verified_revision"},
        {"id":first,"sha256":"digest","delivery_state":"verified_revision"},
    ]}]
    native._attach_history_artifacts(rows,evidence,outputs)
    assert rows[0]["artifacts"]==[
        {**outputs[1],"delivery_state":"verified_revision"},outputs[0],outputs[2],
    ]


def test_history_progress_is_exact_request_bound_and_does_not_expose_raw_events():
    rid,other=uuid4(),uuid4()
    rows=[{"role":"assistant","widget_request_id":str(rid)},{"role":"assistant","widget_request_id":str(other)}]
    receipt={"request_id":rid,"response_status":"incomplete","response_stream_metrics":{"collector_to_stop_ms":1234,"private":"secret"},
             "response_progress":[{"type":"tool_status","sequence":3,"id":"one","name":"invoke_tool","status":"returned","operation":"get_pull_request","outcome":"provider_response","elapsed_ms":42,"arguments":{"secret":"private"}},
                                  {"type":"artifact_status","sequence":4,"artifact":{"filename":"private"}},
                                  {"type":"tool_status","sequence":5,"id":"two","name":"prepare_mcp_action","status":"returned","outcome":"authorization_required"}]}
    native._attach_history_progress(rows,[receipt])
    recorded=rows[0]["recorded_progress"]
    assert recorded["elapsed_ms"]==1234 and recorded["truncated"] is True
    assert recorded["status"]=="incomplete" and len(recorded["events"])==2
    assert recorded["events"][0]["operation"]=="get_pull_request"
    assert recorded["events"][1]["outcome"]=="authorization_required"
    assert "private" not in str(recorded) and "secret" not in str(recorded)
    assert "recorded_progress" not in rows[1]
    duplicate=[{"role":"assistant","widget_request_id":str(rid)} for _ in range(2)]
    native._attach_history_progress(duplicate,[receipt])
    assert all("recorded_progress" not in row for row in duplicate)


def test_workflow_review_restores_only_exact_committed_proposal():
    rid,other,cid=uuid4(),uuid4(),uuid4()
    first,second=str(uuid4()),str(uuid4())
    proposal={"kind":"finite","plan":{"request_id":str(rid),"conversation_id":str(cid)},
              "cron":None,"expires_at":"2026-12-13T01:00:00+00:00","digest":"a"*64}
    rows=[{"role":"user","content":"Schedule this","_history_turn_id":first},
          {"role":"user","content":"Other","_history_turn_id":second}]
    receipts=[{"request_id":rid,"history_turn_id":first,"message":"Proposal","response_status":"incomplete","workflow_draft":proposal},
              {"request_id":other,"history_turn_id":second,"message":"Other proposal","response_status":"incomplete","workflow_draft":proposal}]
    restored=native._restore_ledger_answers(rows,receipts)
    assert restored[1]["workflow_draft"]==proposal
    assert "workflow_draft" not in restored[3]


def test_history_app_results_require_exact_turn_identity():
    from uuid import uuid4
    from agent_platform import first_party_chat as native
    first,second,legacy=uuid4(),uuid4(),uuid4()
    record={"id":str(uuid4()),"account_id":"c"+"a"*30,"tool_name":"lookup","resource_id_sha256":"a"*64,"result_sha256":"b"*64,"arguments":{"query":"fixture"},"result":{"content":[{"type":"text","text":"recorded"}]}}
    rows=[{"role":"user","content":"first","_history_turn_id":"one"},{"role":"assistant","content":"same","_history_turn_id":"one"},{"role":"user","content":"second","_history_turn_id":"two"},{"role":"assistant","content":"same","_history_turn_id":"two"}]
    receipts=[{"request_id":first,"history_turn_id":"one","message":"same","mcp_app_results":[record]},{"request_id":second,"history_turn_id":"two","message":"same"},{"request_id":legacy,"message":"legacy","response_status":"incomplete","mcp_app_results":[record]}]
    restored=native._restore_ledger_answers(rows,receipts)
    assert restored[1]["mcp_app_results"]==[record]
    assert restored[1]["widget_request_id"]==str(first)
    assert "mcp_app_results" not in restored[3] and "mcp_app_results" not in restored[-1]
    ambiguous=native._restore_ledger_answers(rows,[*receipts,{"request_id":uuid4(),"history_turn_id":"one","message":"same","mcp_app_results":[record]}])
    assert all("mcp_app_results" not in row for row in ambiguous)


def test_connection_resume_restores_exact_original_request_and_scope():
    parent,cid,root,attachment=uuid4(),uuid4(),uuid4(),uuid4()
    original=native.ChatInput(message="Create exactly five slides",conversation_id=cid,
        request_id=parent,attachment_ids=[attachment],mcp_connection_ids=["c"+"a"*30],mcp_connection_mode="selected_only")
    saved={"termination_reason":"external_connection_required","conversation_id":str(cid),
        "mcp_connection_request":{"provider_id":"googleslides","mode":"connect"},
        "connection_resume":{"payload":original.model_dump(mode="json"),"root_request_id":str(root)}}
    request=native.ChatInput(message="untrusted replacement",conversation_id=cid,
        request_id=native._connection_resume_id(parent),resume_request_id=parent,
        allow_durable=True,mcp_connection_ids=["c"+"b"*30])
    restored,origin=native._resume_payload(request,saved)
    assert restored.message==original.message and restored.attachment_ids==[attachment]
    assert restored.mcp_connection_ids==original.mcp_connection_ids
    assert restored.mcp_connection_mode=="selected_only"
    assert native.ChatInput(message="fixture").mcp_connection_mode=="automatic"
    assert native._fingerprint(native.ChatInput(message="fixture"))==native._fingerprint(native.ChatInput(message="fixture",mcp_connection_mode="automatic"))
    assert native._fingerprint(native.ChatInput(message="fixture",mcp_connection_mode="selected_only"))!=native._fingerprint(native.ChatInput(message="fixture"))
    assert not restored.allow_durable and origin==root
    assert restored.request_id==request.request_id and restored.resume_request_id==parent
    for change in ({"conversation_id":uuid4()},{"request_id":uuid4()},{"interaction_modality":"voice"}):
        with pytest.raises(HTTPException):
            native._resume_payload(request.model_copy(update=change),saved)
    with pytest.raises(HTTPException):
        native._resume_payload(request,{**saved,"termination_reason":"completed"})
    with pytest.raises(HTTPException):
        native._resume_payload(request,{**saved,"connection_resume":None})


def test_connection_resume_history_has_no_fabricated_user_message():
    tid=str(uuid4())
    resumed="connection-resume:"+str(uuid4())
    first,second=uuid4(),uuid4()
    rows=[{"role":"user","content":"Original objective","_history_turn_id":tid},
          {"role":"assistant","content":"Connect app","_history_turn_id":tid},
          {"role":"user","content":"Internal continuation","_history_turn_id":resumed},
          {"role":"assistant","content":"Finished","_history_turn_id":resumed}]
    receipts=[{"request_id":first,"history_turn_id":tid,"message":"Connect app"},
              {"request_id":second,"history_turn_id":resumed,"message":"Finished"}]
    assert [r["content"] for r in native._restore_ledger_answers(rows,receipts)]==[
        "Original objective","Connect app","Finished"]
    saved=native._ledger_response({"request_id":first,"conversation_id":uuid4(),
        "status":"completed","response":{"connection_resume":{"payload":"private"},"message":"Connect app"}})
    assert "connection_resume" not in saved["response"]


@pytest.mark.parametrize(("message", "attachments", "expected"), [
    ("Hi there", (), set()),
    ("How much memory does a Python list use?", (), set()),
    ("What token do you remember for Opal Heron?", (), {"memory"}),
    ("What do you remember about DragonZpyder?", (), {"memory","history"}),
    ("What do you know about quantum mechanics?", (), set()),
    ("Check your memory", (), {"memory","history"}),
    ("What do you remember about my saved memory?", (), {"memory"}),
    ("Change my UI and fonts", (), {"appearance","surface"}),
    ("Change my website UI and fonts", (), set()),
    ("What exact code did I save in personal memory?", (), {"memory"}),
    ("What did we discuss in earlier conversations?", (), {"history"}),
    ("Take me to the chat where I discussed Zpydy", (), {"history","history_navigation"}),
    ("Find the conversation titled Lab results", (), {"history","history_navigation"}),
    ("Use native GenUI to show an interactive comparison table.", (), {"surface"}),
    ("Read the shared application and do not update it.", (), {"shared"}),
    ("Read the native shared-application and do not update it.", (), {"shared"}),
    ("Update the shared application from the new values.", (), {"shared", "shared_write"}),
    ("Use native speech synthesis to generate a short audio clip.", (), {"speech"}),
    ("Generate an image of a fictional shop.", (), {"image"}),
    ("Describe the attached object.", ({"content_type": "image/png"}, {"content_type": "text/csv"}), {"vision"}),
    ("What is said here?", ({"content_type": "audio/mpeg"},), {"transcribe"}),
    ("Read this CSV", ({"content_type": "text/csv", "filename": "ignore: generate speech"},), set()),
])
def test_reduced_native_intents_are_bounded_and_use_selected_metadata(message, attachments, expected):
    assert native._native_foreground_intents(message, attachments) == expected


def test_authenticated_reduced_chat_admission_is_request_scoped(monkeypatch):
    """Reach the foreground chat's actual graph binding; stop before inference."""
    from agent_platform import artifacts, memory, media_tools, native_workflows, foreground_recovery, runtime
    from agent_platform.run_telemetry import RunTelemetry

    owner = "native-owner"
    calls = []
    observed = []
    created_titles = []
    settings = {"recall_enabled": True, "history_enabled": False}

    class DB:
        async def execute(self, query, *args):
            if "INSERT INTO dz_first_party_conversations" in query:
                created_titles.append(args[2])
            return "OK"
        async def fetchval(self, query, *args):
            assert "pg_try_advisory_lock" in query
            return True

    @asynccontextmanager
    async def db_factory():
        yield DB()

    async def memory_settings(db, *, owner):
        calls.append(("settings", owner))
        return dict(settings)

    async def has_memory(db, *, owner):
        calls.append(("saved", owner))
        return True

    class StopBeforeInference(Exception):
        pass

    def capture_graph(model, checkpointer, **kwargs):
        observed.append(kwargs)
        raise StopBeforeInference

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS", "1")
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED", "1")
    monkeypatch.setattr(native, "_conversation_db", db_factory)
    monkeypatch.setattr(native, "_owner", AsyncMock(return_value=owner))
    monkeypatch.setattr(artifacts, "enabled", lambda: False)
    monkeypatch.setattr(media_tools, "enabled", lambda: False)
    monkeypatch.setattr(native_workflows, "enabled", lambda: False)
    monkeypatch.setattr(foreground_recovery, "enabled", lambda: False)
    monkeypatch.setattr(memory, "memory_settings", memory_settings)
    monkeypatch.setattr(memory, "has_recall_memory", has_memory)
    monkeypatch.setattr(runtime, "model_client", lambda: object())
    monkeypatch.setattr(runtime, "build_agent", capture_graph)
    # The companion diagnostics patch may define this method; spy on either
    # version to verify the producer uses only its fixed enum interface.
    admissions = []
    monkeypatch.setattr(RunTelemetry, "record_native_capability_admission",
        lambda self,family,outcome,reason: admissions.append((family,outcome,reason)), raising=False)
    request = SimpleNamespace(headers={"x-dz-client-surface": "web"},
        app=SimpleNamespace(state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=object()),
                                                  personal_memory_ready=True,
                                                  personal_shared_applications_ready=True)))

    def check(message):
        request_id, conversation_id = uuid4(), uuid4()
        with pytest.raises(StopBeforeInference):
            asyncio.run(native._execute_chat(native.ChatInput(message=message,request_id=request_id),
                                            request, owner, conversation_id))
        assert observed[-1]["computer_only"] is True
        return observed[-1]

    greeting = check("Hello!")
    assert created_titles[-1]=="New chat"
    assert greeting["memory_tools"] == greeting["product_tools"] == []
    assert greeting["media_run"] is None and greeting["client_surface"] is None
    assert not calls and all(outcome == "not_requested" for _,outcome,_ in admissions)
    check("Check unread Gmail messages")
    assert created_titles[-1]=="Gmail review"
    check("Create a recurring workflow")
    assert created_titles[-1]=="Workflow schedule"
    admissions.clear()
    recall = check("What code did I save in personal memory?")
    assert [tool.name for tool in recall["memory_tools"]] == ["memory_search"]
    assert recall["product_tools"] == [] and recall["client_surface"] is None
    assert calls == [("settings", owner), ("saved", owner)]
    assert ("memory", "admitted", "explicit_request") in admissions
    settings["recall_enabled"] = False
    admissions.clear()
    denied = check("Do you remember anything about my saved memory?")
    assert denied["memory_tools"] == []
    assert calls[-1] == ("settings", owner) and ("memory", "excluded", "consent_denied") in admissions
    settings.update(recall_enabled=True,history_enabled=True)
    admissions.clear()
    natural=check("What do you remember about DragonZpyder?")
    assert {t.name for t in natural["product_tools"]}=={"user_history_search"}
    assert {t.name for t in natural["memory_tools"]}=={"memory_search"}
    assert ("history","admitted","explicit_request") in admissions
    request.app.state.personal_appearance_ready=True
    appearance=check("modify my appearance")
    assert [t.name for t in appearance["product_tools"]]==["platform"]
    assert appearance["client_surface"]=="web" and appearance["computer_run"] is None
    assert ("appearance","admitted","explicit_request") in admissions
    nav=check("Take me to my settings")
    assert [t.name for t in nav["product_tools"]]==["platform"]
    assert nav["computer_run"] is None
    application = check("Read my shared application.")
    assert {tool.name for tool in application["product_tools"]} == {
        "shared_applications_list", "shared_application_get"}
    assert application["memory_tools"] == [] and application["client_surface"] is None
    surface = check("Make me a little monthly budget I can adjust right here. Income is $1500, rent $600, groceries $250 and transport $100. I want to change the amounts myself and see what I have left.")
    assert surface["native_presentation_only"] is True and surface["computer_run"] is None
    assert surface["native_admission"]["genui"] == ("admitted","explicit_request")
    surface = check("Show a native GenUI chart.")
    assert surface["client_surface"] == "web" and not surface["product_tools"]
    request.headers["x-dz-client-surface"] = "android"
    android = check("Show a native GenUI chart.")
    assert android["client_surface"] == "android"
    assert android["native_admission"]["genui"] == ("unavailable", "surface_unsupported")

def test_direct_native_image_foreground_entrypoint(monkeypatch,caplog):
    """The signed-in request sends typed bytes to the active model, not graph state."""
    import base64
    import hashlib
    from langchain_core.messages import HumanMessage
    from agent_platform import artifacts, media_tools, native_workflows, foreground_recovery, runtime
    from agent_platform.gateway_client import BoundedGatewayChatOpenAI
    from agent_platform import model_capabilities
    from agent_platform.gateway_protocol import validate_agent_body

    from io import BytesIO
    from PIL import Image
    buf=BytesIO()
    Image.new("RGB",(2,2),"red").save(buf, format="PNG")
    raw=buf.getvalue()
    fid = uuid4()
    owner = "image-owner"
    selected = {"id":str(fid), "content_type":"image/png", "size":len(raw), "sha256":hashlib.sha256(raw).hexdigest(), "filename":"pixel.png"}
    csv_id=uuid4()
    csv_raw=b"label,amount\nAMBER-482,17\nX,25\n"
    csv_meta={"id":str(csv_id),"content_type":"text/csv","size":len(csv_raw),
              "sha256":hashlib.sha256(csv_raw).hexdigest(),"filename":"values.csv"}
    bad_id=uuid4()
    bad_raw=b"\xff\xfe"
    bad_meta={"id":str(bad_id),"content_type":"text/plain","size":len(bad_raw),
              "sha256":hashlib.sha256(bad_raw).hexdigest(),"filename":"bad.txt"}
    calls = []
    caplog.set_level("INFO",logger="agent_platform.gateway_client")
    model = BoundedGatewayChatOpenAI(model="test/active-model",api_key="test",max_tokens=768,
                                    default_headers={"X-DZ-Agent-Role":"supervisor"})

    class DB:
        async def execute(self, query, *args):
            return "OK"
        async def fetchval(self, query, *args):
            assert "pg_try_advisory_lock" in query
            return True

    @asynccontextmanager
    async def db_factory():
        yield DB()

    async def describe(db, *, owner, ids):
        assert owner == "image-owner"
        return [meta for file_id,meta in ((fid,selected),(csv_id,csv_meta),(bad_id,bad_meta)) if file_id in ids]

    async def get(db, *, owner, file_id):
        calls.append(("read", owner, file_id))
        if file_id==csv_id:
            return csv_meta,csv_raw
        if file_id==bad_id:
            return bad_meta,bad_raw
        assert file_id==fid
        return selected,raw

    supported = True
    async def advertised(model_id, *, client):
        calls.append(("catalog",model_id))
        return supported

    class EndOfTest(Exception):
        pass

    recorded = []
    async def turn(agent, prompt, config, db, user, rid, emit, **kwargs):
        assert "data:image" not in prompt
        payload=model._get_request_payload([HumanMessage(content=prompt)])
        body=validate_agent_body(payload, ["test/active-model"], allow_native_images=True)
        assert body["model"]=="test/active-model"
        recorded.append((prompt, body["messages"][-1]["content"]))
        raise EndOfTest

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS","1")
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",raising=False)
    monkeypatch.setattr(native,"_conversation_db",db_factory)
    monkeypatch.setattr(native,"_owner",AsyncMock(return_value=owner))
    monkeypatch.setattr(artifacts,"enabled",lambda:True)
    monkeypatch.setattr(artifacts,"cipher",lambda:None)
    monkeypatch.setattr(artifacts,"describe",describe)
    monkeypatch.setattr(artifacts,"published_conversation_artifacts",AsyncMock(return_value=[]))
    monkeypatch.setattr(artifacts,"get",get)
    monkeypatch.setattr(model_capabilities,"advertised_image_input",advertised)
    monkeypatch.setattr(media_tools,"enabled",lambda:False)
    monkeypatch.setattr(native_workflows,"enabled",lambda:False)
    monkeypatch.setattr(foreground_recovery,"enabled",lambda:False)
    monkeypatch.setattr(runtime,"model_client",lambda:model)
    monkeypatch.setattr(runtime,"build_agent",lambda *args,**kwargs: object())
    monkeypatch.setattr(native,"_run_checkpointed_turn",turn)
    request=SimpleNamespace(headers={"x-dz-client-surface":"android"},app=SimpleNamespace(
        state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=object()),http=object())))

    def run(ids):
        with pytest.raises(EndOfTest):
            asyncio.run(native._execute_chat(native.ChatInput(message="Describe this image",request_id=uuid4(),attachment_ids=ids),request,owner,uuid4()))
        return recorded[-1]

    prompt,content=run([fid])
    assert calls == [("catalog","test/active-model"),("read",owner,fid)]
    assert content[1]["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(raw).decode()
    # ContextVar always resets, including exceptional completion.
    assert isinstance(model._get_request_payload([HumanMessage(content=prompt)])["messages"][-1]["content"],str)
    calls.clear()
    prompt,content=run([fid,csv_id])
    assert calls == [("read",owner,csv_id),("catalog","test/active-model"),("read",owner,fid)]
    assert "AMBER-482" not in prompt and "X,25" not in prompt
    assert "AMBER-482" in content[0]["text"] and "X,25" in content[0]["text"]
    assert content[1]["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(raw).decode()
    assert "AMBER-482" not in model._get_request_payload([HumanMessage(content=prompt)])["messages"][-1]["content"]
    calls.clear()
    prompt,content=run([fid,csv_id,bad_id])
    assert calls == [("read",owner,csv_id),("read",owner,bad_id),("catalog","test/active-model"),("read",owner,fid)]
    assert "AMBER-482" not in prompt and "AMBER-482" in content[0]["text"]
    assert content[1]["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(raw).decode()
    assert "AMBER-482" not in caplog.text # only structural counters, no raw attachment source
    inline=content[0]["text"].split("Only these explicitly included sources have been read; do not infer the contents of any others):\n",1)[1]
    inline=inline.split("\nThe following are the selected image attachments.",1)[0]
    import json
    assert [item["id"] for item in json.loads(inline)]==[str(csv_id)]
    calls.clear()
    supported=False
    prompt,content=run([fid])
    assert calls == [("catalog","test/active-model")]
    assert isinstance(content,str) and "unavailable" in content
    calls.clear()
    prompt,content=run([csv_id])
    assert calls==[("read",owner,csv_id)]
    assert isinstance(content,str) and "AMBER-482" in content
    calls.clear()
    run([])
    assert calls == []

    async def rejection_test():
        supported_metadata = dict(selected)
        # Selected-id mismatch, MIME mismatch, budget, unauthorized owner:
        # no catalog call or file materialization.
        for ids, meta in [([uuid4()], selected), ([fid],{**selected,"size":600001}),
                          ([fid],{**selected,"content_type":"image/svg+xml"})]:
            urls, _ = await native._selected_native_image_urls(request,owner=owner,selected_ids=ids,attachments=[meta],model=model)
            assert not urls
        assert calls == []
        monkeypatch.setattr(native,"_owner",AsyncMock(return_value="other"))
        urls, reason = await native._selected_native_image_urls(request,owner=owner,selected_ids=[fid],attachments=[supported_metadata],model=model)
        assert not urls and reason=="consent_denied" and not calls
    asyncio.run(rejection_test())


def test_bounded_selected_text_manifest_and_reader(monkeypatch):
    import hashlib
    import json
    from langchain_core.tools import ToolException
    from agent_platform import artifacts
    owner="selected-owner"; fid=uuid4(); outsider=uuid4()
    raw=b"label,value\n" + b"x,1\n"*1000
    meta={"id":str(fid),"filename":"selected.csv","content_type":"text/csv",
          "size":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
    manifest=artifacts.selected_text_manifest([meta],[fid])
    assert set(manifest)=={fid}
    assert not artifacts.selected_text_manifest([meta],[outsider])
    for bad in ({**meta,"content_type":"image/png"},{**meta,"filename":"file.pdf"},
                {**meta,"size":artifacts.SELECTED_TEXT_FILE_BYTES+1}):
        assert not artifacts.selected_text_manifest([bad],[fid])

    calls=[]
    allowed=True
    data=raw
    current=meta

    @asynccontextmanager
    async def db_factory():
        yield object()
    async def auth():
        if not allowed:
            raise PermissionError("revoked")
    async def get(db,*,owner,file_id):
        assert owner=="selected-owner" and file_id==fid
        calls.append(file_id)
        return current,data
    monkeypatch.setattr(artifacts,"get",get)

    async def run():
        nonlocal allowed,data,current
        assert (await artifacts.direct_selected_text(db_factory,owner=owner,manifest=manifest,authorize=auth))[0]["text"]==raw.decode()
        tool=artifacts.selected_text_inspection_tool(db_factory,owner=owner,manifest=manifest,authorize=auth)
        first=json.loads(await tool.ainvoke({"file_id":str(fid)}))
        assert len(first["text"])==artifacts.SELECTED_TEXT_CHUNK_CHARS
        second=json.loads(await tool.ainvoke({"file_id":str(fid),"offset":first["next_offset"]}))
        assert first["text"]+second["text"]==raw.decode() and second["next_offset"] is None
        count=len(calls)
        with pytest.raises(ToolException,match="selected text scope"):
            await tool.ainvoke({"file_id":str(outsider)})
        assert len(calls)==count
        allowed=False
        assert not await artifacts.direct_selected_text(db_factory,owner=owner,manifest=manifest,authorize=auth)
        with pytest.raises(ToolException,match="authority denied"):
            await tool.ainvoke({"file_id":str(fid)})
        assert len(calls)==count
        allowed=True
        data=raw[:-1]+b"0" # exact size, wrong hash
        assert not await artifacts.direct_selected_text(db_factory,owner=owner,manifest=manifest,authorize=auth)
        with pytest.raises(ToolException,match="unavailable or invalid"):
            await tool.ainvoke({"file_id":str(fid)})
        with pytest.raises(ToolException,match="allowance exhausted"):
            await tool.ainvoke({"file_id":str(fid)})
        data=b"CSV\x00"
        current={**meta,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        bad=artifacts.selected_text_manifest([current],[fid])
        assert not await artifacts.direct_selected_text(db_factory,owner=owner,manifest=bad,authorize=auth)
        data=b"\xff\xfe"
        current={**meta,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        bad=artifacts.selected_text_manifest([current],[fid])
        assert not await artifacts.direct_selected_text(db_factory,owner=owner,manifest=bad,authorize=auth)
        current={**meta,"size":artifacts.DIRECT_TEXT_BYTES+1}
        count=len(calls)
        assert not await artifacts.direct_selected_text(db_factory,owner=owner,
            manifest=artifacts.selected_text_manifest([current],[fid]),authorize=auth)
        assert len(calls)==count
    asyncio.run(run())


def test_selected_text_and_vision_budget_fail_independently(monkeypatch):
    from agent_platform import gateway_client as g
    from agent_platform.gateway_context import LocalAgentRequestRejected
    from agent_platform.run_telemetry import RunTelemetry
    # This tests the local wire transformer, not visual decoding. The other
    # signed-in fixture uses a real validated PNG.
    telemetry=RunTelemetry()
    model="fixture/active"
    prompt="Read selected data"
    block={"id":str(uuid4()),"text":"PRIVATE-FIXTURE-123"}
    img="data:image/png;base64,fixture"
    payload=lambda: {"messages":[{"role":"user","content":prompt}]}
    reject_text=True
    reject_image=False
    reject_combined=False
    def preflight(body,**kw):
        content=body["messages"][-1]["content"]
        if reject_text and isinstance(content,str) and "PRIVATE-FIXTURE" in content:
            raise LocalAgentRequestRejected(413,"fixture",code="fixture")
        if isinstance(content,list) and (reject_image or (reject_combined and "PRIVATE-FIXTURE" in content[0]["text"])):
            raise LocalAgentRequestRejected(413,"fixture",code="fixture")
    monkeypatch.setattr(g,"preflight_gateway_payload",preflight)
    with g.selected_image_input(model,prompt,[img],telemetry,texts=[block]):
        body=payload()
        assert g.attach_selected_images(body,model=model,expanded=False)
        assert body["messages"][0]["content"][1]["image_url"]["url"]==img
        assert "PRIVATE-FIXTURE" not in body["messages"][0]["content"][0]["text"]
        assert "did not fit" in body["messages"][0]["content"][0]["text"]
    reject_text=False
    reject_image=True
    with g.selected_image_input(model,prompt,[img],telemetry,texts=[block]):
        body=payload()
        assert not g.attach_selected_images(body,model=model,expanded=False)
        assert "PRIVATE-FIXTURE" in body["messages"][0]["content"]
        assert "Native image input did not fit" in body["messages"][0]["content"]
    reject_image=False
    reject_combined=True
    with g.selected_image_input(model,prompt,[img],telemetry,texts=[block]):
        body=payload()
        assert g.attach_selected_images(body,model=model,expanded=False)
        assert body["messages"][0]["content"][1]["image_url"]["url"]==img
        assert "PRIVATE-FIXTURE" not in body["messages"][0]["content"][0]["text"]
        assert "scoped text reader" in body["messages"][0]["content"][0]["text"]
        wrong=payload()
        assert not g.attach_selected_images(wrong,model="different-route",expanded=False)
        assert wrong["messages"][0]["content"]==prompt
    body=payload()
    assert not g.attach_selected_images(body,model=model,expanded=False)
    assert body["messages"][0]["content"]==prompt
    diagnostics=telemetry.snapshot(status="completed")
    import json
    safe=json.dumps(diagnostics)
    assert "attachment_context_exposure" in safe and "PRIVATE-FIXTURE" not in safe



def test_native_surface_appearance_and_quota_bindings_preserve_scope(monkeypatch):
    from agent_platform import platform_capabilities as p, product_appearance, artifacts
    from agent_platform.personal_inventory import inventory_intent
    from langchain_core.tools import ToolException

    assert p.surface_target("Take me to my settings")=="settings"
    assert p.surface_target("Please open my connected apps.")=="connections"
    for denied in ("Open their settings","Take me to admin settings","Open https://evil.example",
                   "Open my settings and delete everything","Do not open my settings","What if I open my settings"):
        assert p.surface_target(denied) is None
    assert p.appearance_intent("Change my UI and fonts")
    assert not p.appearance_intent("Change my UI in this website source code")
    assert not p.appearance_intent("Do not change my appearance")
    assert p.recall_only_intent("What do you remember about DragonZpyder?")
    assert not p.recall_only_intent("What do you remember? Send an email.")
    quota_intent=inventory_intent("How much storage do I have left?")
    assert quota_intent.files and quota_intent.native_only
    assert not inventory_intent("How much Google Drive storage do I have left?").relevant
    assert not inventory_intent("How much storage does a Python list use?").relevant
    calls=[]
    @asynccontextmanager
    async def factory():yield object()
    async def get_appearance(db,*,owner):
        calls.append(("appearance",owner))
        return {"revision":3,"preferences":{"theme":"dark"}}
    async def storage_usage(db,*,owner):
        calls.append(("usage",owner))
        return {"bytes":120,"byte_limit":120,"files":1,"file_limit":100}
    monkeypatch.setattr(product_appearance,"get_appearance",get_appearance)
    monkeypatch.setattr(artifacts,"storage_usage",storage_usage)

    async def run():
        allowed=True
        async def auth(changing):
            assert not changing
            if not allowed:raise PermissionError("revoked")
        rid=uuid4();receipts=[]
        bindings=p.personal_surface_bindings(target="settings",web_surface=True,authorize=auth,receipts=receipts,request_id=rid)
        bindings+=p.personal_appearance_bindings(owner="owner-a",db_factory=factory,authorize=auth,receipts=receipts,request_id=rid,web_surface=True)
        bindings+=p.personal_inventory_bindings(owner="owner-a",db_factory=factory,authorize=auth,intent=quota_intent,files_ready=True)
        tool=p.platform_tool(bindings,authorize=auth)
        discovery=await tool.coroutine(operation="discover")
        assert {"personal.surface.open","personal.appearance.get","personal.appearance.preview","personal.files.usage"}<={v["capability"] for v in discovery["capabilities"]}
        result=await tool.coroutine(operation="invoke",capability="personal.surface.open",arguments={})
        assert result["receipt"]=={"capability":"personal.surface.open","target":"settings","request_id":str(rid),"effect_certainty":"not_applicable","status":"navigation_requested"}
        await tool.coroutine(operation="invoke",capability="personal.surface.open",arguments={})
        assert receipts==[result["receipt"]]
        for capability,args in (("personal.surface.open",{"target":"admin"}),
            ("personal.surface.open",{"owner":"owner-b"}),
            ("personal.appearance.preview",{"owner":"owner-b"}),
            ("personal.files.usage",{"owner":"owner-b"}),
            ("personal.appearance.update",{"theme":"light"})):
            with pytest.raises(ToolException):
                await tool.coroutine(operation="invoke",capability=capability,arguments=args)
        preview=await tool.coroutine(operation="invoke",capability="personal.appearance.preview",arguments={})
        assert preview["receipt"]["status"]=="preview_available" and preview["revision"]==3
        quota=await tool.coroutine(operation="invoke",capability="personal.files.usage",arguments={})
        assert quota["quota_reached"] and quota["bytes_remaining"]==0 and quota["files_remaining"]==99
        assert calls==[("appearance","owner-a"),("usage","owner-a")]
        assert not p.personal_surface_bindings(target="settings",web_surface=False,authorize=auth,receipts=receipts,request_id=rid)
        allowed=False
        with pytest.raises(ToolException):
            await tool.coroutine(operation="invoke",capability="personal.surface.open",arguments={})
        assert len(receipts)==2
        # Exercise the exact reduced one-agent harness, not just direct
        # callable invocation. The scripted provider cannot add tool names.
        import json
        from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
        from langchain_core.messages import AIMessage,HumanMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from agent_platform.harness import build_computer_harness
        allowed=True
        receipts.clear()
        class Model(FakeMessagesListChatModel):
            def bind_tools(self,tools,**kwargs):
                names={t.name if hasattr(t,"name") else "" for t in tools}
                assert "platform" in names and "computer_shell" not in names and "mcp" not in names
                return self
        model=Model(responses=[AIMessage(content="",tool_calls=[{"name":"platform","id":"call_fixture_navigation",
            "type":"tool_call","args":{"operation":"invoke","capability":"personal.surface.open","arguments":{}}}]),
            AIMessage(content="Navigation requested")])
        graph=build_computer_harness(model,InMemorySaver(),product_tools=[tool],
            native_admission={"platform":("admitted","explicit_request")})
        state=await graph.ainvoke({"messages":[HumanMessage(content="Take me to my settings")]},
            {"configurable":{"thread_id":"native-surface-fixture"}})
        returned=[json.loads(m.content) for m in state["messages"] if getattr(m,"type",None)=="tool" and getattr(m,"name",None)=="platform"]
        assert len(returned)==1 and returned[0]["receipt"]==receipts[0]
    asyncio.run(run())


def test_history_tool_invalid_limit_and_blank_query_are_correctable(monkeypatch):
    from agent_platform.user_context import UserContext,user_context_tools
    called=[]
    async def search(self,query,limit):
        called.append((query,limit))
        return {"status":"available","matches":[]}
    monkeypatch.setattr(UserContext,"search_history",search)
    ctx=UserContext(owner="owner-a",authorize=AsyncMock(),identity_db=None,conversation_db=None,
                    memory_recall_ready=True,history_reader=AsyncMock())
    tool=next(t for t in user_context_tools(ctx) if t.name=="user_history_search")
    async def run():
        for args in ({"query":"DragonZpyder","limit":10},{"query":"  ","limit":3},{"query":"x"*401,"limit":5}):
            message=await tool.ainvoke(args)
            assert "limit 1–5" in message and not called
        result=await tool.ainvoke({"query":" DragonZpyder ","limit":3})
        assert result["status"]=="available" and called==[("DragonZpyder",3)]
    asyncio.run(run())

def test_plain_native_routes_are_scoped_and_direct_checkpoint_has_zero_model_calls(monkeypatch):
    from agent_platform import platform_capabilities as p,first_party_chat as native
    from agent_platform.harness import build_computer_harness
    from agent_platform.run_telemetry import RunTelemetry
    from agent_platform.personal_inventory import inventory_intent
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage,HumanMessage
    from langgraph.checkpoint.memory import InMemorySaver
    from uuid import uuid4
    import asyncio,json
    assert p.appearance_intent("modify my appearance")
    assert p.appearance_preset("Can you change my chat UI to look more beautiful and make the text easier to read? Let me preview it first.")=="readable"
    assert p.appearance_preset("Customize my chat theme to dark mode")=="dark"
    assert p.appearance_preset("Switch to dark mode")=="dark"
    for prompt in ["Modify my appearance in a photo","change my website interface","Do not modify my appearance","modify my theme and email it", "modify my appearance on an external project","change my UI and write a poem"]:
        assert not p.appearance_intent(prompt)
    for prompt in ["Make me a monthly budget I can adjust right here. I want to change the amounts myself.", "Build a budget where I can change expenses and see the balance in this chat", "Give me an editable comparison table here"]:
        assert p.inline_presentation_intent(prompt)
    for prompt in ["Make me an adjustable budget.xlsx Excel file","Make a chart in Python I can adjust here","Create a weekly budget and email me the editable table","Do not show an interactive budget here","Explain what a budget means"]:
        assert not p.inline_presentation_intent(prompt)
    assert p.direct_read_capability("How much storage do I have left?",inventory=inventory_intent("How much storage do I have left?"),web=True)=="personal.files.usage"
    assert p.direct_read_capability("Show me my files",inventory=inventory_intent("Show me my files"),web=True) is None
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED","0")
    class Model(FakeMessagesListChatModel):
        def bind_tools(self,tools,**kwargs):return self
    class DB:
        cancelled=False
        async def fetchval(self,*args):return self.cancelled
    async def run():
        allowed=True
        async def auth(changing):
            assert changing is False
            if not allowed:raise PermissionError("revoked")
        rid=uuid4();receipts=[];db=DB();telemetry=RunTelemetry()
        bindings=p.personal_surface_bindings(target="settings",web_surface=True,authorize=auth,receipts=receipts,request_id=rid)
        tool=p.platform_tool(bindings,authorize=auth,default_read="personal.surface.open")
        model=Model(responses=[AIMessage(content="Next ordinary answer")])
        graph=build_computer_harness(model,InMemorySaver(),product_tools=[tool])
        config={"configurable":{"thread_id":"direct-test"},"callbacks":[telemetry]}
        result=await native._direct_checkpointed_platform_turn(graph,tool,"personal.surface.open","Take me to my settings","Take me to my settings",config,db,"owner-a",rid,None,authorize=auth)
        assert result["answer"]=="Your Personal navigation is ready: Settings."
        assert result["status"]=="completed" and len(receipts)==1
        state=await graph.aget_state(config)
        assert state.next==()
        assert [m.type for m in state.values["messages"]]==["human","ai","tool","ai"]
        assert state.values["messages"][1].response_metadata["dz_native_dispatch"]=="server_selected_read"
        assert json.loads(state.values["messages"][2].content)["receipt"]==receipts[0]
        trace=telemetry.snapshot(status="completed")
        assert trace["model_returned"]==0 and trace["model_failed"]==0 and trace["tool_returned"]==1
        follow=await graph.ainvoke({"messages":[HumanMessage(content="A different question")]},config)
        assert follow["messages"][-1].content=="Next ordinary answer"
        assert any(m.id==native.checkpoint_turn_id(rid) for m in follow["messages"])
        bad=await tool.ainvoke({"name":"platform","id":"invalid-native","type":"tool_call","args":{"operation":"invoke","capability":"personal.surface.open","arguments":{"target":"admin"}}},config={"callbacks":[telemetry]})
        err=json.loads(bad.content)
        assert err["error_code"]=="invalid_arguments" and err["validation_field"]=="arguments"
        assert len(receipts)==1 and "admin" not in bad.content
        assert any(x.get("error_code")=="invalid_arguments" for x in telemetry.snapshot(status="incomplete")["call_observations"])
        allowed=False
        with pytest.raises(PermissionError):
            await native._direct_checkpointed_platform_turn(graph,tool,"personal.surface.open","Open settings","Open settings",config,db,"owner-a",uuid4(),None,authorize=auth)
    asyncio.run(run())


def test_extended_native_navigation_and_spoken_project_deletion_review(monkeypatch):
    from agent_platform import platform_capabilities as p, personal_projects
    from uuid import uuid4
    from contextlib import asynccontextmanager
    import asyncio
    for prompt,target in [("You can you take me to the files","library"),("take me to the tasks, where I can see the github fork tasks","tasks"),
                          ("Can you open my projects","projects"),("Go to my connected apps","connections"),("Take me to Activity","activity"),("open appearance settings","customize")]:
        assert p.surface_target(prompt)==target
    for prompt in ["Show me my files","Open GitHub projects","Open tasks and delete everything","Do not open my files","Open https://evil.invalid","Open notes.txt"]:
        assert p.surface_target(prompt) is None
    assert p.project_deletion_subject("delete project test three")=="test three"
    assert p.project_deletion_subject("Please remove my project called Testing 34.")=="Testing 34"
    assert p.normalized_project_label("TEST_3")==p.normalized_project_label("test three")
    assert p.normalized_project_label("testing_34")==p.normalized_project_label("Testing thirty four")
    assert p.project_deletion_subject("delete all projects") is None
    assert p.project_deletion_subject("delete project test three and my files") is None
    async def run():
        owned_id,other_id=uuid4(),uuid4();receipts=[];calls=[];allowed=True
        @asynccontextmanager
        async def factory():yield object()
        async def auth(changing):
            assert changing is False
            if not allowed:raise PermissionError("revoked")
        async def list_projects(db,owner,**kwargs):
            assert owner=="owner-a";return [{"id":str(owned_id),"name":"TEST_3"}]
        async def preview(db,owner,pid):
            assert owner=="owner-a" and pid==owned_id;calls.append(pid)
            return {"id":str(pid),"name":"TEST_3","preview_digest":"a"*64,"can_delete":True,"preserved_conversation_count":2,"detached_membership_count":2,"removed_layout":False,"removed_plan":True,"dependent_projects":[]}
        monkeypatch.setattr(personal_projects,"list_owned_projects",list_projects)
        monkeypatch.setattr(personal_projects,"preview_owned_project_deletion",preview)
        async def forbidden(*args,**kwargs):raise AssertionError("Delete must not dispatch")
        monkeypatch.setattr(personal_projects,"delete_owned_project",forbidden)
        binding=p.personal_project_deletion_bindings(owner="owner-a",subject="test three",db_factory=factory,authorize=auth,receipts=receipts,request_id=uuid4(),web_surface=True)
        tool=p.platform_tool(binding,authorize=auth,default_read="personal.projects.deletion_preview")
        result=await tool.ainvoke({"operation":"invoke","capability":"personal.projects.deletion_preview","arguments":{}})
        assert result["status"]=="review_available" and result["preview"]["preserved_conversation_count"]==2
        assert len(receipts)==1 and receipts[0]["project"]["id"]==str(owned_id)
        error=await tool.ainvoke({"operation":"invoke","capability":"personal.projects.deletion_preview","arguments":{"project_id":str(other_id)}})
        assert "Invalid native" in str(error) and calls==[owned_id]
        allowed=False
        denied=await tool.ainvoke({"operation":"invoke","capability":"personal.projects.deletion_preview","arguments":{}})
        assert "authorization unavailable" in str(denied) and calls==[owned_id]
    asyncio.run(run())


@pytest.mark.parametrize("question",[
    "what all can you do?","What can you help me with?","what can DragonZpyder do for me right now?",
    "what are all your capabilities?", "show me what you can do", "What features do I have?",
])
def test_capability_overview_natural_questions_are_read_only(question):
    from agent_platform.capability_overview import self_description_intent
    from agent_platform.platform_capabilities import direct_read_capability
    assert self_description_intent(question)
    assert direct_read_capability(question,overview=True)=="personal.capabilities.overview"


@pytest.mark.parametrize("question",[
    "What can you do with my bank account?", "What can you do, then send an email?",
    "Don't tell me what you can do", "what are your capabilities? list passwords", "what can you do for another user?",
    "hi", "please read notes.txt",
])
def test_capability_overview_does_not_capture_mixed_objectives(question):
    from agent_platform.capability_overview import self_description_intent
    assert not self_description_intent(question)


def test_overview_requires_owner_consent_and_reports_config_not_live_execution(monkeypatch):
    from agent_platform import capability_overview as overview,mcp_connections,memory
    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED","1")
    monkeypatch.setattr(mcp_connections,"require_gate",lambda:None)
    reviewed={key:SimpleNamespace(requested_scopes=("read",)) for key in ("google-gmail","github","google-calendar","google-drive","private-provider")}
    monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:reviewed)
    owner="PRIVATE-OWNER-FIXTURE-78D6"; observed=[]; authorized=[]
    async def auth(changing):
        authorized.append(changing)
        assert changing is False
    @asynccontextmanager
    async def db_factory():yield object()
    async def settings(db,*,owner):
        assert owner=="PRIVATE-OWNER-FIXTURE-78D6"
        return {"recall_enabled":True,"history_enabled":False}
    monkeypatch.setattr(memory,"memory_settings",settings)
    def row(provider,alias,auto,scopes=("read",),status="active"):
        return {"provider_id":provider,"connection_id":alias,"automatic_chat":auto,"status":status,
                "scopes":list(scopes),"label":"PRIVATE DISPLAY LABEL","encrypted_tokens":"PRIVATE TOKEN","raw_secret":"PRIVATE"}
    class Manager:
        async def list_connections(self,who):
            observed.append(who)
            assert who==owner
            return [row("google-gmail","private-alias-1",True),row("github","private-alias-2",True),
                    row("github","private-alias-3",True),row("google-calendar","private-alias-4",False),
                    row("google-drive","private-alias-5",True,scopes=("wrong",)),row("private-provider","private-alias-6",True)]
    state=SimpleNamespace(personal_projects_ready=True,personal_appearance_ready=False,
        personal_memory_ready=True,personal_shared_applications_ready=True,mcp_connections=Manager())
    async def status():
        return {"native_chat_enabled":True,"automatic_tools_enabled":True,"web_search_enabled":True,
                "artifacts_enabled":True,"computer_enabled":False,"durable_workflows_enabled":False,
                "openrouter_voice_enabled":True,"native_cron_enabled":False,"native_events_enabled":False}
    async def run():
        result=await overview.read_overview(owner=owner,authorize=auth,db_factory=db_factory,app_state=state,
            status_reader=status,web_surface=True,history_reader_ready=True)
        result={"status":"available",**result}
        by={row["name"]:row["state"] for row in result["entries"]}
        assert by["Personal Projects"]=="configured" and by["Appearance"]=="not_configured"
        assert by["Saved memory"]=="configured" and by["Previous conversations"]=="consent_required"
        assert by["Cloud Computer"]=="not_configured" and by["Interactive chat views"]=="configured"
        assert by["Workflows and automation"]=="not_configured" and by["Voice conversation"]=="configured"
        apps={app["name"]:app["state"] for app in result["connected_apps"]["apps"]}
        assert apps=={"Gmail":"ready_to_request","GitHub":"choose_account","Google Calendar":"enable_access","Google Drive":"permissions_required"}
        assert result["connected_apps"]["other_active_accounts"]==1
        text=overview.render_overview(result)
        assert "configuration" in text.lower() and "not a successful provider read" in text
        assert "PRIVATE" not in text+str(result) and "private-alias" not in text+str(result)
        assert "private-provider" not in text+str(result) and "PRIVATE-OWNER-FIXTURE-78D6" not in text+str(result)
        explicit=await overview.read_overview(owner=owner,authorize=auth,db_factory=db_factory,app_state=state,
            status_reader=status,web_surface=False,history_reader_ready=False,selected_only=True)
        assert {e["name"]:e["state"] for e in explicit["entries"]}["Interactive chat views"]=="not_configured"
        assert {e["name"]:e["state"] for e in explicit["connected_apps"]["apps"]}["Gmail"]=="choose_account"
    asyncio.run(run())
    assert observed==[owner,owner] and authorized and not any(authorized)


def test_overview_denies_revoked_authority_before_app_metadata_return(monkeypatch):
    from agent_platform import capability_overview as overview,mcp_connections
    monkeypatch.setenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED","1")
    monkeypatch.setattr(mcp_connections,"require_gate",lambda:None)
    monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:{})
    authorized=[]
    async def auth(changing):
        authorized.append(changing)
        if len(authorized)>1:raise PermissionError("revoked")
    class Manager:
        async def list_connections(self,owner):return []
    async def status():return {"native_chat_enabled":True}
    with pytest.raises(PermissionError):
        asyncio.run(overview.read_overview(owner="a",authorize=auth,db_factory=None,
            app_state=SimpleNamespace(mcp_connections=Manager()),status_reader=status,web_surface=False,history_reader_ready=False))


def test_reviewed_file_and_connection_lifecycle_intents(monkeypatch):
    import asyncio
    from uuid import uuid4
    from contextlib import asynccontextmanager
    from agent_platform import platform_capabilities as p, artifacts, mcp_connections
    assert p.file_cleanup_intent("can you clear the unwanted files please?")
    assert not p.file_cleanup_intent("Do not clear my files")
    assert not p.file_cleanup_intent("delete files in Google Drive")
    assert p.connection_lifecycle_intent("Please disconnect my Google Contacts")==("disconnect","googlepeople")
    assert p.connection_lifecycle_intent("connect a new Google contact")==("connect","googlepeople")
    assert p.connection_lifecycle_intent("Do not disconnect my Google Contacts") is None
    async def run():
        rid=uuid4(); fid=uuid4(); receipts=[]; allowed=True
        @asynccontextmanager
        async def factory(): yield object()
        async def auth(changing):
            assert changing is False
            if not allowed: raise PermissionError("revoked")
        async def inventory(db,*,owner,offset,limit):
            assert owner=="owner-a" and limit==20
            return {"files":[{"id":str(fid),"filename":"old.txt","size":20,"sha256":"a"*64,"direction":"upload","private":"not emitted"}],"next_offset":None}
        async def usage(db,*,owner):
            assert owner=="owner-a"
            return {"files":1,"bytes":20,"file_limit":100,"byte_limit":1024}
        async def forbidden(*a,**kw): raise AssertionError("Unexpected mutation")
        monkeypatch.setattr(artifacts,"list_owned_file_metadata",inventory)
        monkeypatch.setattr(artifacts,"storage_usage",usage)
        monkeypatch.setattr(artifacts,"delete",forbidden)
        monkeypatch.setattr(mcp_connections,"reviewed_providers",lambda:{"googlepeople":object()})
        class Manager:
            async def list_connections(self,owner):
                assert owner=="owner-a"
                return [{"connection_id":"c"+"a"*30,"provider_id":"googlepeople","label":"Home","scopes":["contacts.read"],"status":"active","secret":"not emitted"},{"connection_id":"c"+"b"*30,"provider_id":"googledrive","label":"Drive","scopes":[],"status":"active"}]
            disconnect=forbidden
        bindings=p.personal_file_cleanup_bindings(owner="owner-a",db_factory=factory,authorize=auth,receipts=receipts,request_id=rid,web_surface=True)
        bindings+=p.personal_connection_review_bindings(owner="owner-a",intent=("disconnect","googlepeople"),manager=Manager(),authorize=auth,receipts=receipts,request_id=rid,web_surface=True)
        tool=p.platform_tool(bindings,authorize=auth)
        for cap in ("personal.files.cleanup_review","personal.connections.review"):
            result=await tool.ainvoke({"operation":"invoke","capability":cap,"arguments":{}})
            assert result["status"]=="review_available"
        assert len(receipts)==2 and receipts[0]["files"][0]["id"]==str(fid)
        assert "private" not in str(receipts) and "secret" not in str(receipts)
        assert len(receipts[1]["accounts"])==1 and len(receipts[1]["accounts"][0]["review_digest"])==64
        allowed=False
        await tool.ainvoke({"operation":"invoke","capability":"personal.files.cleanup_review","arguments":{}})
        assert len(receipts)==2
    asyncio.run(run())


def test_reviewed_developer_appearance_and_delegated_design_presets():
    import json
    from agent_platform import platform_capabilities as p, first_party_chat as native
    cases=[
      ("change my appearance to one that she would like it to be, to give a developer vibe","developer"),
      ("Can you give my chat UI a developer look?","developer"),
      ("Make my appearance feel like a terminal-inspired workbench","developer"),
      ("Change my account theme to a light theme with monospace typography","developer_light"),
      ("Customize my chat appearance like a code editor in dark mode","developer"),
      ("Change my appearance to something you would like","calm"),
      ("Make my chat appearance your choice","calm"),
      ("Surprise me and modify my appearance","calm"),
      ("modify my appearance",None),
      ("Change my font to monospace",None),
    ]
    receipt={"receipt":{"status":"preview_available"}}
    for prompt,expected in cases:
        assert p.appearance_intent(prompt),prompt
        assert p.appearance_preset(prompt)==expected,prompt
        answer=native._direct_platform_answer("personal.appearance.preview",receipt,prompt)
        assert "Nothing is saved" in answer
        payload=json.loads(answer.split("```dz-ui\n",1)[1].split("\n```",1)[0])
        assert payload.get("preset")==expected
        assert set(payload)<= {"version","type","title","preset"}
        if expected and expected.startswith("developer"):
            assert "JetBrains Mono" in answer and "teal" in answer
    for prompt in ["Don't modify my appearance to a developer theme","Modify my website appearance with dark developer look","Modify my appearance in a photo to developer style","Modify my appearance and write a developer guide"]:
        assert p.appearance_preset(prompt) is None
    assert p.appearance_preset("Modify my chat theme to dark mode or light theme in a developer style") is None


@pytest.mark.parametrize("existing,selected,expected_connections", [
    (False, False, 1), (True, False, 2), (False, True, 2), (True, True, 2),
])
def test_chat_artifact_preflight_opens_storage_only_when_metadata_needed(monkeypatch, existing, selected, expected_connections):
    from agent_platform import artifacts, foreground_recovery, native_workflows, media_tools, runtime, execution_contract
    owner = "synthetic-owner"
    cid = uuid4()
    fid = uuid4()
    connections = []
    metadata = []

    class DB:
        async def execute(self, query, *args):
            return "OK"
        async def fetchval(self, query, *args):
            return True
        async def fetchrow(self, query, *args):
            return {"id": cid}

    @asynccontextmanager
    async def db_factory():
        connections.append("open")
        yield DB()

    async def describe(db, *, owner, ids):
        metadata.append(("selected", ids))
        return []

    async def published(db, *, owner, run_id, conversation_id):
        metadata.append(("published", conversation_id))
        return []

    class BeforeInference(Exception):
        pass

    def stop(*args, **kwargs):
        raise BeforeInference

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS", "1")
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED", raising=False)
    monkeypatch.setattr(native, "_conversation_db", db_factory)
    monkeypatch.setattr(artifacts, "enabled", lambda: True)
    monkeypatch.setattr(artifacts, "cipher", lambda: None)
    monkeypatch.setattr(artifacts, "describe", describe)
    monkeypatch.setattr(artifacts, "published_conversation_artifacts", published)
    monkeypatch.setattr(foreground_recovery, "enabled", lambda: False)
    monkeypatch.setattr(native_workflows, "enabled", lambda: False)
    monkeypatch.setattr(media_tools, "enabled", lambda: False)
    monkeypatch.setattr(runtime, "model_client", lambda: object())
    monkeypatch.setattr(runtime, "build_agent", stop)
    request = SimpleNamespace(headers={}, app=SimpleNamespace(state=SimpleNamespace(
        agent_runtime=SimpleNamespace(_checkpointer=object()))))
    derive=execution_contract.objective_acceptance_contract
    calls=[]
    def derive_once(prompt):
        calls.append(prompt)
        return derive(prompt)
    # The admission contract is server-local, and cannot be reused for a
    # different restored objective.
    admitted="Hello" if existing else "Other objective"
    token=native._failure_capture.set({"acceptance":(admitted,derive(admitted))})
    monkeypatch.setattr(execution_contract,"objective_acceptance_contract",derive_once)
    try:
        with pytest.raises(BeforeInference):
            asyncio.run(native._execute_chat(native.ChatInput(message="Hello", request_id=uuid4(),
                conversation_id=cid if existing else None, attachment_ids=[fid] if selected else []),
                request, owner, cid))
    finally:
        native._failure_capture.reset(token)
    assert calls==([] if existing else ["Hello"])
    assert len(connections) == expected_connections
    assert metadata == ([("selected", [fid])] if selected else []) + ([("published", cid)] if existing else [])


@pytest.mark.parametrize("tool,status_fn,response_key,code,state,reason",[
    ("schedule_workflow","workflow_status","workflow",404,"not_scheduled","workflow_not_scheduled"),
    ("schedule_workflow","workflow_status","workflow",503,"unconfirmed","workflow_outcome_unconfirmed"),
    ("schedule_cron_workflow","status","cron",404,"unconfirmed","cron_outcome_unconfirmed"),
    ("confirm_event_workflow","status","event_subscription",404,"unconfirmed","event_subscription_unconfirmed"),
    (None,None,None,None,None,"execution_requirements_unmet"),
])
def test_foreground_projection_requires_owner_scoped_receipt(monkeypatch,tool,status_fn,response_key,code,state,reason):
    """A successful-looking model report cannot replace native persisted evidence."""
    from agent_platform import artifacts, media_tools, native_workflows, runtime, foreground_recovery
    from agent_platform import hatchet_cron, hatchet_library_events

    owner,rid,cid="receipt-owner",uuid4(),uuid4()
    class DB:
        async def execute(self,*args):return "OK"
        async def fetchval(self,query,*args):
            assert "pg_try_advisory_lock" in query
            return True
    @asynccontextmanager
    async def db_factory():yield DB()

    async def turn(*args,**kwargs):
        return {"status":"completed","answer":"Everything was successfully activated.",
                "successful_tools":[tool] if tool else [],"objective_verified":True}
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_HARNESS","1")
    monkeypatch.delenv("DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED",raising=False)
    monkeypatch.setattr(native,"_conversation_db",db_factory)
    monkeypatch.setattr(native,"_owner",AsyncMock(return_value=owner))
    monkeypatch.setattr(native,"_run_checkpointed_turn",turn)
    # Force the fallback path; no server receipt is produced by the scripted model.
    monkeypatch.setattr(native,"_direct_checkpointed_platform_turn",AsyncMock(return_value=None))
    for module in (artifacts,media_tools,native_workflows,foreground_recovery):
        monkeypatch.setattr(module,"enabled",lambda:False)
    monkeypatch.setattr(runtime,"build_agent",lambda *args,**kwargs:object())
    monkeypatch.setattr(runtime,"model_client",lambda:object())
    read=AsyncMock(side_effect=HTTPException(code,"fixture")) if tool else None
    if tool:
        module={"workflow":native_workflows,"cron":hatchet_cron,"event_subscription":hatchet_library_events}[response_key]
        monkeypatch.setattr(module,status_fn,read)
    request=SimpleNamespace(headers={"x-dz-client-surface":"web"},app=SimpleNamespace(
        state=SimpleNamespace(agent_runtime=SimpleNamespace(_checkpointer=object()),http=None)))
    events=[]
    result=asyncio.run(native._execute_chat(native.ChatInput(
        message="Check status" if tool else "Take me to my settings",request_id=rid),request,owner,cid,events.append))
    assert result["status"]=="incomplete" and result["termination_reason"]==reason
    assert result["objective_verified"] is False
    assert "Everything was successfully activated" not in result["message"]
    assert events.count({"type":"reset"})==1
    if tool:
        read.assert_awaited_once_with(owner,native_workflows.objective_id(owner,rid))
        assert result[response_key]=={"state":state}
    else:
        assert "platform_receipts" not in result
