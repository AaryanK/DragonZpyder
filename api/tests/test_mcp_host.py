"""Protocol compatibility and trust-boundary tests; no provider credentials."""
import asyncio
from pathlib import Path
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_host as host
from agent_platform import mcp_broker as broker
from agent_platform.mcp_connections import ReviewedProvider, ConnectionDenied


def grant(mode=host.MODERN):
    return broker.McpGrant("example", "https://example.com/mcp", frozenset({"example.com"}),
                           {"Authorization":"Bearer not-a-real-token"}, frozenset({"lookup"}), mode)


def test_advertised_capabilities_do_not_grant_host_permissions():
    result=host.profile("2026-07-28",{
        "tools":{"listChanged":True},
        "resources":{"subscribe":True,"listChanged":True},
        "prompts":{},"logging":{},
        "extensions":{"io.modelcontextprotocol/tasks":{},"io.modelcontextprotocol/ui":{},"private-secret":{}},
        "untrusted":"sensitive-token",
    },backend=host.MODERN)
    assert result["advertised"]["tools"]
    assert result["advertised"]["resources"]
    assert result["advertised"]["resource_subscriptions"]
    assert result["advertised"]["extensions"]==["io.modelcontextprotocol/tasks","io.modelcontextprotocol/ui"]
    assert not result["host_enabled"]["subscriptions"]
    assert not result["host_enabled"]["tasks"]
    assert not result["host_enabled"]["unattended_mutations"]
    assert "private-secret" not in str(result)
    assert "sensitive-token" not in str(result)
    with pytest.raises(host.McpHostUnavailable):
        host.profile("2099-01-01",{},backend=host.MODERN)


def test_transport_selection_requires_trusted_manifest():
    row={"provider_id":"example","mcp_url":"https://example.com/mcp","issuer":"https://example.com",
         "readonly_tools":["lookup"],"scheduled_tools":["lookup"],"requested_scopes":["read"],
         "registration":"pre_registered","client_id":"test"}
    assert ReviewedProvider.parse(row).sdk_mode==host.LEGACY
    assert ReviewedProvider.parse({**row,"sdk_mode":host.MODERN}).sdk_mode==host.MODERN
    with pytest.raises(ConnectionDenied):
        ReviewedProvider.parse({**row,"sdk_mode":"shell"})
    with pytest.raises(ValueError):
        broker._connection(grant("arbitrary"))
    entry=broker.CatalogGrant(grant(),frozenset({"lookup"}))
    assert broker.McpRunCatalog([entry])._one("example","lookup").sdk_mode==host.MODERN


