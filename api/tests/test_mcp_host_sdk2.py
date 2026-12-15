"""Exercise the official pinned SDK over an in-process HTTP server.

Only isolated CI with the reviewed SDK release executes this suite. No outbound
network, real credentials, cloud services, model inference or provider consent.
"""
import asyncio
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform import mcp_host as host
from agent_platform import mcp_broker as broker


@pytest.mark.skipif(host.sdk_version()!=host.MODERN_SDK_VERSION,reason="requires qualified SDK 2.x test environment")
def test_modern_sdk_real_http_negotiation_and_broker(monkeypatch):
    import httpx2
    from mcp.server import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings

    server=MCPServer("dragonzpyder-conformance")
    effects=[]
    @server.tool(structured_output=True)
    def lookup(x:int)->dict[str,int]:
        """Return an integer without performing an external mutation."""
        effects.append(x)
        return {"value":x}
    @server.tool()
    def ungranted()->str:
        raise AssertionError("Unapproved capability invoked")
    @server.resource("catalog://manual")
    def manual()->str:
        return "Reviewed manual"
    @server.prompt()
    def intro()->str:
        return "Provider prompt text"
    app=server.streamable_http_app(stateless_http=True,json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=["localhost"],allowed_origins=["https://localhost"]))
    real_client=httpx2.AsyncClient

    def local_client(*args,**kwargs):
        # Use the real SDK Streamable HTTP client against the real SDK server
        # ASGI app. The localhost HTTPS authority here is simulated, never dialed.
        kwargs["transport"]=httpx2.ASGITransport(app=app)
        return real_client(*args,**kwargs)
    monkeypatch.setattr(httpx2,"AsyncClient",local_client)
    monkeypatch.setenv("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED","1")

    grant=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),
                          {},frozenset({"lookup"}),host.MODERN)

    async def exercise():
        async with app.router.lifespan_context(app):
            negotiated=await host.probe_grant(grant)
            assert negotiated["protocol_version"]=="2026-07-28"
            assert negotiated["advertised"]["tools"]
            assert not negotiated["host_enabled"]["sampling"]
            tools=await broker.discover_granted_mcp_tools([grant],max_tools=1)
            assert [tool.name for tool in tools]==["example_lookup"]
            schema=broker.input_schema(tools[0])
            outcome=await broker.invoke_granted_mcp_tool(tools=tools,provider_id="example",capability_id="lookup",
                approved_ids=grant.capability_ids,arguments={"x":42},expected_schema_sha256=broker.schema_digest(schema))
            assert outcome.result["structuredContent"]=={"value":42}
            assert outcome.receipt.capability_id=="lookup"
            assert effects==[42]
            # The real SDK context must preserve pre-dispatch rejection, not
            # turn the local digest mismatch into a generic connection error.
            catalog=broker.McpRunCatalog([broker.CatalogGrant(grant,grant.capability_ids)])
            described=await catalog.describe("example","lookup")
            assert described["schema_sha256"]==broker.schema_digest(schema)
            with pytest.raises(host.McpHostUnavailable,match="schema changed before invocation"):
                await catalog.invoke("example","lookup",{"x":43},"0"*64)
            assert effects==[42]
            accepted=await catalog.invoke("example","lookup",{"x":44},described["schema_sha256"])
            assert accepted["result"]["structuredContent"]=={"value":44}
            assert effects==[42,44]
            resource=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),
                {},frozenset(),host.MODERN,"resource","catalog://manual")
            assert (await host.read_granted_primitive(resource))["result"]=={"texts":["Reviewed manual"]}
            prompt=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),
                {},frozenset(),host.MODERN,"prompt","intro")
            assert (await host.read_granted_primitive(prompt))["result"]=={"texts":["Provider prompt text"]}
    asyncio.run(exercise())


