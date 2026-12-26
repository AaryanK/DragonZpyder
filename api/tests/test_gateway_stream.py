import json
import pytest
from agent_platform.gateway_stream import CompletionAssembler
from agent_platform.gateway_protocol import AgentProtocolError, validate_agent_response


def chunk(assembler, delta, finish=None):
    assembler.feed(json.dumps({"id":"gen-1","model":"test","choices":[
        {"index":0,"delta":delta,"finish_reason":finish}]}))


def test_text_and_usage_assembled_without_reasoning():
    a=CompletionAssembler()
    chunk(a,{"role":"assistant","reasoning":"private"})
    chunk(a,{"content":"Hello"})
    chunk(a,{"content":" there"},"stop")
    a.feed(json.dumps({"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":3}}))
    a.feed("[DONE]")
    result=validate_agent_response(a.response(),"test")
    assert result["choices"][0]["message"]["content"]=="Hello there"
    assert result["usage"]["completion_tokens"]==3
    assert "private" not in json.dumps(result)


def test_fragmented_tool_call_is_validated_only_after_completion():
    a=CompletionAssembler()
    chunk(a,{"tool_calls":[{"index":0,"id":"call_1","type":"function",
        "function":{"name":"read_file","arguments":'{"path":'}}]})
    chunk(a,{"tool_calls":[{"index":0,"function":{"arguments":'"x"}'}}]},"tool_calls")
    with pytest.raises(AgentProtocolError):
        a.response()
    a.feed("[DONE]")
    result=validate_agent_response(a.response(),"test",allowed_tool_names={"read_file"})
    assert json.loads(result["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])=={"path":"x"}
    with pytest.raises(AgentProtocolError):
        validate_agent_response(a.response(),"test",allowed_tool_names=set())


def test_truncated_stream_never_returns_success():
    a=CompletionAssembler()
    chunk(a,{"content":"Partial"})
    a.feed("[DONE]")
    with pytest.raises(AgentProtocolError):
        a.response()


def test_provider_error_is_not_an_answer():
    a=CompletionAssembler()
    with pytest.raises(AgentProtocolError):
        a.feed(json.dumps({"error":{"message":"upstream failure"}}))


def test_compatible_zero_index_terminal_noop_and_usage_only():
    a=CompletionAssembler()
    chunk(a,{"content":"Confirmed answer"},"stop")
    chunk(a,{})
    chunk(a,{"content":None,"tool_calls":[],"reasoning":None})
    a.feed(json.dumps({"choices":[{"index":0,"delta":None,"finish_reason":None}],"usage":{"prompt_tokens":13,"completion_tokens":2}}))
    a.feed(json.dumps({"choices":[],"usage":{"prompt_tokens":13,"completion_tokens":2,"total_tokens":15}}))
    a.feed("[DONE]")
    result=validate_agent_response(a.response(),"test")
    assert result["choices"][0]["message"]["content"]=="Confirmed answer"
    assert result["usage"]["total_tokens"]==15


@pytest.mark.parametrize("choice,code",[
    ({"index":1,"delta":{},"finish_reason":None},"agent_stream_choice_index"),
    ({"index":False,"delta":{},"finish_reason":None},"agent_stream_choice_index"),
    ({"index":0,"delta":{},"finish_reason":"length"},"agent_stream_finish_conflict"),
    ({"index":0,"delta":{},"finish_reason":{"private":"PRIVATE REASON"}},"agent_stream_finish_conflict"),
    ({"index":0,"delta":{"content":"PRIVATE REPEATED FINISH PAYLOAD"},"finish_reason":"stop"},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"reasoning":"PRIVATE REASONING"},"finish_reason":"stop"},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":"PRIVATE ARGS"}}]},"finish_reason":"stop"},"agent_stream_post_finish_data"),
    ({"index":1,"delta":{},"finish_reason":"stop"},"agent_stream_choice_index"),
    ({"index":0,"delta":{"content":"PRIVATE TEXT"},"finish_reason":None},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"reasoning":"PRIVATE THOUGHT"},"finish_reason":None},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":"PRIVATE ARGS"}}]},"finish_reason":None},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"unreviewed":"PRIVATE FIELD"},"finish_reason":None},"agent_stream_post_finish_data"),
    ({"index":0,"delta":[],"finish_reason":None},"agent_stream_delta_invalid"),
])
def test_malformed_tail_is_typed_never_salvaged_or_replayed(choice,code):
    a=CompletionAssembler()
    chunk(a,{"content":"Text before finish"},"stop")
    a.feed(json.dumps({"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":3,"other":"PRIVATE USAGE"}}))
    with pytest.raises(AgentProtocolError) as rejected:
        a.feed(json.dumps({"choices":[choice]}))
    error=rejected.value
    assert error.code==code and error.finish_seen and error.frames==3
    assert error.accounting["usage"]=={"prompt_tokens":12,"completion_tokens":3}
    assert "PRIVATE" not in str(error)+str(error.accounting)
    with pytest.raises(AgentProtocolError):
        a.feed("[DONE]")
    with pytest.raises(AgentProtocolError):
        a.response()