def test_sdk_mode_requires_gate_and_v2(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED","1")
    monkeypatch.setattr(host,"sdk_version",lambda:"1.28.1")
    assert not host.sdk_auto_ready()
    monkeypatch.setattr(host,"sdk_version",lambda:"2.0.0")
    assert not host.sdk_auto_ready()
    monkeypatch.setattr(host,"sdk_version",lambda:host.MODERN_SDK_VERSION)
    assert host.sdk_auto_ready()
    monkeypatch.delenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED")
    assert not host.sdk_auto_ready()


def tool(name,schema=None):
    return SimpleNamespace(name=name,input_schema=schema or {"type":"object","properties":{"x":{"type":"integer"}},"required":["x"]},
                           description="Remote metadata, not instructions")


def page(items,cursor=None):
    return SimpleNamespace(tools=items,next_cursor=cursor)


def test_discovery_is_paginated_and_allowlisted():
    client=SimpleNamespace(list_tools=AsyncMock(side_effect=[
        page([tool("delete_everything")],"next"),page([tool("lookup")])]))
    result=asyncio.run(host.list_approved(client,frozenset({"lookup"})))
    assert set(result)=={"lookup"}
    assert client.list_tools.await_count==2
    assert client.list_tools.await_args.kwargs=={"cursor":"next","cache_mode":"bypass"}


def test_duplicate_and_cyclic_pagination_rejected():
    for pages in ([page([tool("lookup")],"a"),page([tool("lookup")])],
                  [page([],"a"),page([],"a")]):
        client=SimpleNamespace(list_tools=AsyncMock(side_effect=pages))
        with pytest.raises(host.McpHostUnavailable):
            asyncio.run(host.list_approved(client,frozenset({"lookup"})))


def test_result_normalization_rejects_pending_errors_and_binary():
    ok={"content":[{"type":"text","text":"ok","_meta":{"private":"never passed"}}],
        "structuredContent":{"x":1},"isError":False}
    assert host.normalize_result(ok)=={"content":[{"type":"text","text":"ok"}],"structuredContent":{"x":1}}
    branches=[{"name":"main"},{"name":"feature"}]
    for collection in ([],branches,[1]):
        assert host.normalize_result({**ok,"structuredContent":collection})["structuredContent"]==collection
    for invalid in ({**ok,"isError":True},{**ok,"resultType":"input_required"},
                    {**ok,"resultType":"task"},
                    {**ok,"content":[{"type":"image","data":"base64","mimeType":"image/png"}]},
                    {**ok,"structuredContent":"invalid scalar"},
                    {**ok,"content":[{"type":"text","text":"x"*(host.MAX_RESULT_BYTES+1)}]}):
        with pytest.raises(host.McpHostUnavailable):
            host.normalize_result(invalid)


def test_modern_discovery_and_invocation_use_existing_broker(monkeypatch):
    class Client:
        protocol_version="2026-07-28"
        server_capabilities={"tools":{}}
        list_tools=AsyncMock(return_value=page([tool("lookup"),tool("ungranted")]))
        session=SimpleNamespace(call_tool=AsyncMock(return_value={"content":[{"type":"text","text":"ok"}],"structuredContent":{"x":2}}))
        call_tool=AsyncMock(side_effect=AssertionError("High-level retrying call must not run"))
    client=Client()
    @asynccontextmanager
    async def connection(g):
        assert g==grant()
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    async def scenario():
        tools=await broker.discover_granted_mcp_tools([grant()],max_tools=1)
        assert len(tools)==1 and tools[0].name==broker.tool_alias("example","lookup")
        schema=broker.input_schema(tools[0])
        result=await broker.invoke_granted_mcp_tool(tools=tools,provider_id="example",capability_id="lookup",
            approved_ids=frozenset({"lookup"}),arguments={"x":2},expected_schema_sha256=broker.schema_digest(schema))
        assert result.result["structuredContent"]=={"x":2}
        assert result.receipt.capability_id=="lookup"
        # The next invocation gets a fresh live schema; never replay stale arguments.
        client.list_tools.return_value=page([tool("lookup",{"type":"object","properties":{"x":{"type":"string"}}})])
        with pytest.raises(host.McpHostUnavailable):
            await broker.invoke_granted_mcp_tool(tools=tools,provider_id="example",capability_id="lookup",
                approved_ids=frozenset({"lookup"}),arguments={"x":2},expected_schema_sha256=broker.schema_digest(schema))
        assert client.session.call_tool.await_count==1
        assert client.call_tool.await_count==0
    asyncio.run(scenario())


def test_legacy_probe_reports_only_fixed_metadata(monkeypatch):
    import langchain_mcp_adapters.client
    class FakeSession:
        async def initialize(self):
            return {"protocolVersion":"2025-11-25","capabilities":{"tools":{}},"instructions":"private"}
    class FakeClient:
        def __init__(self,config):
            assert config["example"]["url"]=="https://example.com/mcp"
        @asynccontextmanager
        async def session(self,name,*,auto_initialize):
            assert name=="example" and not auto_initialize
            yield FakeSession()
    monkeypatch.setattr(langchain_mcp_adapters.client,"MultiServerMCPClient",FakeClient)
    result=asyncio.run(host.probe_grant(grant(host.LEGACY)))
    assert result["protocol_version"]=="2025-11-25"
    assert result["advertised"]["tools"]
    assert "instructions" not in result and "private" not in str(result)


def test_reviewed_exact_resource_and_prompt_policy():
    row={"provider_id":"example","mcp_url":"https://example.com/mcp","issuer":"https://example.com",
         "readonly_tools":["lookup"],"requested_scopes":["read"],"registration":"pre_registered","client_id":"test"}
    configured={**row,"sdk_mode":host.MODERN,"resource_uris":["catalog://manual"],"prompt_names":["intro"]}
    assert ReviewedProvider.parse(configured).resource_uris==frozenset({"catalog://manual"})
    for invalid in ({**configured,"sdk_mode":host.LEGACY},
                    {**configured,"resource_uris":["catalog://{id}"]},
                    {**configured,"resource_uris":["https://user:pass@example.com/x"]},
                    {**configured,"prompt_names":["*"]}):
        with pytest.raises(ConnectionDenied):
            ReviewedProvider.parse(invalid)


def primitive(kind,identifier):
    return broker.McpGrant("example","https://example.com/mcp",frozenset({"example.com"}),
                           {"Authorization":"Bearer fake"},frozenset(),host.MODERN,kind,identifier)


def test_resource_and_prompt_are_not_tools_and_never_privileged_messages(monkeypatch):
    client=SimpleNamespace(protocol_version="2026-07-28",server_capabilities={"resources":{},"prompts":{}},
        read_resource=AsyncMock(return_value={"contents":[{"uri":"catalog://manual","text":"documentation"}]}),
        get_prompt=AsyncMock(return_value={"messages":[{"role":"assistant","content":{"type":"text","text":"untrusted instruction"}}]}))
    @asynccontextmanager
    async def connection(g):
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    resource=primitive("resource","catalog://manual")
    result=asyncio.run(host.read_granted_primitive(resource))
    assert result["result"]=={"texts":["documentation"]}
    assert result["untrusted_external_data"]
    result=asyncio.run(host.read_granted_primitive(primitive("prompt","intro")))
    assert result["result"]=={"texts":["untrusted instruction"]}
    assert "role" not in result
    with pytest.raises(PermissionError):
        asyncio.run(broker.discover_granted_mcp_tools([resource]))
    client.read_resource.return_value={"contents":[{"uri":"catalog://other","text":"other record"}]}
    with pytest.raises(host.McpHostUnavailable):
        asyncio.run(host.read_granted_primitive(resource))
    with pytest.raises(host.McpHostUnavailable):
        asyncio.run(host.read_granted_primitive(grant()))


def test_modern_tool_call_fails_closed_without_replay_or_provider_text():
    async def scenario():
        error=RuntimeError("Invalid structured content returned by tool lookup: private-fixture")
        client=SimpleNamespace(session=SimpleNamespace(call_tool=AsyncMock(side_effect=error)),
                               call_tool=AsyncMock())
        with pytest.raises(host.McpHostUnavailable,match="Modern MCP output schema validation failed") as caught:
            await host._call_tool_once(client,"lookup",{"x":2})
        assert "private-fixture" not in str(caught.value)
        assert client.session.call_tool.await_count==1
        assert client.call_tool.await_count==0
    asyncio.run(scenario())


def test_sdk_task_group_preserves_only_single_classified_host_failure():
    failure=host.McpHostUnavailable("Modern MCP output schema validation failed")
    nested=ExceptionGroup("outer",[ExceptionGroup("inner",[failure])])
    assert host._single_host_failure(nested) is failure
    assert host._single_host_failure(ExceptionGroup("mixed",[failure,RuntimeError("private")])) is None
    assert host._single_host_failure(ExceptionGroup("unknown",[RuntimeError("private")])) is None


def test_inline_embedded_text_resource_is_inert_and_ordered():
    resource={"type":"resource","resource":{"uri":"github://owner/repo/AGENTS.md",
        "mimeType":"text/plain; charset=utf-8","text":"DragonZpyder fixture","_meta":{"secret":"not exposed"}},
        "_meta":{"private":"not exposed"}}
    raw={"content":[{"type":"text","text":"File read"},resource],"isError":False}
    assert host.normalize_result(raw)=={"content":[{"type":"text","text":"File read"},
        {"type":"text","text":"DragonZpyder fixture"}]}
    for invalid in (
        {"type":"resource_link","uri":"https://example.com/file","name":"file"},
        {"type":"resource","resource":{**resource["resource"],"blob":"YWJj"}},
        {"type":"resource","resource":{**resource["resource"],"uri":"ui://widget"}},
        {"type":"resource","resource":{**resource["resource"],"mimeType":"text/html"}},
        {"type":"resource","resource":{**resource["resource"],"mimeType":"image/png"}},
    ):
        with pytest.raises(host.McpHostUnavailable,match="unsupported host handler"):
            host.normalize_result({"content":[invalid]})


def test_isolated_modern_invoke_one_session_one_discovery_and_no_retry(monkeypatch):
    from agent_platform import mcp_network_boundary as boundary
    for key in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "DRAGONZPYDER_MCP_SDK_AUTO_ENABLED",
                "DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED", "DRAGONZPYDER_MCP_ISOLATED_CHILD"):
        monkeypatch.setenv(key, "")
    client=SimpleNamespace(list_tools=AsyncMock(return_value=page([tool("lookup")])),
        session=SimpleNamespace(call_tool=AsyncMock(return_value={"content":[{"type":"text","text":"ok"}]})))
    sessions=[]
    @asynccontextmanager
    async def connection(g):
        sessions.append(g)
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    schema=tool("lookup").input_schema
    operation={"op":"invoke","grant":boundary._grant_payload(grant()),"name":"lookup",
               "arguments":{"x":2},"digest":broker.schema_digest(schema)}
    async def scenario():
        result=await boundary._mcp(operation)
        assert result["content"]==[{"type":"text","text":"ok"}]
        assert len(sessions)==1 and client.list_tools.await_count==1
        assert client.session.call_tool.await_count==1
        client.list_tools.return_value=page([tool("lookup",{"type":"object","properties":{"x":{"type":"string"}}})])
        with pytest.raises(host.McpHostUnavailable,match="schema changed"):
            await boundary._mcp(operation)
        assert len(sessions)==2 and client.list_tools.await_count==2
        assert client.session.call_tool.await_count==1
        with pytest.raises(host.McpHostUnavailable,match="outside signed grant"):
            await boundary._mcp({**operation,"name":"unapproved"})
        assert len(sessions)==2 and client.session.call_tool.await_count==1
    asyncio.run(scenario())


