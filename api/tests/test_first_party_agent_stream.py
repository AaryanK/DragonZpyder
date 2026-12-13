import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from fastapi import HTTPException
from langchain_core.messages import AIMessageChunk
from agent_platform import first_party_chat as native


def test_stream_projects_root_public_text_and_never_tool_payloads():
    class Agent:
        async def astream(self, *args, **kwargs):
            assert kwargs["subgraphs"] is False
            yield "messages", (AIMessageChunk(content="private subagent", id="s"), {"langgraph_node":"subagent"})
            yield "messages", (AIMessageChunk(content=[{"type":"reasoning","reasoning":"internal"},{"type":"text","text":"Draft"}], id="a"), {"langgraph_node":"model","langgraph_step":1})
            yield "messages", (AIMessageChunk(content="", id="a", tool_call_chunks=[{"name":"test","args":"secret","id":"call","index":0}]), {"langgraph_node":"model","langgraph_step":1})
            yield "messages", (AIMessageChunk(content="Final", id="b"), {"langgraph_node":"model","langgraph_step":3})
            yield "values", {"messages":["checkpoint"]}
    events=[]
    result=asyncio.run(native._stream_agent(Agent(),{}, {},events.append))
    assert result == {"messages":["checkpoint"]}
    assert [x["text"] for x in events if x["type"]=="delta"] == ["Draft","Final"]
    assert "secret" not in str(events) and "internal" not in str(events) and "private subagent" not in str(events)
    assert any(x["type"]=="reset" for x in events)


def test_cancel_before_inference_does_not_call_agent():
    class Agent:
        ainvoke=AsyncMock()
    class DB:
        async def fetchval(self,*args): return True
    with pytest.raises(HTTPException) as err:
        asyncio.run(native._invoke_cancellable(Agent(),{}, {},DB(),"owner",uuid4(),None))
    assert err.value.status_code==409
    assert Agent.ainvoke.await_count==0


def test_cancel_inflight_stops_local_agent_without_claiming_rollback():
    async def scenario():
        stopped=asyncio.Event()
        class Agent:
            async def ainvoke(self,*args,**kwargs):
                try: await asyncio.Event().wait()
                finally: stopped.set()
        class DB:
            checks=0
            async def fetchval(self,*args):
                self.checks+=1
                return self.checks>1
        with pytest.raises(HTTPException) as err:
            await native._invoke_cancellable(Agent(),{}, {},DB(),"owner",uuid4(),None)
        assert err.value.status_code==409
        assert stopped.is_set()
    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["recursion", "timeout", "output_limit", "provider_timeout", "unknown", "none"])
def test_native_checkpoint_recovery_never_replays_or_credits_old_turn(failure):
    from types import SimpleNamespace
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    from langgraph.errors import GraphRecursionError

    class DB:
        async def fetchval(self, *args):
            return False

    class Agent:
        calls = 0
        values = None

        async def ainvoke(self, inputs, config):
            self.calls += 1
            turn = inputs["messages"][0]
            self.values = {"messages": [
                HumanMessage(content="same request", id="historical"),
                ToolMessage(content="old result", name="old_tool", tool_call_id="old"),
                AIMessage(content="old answer"),
                HumanMessage(content=turn["content"], id=turn["id"]),
                ToolMessage(content="new result", name="new_tool", tool_call_id="new"),
            ]}
            if failure == "recursion":
                raise GraphRecursionError("bounded")
            if failure == "timeout":
                raise TimeoutError("bounded")
            if failure == "output_limit":
                class GatewayFailure(Exception):
                    __module__ = "openai._exceptions"
                    status_code = 502
                    body = {"type": "dragonzpyder_inference_error", "code": "agent_output_limit_reached"}
                raise GatewayFailure("bounded")
            if failure == "provider_timeout":
                class OpenAITimeoutError(Exception):
                    __module__ = "openai._exceptions"
                raise OpenAITimeoutError("Request timed out.")
            if failure == "unknown":
                raise RuntimeError("ambiguous")
            self.values["messages"].append(AIMessage(content="new answer"))
            return self.values

        async def aget_state(self, config):
            return SimpleNamespace(values=self.values)

    agent = Agent()
    run = native._run_checkpointed_turn(agent, "same request", {}, DB(), "owner", None, None)
    if failure == "unknown":
        with pytest.raises(HTTPException) as err:
            asyncio.run(run)
        assert err.value.status_code == 503
    else:
        report = asyncio.run(run)
        assert report["successful_tools"] == ["new_tool"]
        assert report["objective_verified"] is False
        assert report["status"] == ("completed" if failure == "none" else "incomplete")
        if failure != "none":
            assert report["termination_reason"] == {"recursion":"graph_recursion_limit",
                "timeout":"execution_deadline", "output_limit":"inference_output_limit_reached",
                "provider_timeout":"inference_provider_unavailable"}[failure]
    assert agent.calls == 1


