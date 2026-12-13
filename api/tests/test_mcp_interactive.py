import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_interactive as forms,mcp_host as host,mcp_connections as connections
from agent_platform import mcp_actions as actions

def response():
    return {"resultType":"input_required","requestState":"opaque-provider-state",
        "inputRequests":{"region":{"method":"elicitation/create","params":{"mode":"form","message":"Choose region",
            "requestedSchema":{"type":"object","properties":{"region":{"type":"string","enum":["us","eu"]},
                "replicas":{"type":"integer","minimum":1,"maximum":5},"confirmed":{"type":"boolean"}},
                "required":["region","replicas","confirmed"]}}}}}

def test_reviewed_interactive_actions_are_disjoint():
    row={"provider_id":"example","mcp_url":"https://example.com/mcp","issuer":"https://example.com",
        "readonly_tools":["lookup"],"requested_scopes":["write"],"client_id":"test","sdk_mode":"sdk_auto",
        "approval_tools":{"update":["write"]},"interactive_action_tools":["update"]}
    provider=connections.ReviewedProvider.parse(row)
    assert actions.policy_identity(provider,"update")["interactive_form"] is True
    for bad in ("update",["lookup"],["update","update"],["unreviewed"]):
        with pytest.raises(connections.ConnectionDenied):
            connections.ReviewedProvider.parse({**row,"interactive_action_tools":bad})

def test_restricted_form_and_exact_answers():
    parsed=forms.parse_input_required(response(),1)
    assert parsed["request_state"]=="opaque-provider-state"
    assert "request_state" not in parsed["question"]
    forms.validate_answers(parsed,{"region":"eu","replicas":2,"confirmed":False})
    for bad in (None,{},{"region":"x","replicas":2,"confirmed":True},
                {"region":"us","replicas":True,"confirmed":True},
                {"region":"us","replicas":2.0,"confirmed":True},
                {"region":"us","replicas":2,"confirmed":"true"},
                {"region":"us","replicas":2,"confirmed":True,"extra":0}):
        with pytest.raises(connections.ConnectionDenied):forms.validate_answers(parsed,bad)

def test_reject_unbounded_or_sensitive_continuations():
    for raw in ({**response(),"requestState":None},{**response(),"inputRequests":{}},
                {**response(),"inputRequests":{"root":{"method":"roots/list"}}},
                {**response(),"inputRequests":{"login":{"method":"elicitation/create","params":{"mode":"url","url":"https://example.com"}}}}):
        with pytest.raises(connections.ConnectionDenied):forms.parse_input_required(raw,1)
    for schema in ({"type":"object","properties":{"password":{"type":"string","enum":["x"]}}},
                   {"type":"object","properties":{"text":{"type":"string"}}},
                   {"type":"object","properties":{"x":{"type":"integer","minimum":1}}},
                   {"type":"object","properties":{"x":{"type":"boolean","default":True}}},
                   {"type":"object","properties":{"x":{"$ref":"https://example.com/schema"}}}):
        raw=response()
        raw["inputRequests"]["region"]["params"]["requestedSchema"]=schema
        with pytest.raises(connections.ConnectionDenied):forms.parse_input_required(raw,1)
    with pytest.raises(connections.ConnectionDenied):forms.parse_input_required(response(),forms.MAX_ROUNDS+1)
    with pytest.raises(connections.ConnectionDenied):forms.parse_input_required(response(),1,"opaque-provider-state")


def test_sdk_qualified_resolver_identifier_stays_private_and_exact():
    key="test_mcp_host_sdk2:test_sdk_form_continuation_uses_separate_client_sessions.<locals>.ask"
    raw=response()
    request=raw["inputRequests"]["region"]
    raw["inputRequests"]={key:request}
    parsed=forms.parse_input_required(raw,1)
    assert parsed["request_key"]==key
    assert "request_key" not in parsed["question"]
    for bad in ("", "a"*129, "<script>", "a\nb", "a/b", "a.<locals>."+("x"*120)):
        raw["inputRequests"]={bad:request}
        with pytest.raises(connections.ConnectionDenied):
            forms.parse_input_required(raw,1)


def test_provider_approval_labels_are_display_only_and_answers_are_exact():
    raw=response()
    field=raw["inputRequests"]["region"]["params"]["requestedSchema"]["properties"]["region"]
    field["enumNames"]=["United States","Europe"]
    parsed=forms.parse_input_required(raw,1)
    forms.validate_answers(parsed,{"region":"eu","replicas":2,"confirmed":True})
    with pytest.raises(connections.ConnectionDenied):
        forms.validate_answers(parsed,{"region":"Europe","replicas":2,"confirmed":True})
    for labels in (["Only one"],["Good","Enter password"],"not a list"):
        field["enumNames"]=labels
        with pytest.raises(connections.ConnectionDenied):
            forms.parse_input_required(raw,1)


def test_httpx2_transport_error_categories_are_sanitized():
    from agent_platform import mcp_network_boundary as boundary
    status_error=type("HTTPStatusError",(Exception,),{"__module__":"httpx2"})
    exc=status_error("private response")
    exc.response=SimpleNamespace(status_code=429)
    classified=host._sdk_transport_failure(ExceptionGroup("private wrapper",[exc]))
    assert boundary.child_failure(classified)=="http_rate_limited"
    assert "private" not in str(classified)