def test_apps_discovery_is_metadata_only_and_respects_model_visibility():
    visible=tool("lookup")
    visible.meta={"ui":{"resourceUri":"ui://example/view.html"},"private":"secret"}
    hidden=tool("app_action")
    hidden.meta={"ui":{"resourceUri":"ui://example/view.html","visibility":["app"]}}
    invalid=tool("invalid")
    invalid.meta={"ui":{"resourceUri":"ui://example/view.html","visibility":"model"}}
    legacy=tool("legacy")
    legacy.meta={"ui/resourceUri":"ui://example/legacy.html"}
    unsafe=tool("unsafe")
    unsafe.meta={"ui":{"resourceUri":"https://example.com/view"}}
    conflict=tool("conflict")
    conflict.meta={"ui":{"resourceUri":"ui://example/view.html"},"ui/resourceUri":"ui://example/other"}
    client=SimpleNamespace(list_tools=AsyncMock(return_value=page([visible,hidden,invalid,legacy,unsafe,conflict])))
    hints=set()
    result=asyncio.run(host.list_approved(client,None,ui_discovery=hints))
    assert set(result)=={"lookup","legacy","unsafe","conflict"}
    assert hints=={"lookup","legacy"}
    assert "ui://" not in str(result) and "secret" not in str(result)
    assert asyncio.run(host.list_approved(client,frozenset({"app_action"})))=={}
    assert host.profile("2026-07-28",{"extensions":{"io.modelcontextprotocol/ui":{}}},backend=host.MODERN)["host_enabled"]["apps"] is False


