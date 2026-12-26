"""Offline regressions for the 2026-12-15 oversized inference incident.

Synthetic history only; all SDK HTTP requests use a local MockTransport.
These tests do not widen gateway scope or consume provider credits.
"""
import asyncio
import json

import httpx
import pytest

from agent_platform.gateway_context import (
    LocalAgentRequestRejected, encoded_size, partition_summary_history,
    preflight_gateway_payload, summary_history, summary_plan, summary_step_prompt,
)
from agent_platform.gateway_protocol import MAX_MESSAGE_TEXT

MODEL = "openai/gpt-6-luna"
TEMPLATE = "Summarize prior context.\n<history>{messages}</history>"


def request(text, **options):
    return {
        "model": MODEL, "messages": [{"role": "user", "content": text}],
        "max_tokens": 8192, "stream": False, **options,
    }


def preflight(payload, **options):
    return preflight_gateway_payload(payload, model=MODEL, expanded=True,
                                     output_ceiling=8192, **options)


def test_exact_incident_message_is_rejected_locally():
    payload = request("x" * 556615)
    with pytest.raises(LocalAgentRequestRejected) as exc:
        preflight(payload)
    assert exc.value.status == 413
    assert exc.value.message == "Text field exceeded size limit"
    assert payload["messages"][0]["content"] == "x" * 556615
    assert preflight(request("x" * MAX_MESSAGE_TEXT))["model"] == MODEL


def test_gateway_preflight_preserves_scopes_and_protocol_history():
    with pytest.raises(LocalAgentRequestRejected, match="configured model budget"):
        preflight(request("small", max_tokens=8193))
    with pytest.raises(LocalAgentRequestRejected, match="allowlist"):
        preflight(request("small", model="unapproved"))
    with pytest.raises(LocalAgentRequestRejected, match="byte budget"):
        preflight_gateway_payload(request("x" * 160000), model=MODEL,
                                  expanded=False, output_ceiling=8192)
    with pytest.raises(LocalAgentRequestRejected, match="Streaming"):
        preflight(request("small", stream=True))
    voice = request("small", stream=True)
    assert preflight(voice, voice_stream=True)["stream"] is False
    assert voice["stream"] is True
    bad = request("small")
    bad["messages"].append({"role": "tool", "content": "result", "tool_call_id": "orphan"})
    with pytest.raises(LocalAgentRequestRejected, match="no outstanding call"):
        preflight(bad)


def test_summary_partition_is_exact_and_escaped_byte_bounded():
    raw = ('a\n"\\\t\u0000 नेपाली🙂' * 7000)
    parts = partition_summary_history(raw, budget=32000, max_parts=16)
    assert "".join(parts) == raw
    assert len(parts) > 1
    assert all(encoded_size(part) - 2 <= 32000 for part in parts)
    with pytest.raises(LocalAgentRequestRejected, match="bounded repair budget"):
        partition_summary_history("x" * 1000, budget=100, max_parts=2)


def test_summary_plan_never_truncates_unrecognized_user_request():
    raw = "objective; constraints; pending action; receipt-id; " * 11000
    text = TEMPLATE.format(messages=raw)
    prefix, parts, suffix = summary_plan(text, [TEMPLATE])
    assert "".join(parts) == raw
    assert summary_history(text, [TEMPLATE]) == (prefix, raw, suffix)
    assert summary_plan(raw, [TEMPLATE]) is None
    assert summary_plan(TEMPLATE.format(messages="short"), [TEMPLATE]) is None
    prior = "Prior exact receipt id: artifact-1; not verified"
    for index, part in enumerate(parts, 1):
        prompt = summary_step_prompt(prefix, part, suffix, prior,
                                     index=index, count=len(parts))
        payload = request(prompt, max_tokens=3072)
        assert len(prompt) < MAX_MESSAGE_TEXT
        assert encoded_size(payload) < 160000
        assert prior in prompt and part in prompt
        preflight_gateway_payload(payload, model=MODEL, expanded=False,
                                  output_ceiling=8192)


