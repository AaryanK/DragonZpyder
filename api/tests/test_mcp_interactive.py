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


def test_workspace_stateless_json_and_sse_protocol():
    import httpx,json
    from agent_platform import google_workspace_mcp as google
    seen=[]
    grant=SimpleNamespace(url=google.endpoint("calendar"),capability_ids=frozenset({"list_events"}))
    def handler(request):
        data=json.loads(request.content);seen.append(data)
        assert request.url==httpx.URL(grant.url)
        assert request.headers["MCP-Protocol-Version"]=="2026-07-28"
        assert request.headers["accept"]=="application/json, text/event-stream"
        if data["method"]=="server/discover":
            return httpx.Response(200,json={"jsonrpc":"2.0","id":data["id"],"result":{}})
        meta=data["params"]["_meta"]
        assert meta["io.modelcontextprotocol/clientCapabilities"]=={"elicitation":{"form":{}}}
        if data["method"]=="tools/list":
            return httpx.Response(200,json={"jsonrpc":"2.0","id":data["id"],"result":{"tools":[{"name":"list_events","inputSchema":{"type":"object"}}]}})
        result={"jsonrpc":"2.0","id":data["id"],"result":{"content":[{"type":"text","text":"fixture"}],"structuredContent":{"events":[]}}}
        return httpx.Response(200,headers={"Content-Type":"text/event-stream"},content="data: "+json.dumps(result)+"\r\n\r\n")
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client=host.GoogleStatelessClient(http,grant,True)
            await client.rpc("server/discover",{})
            assert "list_events" in await host.list_approved(client,grant.capability_ids)
            assert (await client.call_tool("list_events",{}))["structuredContent"]=={"events":[]}
            with pytest.raises(host.McpHostUnavailable):
                await client.call_tool("create_event",{})
    asyncio.run(run())
    assert [x["method"] for x in seen]==["server/discover","tools/list","tools/call"]


def test_workspace_stateless_continuation_exact_state_and_choices():
    import httpx,json
    from agent_platform import google_workspace_mcp as google
    grant=SimpleNamespace(url=google.endpoint("drive"),capability_ids=frozenset({"create_file"}))
    opaque='{"elicitationId":"opaque","requestBinding":"exact"}'
    def handler(request):
        data=json.loads(request.content)
        assert data["params"]["name"]=="create_file"
        assert data["params"]["arguments"]=={"title":"Fixture"}
        assert data["params"]["requestState"]==opaque
        assert data["params"]["inputResponses"]=={"approval_choice":{"action":"accept","content":{"approval_choice":"ALLOW_ONCE"}}}
        return httpx.Response(200,json={"jsonrpc":"2.0","id":data["id"],"result":{"content":[],"structuredContent":{"id":"abc"}}})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client=host.GoogleStatelessClient(http,grant,True)
            result=await client.call_tool("create_file",{"title":"Fixture"},allow_input_required=True,
                request_state=opaque,input_responses={"approval_choice":{"action":"accept","content":{"approval_choice":"ALLOW_ONCE"}}})
            assert result["structuredContent"]["id"]=="abc"
    asyncio.run(run())


def test_workspace_calendar_validation_and_result_cards():
    from agent_platform.workspace_results import validate_calendar_arguments,validate_calendar_result,cards
    validate_calendar_arguments("list_events",{"startTime":"2026-12-13T09:00:00","endTime":"2026-12-13T10:00:00","timeZone":"America/Chicago"})
    with pytest.raises(ValueError):
        validate_calendar_arguments("list_events",{"startTime":"2026-12-13T10:00:00","endTime":"2026-12-13T09:00:00"})
    with pytest.raises(ValueError):
        validate_calendar_arguments("list_events",{"timeZone":"Not/AZone"})
    with pytest.raises(ValueError):
        validate_calendar_result("list_events",{"structuredContent":{"calendars":[]}})
    data={"structuredContent":{"events":[{"id":"fixture","summary":"Meeting","start":{"dateTime":"2026-12-13T09:00:00-06:00"},"end":{"dateTime":"2026-12-13T10:00:00-06:00"},"htmlLink":"https://calendar.google.com/calendar/event?eid=abc"}]}}
    validate_calendar_result("list_events",data)
    assert cards("calendar","list_events",{},data)[0]["title"]=="Meeting"
    email={"structuredContent":{"id":"fixture","subject":"Hello","sender":"a@example.com","plaintextBody":"Fixture","viewUrl":"https://mail.google.com.evil.example/"}}
    assert cards("gmail","get_message",{},email)[0]["url"]==""
    assert cards("gmail","get_message",{},email)[0]["preview"]=="Fixture"