def test_exact_turn_rejects_stale_duplicate_superseded_or_unfinished_state():
    from langchain_core.messages import HumanMessage, AIMessage
    h = HumanMessage(content="repeat", id="current")
    historical = HumanMessage(content="repeat", id="old")
    pending = AIMessage(content="", tool_calls=[{"name":"tool", "args":{}, "id":"call"}])
    for messages in ([historical, AIMessage(content="old answer")],
                     [h, h, AIMessage(content="answer")],
                     [h, historical, AIMessage(content="answer")],
                     [h, pending]):
        with pytest.raises(RuntimeError):
            native._exact_turn_state({"messages":messages}, "current", "repeat", require_answer=True)
    assert native._exact_turn_state({"messages":[historical,h,pending]},
        "current", "repeat", require_answer=False)["messages"] == [h,pending]


def test_live_tool_events_are_current_turn_only_and_do_not_expose_payloads():
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    old = [HumanMessage(content="old", id="old"),
           AIMessage(content="", tool_calls=[{"name":"old_tool","args":{},"id":"old-call"}]),
           ToolMessage(content="old secret", tool_call_id="old-call")]
    current = HumanMessage(content="create a PDF", id="current")
    call = AIMessage(content="", tool_calls=[{"name":"create_document_artifact",
                                               "args":{"secret":"private arguments"},"id":"new-call"}])
    result = ToolMessage(content="private tool result", tool_call_id="new-call", status="error")
    class Agent:
        async def astream(self,*args,**kwargs):
            yield "values", {"messages":old}
            yield "values", {"messages":old+[current,call]}
            yield "values", {"messages":old+[current,call,result]}
            yield "values", {"messages":old+[current,call,result,AIMessage(content="Final")]}
    events=[]
    asyncio.run(native._stream_agent(Agent(),{"messages":[{"id":"current","content":"create a PDF"}]}, {},events.append))
    assert [(e["name"],e["status"]) for e in events] == [
        ("create_document_artifact","dispatched"),("create_document_artifact","failed")]
    assert events[-1]["elapsed_ms"] >= 0
    assert "private" not in str(events) and "old_tool" not in str(events)


def test_progress_projection_is_bounded_sequenced_and_excludes_text():
    progress=native.ExecutionProgress("owner",uuid4())
    assert progress.record({"type":"phase","message":"before acceptance"})["message"]=="before acceptance"
    assert progress.events==[]
    progress.active=True
    progress.record({"type":"delta","text":"not persisted"})
    for index in range(520):
        progress.record({"type":"tool_status","id":str(index),"name":"test","status":"returned"})
    assert len(progress.events)==512
    assert [e["sequence"] for e in progress.events]==list(range(9,521))
    assert "not persisted" not in str(progress.events)
    from datetime import datetime, timezone
    stamps=[datetime.fromisoformat(e["server_observed_at"]) for e in progress.events]
    assert all(stamp.utcoffset()==timezone.utc.utcoffset(stamp) for stamp in stamps)
    assert stamps==sorted(stamps)


def test_explicit_task_plan_is_not_inherited_or_independent_verification():
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    user=HumanMessage(content="make files",id="current")
    call=AIMessage(content="",tool_calls=[{"name":"write_todos","args":{},"id":"plan-call"}])
    result=ToolMessage(content="private response",tool_call_id="plan-call")
    class Agent:
        async def astream(self,*args,**kwargs):
            yield "values", {"messages":[user],"todos":[{"content":"old task","status":"completed"}]}
            yield "values", {"messages":[user,call],"todos":[{"content":"old task","status":"completed"}]}
            yield "values", {"messages":[user,call,result],"todos":[{"content":"Make report","status":"in_progress"}]}
    events=[]
    asyncio.run(native._stream_agent(Agent(),{"messages":[{"id":"current","content":"make files"}]}, {},events.append))
    plans=[event for event in events if event["type"]=="plan_status"]
    assert plans==[{"type":"plan_status","items":[{"id":"0","title":"Make report","status":"in_progress"}]}]
    assert "old task" not in str(events) and "private response" not in str(events)