def _model(handler, **options):
    from agent_platform.gateway_client import BoundedGatewayChatOpenAI
    sync_client = httpx.Client(transport=httpx.MockTransport(handler))
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    model = BoundedGatewayChatOpenAI(
        model=MODEL, api_key="test",
        base_url="http://local.test/v1", max_tokens=8192, max_retries=0,
        http_client=sync_client, http_async_client=async_client, **options,
    )
    return model, sync_client, async_client


def _mock_response(req, calls):
    body = json.loads(req.content)
    calls.append(body)
    assert len(req.content) < 160000
    assert len(body["messages"]) == 1
    assert len(body["messages"][0]["content"]) < MAX_MESSAGE_TEXT
    assert not body.get("tools")
    assert body.get("max_tokens", body.get("max_completion_tokens")) <= 3072
    return httpx.Response(200, json={
        "id": f"completion-{len(calls)}", "object": "chat.completion",
        "created": 1, "model": MODEL,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": f"summary-{len(calls)}"}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 4, "total_tokens": 104},
    })


@pytest.mark.parametrize("asynchronous", [False, True])
def test_actual_sdk_summary_repairs_exact_size_without_http_413(monkeypatch, asynchronous):
    from agent_platform import gateway_client
    monkeypatch.setattr(gateway_client, "upstream_summary_templates", lambda: iter([TEMPLATE]))
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    calls = []
    model, sync, async_client = _model(lambda req: _mock_response(req, calls))
    raw = "x" * (556615 - len(TEMPLATE.format(messages="")))
    prompt = TEMPLATE.format(messages=raw)
    assert len(prompt) == 556615
    try:
        if asynchronous:
            result = asyncio.run(model.ainvoke(prompt, {"metadata": {"lc_source": "summarization"}}))
        else:
            result = model.invoke(prompt, {"metadata": {"lc_source": "summarization"}})
        assert result.content == f"summary-{len(calls)}"
        assert 1 < len(calls) <= 16
        _, parts, _ = summary_plan(prompt, [TEMPLATE])
        assert len(parts) == len(calls)
        for i, (body, part) in enumerate(zip(calls, parts)):
            text = body["messages"][0]["content"]
            assert part in text
            if i:
                assert f"summary-{i}" in text
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_invalid_unrecognized_input_never_reaches_transport_even_if_reinvoked(monkeypatch):
    from agent_platform import gateway_client
    from agent_platform.execution_contract import inference_failure_code
    monkeypatch.setattr(gateway_client, "upstream_summary_templates", lambda: iter([TEMPLATE]))
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    calls = []
    model, sync, async_client = _model(lambda req: _mock_response(req, calls))
    try:
        for _ in range(3):
            with pytest.raises(LocalAgentRequestRejected) as exc:
                model.invoke("x" * 556615)
            assert inference_failure_code(exc.value) == "INFERENCE_REQUEST_REJECTED"
        assert calls == []
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_local_input_rejection_is_not_retried_by_harness():
    from agent_platform.harness import bounded_inference_recovery

    class Request:
        messages = []

    calls = []
    async def rejected(value):
        calls.append(value)
        raise LocalAgentRequestRejected(413, "Text field exceeded size limit")

    middleware = bounded_inference_recovery()
    with pytest.raises(LocalAgentRequestRejected):
        asyncio.run(middleware.awrap_model_call(Request(), rejected))
    assert len(calls) == 1


def test_compacted_receipt_remains_pageable_after_history_projection_shrinks():
    from langchain_core.messages import HumanMessage, ToolMessage
    from agent_platform.progress_guard import compact_active_receipts, execution_receipt_tool

    raw = "previous exact evidence " * 500
    receipt = ToolMessage(content=raw, name="computer_read_file", tool_call_id="old")
    recent = ToolMessage(content="recent", name="computer_read_file", tool_call_id="new")
    messages = [HumanMessage(content="work"), receipt, recent]
    cache = {}
    projected = compact_active_receipts(messages, cache, trigger_chars=1000, keep_recent=1)
    assert len(projected[1].content) < len(raw)
    assert messages[1].content == raw
    # A subsequent projection may contain only a small upstream summary.
    compact_active_receipts([HumanMessage(content="compacted context")], cache)
    result = execution_receipt_tool(cache).invoke({"tool_call_id": "old", "offset": 0, "limit": 50})
    assert result["content"] == raw[:50]