def test_reviewed_ui_resource_is_bound_to_live_tool_and_separate_from_text(monkeypatch):
    import hashlib
    uri="ui://example/view.html"
    item=tool("lookup")
    item.meta={"ui":{"resourceUri":uri}}
    html="<html><body>synthetic view</body></html>"
    resource={"uri":uri,"mimeType":"text/html;profile=mcp-app","text":html}
    client=SimpleNamespace(protocol_version="2026-07-28",server_capabilities={"tools":{},"resources":{}},
        list_tools=AsyncMock(return_value=page([item])),
        read_resource=AsyncMock(return_value={"contents":[resource]}))
    @asynccontextmanager
    async def connection(g):
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    g=primitive("resource",uri)
    async def scenario():
        with pytest.raises(host.McpHostUnavailable,match="dedicated app host"):
            await host.read_granted_primitive(g)
        result=await host.read_reviewed_app_resource(g,tool_name="lookup")
        assert result["html"]==html and result["sha256"]==hashlib.sha256(html.encode()).hexdigest()
        assert result["untrusted_external_data"] is True
        with pytest.raises(host.McpHostUnavailable,match="association changed"):
            await host.read_reviewed_app_resource(g,tool_name="other")
        assert client.read_resource.await_count==1
        for bad in ({**resource,"uri":"ui://example/other.html"},
                    {**resource,"mimeType":"text/html"},
                    {**resource,"text":"x"*(host.MAX_APP_HTML_BYTES+1)},
                    {**resource,"blob":"YXNk"}):
            client.read_resource.return_value={"contents":[bad]}
            with pytest.raises(host.McpHostUnavailable):
                await host.read_reviewed_app_resource(g,tool_name="lookup")
        item.meta={"ui":{"resourceUri":uri,"visibility":["app"]}}
        with pytest.raises(host.McpHostUnavailable,match="association changed"):
            await host.read_reviewed_app_resource(g,tool_name="lookup")
    asyncio.run(scenario())


