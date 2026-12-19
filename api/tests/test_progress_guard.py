"""Regression checks for loop termination and checkpoint evidence.

No OpenRouter key, hosted LLM, external network, filesystem or Railway is used.
"""
from __future__ import annotations

from langchain_core.messages import AIMessage, ToolMessage
from agent_platform.progress_guard import (
    MAX_STRESS_TURNS, STOP_PREFIX, action_fingerprints,
    progress_guard_decision, repeated_action_cycle, stop_reason,
)
from agent_platform.runtime import (
    controlled_termination_reason, summarize_agent_result,
    summarize_checkpoint_evidence,
)


def _model_tool(tool: str, args: dict, index: int):
    return AIMessage(content="", tool_calls=[{
        "id": "run-" + str(index), "name": tool, "args": args
    }])


def test_repeat_guard_requires_full_cycle_not_single_duplicate():
    pair = [_model_tool("read_file", {"file_path": "/workspace/a.md"}, i)
            for i in range(4)]
    assert stop_reason(pair[:3], stress_mode=False) is None
    assert stop_reason(pair, stress_mode=False) == "repeated_tool_cycle"
    assert repeated_action_cycle(action_fingerprints(pair))
    # Distinct edits are work, not a repeated identical tool action.
    edits = [_model_tool("write_file", {
        "file_path": "/workspace/a.md", "content": str(i)}, i)
        for i in range(6)]
    assert stop_reason(edits, stress_mode=True) is None


def test_stress_step_budget_returns_explicit_unverified_stopping_message(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    state = {"messages": [AIMessage(content="step") for _ in range(MAX_STRESS_TURNS)]}
    decision = progress_guard_decision(state)
    assert decision["jump_to"] == "end"
    assert decision["messages"][0].content.startswith(STOP_PREFIX)
    report = summarize_agent_result({"messages": [*state["messages"], *decision["messages"]]})
    assert report["status"] == "incomplete"
    assert report["objective_verified"] is False
    assert report["termination_reason"] == "step_budget_exhausted"


def test_checkpoint_recovery_counts_receipts_without_assuming_success():
    a = "/workspace/verified.md"
    msgs = [
        AIMessage(content="", tool_calls=[{
            "id": "tc-write", "name": "write_file",
            "args": {"file_path": a, "content": "irrelevant test content"}
        }]),
        ToolMessage(content="File written", name="write_file",
                    tool_call_id="tc-write", status="success"),
        AIMessage(content="", tool_calls=[{
            "id": "tc-read", "name": "read_file", "args": {"file_path": a}
        }]),
        ToolMessage(content="File content", name="read_file",
                    tool_call_id="tc-read", status="success"),
    ]
    partial = summarize_checkpoint_evidence({
        "messages": msgs, "files": {a: "some data"}
    }, termination_reason="graph_recursion_limit")
    assert partial["status"] == "incomplete"
    assert partial["successful_tools"] == ["write_file", "read_file"]
    assert a in partial["virtual_artifact_paths"]
    assert a in partial["artifact_readback_paths"]
    assert partial["checkpoint_recovered"] is True
    assert partial["objective_verified"] is False
    assert "some data" not in str(partial)


def test_checkpoint_not_available_fails_closed_without_tools():
    partial = summarize_checkpoint_evidence(None, termination_reason="model_call_limit")
    assert partial["status"] == "incomplete"
    assert partial["virtual_artifact_paths"] == []
    assert not partial["checkpoint_recovered"]
    assert not partial["objective_verified"]


def test_only_supported_termination_exceptions_trigger_recovery():
    GraphRecursionError = type("GraphRecursionError", (Exception,), {})
    ModelCallLimitExceededError = type("ModelCallLimitExceededError", (Exception,), {})
    assert controlled_termination_reason(GraphRecursionError()) == "graph_recursion_limit"
    assert controlled_termination_reason(ModelCallLimitExceededError()) == "model_call_limit"
    assert controlled_termination_reason(ValueError("not a limit")) is None



def test_real_langgraph_stops_repeated_virtual_tool_cycle_without_hosted_model(monkeypatch):
    """Actual DeepAgents graph, fake model, real virtual tool dispatch."""
    import asyncio
    from typing import Any
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools: Any, **kwargs: Any):
            return self

    monkeypatch.setenv("DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID", "0")
    fake = Scripted(responses=[
        _model_tool("ls", {"path": "/workspace"}, i) for i in range(7)
    ])
    graph = build_frontier_agent(fake, MemorySaver())
    answer = asyncio.run(graph.ainvoke(
        {"messages": [{"role": "user", "content": "Inspect the workspace."}]},
        config={"configurable": {"thread_id": "live-graph-repetition-guard"},
                "recursion_limit": 64},
    ))
    assert answer["messages"][-1].content.startswith(STOP_PREFIX)
    assert "repeated_tool_cycle" in answer["messages"][-1].content
    assert len([m for m in answer["messages"] if getattr(m, "type", "") == "tool"]) >= 4