def test_existing_deepagents_graph_builds_with_one_named_summary_middleware(monkeypatch):
    from deepagents.backends import StateBackend
    from deepagents.middleware.summarization import create_summarization_middleware
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent, early_gateway_compaction
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    model, sync, async_client = _model(lambda req: pytest.fail("unexpected inference"))
    try:
        backend = StateBackend()
        replacement, = early_gateway_compaction(model, backend)
        assert replacement.name == create_summarization_middleware(model, backend).name
        graph = build_frontier_agent(model, MemorySaver())
        assert hasattr(graph, "aget_state")
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_oversized_recent_success_is_offloaded_without_changing_original():
    from langchain_core.messages import HumanMessage, ToolMessage
    from agent_platform.progress_guard import compact_active_receipts
    raw = "z" * 270000
    recent = ToolMessage(content=raw, name="computer_read_file", tool_call_id="latest")
    cache = {}
    projected = compact_active_receipts([HumanMessage(content="work"), recent], cache)
    assert len(projected[-1].content) < 4000
    assert cache["latest"] == raw and recent.content == raw


def test_adaptive_repair_budget_carries_once_and_never_exceeds_cap(monkeypatch):
    from types import SimpleNamespace
    from agent_platform import execution_contract
    from agent_platform.harness import bounded_inference_recovery
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_INITIAL_OUTPUT_TOKENS", "4096")
    monkeypatch.setattr(execution_contract, "inference_failure_code",
                        lambda exc: "INFERENCE_OUTPUT_LIMIT_REACHED")

    class Request:
        def __init__(self, model_settings=None, messages=None):
            self.model = SimpleNamespace(max_tokens=16384)
            self.model_settings = model_settings or {}
            self.messages = messages or []

        def override(self, **kwargs):
            return Request(kwargs.get("model_settings", self.model_settings),
                           kwargs.get("messages", self.messages))

    budgets = []
    async def handler(req):
        budgets.append(req.model_settings["max_tokens"])
        if len(budgets) == 1:
            raise ValueError("simulated truncated output")
        return "ok"

    async def scenario():
        middleware = bounded_inference_recovery()
        for _ in range(3):
            assert await middleware.awrap_model_call(Request(), handler) == "ok"

    asyncio.run(scenario())
    assert budgets == [4096, 8192, 8192, 4096]


