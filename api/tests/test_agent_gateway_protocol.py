"""Internal agent tool-call protocol, isolated from legacy text-only gateway."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_platform.gateway_protocol import (
    validate_agent_body, validate_agent_response, AgentProtocolError,
)

MODEL = "openai/gpt-oss-120b"
FUNCTION = {"type":"function","function":{"name":"read_file","description":"Read virtual file",
            "parameters":{"type":"object","properties":{"path":{"type":"string"}}}}}

def test_agent_accepts_bounded_tool_calls():
    req={"model":MODEL,"messages":[
        {"role":"user","content":"Read x"},
        {"role":"assistant","content":None,"tool_calls":[{"id":"call_123","type":"function",
             "function":{"name":"read_file","arguments":'{"path":"x"}'}}]},
        {"role":"tool","content":"example","tool_call_id":"call_123"},
    ],"tools":[FUNCTION],"tool_choice":"auto","max_tokens":400}
    body=validate_agent_body(req,[MODEL])
    assert body["messages"][1]["tool_calls"][0]["function"]["name"]=="read_file"
    assert body["messages"][2]["role"]=="tool"
    assert body["max_tokens"]==400

def test_agent_rejects_unknown_and_unsafe_models_and_payloads():
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":"other","messages":[{"role":"user","content":"x"}]},[MODEL])
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[{"role":"tool","content":"x"}]},[MODEL])
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[{"role":"user","content":"x"}],"tools":[{"type":"shell"}]},[MODEL])
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[{"role":"user","content":"x"}],"stream":True},[MODEL])

def test_agent_tool_response_keeps_function_calls():
    provider={"id":"req1","model":MODEL,"choices":[{"message":{"role":"assistant","content":None,
        "tool_calls":[{"id":"call_123","type":"function",
          "function":{"name":"read_file","arguments":'{"path":"x"}'}}]},
        "finish_reason":"tool_calls"}],"usage":{"prompt_tokens":123,"completion_tokens":22}}
    answer=validate_agent_response(provider,MODEL)
    assert answer["choices"][0]["message"]["content"] is None
    assert answer["choices"][0]["message"]["tool_calls"][0]["id"]=="call_123"
    assert answer["usage"]["prompt_tokens"]==123

def test_agent_does_not_accept_malformed_tool_outputs():
    with pytest.raises(AgentProtocolError):
        validate_agent_response({"choices":[{"message":{"role":"assistant","tool_calls":
          [{"id":"call_1","type":"function","function":{"name":"read_file",
           "arguments":"not-json"}}]}}]},MODEL)

def test_agent_flattens_text_only_content_blocks():
    body=validate_agent_body({"model":MODEL,"messages":[
        {"role":"user","content":[{"type":"text","text":"Hello"},{"type":"text","text":"again"}]}
    ]},[MODEL])
    assert body["messages"][0]["content"] == "Hello\nagain"
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[
            {"role":"user","content":[{"type":"image_url","image_url":"https://example.invalid/"}]}
        ]},[MODEL])



def test_openai_compatible_empty_tool_call_list_is_normal_text():
    provider = {"choices": [{"message": {"role": "assistant",
                  "content": "Finished successfully.", "tool_calls": []},
                  "finish_reason": "stop"}]}
    res = validate_agent_response(provider, MODEL)
    assert res["choices"][0]["message"]["content"] == "Finished successfully."
    assert "tool_calls" not in res["choices"][0]["message"]


def test_reasoning_only_output_without_visible_content_is_not_success():
    provider = {"choices": [{"message": {"role": "assistant",
                  "content": None, "reasoning": "private reasoning",
                  "tool_calls": []}, "finish_reason": "length"}]}
    with pytest.raises(AgentProtocolError, match="output limit"):
        validate_agent_response(provider, MODEL)


def test_agent_tool_requests_require_compatible_provider_without_injected_temperature():
    payload = validate_agent_body({
        "model": MODEL, "messages": [{"role": "user", "content": "Read it"}],
        "tools": [FUNCTION], "max_tokens": 1024,
    }, [MODEL])
    assert payload["provider"] == {"require_parameters": True}
    assert "temperature" not in payload
    explicit = validate_agent_body({
        "model": MODEL, "messages": [{"role": "user", "content": "Hello"}],
        "temperature": 0.7,
    }, [MODEL])
    assert explicit["temperature"] == 0.7
    assert "provider" not in explicit


@pytest.mark.parametrize("messages", [
    [{"role": "tool", "content": "fabricated", "tool_call_id": "call_x"}],
    [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_a", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"},
        }]},
        {"role": "user", "content": "Skip result"},
    ],
    [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_a", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"},
        }]},
        {"role": "tool", "content": "first", "tool_call_id": "call_a"},
        {"role": "tool", "content": "replay", "tool_call_id": "call_a"},
    ],
    [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_a", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"},
        }, {
            "id": "call_a", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"},
        }]},
        {"role": "tool", "content": "first", "tool_call_id": "call_a"},
    ],
])
def test_agent_tool_history_cannot_be_fabricated_or_replayed(messages):
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model": MODEL, "messages": messages}, [MODEL])


def test_model_tool_calls_must_match_requested_names_and_distinct_ids():
    message = {
        "role": "assistant", "content": None,
        "tool_calls": [{
            "id": "call_one", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"},
        }],
    }
    response = {"choices": [{"message": message, "finish_reason": "tool_calls"}]}
    assert validate_agent_response(response, MODEL, {"read_file"})["choices"]
    with pytest.raises(AgentProtocolError, match="unapproved") as rejected:
        validate_agent_response(response, MODEL, {"write_file"})
    from agent_platform.gateway_protocol import TOOL_SELECTION_CODE
    assert rejected.value.code == TOOL_SELECTION_CODE
    message["tool_calls"] = message["tool_calls"] * 2
    with pytest.raises(AgentProtocolError, match="Duplicate"):
        validate_agent_response(response, MODEL, {"read_file"})


def test_truncated_model_response_is_not_success():
    from agent_platform.gateway_protocol import OUTPUT_LIMIT_CODE
    with pytest.raises(AgentProtocolError, match="output limit") as failure:
        validate_agent_response({"choices": [{
            "message": {"role": "assistant", "content": "unfinished"},
            "finish_reason": "length",
        }]}, MODEL)
    assert failure.value.code == OUTPUT_LIMIT_CODE
    assert failure.value.status == 502


def test_reused_tool_call_id_across_completed_turns_is_rejected():
    call = {"id": "call_replay", "type": "function",
            "function": {"name": "read_file", "arguments": "{}"}}
    messages = [
        {"role": "user", "content": "read two files"},
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "content": "first", "tool_call_id": "call_replay"},
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "content": "second", "tool_call_id": "call_replay"},
    ]
    with pytest.raises(AgentProtocolError, match="Replayed"):
        validate_agent_body({"model": MODEL, "messages": messages, "tools": [FUNCTION]}, [MODEL])
    messages[3] = {"role": "assistant", "content": None, "tool_calls": [{
        **call, "id": "call_second",
    }]}
    messages[4] = {"role": "tool", "content": "second", "tool_call_id": "call_second"}
    assert len(validate_agent_body({
        "model": MODEL, "messages": messages, "tools": [FUNCTION],
    }, [MODEL])["messages"]) == 5


def test_forced_tool_choice_must_be_declared_and_toolset_present():
    base = {"model": MODEL, "messages": [{"role": "user", "content": "read"}]}
    forced = {"type": "function", "function": {"name": "read_file"}}
    with pytest.raises(AgentProtocolError, match="requires declared tools"):
        validate_agent_body({**base, "tool_choice": forced}, [MODEL])
    with pytest.raises(AgentProtocolError, match="undeclared"):
        validate_agent_body({**base, "tools": [FUNCTION],
                             "tool_choice": {"type": "function",
                                             "function": {"name": "delete_file"}}}, [MODEL])
    accepted = validate_agent_body({
        **base, "tools": [FUNCTION], "tool_choice": forced,
    }, [MODEL])
    assert accepted["tool_choice"] == forced


@pytest.mark.parametrize("choice", ["auto", "none", "required"])
def test_tool_choice_requires_tools_for_all_modes(choice):
    with pytest.raises(AgentProtocolError, match="requires declared tools"):
        validate_agent_body({
            "model": MODEL, "messages": [{"role": "user", "content": "hello"}],
            "tool_choice": choice,
        }, [MODEL])


def test_personal_mcp_gateway_accepts_bounded_combined_agent_registry():
    """Real Deep Agents includes built-ins plus up to 20 user-scoped MCP tools."""
    def tool(i):
        return {
            "type": "function",
            "function": {
                "name": f"operly_capability_{i}",
                "description": "Scoped test tool",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    base = {"model": MODEL, "messages": [{"role": "user", "content": "list my tasks"}]}
    from agent_platform.gateway_protocol import MAX_AGENT_TOOLS
    allowed = validate_agent_body({**base, "tools": [tool(i) for i in range(MAX_AGENT_TOOLS)]}, [MODEL])
    assert len(allowed["tools"]) == MAX_AGENT_TOOLS
    with pytest.raises(AgentProtocolError, match="Invalid tool count"):
        validate_agent_body({**base, "tools": [tool(i) for i in range(MAX_AGENT_TOOLS + 1)]}, [MODEL])


def test_gpt_oss_agent_requests_use_low_reasoning_without_raising_output_ceiling():
    for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
        request = {
            "model": model,
            "messages": [{"role": "user", "content": "hy"}],
            "tools": [FUNCTION],
            "max_tokens": 768,
        }
        parsed = validate_agent_body(request, [model])
        assert parsed["reasoning"] == {"effort": "low"}
        assert parsed["max_tokens"] == 768
        assert parsed["provider"] == {"require_parameters": True}
        assert "temperature" not in parsed


def test_unrelated_models_do_not_get_gpt_oss_reasoning_override():
    other = "other/example"
    parsed = validate_agent_body({
        "model": other,
        "messages": [{"role": "user", "content": "hy"}],
        "max_tokens": 768,
    }, [other])
    assert "reasoning" not in parsed
    assert parsed["max_tokens"] == 768

def test_tool_count_is_bounded_and_typed():
    from agent_platform.gateway_protocol import MAX_AGENT_TOOLS, TOOL_COUNT_CODE
    tools = [{"type":"function","function":{"name":f"tool_{i}","parameters":{"type":"object","properties":{}}}}
             for i in range(MAX_AGENT_TOOLS + 1)]
    body = {"model":MODEL,"messages":[{"role":"user","content":"test"}]}
    assert len(validate_agent_body({**body,"tools":tools[:-1]},[MODEL])["tools"]) == MAX_AGENT_TOOLS
    for invalid in (tools, [], "not a tool list"):
        with pytest.raises(AgentProtocolError) as caught:
            validate_agent_body({**body,"tools":invalid},[MODEL])
        assert caught.value.status == 400
        assert caught.value.code == TOOL_COUNT_CODE


def test_only_typed_gateway_shape_rejections_are_classified():
    import httpx
    from openai import BadRequestError
    from agent_platform.gateway_protocol import TOOL_COUNT_CODE
    from agent_platform.personal_bridge import inference_failure_code
    response = httpx.Response(400, request=httpx.Request("POST","https://gateway.example.org"))
    typed = BadRequestError("rejected",response=response,body={"error":{"type":"dragonzpyder_inference_error","code":TOOL_COUNT_CODE}})
    generic = BadRequestError("Invalid tool count",response=response,body={"error":{"message":"Invalid tool count"}})
    assert inference_failure_code(typed) == "INFERENCE_REQUEST_REJECTED"
    assert inference_failure_code(generic) is None

def test_shared_inference_recovery_mapping_preserves_surface_policy(monkeypatch):
    from agent_platform import execution_contract as contract, personal_bridge
    assert personal_bridge.inference_failure_code is contract.inference_failure_code
    assert personal_bridge.execution_receipt_report is contract.execution_receipt_report
    monkeypatch.setattr(contract, "inference_failure_code", lambda _: "INFERENCE_REQUEST_REJECTED")
    assert contract.inference_recovery_reason(RuntimeError()) == "inference_request_rejected"
    assert contract.inference_recovery_reason(RuntimeError(), include_request_rejection=False) is None
    monkeypatch.setattr(contract, "inference_failure_code", lambda _: "INFERENCE_PROVIDER_UNAVAILABLE")
    assert contract.inference_recovery_reason(RuntimeError()) == "inference_provider_unavailable"
    assert contract.inference_recovery_reason(RuntimeError(), include_request_rejection=False) == "inference_provider_unavailable"

def test_shared_execution_runs_once_and_cancels_on_revocation():
    import asyncio
    from agent_platform.execution_contract import execute_once
    calls = []
    async def operation():
        calls.append("start")
        try:
            await asyncio.sleep(60)
        finally:
            calls.append("stop")
    async def revoke():
        raise PermissionError("authority revoked")
    with pytest.raises(PermissionError):
        asyncio.run(execute_once(operation(), timeout_seconds=1,
                                  check_authority=revoke, poll_seconds=.001))
    assert calls == ["start", "stop"]
    async def success():
        return 42
    assert asyncio.run(execute_once(success(), timeout_seconds=1)) == 42
    assert asyncio.run(execute_once(success(), timeout_seconds=1,
                                    check_authority=revoke, poll_seconds=.1)) == 42


def test_shared_execution_deadline_cancels_without_replaying():
    import asyncio
    from agent_platform.execution_contract import execute_once
    calls = []
    async def operation():
        calls.append("start")
        try:
            await asyncio.sleep(60)
        finally:
            calls.append("stop")
    async def allowed():
        return None
    with pytest.raises(TimeoutError):
        asyncio.run(execute_once(operation(), timeout_seconds=.01,
                                  check_authority=allowed, poll_seconds=.002))
    assert calls == ["start", "stop"]


def test_composed_instruction_budget_preserves_other_message_and_aggregate_bounds():
    from agent_platform.gateway_protocol import (
        MAX_INSTRUCTION_TEXT, MAX_MESSAGE_TEXT, MAX_CONVERSATION_TEXT,
    )
    system = "x" * (MAX_MESSAGE_TEXT + 1000)
    base = {"model": MODEL, "tools": [FUNCTION], "messages": [
        {"role": "system", "content": [{"type": "text", "text": system}]},
        {"role": "user", "content": "Discover all connected tools"},
    ]}
    assert validate_agent_body(base, [MODEL])["messages"][0]["content"] == system
    for role in ("system", "developer"):
        with pytest.raises(AgentProtocolError, match="Text field exceeded") as error:
            validate_agent_body({**base, "messages": [
                {"role": role, "content": "x" * (MAX_INSTRUCTION_TEXT + 1)}
            ]}, [MODEL])
        assert error.value.status == 413
    with pytest.raises(AgentProtocolError, match="Text field exceeded"):
        validate_agent_body({**base, "messages": [
            {"role": "user", "content": "x" * (MAX_MESSAGE_TEXT + 1)}
        ]}, [MODEL])
    with pytest.raises(AgentProtocolError, match="conversation exceeds input budget"):
        validate_agent_body({**base, "messages": [
            {"role": "system", "content": "x" * MAX_INSTRUCTION_TEXT},
            *[{"role": "user", "content": "x" * MAX_MESSAGE_TEXT}
              for _ in range(MAX_CONVERSATION_TEXT // MAX_MESSAGE_TEXT)],
        ]}, [MODEL])


def test_large_agent_completion_and_history_stay_bounded():
    import json
    from agent_platform.gateway_protocol import MAX_AGENT_OUTPUT_TOKENS, MAX_AGENT_TOOL_ARGUMENTS
    request = {"model": MODEL, "messages": [{"role": "user", "content": "Create a file"}]}
    for limit in (8192, MAX_AGENT_OUTPUT_TOKENS):
        assert validate_agent_body({**request, "max_tokens": limit}, [MODEL])["max_tokens"] == limit
    with pytest.raises(AgentProtocolError, match="output token limit"):
        validate_agent_body({**request, "max_tokens": MAX_AGENT_OUTPUT_TOKENS+1}, [MODEL])
    args = json.dumps({"content": "<div>" + "x"*40000 + "</div>"})
    call = {"id":"call_long", "type":"function", "function":{"name":"write_file","arguments":args}}
    response = {"choices":[{"message":{"role":"assistant","content":None,"tool_calls":[call]},"finish_reason":"tool_calls"}]}
    valid = validate_agent_response(response, MODEL, {"write_file"}, output_token_limit=8192)
    assert valid["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] == args
    history = request["messages"] + [valid["choices"][0]["message"], {"role":"tool","content":"saved","tool_call_id":"call_long"}]
    assert validate_agent_body({**request,"messages":history,"max_tokens":8192},[MODEL])["messages"][-1]["content"]=="saved"
    call["function"]["arguments"] = json.dumps({"content":"x"*MAX_AGENT_TOOL_ARGUMENTS})
    with pytest.raises(AgentProtocolError):
        validate_agent_response(response,MODEL,{"write_file"},output_token_limit=8192)


def test_malformed_tool_calls_at_budget_are_typed_and_never_dispatched():
    from agent_platform.gateway_protocol import OUTPUT_LIMIT_CODE, INVALID_TOOL_ARGUMENTS_CODE
    response = {"choices":[{"message":{"role":"assistant","content":None,"tool_calls":[
        {"id":"call_cut","type":"function","function":{"name":"write_file","arguments":'{"content":"unfinished'}}
    ]},"finish_reason":"tool_calls"}],"usage":{"completion_tokens":4096}}
    for limit, expected in ((4096,OUTPUT_LIMIT_CODE),(8192,INVALID_TOOL_ARGUMENTS_CODE),(None,INVALID_TOOL_ARGUMENTS_CODE)):
        with pytest.raises(AgentProtocolError) as caught:
            validate_agent_response(response,MODEL,{"write_file"},output_token_limit=limit)
        assert caught.value.status==502 and caught.value.code==expected
    response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]='{"content":"complete"}'
    assert validate_agent_response(response,MODEL,{"write_file"},output_token_limit=4096)["choices"]


def test_empty_search_result_does_not_block_next_model_call():
    messages=[{"role":"user","content":"What can you do from MCP?"},
        {"role":"assistant","content":None,"tool_calls":[{"id":"call_search","type":"function",
            "function":{"name":"search_tools","arguments":"{}"}}]},
        {"role":"tool","content":[],"tool_call_id":"call_search"}]
    body=validate_agent_body({"model":MODEL,"messages":messages},[MODEL])
    assert body["messages"][-1]["content"]=="[]"
    assert body["messages"][-1]["tool_call_id"]=="call_search"
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[{"role":"user","content":[]}]},[MODEL])
    with pytest.raises(AgentProtocolError):
        validate_agent_body({"model":MODEL,"messages":[messages[-1]]},[MODEL])


def test_incident_oversized_batch_is_typed_and_never_partially_accepted():
    from agent_platform.gateway_protocol import TOOL_BATCH_CODE, MAX_TOOL_CALLS_PER_RESPONSE
    calls = [{"id": f"call_{i}", "type": "function",
              "function": {"name": "read_file", "arguments": "{}"}} for i in range(15)]
    response = {"choices": [{"message": {"role": "assistant", "content": None,
                                          "tool_calls": calls}, "finish_reason": "tool_calls"}]}
    with pytest.raises(AgentProtocolError) as exc:
        validate_agent_response(response, MODEL, {"read_file"})
    assert exc.value.status == 502 and exc.value.code == TOOL_BATCH_CODE
    assert len(response["choices"][0]["message"]["tool_calls"]) == 15
    response["choices"][0]["message"]["tool_calls"] = calls[:MAX_TOOL_CALLS_PER_RESPONSE]
    accepted = validate_agent_response(response, MODEL, {"read_file"})
    assert [c["id"] for c in accepted["choices"][0]["message"]["tool_calls"]] == [c["id"] for c in calls[:MAX_TOOL_CALLS_PER_RESPONSE]]


def test_native_images_require_explicit_gateway_scope_and_inline_signature():
    import base64
    from io import BytesIO
    from PIL import Image
    buf=BytesIO()
    Image.new("RGB",(2,2),"red").save(buf, format="PNG")
    raw=buf.getvalue()
    url = "data:image/png;base64," + base64.b64encode(raw).decode()
    blocks = [{"type":"text","text":"Describe this image"},
              {"type":"image_url","image_url":{"url":url}}]
    req = {"model":MODEL, "messages":[{"role":"user","content":blocks}]}
    assert validate_agent_body(req,[MODEL],allow_native_images=True)["messages"][0]["content"] == blocks
    with pytest.raises(AgentProtocolError):
        validate_agent_body(req,[MODEL])
    for bad in ["https://example.invalid/photo.png",url.replace("image/png","image/jpeg"),
                "data:image/png;base64,"+"A"*800004]:
        with pytest.raises(AgentProtocolError):
            validate_agent_body({**req,"messages":[{"role":"user","content":[blocks[0],
                {"type":"image_url","image_url":{"url":bad}}]}]},[MODEL],allow_native_images=True)
    with pytest.raises(AgentProtocolError):
        validate_agent_body({**req,"messages":[*req["messages"],{"role":"user","content":"later"}]},[MODEL],allow_native_images=True)
    with pytest.raises(AgentProtocolError):
        validate_agent_body({**req,"messages":[{"role":"assistant","content":blocks}]},[MODEL],allow_native_images=True)