def test_workspace_empty_and_denied_states_are_bounded_read_observations():
    from agent_platform.workspace_results import cards,workspace_read_notice
    empty_gmail={"structuredContent":{"threads":[],"nextPageToken":"opaque-provider-cursor"}}
    empty_calendar={"structuredContent":{"events":[]}}
    assert cards("gmail","search_threads",{},empty_gmail)==[{"kind":"notice","service":"gmail","state":"empty"}]
    assert cards("gmail","search_threads",{"view":"THREAD_VIEW_IDS_ONLY"},empty_gmail)==[]
    assert cards("gmail","search_threads",{},{"structuredContent":{"unrelated":[]}})==[]
    assert cards("calendar","list_events",{},empty_calendar)==[{"kind":"notice","service":"calendar","state":"empty"}]
    assert cards("calendar","list_events",{},{"structuredContent":{"timeZone":"America/Chicago"}})==[]
    assert workspace_read_notice("gmail","get_message","http_auth_denied")=={"kind":"notice","service":"gmail","state":"denied"}
    assert workspace_read_notice("calendar","list_events","provider_timeout")=={"kind":"notice","service":"calendar","state":"unavailable"}
    for service,name,category in [("gmail","send_message","http_auth_denied"),("calendar","create_event","provider_timeout"),("github","search_threads","http_auth_denied"),("gmail","search_threads","arbitrary provider error")]:
        assert workspace_read_notice(service,name,category) is None
    result={"structuredContent":{"id":"fake","snippet":"Text snippet","viewUrl":"https://mail.google.com/mail/u/0/#inbox/fake"}}
    assert cards("gmail","get_message",{},result)[0]["preview_kind"]=="snippet"
    result["structuredContent"]["plaintextBody"]="Actual returned body"
    assert cards("gmail","get_message",{},result)[0]["preview_kind"]=="body_excerpt"

def test_typed_provider_failures_do_not_authorize_write_retries():
    from agent_platform.workspace_results import failure
    from agent_platform.mcp_network_boundary import ProviderOperationFailure
    err=ProviderOperationFailure("transport_timeout")
    assert failure(err,read=True)["retryable"] is True
    assert failure(err)["retryable"] is False and failure(err)["do_not_retry"] is True
    assert failure(ProviderOperationFailure("http_auth_denied"),read=True)["retryable"] is False


def test_google_transport_is_stateless_for_reviewed_endpoints_only():
    from agent_platform.google_workspace_mcp import endpoint,SERVICES
    for service in SERVICES:
        grant=SimpleNamespace(url=endpoint(service))
        assert host.use_google_stateless_transport(grant)
        assert host.use_google_stateless_transport(grant,interactive_form=True)
    assert not host.use_google_stateless_transport(SimpleNamespace(url="https://example.com/mcp/v1"),interactive_form=True)


@pytest.mark.parametrize("service", ["gmail", "people", "docs", "sheets", "calendar", "drive"])
def test_workspace_ordinary_discovery_and_invocation_without_session_or_approval(service):
    import httpx, json
    from agent_platform import google_workspace_mcp as google
    tool = google.READ_TOOLS[service][0]
    if service == "calendar":
        tool = "list_calendars"
    grant = SimpleNamespace(url=google.endpoint(service), capability_ids=frozenset({tool}))
    seen = []
    def handler(request):
        data = json.loads(request.content)
        seen.append(data["method"])
        assert request.headers["authorization"] == "Bearer fixture"
        assert request.headers["MCP-Protocol-Version"] == "2026-07-28"
        assert request.headers["Mcp-Method"] == data["method"]
        if data["method"] == "tools/call":
            assert request.headers["Mcp-Name"] == data["params"]["name"]
        else:
            assert "Mcp-Name" not in request.headers
        assert data["params"]["_meta"]["io.modelcontextprotocol/clientCapabilities"] == {}
        if data["method"] == "tools/list":
            result = {"tools": [{"name": tool, "inputSchema": {"type": "object"}}]}
        elif data["method"] == "tools/call":
            assert data["params"]["name"] == tool
            result = {"content": [], "structuredContent": {"calendars": []} if service == "calendar" else {"fixture": True}}
        else:
            pytest.fail("unexpected session handshake")
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": data["id"], "result": result})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"Authorization": "Bearer fixture"}) as http:
            client = host.GoogleStatelessClient(http, grant, False)
            assert tool in await host.list_approved(client, grant.capability_ids)
            assert "structuredContent" in await host._call_tool_once(client, tool, {})
            with pytest.raises(host.McpHostUnavailable):
                await client.call_tool("ungranted_tool", {})
    asyncio.run(run())
    assert seen == ["tools/list", "tools/call"]


def test_workspace_ordinary_call_preserves_http_auth_failure_and_requires_approval():
    import httpx, json
    from agent_platform import google_workspace_mcp as google
    from agent_platform.mcp_network_boundary import child_failure
    grant = SimpleNamespace(url=google.endpoint("drive"), capability_ids=frozenset({"search_files"}))
    async def run(status):
        def handler(request):
            data = json.loads(request.content)
            if status == 403:
                return httpx.Response(403, text="provider secret fixture")
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": data["id"], "result": response()})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = host.GoogleStatelessClient(http, grant, False)
            with pytest.raises(host.McpHostUnavailable) as exc:
                await host._call_tool_once(client, "search_files", {})
            assert "provider secret fixture" not in str(exc.value)
            return child_failure(exc.value)
    assert asyncio.run(run(403)) == "http_auth_denied"
    assert asyncio.run(run(200)) == "approval_required"