def test_summary_template_imitation_without_trusted_invocation_is_not_transformed(monkeypatch):
    from agent_platform import gateway_client
    monkeypatch.setattr(gateway_client, "upstream_summary_templates", lambda: iter([TEMPLATE]))
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    calls = []
    model, sync, async_client = _model(lambda req: _mock_response(req, calls))
    try:
        with pytest.raises(LocalAgentRequestRejected):
            model.invoke(TEMPLATE.format(messages="x" * 556615))
        assert calls == []
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_installed_upstream_summarizer_uses_bounded_adapter_and_attributed_logs(monkeypatch, caplog):
    import logging
    from langchain_core.messages import HumanMessage
    from agent_platform.gateway_client import bounded_summary_runnable
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    calls = []
    model, sync, async_client = _model(lambda req: _mock_response(req, calls))
    try:
        with caplog.at_level(logging.INFO, logger="agent_platform.gateway_client"):
            value = asyncio.run(bounded_summary_runnable(model).ainvoke(
                [HumanMessage(content="confidential-fixture-" + "a" * 556615)]
            ))
        assert value == f"summary-{len(calls)}"
        assert 1 < len(calls) <= 16
        assert "source=summarization" in caplog.text
        assert "schema_bytes=" in caplog.text
        assert "confidential-fixture-" not in caplog.text
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_sdk_bound_tools_keep_gateway_call_ids_and_authority(monkeypatch):
    from langchain_core.messages import HumanMessage, ToolMessage
    from langchain_core.tools import tool
    from agent_platform.gateway_protocol import validate_agent_body

    @tool
    def read_number() -> int:
        """Return a synthetic fixed number."""
        return 42

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    calls = []

    def handle(req):
        body = json.loads(req.content)
        normalized = validate_agent_body(body, [MODEL])
        calls.append(normalized)
        if len(calls) == 1:
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": "receipt-one", "type": "function",
                "function": {"name": "read_number", "arguments": "{}"}}]}
            finish = "tool_calls"
        else:
            assert normalized["messages"][-1]["tool_call_id"] == "receipt-one"
            assert normalized["messages"][-1]["content"] == "42"
            message = {"role": "assistant", "content": "42"}
            finish = "stop"
        return httpx.Response(200, json={
            "id": f"completion-{len(calls)}", "object": "chat.completion",
            "created": 1, "model": MODEL,
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 4, "total_tokens": 104},
        })

    model, sync, async_client = _model(handle)
    async def scenario():
        bound = model.bind_tools([read_number])
        user = HumanMessage(content="Read the authorized number.")
        reply = await bound.ainvoke([user])
        assert reply.tool_calls[0]["name"] == "read_number"
        assert reply.tool_calls[0]["id"] == "receipt-one"
        final = await bound.ainvoke([user, reply, ToolMessage(
            content=str(read_number.invoke({})), tool_call_id="receipt-one", name="read_number")])
        assert final.content == "42"
    try:
        asyncio.run(scenario())
        assert len(calls) == 2
        assert [t["function"]["name"] for t in calls[0]["tools"]] == ["read_number"]
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_checkpoint_receipt_lookup_never_crosses_turn_or_accepts_preview():
    from langchain_core.messages import HumanMessage, ToolMessage
    from agent_platform.progress_guard import checkpoint_receipt_content
    prior = ToolMessage(content="previous-private-receipt", name="computer_read_file",
                        tool_call_id="old", status="success")
    active = ToolMessage(content="exact active evidence", name="computer_read_file",
                         tool_call_id="new", status="success")
    preview = ToolMessage(content='{"receipt_compacted":true}', name="computer_read_file",
                          tool_call_id="preview", status="success")
    failed = ToolMessage(content="failed", name="computer_read_file",
                         tool_call_id="failed", status="error")
    state = {"messages": [HumanMessage(content="prior turn"), prior,
                          HumanMessage(content="current turn"), active, preview, failed]}
    assert checkpoint_receipt_content(state, "new") == active.content
    for invalid in ("old", "preview", "failed", "missing"):
        assert checkpoint_receipt_content(state, invalid) is None
    state["messages"].append(active)
    assert checkpoint_receipt_content(state, "new") is None