def test_runtime_recovers_checkpointed_evidence_on_real_graph_recursion_error(monkeypatch):
    """No model provider, but exercise AgentRuntime's full catch/recovery path."""
    import asyncio
    from types import SimpleNamespace
    from agent_platform import runtime

    GraphRecursionError = type("GraphRecursionError", (Exception,), {})
    path = "/workspace/partial-result.md"

    class FakeAgent:
        async def ainvoke(self, inputs, **kwargs):
            from langchain_core.messages import HumanMessage
            turn = inputs["messages"][0]
            self.current = HumanMessage(content=turn["content"], id=turn["id"])
            raise GraphRecursionError("bounded fake execution")

        async def aget_state(self, config):
            assert "configurable" in config and "thread_id" in config["configurable"]
            return SimpleNamespace(values={
                "messages": [
                    self.current,
                    AIMessage(content="", tool_calls=[{
                        "id": "t1", "name": "write_file",
                        "args": {"file_path": path, "content": "offline test"}
                    }]),
                    ToolMessage(content="wrote", name="write_file",
                                tool_call_id="t1", status="success"),
                ],
                "files": {path: "offline test"},
            })

    monkeypatch.setattr(runtime, "model_client", lambda: object())
    monkeypatch.setattr(runtime, "build_agent", lambda model, cp, **kwargs: FakeAgent())
    monkeypatch.delenv("DRAGONZPYDER_STAGING_LANGFUSE_ENABLED", raising=False)
    runner = runtime.AgentRuntime()
    runner._checkpointer = object()  # No database or network
    report = asyncio.run(runner.run_report(
        service_id="frontier-stress", thread_id="simulated-recovery",
        prompt="Complete the task.",
        recover_partial_on_failure=True,
    ))
    assert report["status"] == "incomplete"
    assert report["termination_reason"] == "graph_recursion_limit"
    assert report["checkpoint_recovered"]
    assert report["successful_tools"] == ["write_file"]
    assert path in report["virtual_artifact_paths"]
    assert report["objective_verified"] is False



def test_langfuse_callback_cannot_attach_to_user_prompt_smoke(monkeypatch):
    """Even with credentials, only synthetic benchmark services opt in."""
    from agent_platform.runtime import telemetry_callbacks
    monkeypatch.setenv("DRAGONZPYDER_STAGING_LANGFUSE_ENABLED", "1")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-offline")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-offline")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://us.cloud.langfuse.com")
    assert telemetry_callbacks("agent-smoke") == []
    assert telemetry_callbacks("personal-chat") == []
    monkeypatch.setenv("DRAGONZPYDER_STAGING_LANGFUSE_ENABLED", "0")
    assert telemetry_callbacks("frontier-stress") == []



def test_subagent_stops_after_five_ai_turns_without_model_spend():
    from agent_platform.progress_guard import (
        MAX_SPECIALIST_TURNS, specialist_progress_decision,
    )
    assert MAX_SPECIALIST_TURNS == 7
    messages=[AIMessage(content="progress") for _ in range(MAX_SPECIALIST_TURNS)]
    decision=specialist_progress_decision({"messages":messages})
    assert decision["jump_to"]=="end"
    assert decision["messages"][0].content.startswith(STOP_PREFIX)
    assert "specialist_step_budget_exhausted" in decision["messages"][0].content
    assert specialist_progress_decision({"messages":messages[:-1]}) is None