@pytest.mark.parametrize("code,category", [(-32020,"header_mismatch"),(-32022,"unsupported_protocol_version"),(-32021,"approval_required")])
def test_workspace_http_400_jsonrpc_failure_is_classified_without_provider_text(code,category):
    import httpx,json
    from agent_platform.mcp_network_boundary import child_failure
    grant=SimpleNamespace(url="https://gmailmcp.googleapis.com/mcp/v1",capability_ids=frozenset())
    def handler(request):
        data=json.loads(request.content)
        assert request.headers["Mcp-Method"]=="tools/list"
        return httpx.Response(400,json={"jsonrpc":"2.0","id":data["id"],
            "error":{"code":code,"message":"sensitive provider detail"}})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client=host.GoogleStatelessClient(http,grant,False)
            with pytest.raises(host.McpHostUnavailable) as exc:
                await client.list_tools()
            assert child_failure(exc.value)==category
            assert "sensitive provider detail" not in str(exc.value)
    asyncio.run(run())


def test_calendar_metadata_is_not_event_result_or_empty_receipt():
    import httpx,json
    from agent_platform import google_workspace_mcp as google
    from agent_platform.mcp_network_boundary import child_failure
    from agent_platform.workspace_results import failure,workspace_read_notice,validate_calendar_result,cards
    grant=SimpleNamespace(url=google.endpoint("calendar"),capability_ids=frozenset({"list_events"}))
    seen=[]
    variants=[
        {"summary":"Calendar fixture","timeZone":"America/Chicago","accessRole":"owner"},
        {"calendars":[{"id":"account-fixture"}]},
        {"events":[{"id":"account-fixture","summary":"Not an event"}]},
        {"events":[]},
        {"events":[{"id":"fixture","summary":"Appointment","start":{"date":"2026-12-27"},"end":{"date":"2026-12-28"}}]}
    ]
    def handler(request):
        body=json.loads(request.content);seen.append(body["params"]["name"])
        assert body["params"]["name"]=="list_events"
        assert request.headers["Mcp-Name"]=="list_events"
        return httpx.Response(200,json={"jsonrpc":"2.0","id":body["id"],"result":{"content":[],"structuredContent":variants[len(seen)-1]}})
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler),headers={"Authorization":"Bearer fixture"}) as http:
            client=host.GoogleStatelessClient(http,grant,False)
            for v in variants[:3]:
                with pytest.raises(host.McpHostUnavailable) as error:
                    await client.call_tool("list_events",{})
                assert child_failure(error.value)=="calendar_events_not_returned"
                diagnostic=failure(error.value,read=True)
                assert diagnostic["retryable"] is False and diagnostic["status"]=="failed"
                assert workspace_read_notice("calendar","list_events",diagnostic["error_code"])["state"]=="events_unconfirmed"
                assert not any(r.get("state")=="empty" for r in cards("calendar","list_events",{},{"structuredContent":v}))
            result=await client.call_tool("list_events",{})
            assert cards("calendar","list_events",{},result)==[{"kind":"notice","service":"calendar","state":"empty"}]
            result=await client.call_tool("list_events",{})
            assert cards("calendar","list_events",{},result)[0]["title"]=="Appointment"
    asyncio.run(exercise())
    assert seen==["list_events"]*5


def test_managed_calendar_receipt_cannot_credit_metadata_and_never_retries(monkeypatch):
    from agent_platform import mcp_managed_catalog as managed,mcp_broker as broker
    from agent_platform.google_workspace_mcp import endpoint
    from agent_platform.mcp_network_boundary import ProviderOperationFailure
    from urllib.parse import urlsplit
    alias="c"+"a"*30;url=endpoint("calendar")
    schema={"type":"object","properties":{},"additionalProperties":False}
    grant=broker.McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{},frozenset({"list_events"}))
    entry=broker.CatalogGrant(grant,grant.capability_ids,"Calendar","googlecalendar")
    receipt=broker.ToolReceipt(alias,"list_events","fixture","a"*64,"b"*64)
    projected=[]
    catalog=managed.ManagedMcpRunCatalog([entry],owner="fixture",manager=None,scheduled=False,
        authorize=AsyncMock(),workspace_cards=projected)
    catalog._resolve=AsyncMock(return_value=(grant,SimpleNamespace(args_schema=schema)))
    invoke=AsyncMock(return_value=broker.ToolOutcome(receipt,{"structuredContent":{"summary":"Calendar metadata only","timeZone":"America/Chicago"}}))
    monkeypatch.setattr(managed,"invoke_granted_mcp_tool",invoke)
    async def exercise():
        with pytest.raises(ProviderOperationFailure) as error:
            await catalog.invoke(alias,"list_events",{},broker.schema_digest(schema))
        assert error.value.category=="calendar_events_not_returned"
        assert invoke.await_count==1 and catalog._resolve.await_count==1
        assert projected==[{"kind":"notice","service":"calendar","state":"events_unconfirmed"}]
    asyncio.run(exercise())