def test_integrated_long_objective_sdk_graph_compacts_and_delivers_three_readback_drafts(monkeypatch, caplog):
    """Real Deep Agents + SDK transport + canonical state; synthetic inference only."""
    import logging
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.gateway_protocol import validate_agent_body
    from agent_platform.harness import build_frontier_agent
    from agent_platform.runtime import summarize_agent_result

    for name in ("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "DRAGONZPYDER_AGENT_WEB_FETCH_ENABLED",
                 "DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID"):
        monkeypatch.setenv(name, "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY", "1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")

    marker = "DZ-OBJECTIVE-THREE-DRAFTS"
    objective = marker + ": Create and read back research, finance and brief virtual drafts."
    raw = "SOURCE-EVIDENCE-EXACT " * 1800
    history = [HumanMessage(content=objective)]
    for i in range(16):
        call_id = f"source-{i}"
        history.extend([
            AIMessage(content="", tool_calls=[{
                "id": call_id, "name": "computer_read_file", "args": {"index": i}
            }]),
            ToolMessage(content=raw + str(i), tool_call_id=call_id,
                        name="computer_read_file", status="success"),
        ])
    assert sum(len(m.content) for m in history if isinstance(m.content, str)) > 556615

    drafts = {
        "/workspace/research.md": "Research findings: synthetic evidence only.",
        "/workspace/finance.csv": "month,revenue\n1,42\n2,84\n",
        "/workspace/brief.md": "Brief: revenue assumptions are illustrative.",
    }
    actions = [("read_execution_receipt", {"tool_call_id": "source-0", "offset": 0, "limit": 21})]
    actions += [("write_file", {"file_path": path, "content": data}) for path, data in drafts.items()]
    actions += [("read_file", {"file_path": path}) for path in drafts]
    seen, summaries, requests = [], [], []

    def respond(req):
        body = json.loads(req.content)
        normalized = validate_agent_body(body, [MODEL])
        requests.append(normalized)
        messages = normalized["messages"]
        if not normalized.get("tools") and len(messages) == 1 and messages[0]["role"] == "user":
            summaries.append(messages[0]["content"])
            message = {"role": "assistant", "content": objective + "\nExact source receipt: source-0."}
            finish = "stop"
        elif len(seen) < len(actions):
            assert marker in json.dumps(messages)
            if seen and seen[-1] == "read_execution_receipt":
                page = json.loads(messages[-1]["content"])
                assert page["content"] == raw[:21]
            name, args = actions[len(seen)]
            assert name in {t["function"]["name"] for t in normalized["tools"]}
            seen.append(name)
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": f"draft-action-{len(seen)}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }]}
            finish = "tool_calls"
        else:
            message = {"role": "assistant", "content": "Three virtual drafts created and read back."}
            finish = "stop"
        input_tokens = max(1, len(req.content) // 4)
        return httpx.Response(200, json={
            "id": f"long-fixture-{len(requests)}", "object": "chat.completion",
            "created": 1, "model": MODEL,
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": input_tokens, "completion_tokens": 10,
                      "total_tokens": input_tokens + 10},
        })

    model, sync, async_client = _model(respond)
    async def scenario():
        from uuid import uuid4
        graph = build_frontier_agent(model, MemorySaver())
        config = {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 180}
        state = await graph.ainvoke({"messages": history}, config=config)
        report = summarize_agent_result(state)
        assert set(report["artifact_readback_paths"]) == set(drafts)
        assert set(drafts) <= set(state["files"])
        assert any(getattr(m, "content", None) == raw + "0" for m in state["messages"])
        assert report["objective_verified"] is False  # virtual readback is not external delivery
        return state

    try:
        with caplog.at_level(logging.INFO, logger="agent_platform.gateway_client"):
            asyncio.run(scenario())
        assert seen == [name for name, _ in actions]
        assert summaries, "The actual upstream compaction path was never exercised"
        assert "source=summarization" in caplog.text
        assert all(len(req["messages"]) <= 2048 for req in requests)
    finally:
        sync.close()
        asyncio.run(async_client.aclose())