def test_duplicate_choices_and_tool_fragments_rejected_before_completion():
    a=CompletionAssembler()
    with pytest.raises(AgentProtocolError) as rejected:
        a.feed(json.dumps({"choices":[{"index":0,"delta":{}},{"index":0,"delta":{}}]}))
    assert rejected.value.code=="agent_stream_choice_shape"
    b=CompletionAssembler()
    with pytest.raises(AgentProtocolError) as rejected:
        chunk(b,{"tool_calls":[{"index":0,"function":{"name":"read_file"}},{"index":0,"function":{"arguments":"{}"}}]})
    assert rejected.value.code=="agent_stream_tool_fragment"


def test_trailing_noop_frames_are_bounded():
    a=CompletionAssembler()
    chunk(a,{"content":"Answer"},"stop")
    for _ in range(8):chunk(a,{})
    with pytest.raises(AgentProtocolError) as rejected:chunk(a,{})
    assert rejected.value.code=="agent_stream_bounds"


def test_stream_gateway_receipt_is_not_a_transport_retry():
    import httpx
    from openai import APIStatusError
    from agent_platform.execution_contract import inference_failure_code,inference_recovery_reason
    from agent_platform.run_telemetry import safe_exception_code
    from agent_platform.gateway_protocol import stream_failure_code
    response=httpx.Response(502,request=httpx.Request("POST","https://fixture.invalid"))
    error=APIStatusError("Private provider body",response=response,body={"error":{"type":"dragonzpyder_inference_error",
        "code":"agent_stream_post_finish_data"}})
    assert stream_failure_code(error)=="agent_stream_post_finish_data"
    assert inference_failure_code(error)=="INFERENCE_STREAM_REJECTED"
    assert inference_recovery_reason(error) is None
    assert safe_exception_code(error)=="agent_stream_post_finish_data"


def test_accepted_stream_transport_interruption_is_not_retryable():
    import asyncio,httpx
    from agent_platform.gateway_stream import read_completion_stream
    from agent_platform.gateway_protocol import stream_failure_code
    class Interrupted:
        async def aiter_lines(self):
            yield 'data: {"id":"gen-fixture","choices":[{"index":0,"delta":{"content":"Partial private text"},"finish_reason":null}]}'
            yield 'data: {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":2}}'
            raise httpx.ReadError("private upstream details")
    with pytest.raises(AgentProtocolError) as failure:
        asyncio.run(read_completion_stream(Interrupted()))
    error=failure.value
    assert stream_failure_code(error)=="agent_stream_transport_interrupted"
    assert error.accounting["usage"]=={"prompt_tokens":4,"completion_tokens":2}
    assert "private" not in str(error)+str(error.accounting)


@pytest.mark.parametrize("finish",["stop","tool_calls"])
def test_identical_terminal_marker_is_inert_and_requires_done(finish):
    a=CompletionAssembler()
    if finish=="tool_calls":
        chunk(a,{"tool_calls":[{"index":0,"id":"call_1","type":"function","function":{"name":"read_file","arguments":"{}"}}]},finish)
    else:
        chunk(a,{"content":"Confirmed answer"},finish)
    chunk(a,{},finish)
    chunk(a,{"content":None,"tool_calls":[],"reasoning_content":""},finish)
    a.feed(json.dumps({"choices":[{"index":0,"delta":None,"finish_reason":finish}]}))
    with pytest.raises(AgentProtocolError) as rejected:
        a.response()
    assert rejected.value.code=="agent_stream_incomplete"
    assert a.duplicate_finishes==3
    a.feed(json.dumps({"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":3}}))
    a.feed("[DONE]")
    result=validate_agent_response(a.response(),"test",allowed_tool_names={"read_file"})
    if finish=="tool_calls":
        assert len(result["choices"][0]["message"]["tool_calls"])==1
    else:
        assert result["choices"][0]["message"]["content"]=="Confirmed answer"