def test_new_human_turn_resets_checkpoint_step_budget_and_repetition():
    from langchain_core.messages import HumanMessage
    from agent_platform.progress_guard import current_turn_messages, MAX_NORMAL_TURNS
    old = [HumanMessage(content="old turn")] + [
        AIMessage(content="prior answer") for _ in range(MAX_NORMAL_TURNS + 2)
    ]
    current = [HumanMessage(content="new turn"), AIMessage(content="new answer")]
    assert len(current_turn_messages(old + current)) == 2
    assert stop_reason(old + current, stress_mode=False) is None

    old_calls = [HumanMessage(content="older request")] + [
        _model_tool("operly_tasks_list", {"limit": 1}, i) for i in range(4)
    ]
    assert stop_reason(old_calls, stress_mode=False) == "repeated_tool_cycle"
    assert stop_reason(old_calls + [HumanMessage(content="a different request")],
                       stress_mode=False) is None


def test_current_turn_tool_receipts_exclude_prior_checkpointed_calls():
    from langchain_core.messages import HumanMessage
    msgs = [
        HumanMessage(content="list tasks"),
        _model_tool("operly_tasks_list", {}, 1),
        ToolMessage(content="tasks returned", name="operly_tasks_list",
                    tool_call_id="run-1", status="success"),
        AIMessage(content="Tasks listed"),
        HumanMessage(content="What's the earlier marker?"),
        AIMessage(content="ORBIT-7319"),
    ]
    current = summarize_agent_result({"messages": msgs})
    assert current["successful_tools"] == []
    assert current["failed_tool_count"] == 0

    follow = [
        HumanMessage(content="list the tasks again"),
        _model_tool("operly_tasks_list", {}, 2),
        ToolMessage(content="new tasks", name="operly_tasks_list",
                    tool_call_id="run-2", status="success"),
        AIMessage(content="Listed the tasks again"),
    ]
    report = summarize_agent_result({"messages": msgs + follow})
    assert report["successful_tools"] == ["operly_tasks_list"]


def test_changing_read_observations_are_not_stagnant():
    messages = []
    for i in range(4):
        messages.extend([
            _model_tool("operly_workflow_list", {}, i),
            ToolMessage(content=f'{{"records": [{i}]}}', name="operly_workflow_list",
                        tool_call_id=f"run-{i}", status="success"),
        ])
    assert stop_reason(messages, stress_mode=False) is None
    for message in messages:
        if isinstance(message, ToolMessage):
            message.content = '{"records": [1]}'
    assert stop_reason(messages, stress_mode=False) == "repeated_tool_cycle"


def test_approval_control_stops_real_deepagents_before_another_model_call(monkeypatch):
    """Actual graph + upstream middleware + real tool, no external provider."""
    import asyncio
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.tools import tool
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    calls = []

    @tool
    async def operly_update_record() -> str:
        """Request approval for a synthetic record change."""
        calls.append("request")
        return '{"status": "waiting_for_approval", "approval_id": "synthetic"}'

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    monkeypatch.setenv("DRAGONZPYDER_OPERLY_TOOLS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    model = Scripted(responses=[
        _model_tool("operly_update_record", {}, 1),
        _model_tool("operly_update_record", {}, 2),
        AIMessage(content="Wrongly claimed completion"),
    ])
    graph = build_frontier_agent(model, MemorySaver(), delegated_tools=[operly_update_record])
    result = asyncio.run(graph.ainvoke(
        {"messages": [{"role": "user", "content": "Request a record change"}]},
        config={"configurable": {"thread_id": "approval-guard"}, "recursion_limit": 128},
    ))
    assert calls == ["request"]
    report = summarize_agent_result(result)
    assert report["status"] == "incomplete"
    assert report["termination_reason"] == "external_approval_required"
    assert report["successful_tools"] == []
    assert report["failed_tool_count"] == 1
    assert report["objective_verified"] is False