def test_next_goal_wake_uses_recorded_schedule_only():
    row={"state":"active","next_sequence":1,"scheduled_wakes_at":["2026-11-29T12:00:00+00:00","2026-11-29T12:02:00+00:00"]}
    assert native._next_scheduled_wake(row)=="2026-11-29T12:02:00+00:00"
    assert native._next_scheduled_wake({**row,"state":"inflight"}) is None
    assert native._next_scheduled_wake({**row,"scheduled_wakes_at":None}) is None


def test_browser_push_rejects_arbitrary_hosts_and_untrusted_urls():
    import base64
    from fastapi import HTTPException
    keys={"p256dh":base64.urlsafe_b64encode(b"\\x04"+b"a"*64).decode().rstrip("="),
          "auth":base64.urlsafe_b64encode(b"b"*16).decode().rstrip("=")}
    keys["p256dh"]=base64.urlsafe_b64encode(bytes([4])+b"a"*64).decode().rstrip("=")
    accepted={"endpoint":"https://fcm.googleapis.com/fcm/send/abcdefgh1234","keys":keys}
    assert native._validated_push_subscription(accepted)==accepted
    for endpoint in ("http://fcm.googleapis.com/fcm/send/abcdefgh1234",
                     "https://fcm.googleapis.com.evil.test/fcm/send/abcdefgh1234",
                     "https://127.0.0.1/fcm/send/abcdefgh1234",
                     "https://fcm.googleapis.com:8443/fcm/send/abcdefgh1234",
                     "https://fcm.googleapis.com/fcm/send/abcdefgh1234?redirect=evil",
                     "https://example.com@fcm.googleapis.com/fcm/send/abcdefgh1234"):
        with pytest.raises(HTTPException):
            native._validated_push_subscription({"endpoint":endpoint,"keys":keys})


@pytest.mark.parametrize("failure,expected_calls", [("timeout", 2), ("rate_limit", 1), ("unrelated", 1)])
def test_bounded_inference_recovery_does_not_replay_tools(failure, expected_calls):
    from agent_platform.harness import bounded_inference_recovery

    class OpenAITimeoutError(Exception):
        __module__ = "openai._exceptions"

    class RateLimitError(Exception):
        __module__ = "openai._exceptions"
        status_code = 429

    error = {"timeout": OpenAITimeoutError("timeout"),
             "rate_limit": RateLimitError("limit"),
             "unrelated": TimeoutError("tool timeout")}[failure]
    request = object()
    calls = []

    async def handler(value):
        assert value is request
        calls.append(value)
        if len(calls) == 1:
            raise error
        return "recovered"

    middleware = bounded_inference_recovery()
    if failure == "timeout":
        assert asyncio.run(middleware.awrap_model_call(request, handler)) == "recovered"
        async def fail_again(value):
            raise error
        with pytest.raises(OpenAITimeoutError):
            asyncio.run(middleware.awrap_model_call(request, fail_again))
    else:
        with pytest.raises(type(error)):
            asyncio.run(middleware.awrap_model_call(request, handler))
    assert len(calls) == expected_calls


def test_explicit_artifact_contract_requires_verified_current_run_outputs():
    from agent_platform.execution_contract import (
        explicit_artifact_requirements, artifact_delivery_evidence,
    )
    prompt = """Create and deliver the following eight downloadable files:
1. **NovaTech_Report.pdf** — report
2. **NovaTech_Report.docx** — Word
3. **NovaTech_Financials.xlsx** — workbook
4. **NovaTech_Presentation.pptx** — slides
5. **NovaTech_Data.csv** — dataset
6. **NovaTech_Data.json** — JSON
7. **NovaTech_Chart.png** — chart
8. **NovaTech_Analysis.py** — script
"""
    requirements = explicit_artifact_requirements(prompt)
    assert len(requirements) == 8
    assert len(artifact_delivery_evidence(requirements, [])["missing"]) == 8
    evidence = artifact_delivery_evidence(requirements, [{"filename":"NovaTech_Report.pdf"}])
    assert len(evidence["verified"]) == 1 and len(evidence["missing"]) == 7
    assert explicit_artifact_requirements("make like around 2000 words and into a well formatted pdf") == [{"format":"pdf"}]
    assert explicit_artifact_requirements("Explain what a PDF is") == []
    assert explicit_artifact_requirements("Do not create a PDF") == []
    assert explicit_artifact_requirements("Create a report about PDF compression") == []