def test_identical_terminal_markers_share_existing_trailing_bound():
    a=CompletionAssembler()
    chunk(a,{"content":"Answer"},"stop")
    for _ in range(8):chunk(a,{},"stop")
    with pytest.raises(AgentProtocolError) as rejected:chunk(a,{},"stop")
    assert rejected.value.code=="agent_stream_bounds"
    with pytest.raises(AgentProtocolError):
        a.response()


def test_duplicate_terminal_without_done_cannot_report_normalized_completion():
    import asyncio
    from agent_platform.gateway_stream import read_completion_stream
    class MissingDone:
        async def aiter_lines(self):
            for delta in ({"content":"Answer"},{}):
                yield "data: "+json.dumps({"choices":[{"index":0,"delta":delta,"finish_reason":"stop"}]})
    diagnostics={}
    with pytest.raises(AgentProtocolError) as rejected:
        asyncio.run(read_completion_stream(MissingDone(),diagnostics=diagnostics))
    assert rejected.value.code=="agent_stream_incomplete"
    assert diagnostics=={}


def test_documented_openrouter_terminal_usage_chunk_repeats_assistant_and_native_reason():
    a=CompletionAssembler()
    chunk(a,{"content":"Confirmed answer"})
    a.feed(json.dumps({"choices":[{"index":0,"delta":{"content":"","role":"assistant"},
        "finish_reason":"stop","native_finish_reason":"native_stop"}]}))
    final={"choices":[{"index":0,"delta":{"content":"","role":"assistant"},
        "finish_reason":"stop","native_finish_reason":"native_stop"}],
        "usage":{"prompt_tokens":21,"completion_tokens":4,"total_tokens":25}}
    a.feed(json.dumps(final))
    with pytest.raises(AgentProtocolError) as missing:
        a.response()
    assert missing.value.code=="agent_stream_incomplete"
    a.feed("[DONE]")
    result=validate_agent_response(a.response(),"test")
    assert result["choices"][0]["message"]["content"]=="Confirmed answer"
    assert result["usage"]["total_tokens"]==25
    assert a.duplicate_finishes==1 and a.documented_usage_tails==1
    assert "native_stop" not in json.dumps(result)


@pytest.mark.parametrize("choice,usage,code",[
    ({"index":0,"delta":{"role":"assistant"},"finish_reason":"stop","native_finish_reason":"stop"},None,"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"role":"assistant"},"finish_reason":"stop","native_finish_reason":"OTHER PRIVATE"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"role":"user"},"finish_reason":"stop","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"role":"assistant","content":"PRIVATE TEXT"},"finish_reason":"stop","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"reasoning":"PRIVATE REASONING"},"finish_reason":"stop","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"tool_calls":[{"id":"PRIVATE"}]},"finish_reason":"stop","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"PRIVATE KEY":"PRIVATE VALUE"},"finish_reason":"stop","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_post_finish_data"),
    ({"index":0,"delta":{"role":"assistant"},"finish_reason":"length","native_finish_reason":"stop"}, {"total_tokens":4},"agent_stream_finish_conflict"),
])
def test_documented_accounting_shape_still_rejects_payload_and_logs_only_shape(choice,usage,code):
    a=CompletionAssembler()
    a.feed(json.dumps({"choices":[{"index":0,"delta":{"content":"Before finish"},"finish_reason":"stop","native_finish_reason":"stop"}]}))
    with pytest.raises(AgentProtocolError) as rejected:
        a.feed(json.dumps({"choices":[choice],"usage":usage}))
    e=rejected.value
    assert e.code==code and e.finish_seen
    assert e.tail_shape["delta"]=="object" and e.tail_shape["usage"] is isinstance(usage,dict)
    assert "PRIVATE" not in str(e.tail_shape)+str(e.accounting)+str(e)
    assert set(e.tail_shape)<= {"usage","delta","finish_reason","native_finish_reason","logprobs",
        "unknown_choice_fields","unknown_delta_fields","role","content","reasoning","reasoning_content","tool_calls","reasoning_details"}
    with pytest.raises(AgentProtocolError):
        a.response()
