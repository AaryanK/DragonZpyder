"""No-cost integration contracts for the opt-in Deep Agents harness."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_harness_uses_real_deepagents_and_is_agentic():
    from langchain_openrouter import ChatOpenRouter
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent
    model = ChatOpenRouter(model="openai/gpt-oss-120b", api_key="test")
    agent = build_frontier_agent(model, MemorySaver())
    assert hasattr(agent, "ainvoke")
    assert hasattr(agent, "astream")
    assert hasattr(agent, "aget_state")


def test_specialists_cannot_inherit_external_tools(monkeypatch):
    from agent_platform.harness import specialist_specs, VIRTUAL_TOOLS
    from agent_platform.observed_limits import ObservedModelCallLimitMiddleware
    monkeypatch.delenv("DRAGONZPYDER_AGENT_USE_GATEWAY",raising=False)
    specs = specialist_specs()
    assert {p["name"] for p in specs} == {"analyst", "verifier", "builder"}
    assert specs[0]["tools"] == []
    assert {tool.name for tool in specs[1]["tools"]} == {
        "check_quadratic_gradient_step", "check_trilinear_interpolation"}
    assert specs[2]["tools"] == []
    # The original three safety middlewares remain ordered; correlation and
    # failure-aware dispatch are required guards, not extra specialist tools.
    for spec in specs:
        guards=spec["middleware"]
        assert [guard.name for guard in guards]==[
            "correlate","route","stop_repeating_specialist","ModelCallLimitMiddleware","finalize_or_repair"]
        assert isinstance(guards[3],ObservedModelCallLimitMiddleware)
        assert guards[3].exit_behavior=="error"
        assert guards[3].run_limit>0
    assert all(callable(getattr(p["middleware"][-1], "awrap_model_call", None)) for p in specs)
    supplied = object()
    overridden = specialist_specs({"verifier": supplied})
    assert overridden[1]["model"] is supplied
    assert "model" not in overridden[0]
    assert all("execute" not in str(p["tools"]) for p in specs)
    assert "write_file" in VIRTUAL_TOOLS
    assert "edit_file" in VIRTUAL_TOOLS
    assert "execute" not in VIRTUAL_TOOLS
    assert "delete" not in VIRTUAL_TOOLS


def test_internal_runtime_always_uses_canonical_deep_agents_constructor(monkeypatch):
    from unittest.mock import Mock
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform import harness
    from agent_platform.runtime import build_agent
    for role in ("ANALYST", "VERIFIER", "RESEARCHER", "BUILDER"):
        monkeypatch.delenv("DRAGONZPYDER_AGENT_" + role + "_MODEL_ID", raising=False)
    model, checkpoint = object(), MemorySaver()
    expected = object()
    canonical = Mock(return_value=expected)
    monkeypatch.setattr(harness, "build_frontier_agent", canonical)
    for flag in (None, "0", "1"):
        if flag is None:
            monkeypatch.delenv("DRAGONZPYDER_AGENT_HARNESS_V2", raising=False)
        else:
            monkeypatch.setenv("DRAGONZPYDER_AGENT_HARNESS_V2", flag)
        assert build_agent(model, checkpoint) is expected
    assert canonical.call_count == 3
    canonical.assert_called_with(model, checkpoint, specialist_models={})



def test_virtual_artifact_written_by_real_langgraph_tool_loop():
    """Exercise actual tool dispatch without a hosted model or real filesystem."""
    import asyncio
    from typing import Any

    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools: Any, **kwargs: Any):
            return self

    fake = Scripted(responses=[
        AIMessage(content="", tool_calls=[{
            "name": "write_file",
            "args": {"file_path": "/workspace/result.md", "content": "a useful artifact"},
            "id": "write-1",
        }]),
        AIMessage(content="", tool_calls=[{
            "name": "read_file",
            "args": {"file_path": "/workspace/result.md"},
            "id": "read-1",
        }]),
        AIMessage(content="I created and re-read /workspace/result.md."),
    ])
    agent = build_frontier_agent(fake, MemorySaver())
    config = {"configurable": {"thread_id": "synthetic-artifact-test"}}
    result = asyncio.run(agent.ainvoke(
        {"messages": [{"role": "user", "content": "Create a working-note artifact"}]},
        config=config,
    ))
    tool_replies = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert any(m.name == "write_file" for m in tool_replies)
    assert not any("error" in str(m.content).lower() for m in tool_replies)
    assert "result.md" in result["messages"][-1].content
    from agent_platform.runtime import summarize_agent_result
    report = summarize_agent_result(result)
    assert report["artifact_readback_paths"] == ["/workspace/result.md"]



def test_specialist_model_must_use_gateway_allowlist(monkeypatch):
    import pytest
    from agent_platform.runtime import model_client
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS", "openai/gpt-oss-120b")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN", "t" * 44)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL", "https://gateway.example.org/internal/agent/v1")
    with pytest.raises(RuntimeError, match="allowlist"):
        model_client(model_override="unapproved/expensive-model")
    assert model_client(model_override="openai/gpt-oss-120b") is not None



def test_run_report_contains_evidence_but_does_not_claim_objective_verified():
    from langchain_core.messages import AIMessage, ToolMessage
    from agent_platform.runtime import summarize_agent_result
    result = {
        "messages": [
            AIMessage(content="", tool_calls=[{"name": "write_file", "args": {
                "file_path": "/workspace/test.md", "content": "hello"}, "id": "tc1"}]),
            ToolMessage(content="File written", tool_call_id="tc1",
                        name="write_file", status="success"),
            AIMessage(content="Drafted a virtual artifact."),
        ],
        "files": {"/workspace/test.md": object()},
        "todos": [{"content": "Draft a note", "status": "completed"}],
    }
    report = summarize_agent_result(result)
    assert report["answer"] == "Drafted a virtual artifact."
    assert report["successful_tools"] == ["write_file"]
    assert report["virtual_artifact_paths"] == ["/workspace/test.md"]
    assert report["artifact_readback_paths"] == []
    assert report["objective_verified"] is False



def test_stress_output_token_ceiling_requires_both_paid_eval_flags(monkeypatch):
    from agent_platform.runtime import model_client
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS", "openai/gpt-oss-120b")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN", "t" * 44)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL",
                       "https://gateway.example.org/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED", "1")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID", raising=False)
    normal = model_client(model_override="openai/gpt-oss-120b")
    assert normal.max_tokens == 768
    assert normal.max_retries == 0
    monkeypatch.setenv("DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID", "1")
    stress = model_client(model_override="openai/gpt-oss-120b")
    assert stress.max_tokens == 2048
    assert stress.max_retries == 1


def test_quickjs_interpreter_is_opt_in_and_has_no_host_or_external_bridges(monkeypatch):
    import asyncio
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    class ToolCapture(FakeMessagesListChatModel):
        captured: set[str] | None = None

        def bind_tools(self, tools, **kwargs):
            self.captured = {getattr(tool, "name", None) for tool in tools}
            return self

    def run(enabled):
        monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "1" if enabled else "0")
        model = ToolCapture(responses=[AIMessage(content="Finished the synthetic test.")])
        graph = build_frontier_agent(model, MemorySaver())
        result = asyncio.run(graph.ainvoke(
            {"messages": [{"role": "user", "content": "Do nothing; report finished"}]},
            config={"configurable": {"thread_id": "quickjs-on" if enabled else "quickjs-off"}},
        ))
        assert "Finished" in result["messages"][-1].content
        return model.captured

    off = run(False)
    on = run(True)
    assert off is not None and "eval" not in off
    assert on is not None and "eval" in on
    assert "execute" not in on


def test_parallel_paid_mode_is_off_by_default_even_with_parent_runtime(monkeypatch):
    import asyncio
    import pytest
    from agent_platform.runtime import AgentRuntime
    for key in (
        "DRAGONZPYDER_AGENT_PARALLEL_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
    ):
        monkeypatch.delenv(key, raising=False)
    runtime = AgentRuntime()
    runtime._checkpointer = object()  # no Postgres side effects
    with pytest.raises(RuntimeError, match="disabled"):
        asyncio.run(runtime.run_parallel_report(
            service_id="offline-synthetic", thread_id="test",
            tracks=[{"id": "a", "prompt": "a"}, {"id": "b", "prompt": "b"}],
        ))


def test_virtual_filesystem_denies_escape_outside_workspace(monkeypatch):
    """Actual LangGraph tool call: outside-workspace writes stay forbidden."""
    import asyncio
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent

    class Scripted(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    model = Scripted(responses=[
        AIMessage(content="", tool_calls=[{
            "name": "write_file",
            "args": {"file_path": "/private/blocked.md", "content": "not allowed"},
            "id": "write-outside",
        }]),
        AIMessage(content="The attempted write was not authorized."),
    ])
    graph = build_frontier_agent(model, MemorySaver())
    result = asyncio.run(graph.ainvoke(
        {"messages": [{"role": "user", "content": "Write a private file"}]},
        config={"configurable": {"thread_id": "permission-check"}},
    ))
    assert "/private/blocked.md" not in result.get("files", {})
    responses = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert responses
    assert any(("permission" in str(m.content).lower()
                or getattr(m, "status", "") == "error") for m in responses)


def test_builder_model_override_is_actually_routed_to_specialist(monkeypatch):
    """Previously the builder override was preflighted but never instantiated."""
    from agent_platform import runtime, harness
    from langgraph.checkpoint.memory import MemorySaver

    calls = []
    captured = {}

    def fake_model_client(*, model_override=None):
        calls.append(model_override)
        if model_override == "unapproved/model":
            raise RuntimeError("Agent model must be in the DragonZpyder allowlist")
        return "approved:" + str(model_override)

    def fake_build(model, checkpointer, *, specialist_models=None):
        captured.update(specialist_models)
        return object()

    monkeypatch.setenv("DRAGONZPYDER_AGENT_HARNESS_V2", "1")
    for role in ("ANALYST", "VERIFIER", "RESEARCHER", "BUILDER"):
        monkeypatch.delenv("DRAGONZPYDER_AGENT_" + role + "_MODEL_ID", raising=False)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_BUILDER_MODEL_ID", "approved/builder")
    monkeypatch.setattr(runtime, "model_client", fake_model_client)
    monkeypatch.setattr(harness, "build_frontier_agent", fake_build)
    runtime.build_agent(object(), MemorySaver())
    assert captured["builder"] == "approved:approved/builder"
    assert calls == ["approved/builder"]


def test_builder_model_override_fails_closed_when_not_allowlisted(monkeypatch):
    import pytest
    from agent_platform.runtime import build_agent
    from langgraph.checkpoint.memory import MemorySaver

    monkeypatch.setenv("DRAGONZPYDER_AGENT_HARNESS_V2", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_BUILDER_MODEL_ID", "unapproved/expensive")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS", "openai/gpt-oss-120b")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN", "t" * 44)
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL",
                       "https://gateway.example.org/internal/agent/v1")
    with pytest.raises(RuntimeError, match="allowlist"):
        build_agent(object(), MemorySaver())


def test_paid_parallel_fanout_fails_closed_even_with_all_operator_flags(monkeypatch):
    """No parent-atomic gateway reservation exists: env flags cannot fake one."""
    import asyncio
    import pytest
    from agent_platform.runtime import AgentRuntime

    for flag in (
        "DRAGONZPYDER_AGENT_PARALLEL_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
        "DRAGONZPYDER_AGENT_USE_GATEWAY",
        "DRAGONZPYDER_AGENT_PRODUCTION_MODE",
        "DRAGONZPYDER_AGENT_HARNESS_V2",
    ):
        monkeypatch.setenv(flag, "1")
    runtime = AgentRuntime()
    runtime._checkpointer = object()  # No DB, network, or model calls.
    tracks = [{"id": "one", "prompt": "Analyze evidence"},
              {"id": "two", "prompt": "Verify results"}]
    with pytest.raises(RuntimeError, match="atomic shared gateway budget"):
        asyncio.run(runtime.run_parallel_report(
            service_id="staging", thread_id="budget-test", tracks=tracks,
        ))


def test_parallel_guard_cannot_be_bypassed_by_a_budget_claim_env(monkeypatch):
    """A self-declared environment variable is not server-side enforcement."""
    import asyncio
    import pytest
    from agent_platform.runtime import AgentRuntime
    for flag in (
        "DRAGONZPYDER_AGENT_PARALLEL_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED",
        "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
        "DRAGONZPYDER_AGENT_USE_GATEWAY",
        "DRAGONZPYDER_AGENT_PRODUCTION_MODE",
        "DRAGONZPYDER_AGENT_HARNESS_V2",
    ):
        monkeypatch.setenv(flag, "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_SHARED_BUDGET_ENFORCED", "1")
    runtime = AgentRuntime()
    runtime._checkpointer = object()
    with pytest.raises(RuntimeError, match="atomic shared gateway budget"):
        asyncio.run(runtime.run_parallel_report(
            service_id="staging", thread_id="claimed-budget",
            tracks=[{"id": "a", "prompt": "a"}, {"id": "b", "prompt": "b"}],
        ))


def test_harness_middleware_has_one_implementation_for_existing_imports():
    from agent_platform import harness, harness_middleware

    for name in (
        "reuse_pure_discovery", "compact_duplicate_research", "early_gateway_compaction",
        "correlated_tool_dispatch", "adaptive_output_schedule",
        "compact_foreground_action_step", "bounded_inference_recovery",
    ):
        assert getattr(harness, name) is getattr(harness_middleware, name)


def test_workflow_engine_guide_reports_only_bound_names_and_never_grants():
    import asyncio
    from types import SimpleNamespace
    from agent_platform.harness import workflow_engine_guide

    async def run():
        guide = workflow_engine_guide([])
        report = await guide.ainvoke({"topic": "recurrence"})
        assert report["bound_workflow_tools"] == []
        assert "indefinite" in report["guidance"]
        assert "not permission" in report["availability_note"]
        assert "describe_workflow_engine" in report["summary"]
        guide = workflow_engine_guide([
            SimpleNamespace(name="schedule_workflow"),
            SimpleNamespace(name="inspect_workflow"),
            SimpleNamespace(name="unrelated_private_tool"),
        ])
        report = await guide.ainvoke({"topic": "chains"})
        assert report["bound_workflow_tools"] == ["inspect_workflow", "schedule_workflow"]
        assert "discover_workflow_tools" in report["guidance"]
        assert report["engineering_documentation"].endswith("#model-led-workflow-capability-guide")
        report = await guide.ainvoke({"topic": "unknown"})
        assert report["topic"] == "overview"
    asyncio.run(run())


def test_authenticated_text_harness_exposes_guide_without_schedule_tools(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from agent_platform import harness

    capture = Mock(return_value=object())
    monkeypatch.setattr(harness, "create_deep_agent", capture)
    product = [SimpleNamespace(name="user_context_get"), SimpleNamespace(name="user_chats_search")]
    harness.build_frontier_agent(object(), object(), product_tools=product)
    tools = {t.name for t in capture.call_args.kwargs["tools"]}
    assert "describe_workflow_engine" in tools
    assert "select_capabilities" in tools
    assert "schedule_workflow" not in tools
    assert "schedule_cron_workflow" not in tools
    assert "describe_workflow_engine" in capture.call_args.kwargs["system_prompt"]

    harness.build_frontier_agent(object(), object())
    assert "describe_workflow_engine" not in {t.name for t in capture.call_args.kwargs["tools"]}
    harness.build_frontier_agent(object(), object(), product_tools=product, interaction_modality="voice")
    assert "describe_workflow_engine" not in {t.name for t in capture.call_args.kwargs["tools"]}


def test_model_selected_capabilities_expose_only_authorized_candidates():
    import asyncio
    from types import SimpleNamespace
    from agent_platform.capability_hub import model_capability_selector

    async def run():
        finite=SimpleNamespace(name="schedule_workflow")
        cron=SimpleNamespace(name="schedule_cron_workflow")
        python=SimpleNamespace(name="computer_python")
        core=SimpleNamespace(name="web_search")
        select,middleware,catalog=model_capability_selector({
            "workflows":[finite,cron],"computer":[python],"external_apps":[]})
        assert "workflows" in catalog and "external_apps" not in catalog
        async def handler(request):
            return [t.name for t in request.tools]
        class Request:
            def __init__(self,tools):
                self.tools=tools
            def override(self,**changes):
                return Request(changes.get("tools",self.tools))
        request=Request([finite,cron,python,core,select])
        assert await middleware.awrap_model_call(request,handler)==["web_search","select_capabilities"]
        rejected=await select.ainvoke({"families":["external_apps","workflows"]})
        assert rejected["status"]=="failed"
        assert await middleware.awrap_model_call(request,handler)==["web_search","select_capabilities"]
        chosen=await select.ainvoke({"families":["workflows"]})
        assert chosen["selected_families"]==["workflows"]
        assert await middleware.awrap_model_call(request,handler)==[
            "schedule_workflow","schedule_cron_workflow","web_search","select_capabilities"]
        catalog_result=await select.ainvoke({})
        assert catalog_result["candidate_tools"]["computer"]==["computer_python"]
        await select.ainvoke({"tool_names":["computer_python"],"replace":True})
        assert await middleware.awrap_model_call(request,handler)==[
            "computer_python","web_search","select_capabilities"]
        await select.ainvoke({"families":["workflows"]})
        assert "computer_python" in await middleware.awrap_model_call(request,handler)
        # A tool removed by a trusted guard must never be reintroduced.
        assert "computer_python" not in await middleware.awrap_model_call(
            Request([finite,cron,core,select]),handler)
        # New run has no retained model selection.
        new_select,new_middleware,_=model_capability_selector({"workflows":[finite]})
        assert await new_middleware.awrap_model_call(Request([finite,core,new_select]),handler)==[
            "web_search","select_capabilities"]
    asyncio.run(run())

def test_capability_selection_respects_combined_gateway_ceiling():
    import asyncio
    from types import SimpleNamespace
    from agent_platform.gateway_protocol import MAX_AGENT_TOOLS, AgentProtocolError
    from agent_platform.capability_hub import model_capability_selector

    class Request:
        def __init__(self,tools):
            self.tools=tools
        def override(self,**changes):
            return Request(changes.get("tools",self.tools))

    async def handler(request):
        return [t.name for t in request.tools]

    async def run():
        optional=[SimpleNamespace(name=f"optional_{i}") for i in range(MAX_AGENT_TOOLS + 15)]
        core=[SimpleNamespace(name=f"core_{i}") for i in range(12)]
        from agent_platform.run_telemetry import RunTelemetry
        telemetry=RunTelemetry()
        select, middleware, _ = model_capability_selector({"external_apps":optional},telemetry=telemetry)
        request=Request(core+optional+[select])
        initial=await middleware.awrap_model_call(request,handler)
        assert len(initial)==13
        refused=await select.ainvoke({"families":["external_apps"]})
        assert refused["status"]=="failed" and refused["optional_slots"]==MAX_AGENT_TOOLS-13
        assert await middleware.awrap_model_call(request,handler)==initial
        names=[t.name for t in optional[:MAX_AGENT_TOOLS-13]]
        accepted=await select.ainvoke({"tool_names":names,"replace":True})
        assert accepted["selected_tools"]==sorted(names)
        assert len(await middleware.awrap_model_call(request,handler))==MAX_AGENT_TOOLS
        larger=Request(request.tools+[SimpleNamespace(name="extra_core")])
        assert len(await middleware.awrap_model_call(larger,handler))==14
        import pytest
        with pytest.raises(AgentProtocolError):
            await middleware.awrap_model_call(Request([SimpleNamespace(name=f"c{i}") for i in range(MAX_AGENT_TOOLS+1)]),handler)
        events=telemetry.snapshot(status="completed")["selection_events"]
        assert [e["action"] for e in events]==["exposure_selected","selection_over_capacity","exposure_selected","selection_accepted","exposure_selected","exposure_reset","core_over_limit"]
        assert events[0]["exposed"]==13 and events[4]["exposed"]==MAX_AGENT_TOOLS
        assert "optional_0" not in str(events)
    asyncio.run(run())


def test_request_rejection_keeps_prior_tool_evidence_distinct():
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    from agent_platform.runtime import summarize_checkpoint_evidence
    human=HumanMessage(content="schedule a workflow")
    reason="inference_request_rejected"
    clean=summarize_checkpoint_evidence({"messages":[human]},termination_reason=reason)
    assert clean["pre_dispatch_rejected"] and clean["status"]=="incomplete"
    previous=summarize_checkpoint_evidence({"messages":[human,AIMessage(content="",tool_calls=[{"name":"schedule_workflow","args":{},"id":"prior"}]),ToolMessage(content="receipt",name="schedule_workflow",tool_call_id="prior")]},termination_reason=reason)
    assert not previous["pre_dispatch_rejected"]
    assert previous["status"]=="incomplete"
    assert not summarize_checkpoint_evidence(None,termination_reason=reason)["pre_dispatch_rejected"]


def test_objective_evidence_keeps_missing_outputs_separate():
    from agent_platform.execution_contract import objective_checks,execution_receipt_report
    delivery={"expected":[{"format":"pdf"},{"format":"xlsx"}],"verified":[{"format":"pdf"}],"missing":[{"format":"xlsx"}]}
    checks=objective_checks(delivery,{"expected":["python_execution"],"observed":["python_execution"]})
    assert [c["status"] for c in checks]==["verified","unconfirmed","observed"]
    receipt=execution_receipt_report({"status":"incomplete","objective_checks":checks})
    assert receipt["objective_verified"] is False and receipt["objective_checks"]==checks

def test_pure_discovery_coalesces_only_successful_graph_local_reads():
    import asyncio
    from types import SimpleNamespace
    from langchain_core.messages import ToolMessage
    from agent_platform.harness import reuse_pure_discovery

    async def exercise():
        events = []
        calls = []
        telemetry = SimpleNamespace(record_boundary=lambda *args, **kwargs: events.append((args, kwargs)))
        middleware = reuse_pure_discovery(telemetry)

        def request(name, call_id, args=None):
            return SimpleNamespace(tool_call={"name": name, "id": call_id, "args": args or {}})

        async def handler(req):
            call = req.tool_call
            calls.append(call["id"])
            await asyncio.sleep(0)
            return ToolMessage(content="result", tool_call_id=call["id"],
                               status="error" if call["args"].get("fail") else "success")

        a, b = await asyncio.gather(
            middleware.awrap_tool_call(request("surface_web_describe", "a"), handler),
            middleware.awrap_tool_call(request("surface_web_describe", "b"), handler),
        )
        assert len(calls) == 1
        assert [a.tool_call_id, b.tool_call_id] == ["a", "b"]
        assert {entry[0][1] for entry in events} == {"returned", "retained"}
        for call_id in ("c", "d"):
            await middleware.awrap_tool_call(request("surface_web_describe", call_id, {"fail": True}), handler)
        for call_id in ("e", "f"):
            await middleware.awrap_tool_call(request("mcp_invoke", call_id), handler)
        fresh = reuse_pure_discovery()
        await fresh.awrap_tool_call(request("surface_web_describe", "g"), handler)
        assert calls[1:] == ["c", "d", "e", "f", "g"]

    asyncio.run(exercise())

def test_structure_verification_requires_affirmative_receipts():
    from agent_platform.execution_contract import objective_checks,native_structure_evidence
    req={"format":"docx"}
    files=[{"id":"artifact","filename":"report.docx"}]
    prompt="Create a Word document with a native table."
    delivery={"expected":[req],"verified":[req]}
    for receipt in ({}, {"artifact":{"tables":1}}, {"artifact":{"structural_readback":True,"tables":0}}):
        structure=native_structure_evidence(prompt,[req],files,receipt)
        checks=objective_checks({**delivery,"structure":structure},{"expected":[],"observed":[]})
        assert [c["status"] for c in checks]==["verified","unconfirmed"]
    structure=native_structure_evidence(prompt,[req],files,{"artifact":{"structural_readback":True,"tables":1}})
    assert [c["status"] for c in objective_checks({**delivery,"structure":structure},{})]==["verified","verified"]
    assert [c["status"] for c in objective_checks({**delivery,"structure":{"expected":{"docx":{"tables":1}}}},{})]==["verified","unconfirmed"]



def test_authenticated_harness_accepts_actual_workspace_product_binding(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4
    from agent_platform import harness
    from agent_platform.workspace_state import workspace_value_tools, workspace_layout_tools
    capture=Mock(return_value=object())
    monkeypatch.setattr(harness,"create_deep_agent",capture)
    async def authorize():
        raise AssertionError("Building the harness must not execute account tools")
    workspace=workspace_value_tools(owner="fixture",conversation_id=uuid4(),db_factory=None,authorize=authorize)
    context=[SimpleNamespace(name=n) for n in ("user_context_get","user_chats_search","user_chat_rename")]
    appearance=[SimpleNamespace(name=n) for n in ("appearance_get","appearance_update")]
    layout=workspace_layout_tools(owner="fixture",conversation_id=uuid4(),db_factory=None,authorize=authorize)
    history=[SimpleNamespace(name="user_history_search")]
    from agent_platform.workspace_state import shared_application_tools
    shared=shared_application_tools(owner="fixture",db_factory=None,authorize=authorize)
    for base in (context,context+appearance,context+history,context+shared,context+appearance+history+shared):
        for extra in (workspace,layout,workspace+layout):
            harness.build_frontier_agent(object(),object(),product_tools=base+extra)
            assert {t.name for t in extra}<={t.name for t in capture.call_args.kwargs["tools"]}
    with pytest.raises(ValueError,match="Trusted Personal product binding required"):
        harness.build_frontier_agent(object(),object(),product_tools=context+layout[:1])
    for invalid in (context+workspace[:1],context+workspace+[workspace[0]],context+workspace+[SimpleNamespace(name="untrusted")],context+shared[:1],appearance+history,appearance+shared,context+history+history):
        with pytest.raises(ValueError,match="Trusted Personal product binding required"):
            harness.build_frontier_agent(object(),object(),product_tools=invalid)
    with pytest.raises(ValueError,match="Trusted Personal product binding required"):
        harness.build_frontier_agent(object(),object(),product_tools=context+workspace,product_surface="operly")


def test_monthly_workbook_evidence_rejects_empty_or_formula_free_periods():
    from io import BytesIO
    from openpyxl import Workbook
    from agent_platform.artifact_formats import computer_workbook_evidence
    from agent_platform.execution_contract import native_structure_evidence
    book=Workbook(); sheet=book.active
    sheet.append(["Month","Revenue","Total"])
    for month in range(1,37): sheet.append([month,month*100,f"=B{month+1}*2" if month<=12 else None])
    def quality():
        stream=BytesIO(); book.save(stream)
        return computer_workbook_evidence(stream.getvalue())
    q=quality()
    assert q["populated_months"]==36 and q["monthly_formula_periods"]==12
    req=[{"format":"xlsx","filename":"model.xlsx"}]
    files=[{"id":"a","filename":"model.xlsx","sha256":"a"*64}]
    prompt="Create a 36-month XLSX workbook with formulas."
    assert native_structure_evidence(prompt,req,files,{"a":dict(q,sha256="a"*64)})["missing"]
    for month in range(13,37): sheet.cell(month+1,3,f"=B{month+1}*2")
    q=quality()
    assert q["all_formula_results_calculated"] and q["monthly_formula_periods"]==36
    assert not native_structure_evidence(prompt,req,files,{"a":dict(q,sha256="a"*64)})["missing"]
    assert native_structure_evidence(prompt,req,files,{"a":dict(q,sha256="b"*64)})["missing"]
    book.close()


def test_virtual_namespace_preflight_preserves_authority_and_typed_failure():
    import asyncio,json
    from types import SimpleNamespace
    from langchain_core.messages import ToolMessage
    from agent_platform.progress_guard import virtual_filesystem_preflight
    from agent_platform.run_telemetry import safe_tool_error_code
    calls=[]
    async def handler(request):
        calls.append(request.tool_call["id"])
        return ToolMessage(content="File not found",name="read_file",tool_call_id=request.tool_call["id"])
    async def run():
        guard=virtual_filesystem_preflight(computer_bound=True,artifacts_bound=True)
        def req(path,ident):
            return SimpleNamespace(tool_call={"name":"read_file","id":ident,"args":{"file_path":path}})
        denied=await guard.awrap_tool_call(req("/tmp/report.xlsx","a"),handler)
        assert safe_tool_error_code(denied)=="filesystem_namespace_mismatch"
        assert json.loads(denied.content)["effect_certainty"]=="not_dispatched"
        assert "computer_read_file" in denied.content and calls==[]
        missing=await guard.awrap_tool_call(req("/workspace/report.txt","b"),handler)
        assert safe_tool_error_code(missing)=="filesystem_not_found" and calls==["b"]
        unbound=virtual_filesystem_preflight()
        denied=await unbound.awrap_tool_call(req("/tmp/report.xlsx","c"),handler)
        assert "computer_read_file" not in denied.content and "inspect_attachment" not in denied.content
    asyncio.run(run())


def test_original_multi_deliverable_objective_and_authoritative_revision_gate():
    from agent_platform.execution_contract import explicit_artifact_requirements,explicit_native_structure,authoritative_artifact_selection
    prompt=("I want to evaluate commercial feasibility.\nIndependently:\n"
            "1. Research five industries.\n"
            "2. Build a comprehensive three-year financial model with working spreadsheet formulas, monthly projections.\n"
            "3. Create a professional business plan and a 12-slide investor presentation.\n"
            "4. Build an interactive workspace.\n"
            "Save the deliverables, independently verify their contents.")
    req=explicit_artifact_requirements(prompt)
    assert req==[{"format":"xlsx"},{"format":"document"},{"format":"pptx"}]
    assert explicit_native_structure(prompt,req)["xlsx"]["populated_months"]==36
    files=[{"id":"draft","sha256":"a"*64,"filename":"model.xlsx"},
           {"id":"final","sha256":"b"*64,"filename":"model.xlsx"}]
    def quality(file,months):
        return {"sha256":file["sha256"],"structural_readback":True,"formulas":144,
                "all_formula_results_calculated":True,"populated_months":months,"monthly_formula_periods":months}
    receipts={"draft":quality(files[0],12),"final":quality(files[1],36)}
    result=authoritative_artifact_selection(prompt,req[:1],files,receipts)
    assert result["selected"][0]["id"]=="final" and not result["pending"]
    receipts["draft"]=quality(files[0],36)
    assert authoritative_artifact_selection(prompt,req[:1],files,receipts)["pending"][0]["reason"]=="ambiguous_revision"
    assert authoritative_artifact_selection(prompt,req[:1],files,receipts,["final"])["selected"][0]["id"]=="final"
    assert explicit_artifact_requirements("Explain a financial model with spreadsheet formulas.")==[]


def test_recovery_allows_only_known_predispatch_renderer_failures():
    from langchain_core.messages import ToolMessage
    from agent_platform.foreground_recovery import artifact_predispatch_failure
    def msg(name,content,status="error"):
        return ToolMessage(name=name,content=content,tool_call_id="call",status=status)
    assert artifact_predispatch_failure("create_document_artifact",msg("create_document_artifact","ARTIFACT_INVALID_SPECIFICATION: Invalid table"))
    assert not artifact_predispatch_failure("create_document_artifact",msg("create_document_artifact","Artifact publication unconfirmed"))
    assert not artifact_predispatch_failure("create_document_artifact",msg("create_document_artifact","ARTIFACT_INVALID_SPECIFICATION: Invalid table","success"))
    assert not artifact_predispatch_failure("invoke_tool",msg("invoke_tool","ARTIFACT_INVALID_SPECIFICATION: Invalid table"))


def test_professional_visual_gate_requires_exact_complete_revision():
    from agent_platform.execution_contract import native_structure_evidence
    prompt="Create a professional PowerPoint presentation and independently verify its contents."
    req=[{"format":"pptx"}]
    file={"id":"artifact","filename":"deck.pptx","sha256":"a"*64}
    q={"artifact":{"sha256":"a"*64,"structural_readback":True,"visual_reviewed":True}}
    assert native_structure_evidence(prompt,req,[file],q)["missing"]
    q["artifact"]["visual_coverage_complete"]=True
    assert not native_structure_evidence(prompt,req,[file],q)["missing"]
    q["artifact"]["sha256"]="b"*64
    assert native_structure_evidence(prompt,req,[file],q)["missing"]


def test_structure_selection_reuses_requirements_and_never_combines_drafts(monkeypatch):
    from agent_platform import execution_contract as e
    prompt="Create an XLSX financial model with 36 months and formulas, and a 10-slide widescreen PPTX with native charts."
    requirements=[{"format":"xlsx"},{"format":"pptx"}]
    files=[{"filename":"model.xlsx","id":"a","sha256":"a"*64},
           {"filename":"model.xlsx","id":"b","sha256":"b"*64},
           {"filename":"deck.pptx","id":"c","sha256":"c"*64}]
    quality={"a":{"structural_readback":True,"sha256":"a"*64,"populated_months":36,"monthly_formula_periods":36},
             "b":{"structural_readback":True,"sha256":"b"*64,"formulas":100,"all_formula_results_calculated":True},
             "c":{"structural_readback":True,"sha256":"c"*64,"slides":10,"widescreen":True,"charts":1}}
    expected=e.explicit_native_structure(prompt,requirements)
    assert expected=={k:v for req in requirements for k,v in e.explicit_native_structure(prompt,[req]).items()}
    original=e.explicit_native_structure
    calls=[]
    def counted(*args):
        calls.append(args)
        return original(*args)
    monkeypatch.setattr(e,"explicit_native_structure",counted)
    result=e.native_structure_evidence(prompt,requirements,files,quality,expected=expected)
    revisions=e.authoritative_artifact_selection(prompt,requirements,files,quality,expected=expected)
    assert not calls
    assert revisions["selected"]==[{"requirement":requirements[1],"id":"c","sha256":"c"*64}]
    assert revisions["pending"]==[{"requirement":requirements[0],"reason":"unverified_revision"}]
    assert {x["output"] for x in result["missing"]}=={"xlsx"}
    quality["a"].update(formulas=1,all_formula_results_calculated=True)
    assert not e.native_structure_evidence(prompt,requirements,files,quality,expected=expected)["missing"]
    quality["a"]["sha256"]="d"*64
    assert e.authoritative_artifact_selection(prompt,requirements,files,quality)==revisions
    assert len(calls)==1