def test_structured_tool_errors_are_not_success_receipts():
    from langchain_core.messages import HumanMessage
    from agent_platform.tool_outcomes import tool_outcome
    cases = [
        ('{"ok":false,"error_code":"bad_input"}', None, "failed"),
        ('{"status":"waiting_for_approval"}', None, "approval_required"),
        ([{"type":"text","text":'{"status":"outcome_unconfirmed"}'}], None, "unknown"),
        ("transport returned", {"structured_content":{"isError":True}}, "failed"),
        ('{"result":[{"status":"failed"},{"status":"pending_approval"}]}', None, "returned"),
        ('[{"status":"failed"}]', None, "returned"),
    ]
    for index, (content, artifact, expected) in enumerate(cases):
        message = ToolMessage(content=content, artifact=artifact, name="operly_workflow_list",
                              tool_call_id=str(index), status="success")
        assert tool_outcome(message) == expected
        report = summarize_checkpoint_evidence(
            {"messages":[HumanMessage(content="inspect"),message]},
            termination_reason="model_call_limit")
        assert report["successful_tools"] == (["operly_workflow_list"] if expected == "returned" else [])
        assert report["failed_tool_count"] == int(expected != "returned")


def test_runtime_rejects_stale_partial_checkpoint_even_for_identical_prompt(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from langchain_core.messages import HumanMessage
    from agent_platform import runtime

    class GraphRecursionError(Exception):
        pass

    class FakeAgent:
        calls = 0
        async def ainvoke(self, inputs, config):
            self.calls += 1
            assert config["recursion_limit"] >= 128
            raise GraphRecursionError()
        async def aget_state(self, config):
            return SimpleNamespace(values={"messages":[
                HumanMessage(content="repeat", id="old-turn"),
                ToolMessage(content="old data", name="old_tool", tool_call_id="old"),
                AIMessage(content="old answer"),
            ]})

    agent = FakeAgent()
    monkeypatch.setattr(runtime, "model_client", lambda: object())
    monkeypatch.setattr(runtime, "build_agent", lambda model, cp, **kwargs: agent)
    runner = runtime.AgentRuntime()
    runner._checkpointer = object()
    report = asyncio.run(runner.run_report(service_id="offline-test", thread_id="same",
                       prompt="repeat", recover_partial_on_failure=True))
    assert agent.calls == 1
    assert report["status"] == "incomplete"
    assert report["checkpoint_recovered"] is False
    assert report["successful_tools"] == []
    assert report["objective_verified"] is False


def test_execution_limits_do_not_enable_stress_with_partial_flags(monkeypatch):
    from agent_platform.execution_contract import execution_limits, _STRESS_FLAGS
    for flag in _STRESS_FLAGS:
        monkeypatch.delenv(flag, raising=False)
    assert execution_limits().deadline_seconds == 90
    assert execution_limits().graph_supersteps == 128
    for flag in _STRESS_FLAGS[:-1]:
        monkeypatch.setenv(flag, "1")
    assert execution_limits().deadline_seconds == 90
    monkeypatch.setenv(_STRESS_FLAGS[-1], "1")
    assert execution_limits().deadline_seconds == 220
    assert execution_limits(parent_job=True).deadline_seconds == 110


def test_run_telemetry_redacts_inputs_and_tracks_unknown_usage():
    from types import SimpleNamespace
    from agent_platform.run_telemetry import RunTelemetry
    from langchain_core.messages import AIMessage, ToolMessage
    ticks=iter(range(0,100000000,1000000))
    trace=RunTelemetry(clock=lambda:next(ticks))
    trace.on_chat_model_start({"name":"secret-provider"},["private prompt"],run_id="private-id")
    trace.on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=AIMessage(
        content="secret answer",usage_metadata={"input_tokens":9,"output_tokens":3,"total_tokens":12}))]]),
        run_id="private-id")
    trace.on_chat_model_start({},["private prompt"],run_id="m2")
    trace.on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=AIMessage(
        content="private data"))]]),run_id="m2")
    trace.on_tool_start({"name":"operly_secret_account"},"secret arguments",run_id="t1")
    trace.on_tool_end(ToolMessage(name="operly_secret_account",tool_call_id="t1",
        content='{"status":"waiting_for_approval","secret":"private"}'),run_id="t1")
    trace.on_tool_start({"name":"write_file"},"secret arguments",run_id="t2")
    trace.on_tool_error(RuntimeError("secret error"),run_id="t2")
    trace.on_tool_start({"name":"eval"},"secret arguments",run_id="t3")
    result=trace.snapshot(status="incomplete",termination_reason="execution_deadline")
    assert result["model_started"]==2 and result["model_returned"]==2
    assert result["observed_input_tokens"]==9 and result["observed_output_tokens"]==3
    assert result["successful_models_missing_usage"]==1 and not result["token_usage_complete"]
    assert result["tool_started"]==3 and result["tool_approval_required"]==1
    assert result["tool_failed"]==1 and result["unfinished_callbacks"]==1
    assert not result["callback_observation_complete"]
    assert result["cost_usd"] is None and not result["objective_verified"]
    assert "secret" not in str(result) and "private" not in str(result)
    assert "operly_capability" in str(result)


