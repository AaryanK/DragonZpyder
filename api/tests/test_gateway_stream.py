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