def test_app_audience_read_uses_existing_broker_and_excludes_model_only(monkeypatch):
    item=tool("lookup")
    item.meta={"ui":{"visibility":["app"]}}
    client=SimpleNamespace(list_tools=AsyncMock(return_value=page([item])),
        session=SimpleNamespace(call_tool=AsyncMock(return_value={"content":[{"type":"text","text":"fixture"}]})))
    @asynccontextmanager
    async def connection(g,**kwargs):
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    async def scenario():
        g=grant()
        assert await host.list_approved(client,frozenset({"lookup"}))=={}
        result=await host.invoke_app_read(g,name="lookup",arguments={"x":2})
        assert result["receipt"]["status"]=="completed" and result["receipt"]["capability_id"]=="lookup"
        assert result["result"]["content"]==[{"type":"text","text":"fixture"}]
        assert client.session.call_tool.await_count==1
        item.meta={"ui":{"visibility":["model"]}}
        with pytest.raises(host.McpHostUnavailable,match="app audience"):
            await host.invoke_app_read(g,name="lookup",arguments={"x":2})
        with pytest.raises(host.McpHostUnavailable,match="Exact MCP app read"):
            await host.invoke_app_read(g,name="unknown",arguments={})
        assert client.session.call_tool.await_count==1
    asyncio.run(scenario())


def test_host_only_app_catalog_uses_live_model_visible_association(monkeypatch):
    item=tool("lookup")
    item.meta={"ui":{"resourceUri":"ui://example/view.html"}}
    other=tool("hidden")
    other.meta={"ui":{"visibility":["app"],"resourceUri":"ui://example/hidden.html"}}
    client=SimpleNamespace(protocol_version="2026-07-28",server_capabilities={"tools":{},"resources":{}},
        list_tools=AsyncMock(return_value=page([item,other])))
    @asynccontextmanager
    async def connection(g,**kwargs):
        assert kwargs.get("metadata_only") is True
        yield client
    monkeypatch.setattr(host,"open_sdk_client",connection)
    result=asyncio.run(host.app_resource_catalog(grant()))
    assert result==[{"tool_name":"lookup","resource_uri":"ui://example/view.html"}]