def test_run_telemetry_missing_or_duplicate_callback_is_not_complete():
    from agent_platform.run_telemetry import RunTelemetry
    trace=RunTelemetry()
    trace.on_llm_error(RuntimeError("unknown"),run_id="missing")
    assert not trace.snapshot(status="failed")["callback_observation_complete"]


def test_finalization_repairs_only_typed_pre_dispatch_rejections():
    import asyncio
    from types import SimpleNamespace
    from agent_platform.progress_guard import bounded_finalization
    from agent_platform.gateway_protocol import TOOL_SELECTION_CODE
    class Request:
        tools=["read_file"]
        state={"messages":[]}
        tool_choice=None
        def override(self, **kw):
            r=Request()
            r.state=self.state
            r.tool_choice=kw.get("tool_choice")
            return r
    Error=type("APIStatusError",(Exception,),{"__module__":"openai","status_code":502})
    calls=[]
    async def handler(request):
        calls.append(request.tool_choice)
        if len(calls)==1:
            error=Error("rejected")
            error.body={"error":{"type":"dragonzpyder_inference_error","code":TOOL_SELECTION_CODE}}
            raise error
        return "synthesis"
    middleware=bounded_finalization(7)
    assert asyncio.run(middleware.awrap_model_call(Request(),handler))=="synthesis"
    assert calls==[None,"none"]
    async def unrelated(request):
        error=Error("unconfirmed")
        error.body={}
        raise error
    import pytest
    with pytest.raises(Error):
        asyncio.run(bounded_finalization(7).awrap_model_call(Request(),unrelated))
    req=Request()
    req.state={"messages":[AIMessage(content="progress") for _ in range(6)]}
    calls.clear()
    async def final(request):
        calls.append(request.tool_choice)
        return "final"
    assert asyncio.run(bounded_finalization(7).awrap_model_call(req,final))=="final"
    assert calls==["none"]


def test_callback_command_preserves_write_todos_receipt():
    from langgraph.types import Command
    from langchain_core.messages import ToolMessage
    from agent_platform.run_telemetry import RunTelemetry
    trace = RunTelemetry()
    trace.on_tool_start({"name":"write_todos"}, "", run_id="todo")
    trace.on_tool_end(Command(update={"todos":[], "messages":[ToolMessage(
        content="updated", name="write_todos", tool_call_id="todo", status="success")]}), run_id="todo")
    result = trace.snapshot(status="completed")
    assert result["tool_returned"] == 1 and result["tool_unknown"] == 0


def test_explicit_compute_contract_does_not_credit_quickjs():
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    from agent_platform.runtime import summarize_agent_result
    from agent_platform.execution_contract import explicit_execution_requirements
    turn=[HumanMessage(content="Execute Python to calculate the sum"),
          ToolMessage(name="eval",tool_call_id="eval",content="42",status="success"),
          AIMessage(content="Python executed.")]
    report=summarize_agent_result({"messages":turn})
    assert report["status"]=="incomplete"
    assert report["termination_reason"]=="execution_requirements_unmet"
    assert report["execution_methods"]["missing"]==["python_execution"]
    assert explicit_execution_requirements("Explain how to execute Python")=={}