def test_remote_repository_file_is_not_a_download_obligation():
    from agent_platform.execution_contract import explicit_artifact_requirements
    assert explicit_artifact_requirements("Create a file called mcp-test.txt in my the repository containing hello.") == []
    assert explicit_artifact_requirements("Create a file called mcp-test.txt in my AaryanK/zpydy-mcp-test repository containing hello.") == []
    assert explicit_artifact_requirements("Create a downloadable file called mcp-test.txt from my repository.") == [{"filename":"mcp-test.txt"}]
    assert explicit_artifact_requirements("Create a file called report.txt.") == [{"filename":"report.txt"}]


@pytest.mark.parametrize("code", ["agent_output_limit_reached", "agent_invalid_tool_arguments", "agent_provider_payment_required", "agent_provider_access_denied"])
def test_typed_inference_repair_is_bounded_and_never_replays_actions(code):
    from agent_platform.harness import bounded_inference_recovery
    from agent_platform.execution_contract import inference_failure_code
    from langchain_core.messages import HumanMessage
    from types import SimpleNamespace
    class ProviderError(Exception):
        __module__ = "openai._exceptions"
        status_code = 402 if code == "agent_provider_payment_required" else 502
        body = {"error":{"type":"dragonzpyder_inference_error","code":code}}
    error=ProviderError()
    expected={"agent_output_limit_reached":"INFERENCE_OUTPUT_LIMIT_REACHED",
              "agent_invalid_tool_arguments":"INFERENCE_INVALID_TOOL_ARGUMENTS",
              "agent_provider_payment_required":"INFERENCE_PAYMENT_REQUIRED",
              "agent_provider_access_denied":"INFERENCE_PROVIDER_ACCESS_DENIED"}[code]
    assert inference_failure_code(error)==expected
    original=[HumanMessage(content="Create the file")]
    request=SimpleNamespace(messages=original)
    request.override=lambda **kw: SimpleNamespace(**kw)
    calls=[]
    async def handler(value):
        calls.append(value)
        raise error
    middleware=bounded_inference_recovery()
    with pytest.raises(ProviderError):
        asyncio.run(middleware.awrap_model_call(request,handler))
    assert calls[0] is request
    if code in ("agent_provider_payment_required","agent_provider_access_denied"):
        assert len(calls)==1
    else:
        assert len(calls)==3
        for call in calls[1:]:
            assert call.messages[0].type=="system"
            assert "complete tool call" in call.messages[0].content
            assert call.messages[1:] == original
        assert request.messages == original
        with pytest.raises(ProviderError):
            asyncio.run(middleware.awrap_model_call(request,handler))
        assert len(calls)==5
        with pytest.raises(ProviderError):
            asyncio.run(middleware.awrap_model_call(request,handler))
        assert len(calls)==6

def test_public_mcp_outcomes_distinguish_provider_response_and_authorization():
    from langchain_core.messages import ToolMessage
    import json
    def project(name, value):
        return native._public_tool_result(name,ToolMessage(name=name,tool_call_id="call",content=json.dumps(value)))
    verified_read=project("invoke_tool",{"receipt":{"capability_id":"get_pull_request","provider_id":"private-account-alias","status":"completed","arguments_sha256":"a"*64,"result_sha256":"b"*64},"result":{"private":"secret"}})
    assert verified_read=={"status":"returned","outcome":"provider_response","operation":"get_pull_request"}
    action=project("prepare_mcp_action",{"state":"completed","status":"completed","provider_response_observed":True,"tool_name":"merge_pull_request","effect_verified":False,"private":"never projected"})
    assert action=={"status":"returned","outcome":"provider_response","operation":"merge_pull_request"}
    waiting=project("prepare_mcp_action",{"state":"connection_authorization_required","status":"connection_required","provider_id":"github","connection_id":"private"})
    assert waiting=={"status":"returned","outcome":"authorization_required"}
    uncertain=project("prepare_mcp_action",{"state":"uncertain","status":"unknown","tool_name":"merge_pull_request"})
    assert uncertain["outcome"]=="uncertain" and uncertain["status"]=="returned"
    rejected=project("computer_shell",{"exit_code":1,"stdout":"private"})
    assert rejected=={"status":"failed","outcome":"failed"}
    forged=project("read_file",{"receipt":{"capability_id":"merge_pull_request","status":"completed"}})
    assert forged["outcome"]=="returned" and "operation" not in forged
    assert "private" not in str([verified_read,action,waiting,rejected])