def test_oversized_tool_batch_retries_serially_without_dispatching_rejected_calls(monkeypatch):
    from types import SimpleNamespace
    from openai import InternalServerError
    from langchain_core.messages import HumanMessage, ToolMessage, AIMessage
    from agent_platform.gateway_protocol import TOOL_BATCH_CODE, validate_agent_response, AgentProtocolError
    from agent_platform.execution_contract import inference_failure_code
    from agent_platform.harness import bounded_inference_recovery
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_INITIAL_OUTPUT_TOKENS", "4096")
    earlier = [HumanMessage(content="Read these files"), AIMessage(content="", tool_calls=[
        {"name":"read_file","args":{"path":"old"},"id":"prior","type":"tool_call"}]),
        ToolMessage(content="prior result", tool_call_id="prior")]
    class Request:
        def __init__(self, model_settings=None, messages=None):
            self.model = SimpleNamespace(max_tokens=8192)
            self.model_settings = model_settings or {}
            self.messages = earlier if messages is None else messages
        def override(self, **kwargs):
            return Request(kwargs.get("model_settings", self.model_settings), kwargs.get("messages", self.messages))
    attempts, dispatched = [], []
    def provider(count):
        return {"choices":[{"message":{"role":"assistant","content":None,"tool_calls":[
            {"id":f"new_{i}","type":"function","function":{"name":"read_file","arguments":"{}"}}
            for i in range(count)]},"finish_reason":"tool_calls"}]}
    async def handler(req):
        attempts.append(req)
        try:
            value = validate_agent_response(provider(15 if len(attempts) == 1 else 1), MODEL, {"read_file"})
        except AgentProtocolError as exc:
            detail = {"type":"dragonzpyder_inference_error","code":exc.code}
            error = InternalServerError("rejected", response=httpx.Response(502,
                request=httpx.Request("POST","https://gateway.invalid")), body={"error":detail})
            assert inference_failure_code(error) == "INFERENCE_TOOL_BATCH_REJECTED"
            raise error from None
        return value
    value = asyncio.run(bounded_inference_recovery().awrap_model_call(Request(), handler))
    dispatched.extend(c["id"] for c in value["choices"][0]["message"]["tool_calls"])
    assert dispatched == ["new_0"]
    assert len(attempts) == 2 and attempts[1].model_settings["parallel_tool_calls"] is False
    assert attempts[1].messages[1:] == earlier
    assert attempts[0].model_settings["max_tokens"] == attempts[1].model_settings["max_tokens"] == 4096


def test_short_described_action_is_compact_before_rejection_and_never_grows_budget(monkeypatch):
    import json
    from types import SimpleNamespace
    from langchain_core.messages import HumanMessage,ToolMessage
    from agent_platform import execution_contract
    from agent_platform.harness import bounded_inference_recovery,compact_foreground_action_step
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_INITIAL_OUTPUT_TOKENS","4096")
    monkeypatch.setattr(execution_contract,"inference_failure_code",lambda exc:"INFERENCE_OUTPUT_LIMIT_REACHED")
    row={"permission":"exact_user_approval_required","schema_sha256":"a"*64,
        "input_schema":{"type":"object","properties":{"to":{"type":"array"},"body":{"type":"string"}}}}
    description=ToolMessage(name="mcp",tool_call_id="describe-fixture",content=json.dumps(row),
        additional_kwargs={"mcp_operation":"describe_mcp_action"})
    class Request:
        def __init__(self,settings=None,messages=None):
            self.model=SimpleNamespace(max_tokens=16384)
            self.model_settings=settings or {}
            self.messages=[HumanMessage(content="Send a brief test email."),description] if messages is None else messages
        def override(self,**kw):
            return Request(kw.get("model_settings",self.model_settings),kw.get("messages",self.messages))
    assert compact_foreground_action_step(Request())
    assert not compact_foreground_action_step(Request(messages=[HumanMessage(content="Create a presentation document and send it"),description]))
    assert not compact_foreground_action_step(Request(messages=[HumanMessage(content="Unrelated"),ToolMessage(name="mcp",tool_call_id="x",content=json.dumps(row))]))
    attempts=[]
    async def handler(request):
        attempts.append(request)
        if len(attempts)==1:raise ValueError("rejected before dispatch")
        return "observed"
    async def exercise():
        middleware=bounded_inference_recovery()
        assert await middleware.awrap_model_call(Request(),handler)=="observed"
        assert [r.model_settings["max_tokens"] for r in attempts]==[3072,3072]
        assert "exact tool and schema" in attempts[0].messages[0].content
        assert description in attempts[1].messages
        async def always_fail(request):raise ValueError("rejected")
        with pytest.raises(ValueError):
            await middleware.awrap_model_call(Request(),always_fail)
    asyncio.run(exercise())