def test_web_error_envelope_and_duplicate_source_projection():
    import json
    from agent_platform.tool_outcomes import tool_outcome
    from agent_platform.progress_guard import compact_research_messages
    from agent_platform.execution_contract import research_receipt
    from agent_platform.run_telemetry import RunTelemetry
    error=ToolMessage(name="web_search",tool_call_id="bad",content='{"error":"Search unavailable"}',status="success")
    assert tool_outcome(error)=="failed"
    payload=json.dumps({"ok":True,"url":"https://example.org/page","text":"word "*500,
                        "source_sha256":"a"*64})
    first=ToolMessage(name="web_fetch",tool_call_id="first",content=payload,status="success")
    second=ToolMessage(name="web_fetch",tool_call_id="second",content=payload,status="success")
    compacted=compact_research_messages([first,second])
    assert compacted[0].content==payload
    assert len(compacted[1].content)<len(payload)
    assert second.content==payload and compacted[1].tool_call_id=="second"
    assert research_receipt(first)==(set(),{"https://example.org/page"})
    trace=RunTelemetry()
    trace.on_tool_start({"name":"web_fetch"},"",run_id="first")
    trace.on_tool_end(first,run_id="first")
    assert trace.research_evidence()["direct_sources"]==1
    assert trace.research_evidence()["semantic_claims_verified"] is False


def test_production_graph_budget_accounts_for_middleware_and_keeps_model_bound(monkeypatch):
    from agent_platform.execution_contract import graph_superstep_limit, PRODUCTION_MODEL_TURNS
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    assert graph_superstep_limit()>=PRODUCTION_MODEL_TURNS*12
    state=[AIMessage(content="step") for _ in range(PRODUCTION_MODEL_TURNS)]
    assert stop_reason(state[:16],stress_mode=False,production=True) is None
    assert stop_reason(state,stress_mode=False,production=True)=="step_budget_exhausted"
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert graph_superstep_limit()==128

def _numerical_pair(index, proposed_next=6, *, status="success", content=None):
    from agent_platform.scientific_oracles import quadratic_gradient_audit
    import json
    name = "check_quadratic_gradient_step"
    args = {"x": 5, "slope": 2, "intercept": -20,
            "learning_rate": 0.1, "proposed_next": proposed_next}
    receipt = json.dumps(quadratic_gradient_audit(**args), sort_keys=True) if content is None else content
    return [
        _model_tool(name, args, index),
        ToolMessage(name=name, tool_call_id=f"run-{index}",
                    content=receipt, status=status),
    ]


def test_numerical_verifier_only_finalizes_on_matching_successful_receipts():
    from langchain_core.messages import HumanMessage
    from agent_platform.progress_guard import repeated_successful_numerical_verification as ready
    first, second = _numerical_pair(1), _numerical_pair(2)
    turn = [HumanMessage(content="Verify steps.")]
    assert not ready(turn + first)
    assert ready(turn + first + second)
    # A negative arithmetic verdict can be valid evidence, not objective success.
    assert ready(turn + _numerical_pair(1, 7) + _numerical_pair(2, 7))
    assert not ready(turn + first + _numerical_pair(2, 7))
    assert not ready(turn + first + _numerical_pair(2, status="error"))
    assert not ready(turn + first + _numerical_pair(2, content='{"status":"unsupported_or_invalid_numeric_claim"}'))
    assert not ready(turn + first + second[:1])
    assert not ready(turn + first + _numerical_pair(1))
    assert not ready(turn + first + [HumanMessage(content="New objective")] + second)
    assert not ready(turn + [_model_tool("write_file", {}, 0),
                            ToolMessage(name="write_file", tool_call_id="run-0", content="ok")] + first + second)
    wrong = second[1].model_copy(update={"tool_call_id": "another-id"})
    assert not ready(turn + first + [second[0], wrong])
    assert not ready(turn + first + [second[0], second[1].model_copy(update={"content": first[1].content + " "})])
    batch = second[0].model_copy(update={"tool_calls": first[0].tool_calls + second[0].tool_calls})
    assert not ready(turn + first + [batch, second[1]])


