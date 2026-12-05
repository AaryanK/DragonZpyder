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
            resource=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),
                {},frozenset(),host.MODERN,"resource","catalog://manual")
            assert (await host.read_granted_primitive(resource))["result"]=={"texts":["Reviewed manual"]}
            prompt=broker.McpGrant("example","https://localhost/mcp",frozenset({"localhost"}),
                {},frozenset(),host.MODERN,"prompt","intro")
            assert (await host.read_granted_primitive(prompt))["result"]=={"texts":["Provider prompt text"]}
    asyncio.run(exercise())