@pytest.mark.skipif(host.sdk_version()!=host.MODERN_SDK_VERSION,reason="requires qualified SDK 2.x test environment")
def test_sdk_form_continuation_uses_separate_client_sessions(monkeypatch):
    import httpx2
    import hashlib,json
    from typing import Annotated,Literal
    from pydantic import BaseModel
    from mcp.server import MCPServer
    from mcp.server.mcpserver import Elicit,Resolve
    from mcp.server.transport_security import TransportSecuritySettings
    from agent_platform import mcp_interactive as forms
    server=MCPServer("dragonzpyder-form-conformance")
    effects=[]
    class Region(BaseModel):
        region:Literal["us","eu"]
    def ask():
        return Elicit("Choose region",Region)
    @server.tool(structured_output=True)
    def deploy(name:str,choice:Annotated[Region,Resolve(ask)])->dict[str,str]:
        effects.append((name,choice.region))
        return {"region":choice.region}
    app=server.streamable_http_app(stateless_http=True,json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=["localhost"],allowed_origins=["https://localhost"]))
    real_client=httpx2.AsyncClient
    def local_client(*args,**kwargs):
        kwargs["transport"]=httpx2.ASGITransport(app=app)
        return real_client(*args,**kwargs)
    monkeypatch.setattr(httpx2,"AsyncClient",local_client)
    for key in ("DRAGONZPYDER_MCP_SDK_AUTO_ENABLED","DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED","DRAGONZPYDER_MCP_INTERACTIVE_ACTIONS_ENABLED"):
        monkeypatch.setenv(key,"1")
    grant=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),{},frozenset({"deploy"}),host.MODERN)
    async def exercise():
        async with app.router.lifespan_context(app):
            tools=await broker.discover_granted_mcp_tools([grant],max_tools=1)
            tool=tools[0]
            payload={"connection_id":"example","policy":{"tool":"deploy","interactive_form":True},
                     "arguments":{"name":"test"},"schema_sha256":broker.schema_digest(broker.input_schema(tool)),
                     "description_sha256":hashlib.sha256(json.dumps(tool.description,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()}
            first=await forms.invoke_round(grant,tool,payload)
            assert first["continuation"]["question"]["round"]==1
            assert first["continuation"]["request_key"].endswith(".<locals>.ask")
            assert "request_key" not in first["continuation"]["question"]
            assert "request_state" not in first["continuation"]["question"]
            assert effects==[]
            second=await forms.invoke_round(grant,tool,{**payload,"continuation":first["continuation"]},{"region":"eu"})
            assert second["continuation"] is None
            assert effects==[("test","eu")]
    asyncio.run(exercise())



def test_modern_catalog_uses_one_live_session_after_description_and_rejects_real_drift(monkeypatch):
    from contextlib import asynccontextmanager
    from agent_platform import mcp_broker as broker,mcp_host as host
    schema={"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}
    state={"schema":schema,"sessions":0,"reads":0}
    calls=[]
    class Client:
        protocol_version="2025-11-25"
        server_capabilities={"tools":{}}
    @asynccontextmanager
    async def open_client(grant,**kwargs):
        assert grant.capability_ids==frozenset({"lookup"})
        state["sessions"]+=1
        yield Client()
    async def list_tools(client,allowed,**kwargs):
        assert allowed==frozenset({"lookup"})
        state["reads"]+=1
        return {"lookup":(state["schema"],"Read")}
    async def call_once(client,name,args):
        calls.append((name,args))
        return {"content":[{"type":"text","text":"verified read"}]}
    monkeypatch.setattr(host,"open_sdk_client",open_client)
    monkeypatch.setattr(host,"list_approved",list_tools)
    monkeypatch.setattr(host,"_call_tool_once",call_once)
    grant=broker.McpGrant("example","https://example.com/mcp",frozenset({"example.com"}),
        {},frozenset({"lookup"}),host.MODERN)
    catalog=broker.McpRunCatalog([broker.CatalogGrant(grant,grant.capability_ids)])
    async def run():
        described=await catalog.describe("example","lookup")
        result=await catalog.invoke("example","lookup",{"query":"hello"},described["schema_sha256"])
        assert result["receipt"]["schema_sha256"]==described["schema_sha256"]
        assert state["sessions"]==state["reads"]==2
        assert calls==[("lookup",{"query":"hello"})]
        state["schema"]={**schema,"properties":{"query":{"type":"integer"}}}
        with pytest.raises(host.McpHostUnavailable,match="schema changed before invocation"):
            await catalog.invoke("example","lookup",{"query":"hello"},described["schema_sha256"])
        assert state["sessions"]==state["reads"]==3
        assert len(calls)==1
        with pytest.raises(PermissionError):
            await catalog.invoke("example","unapproved",{},described["schema_sha256"])
        assert state["sessions"]==3
    asyncio.run(run())