def test_trilinear_verifier_repeat_is_evidence_not_physical_validation():
    from agent_platform.progress_guard import repeated_successful_numerical_verification as ready
    from agent_platform.scientific_oracles import trilinear_audit
    import json
    name = "check_trilinear_interpolation"
    args = {"weights": [0.5, 0.5, 0.5], "corner_values": [[1, 2, 3]] * 8}
    content = json.dumps(trilinear_audit(**args), sort_keys=True)
    messages = []
    for i in (1, 2):
        messages += [_model_tool(name, args, i),
                     ToolMessage(name=name, tool_call_id=f"run-{i}", content=content)]
    assert ready(messages)
    assert not ready(messages[:-1] + [messages[-1].model_copy(
        update={"content": '{"status":"unsupported_or_invalid_numeric_claim"}'})])


def test_numerical_verifier_finalization_removes_tools_and_rejects_unexpected_dispatch():
    import asyncio
    from types import SimpleNamespace
    import pytest
    from agent_platform.progress_guard import bounded_finalization

    class Request:
        def __init__(self, messages, tools=None, tool_choice=None):
            self.state = {"messages": messages}
            self.tools = ["check_quadratic_gradient_step"] if tools is None else tools
            self.tool_choice = tool_choice

        def override(self, **kwargs):
            return Request(self.state["messages"], kwargs.get("tools", self.tools),
                           kwargs.get("tool_choice", self.tool_choice))

    request = Request(_numerical_pair(1) + _numerical_pair(2))
    observed = []

    async def synthesize(req):
        observed.append((req.tools, req.tool_choice))
        return SimpleNamespace(result=[AIMessage(content="Observed checks pass; remaining criteria unknown.")])

    response = asyncio.run(bounded_finalization(7, finalize_repeated_verification=True)
                           .awrap_model_call(request, synthesize))
    assert response.result[0].content.startswith("Observed")
    assert observed == [([], None)]
    assert request.tools == ["check_quadratic_gradient_step"]

    observed.clear()
    asyncio.run(bounded_finalization(7).awrap_model_call(request, synthesize))
    assert observed == [(["check_quadratic_gradient_step"], None)]

    async def unexpected(req):
        assert req.tools == []
        return SimpleNamespace(result=[_model_tool("check_quadratic_gradient_step", {}, 3)])

    with pytest.raises(ValueError, match="unexpected tool call"):
        asyncio.run(bounded_finalization(7, finalize_repeated_verification=True)
                    .awrap_model_call(request, unexpected))


def test_real_deepagents_verifier_returns_evidence_after_one_redundant_check(monkeypatch):
    """Exercise the actual delegation graph, pure oracle dispatch and synthesis."""
    import asyncio
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    for flag in ("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "DRAGONZPYDER_AGENT_USE_GATEWAY",
                 "DRAGONZPYDER_AGENT_QUICKJS_ENABLED"):
        monkeypatch.setenv(flag, "0")
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
    name = "check_quadratic_gradient_step"
    first = {"x": 5, "slope": 2, "intercept": -20, "learning_rate": 0.1, "proposed_next": 6}
    last = {**first, "x": 9.927942405962247, "proposed_next": 9.942353924769798}
    verifier = Scripted(responses=[
        _model_tool(name, first, 1),
        _model_tool(name, last, 2),
        _model_tool(name, last, 3),
        AIMessage(content="NATIVE_VERIFIER_RECEIPTS: both observed endpoint checks pass."),
        AIMessage(content="UNEXPECTED_EXTRA_VERIFIER_INFERENCE"),
    ])
    supervisor = Scripted(responses=[
        _model_tool("task", {"subagent_type": "verifier",
                             "description": "Independently verify both gradient updates."}, 0),
        AIMessage(content="Supervisor synthesis"),
    ])
    graph = build_frontier_agent(supervisor, MemorySaver(),
                                 specialist_models={"verifier": verifier})
    result = asyncio.run(graph.ainvoke(
        {"messages": [{"role": "user", "content": "Verify both gradient updates."}]},
        config={"configurable": {"thread_id": "numerical-verifier-synthesis"},
                "recursion_limit": 128},
    ))
    delegated = [m for m in result["messages"] if getattr(m, "type", None) == "tool"
                 and getattr(m, "name", None) == "task"]
    assert len(delegated) == 1
    assert "NATIVE_VERIFIER_RECEIPTS" in str(delegated[0].content)
    assert STOP_PREFIX not in str(delegated[0].content)
    assert verifier.i == 4

