"""Real GitHub MCP read from the restricted CI namespace.

The only credential is a short-lived, read-only GitHub Actions token, supplied
via stdin. This does not test user OAuth or activate any application gate.
"""
import asyncio
import json
import os
import sys
import socket
import socketserver
import threading
from agent_platform.mcp_network_boundary import _pipe

import httpx

from agent_platform.mcp_broker import CatalogGrant, McpGrant, McpRunCatalog
from agent_platform.mcp_connections import ReviewedProvider, discover_oauth
from agent_platform.mcp_host import McpHostUnavailable, probe_grant, sdk_version, MODERN_SDK_VERSION

PROXY = "http://10.231.72.1:18443"


class LocalProxy(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection(('10.231.72.1',18443),timeout=8) as upstream:
            self.request.settimeout(8)
            upstream.settimeout(8)
            _pipe(self.request,upstream)


async def main(token):
    modern = len(sys.argv)>1 and sys.argv[1]=='modern'
    if modern:
        # Same fixed loopback HTTP proxy interface used by the isolated child;
        # CI's outer namespace firewall permits only the test relay.
        server=socketserver.ThreadingTCPServer(('127.0.0.1',18443),LocalProxy)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        os.environ.update(DRAGONZPYDER_MCP_SDK_AUTO_ENABLED='1',
                          DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED='1',
                          DRAGONZPYDER_MCP_ISOLATED_CHILD='1')
    provider = ReviewedProvider.parse({
        "provider_id": "github",
        "mcp_url": "https://api.githubcopilot.com/mcp",
        "issuer": "https://github.com/login/oauth",
        "readonly_tools": ["get_file_contents", "issue_read"],
        "scheduled_tools": [],
        "requested_scopes": [],
        "registration": "pre_registered",
        "client_id": "discovery-only-placeholder",
        "token_endpoint_auth_method": "client_secret_post",
        "client_secret_env": "DZ_GITHUB_APP_CLIENT_SECRET",
        "sdk_mode": "legacy_adapter",
        "description": "Read explicitly authorized GitHub repository content and issues",
    })
    async with httpx.AsyncClient(proxy=PROXY, timeout=15,
                                 follow_redirects=False, trust_env=False) as http:
        response=await http.get("https://api.github.com/repos/AaryanK/DragonZpyder",
                                headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json"})
        assert response.status_code==200, "Authenticated REST fixture unavailable: HTTP "+str(response.status_code)
        assert response.json()["full_name"]=="AaryanK/DragonZpyder"
        print("PASS authenticated TLS fixture through restricted relay",flush=True)
        metadata = await discover_oauth(provider, http)
    assert metadata["issuer"] == provider.issuer
    print("PASS actual GitHub OAuth metadata through restricted relay", flush=True)

    # The actual legacy adapter uses the standard HTTP client proxy environment.
    # Kernel rules independently deny fallback direct connections.
    os.environ["HTTPS_PROXY"] = PROXY
    os.environ["HTTP_PROXY"] = PROXY
    os.environ["NO_PROXY"] = ""
    name = "get_file_contents"
    allowed = frozenset({name})
    grant = McpGrant("github", provider.mcp_url,
                     frozenset({"api.githubcopilot.com"}),
                     {"Authorization": "Bearer " + token}, allowed,
                     "sdk_auto" if modern else "legacy_adapter")
    # Separate SDK negotiation, schema discovery, and invocation. Only fixed
    # checkpoints and the host's bounded protocol/capability projection may be
    # logged; never provider exception text or response bodies.
    if modern:
        assert sdk_version() == MODERN_SDK_VERSION, "Unexpected modern SDK version"
        print("BEGIN modern SDK negotiation", flush=True)
        negotiated = await probe_grant(grant)
        assert negotiated["advertised"]["tools"], "MCP tools not advertised"
        print("PASS modern SDK negotiation and tools capability", flush=True)
    catalog = McpRunCatalog([CatalogGrant(grant, allowed, "GitHub read qualification")])
    print("BEGIN "+grant.sdk_mode+" exact schema discovery", flush=True)
    schema = await catalog.describe("github", name)
    print("PASS "+grant.sdk_mode+" exact schema discovery", flush=True)
    print("BEGIN "+grant.sdk_mode+" exact read invocation", flush=True)
    result = await catalog.invoke("github", name, {
        "owner": "AaryanK", "repo": "DragonZpyder", "path": "AGENTS.md",
    }, schema["schema_sha256"])
    assert result["receipt"]["status"] == "completed"
    assert "DragonZpyder" in json.dumps(result["result"])
    print("PASS authenticated repository read via "+grant.sdk_mode+" catalog and restricted relay", flush=True)
    print("PASS receipt completed; no repository content or credential printed", flush=True)


async def workspace_public():
    """Qualify actual unauthenticated tools/list, never user OAuth or tool execution."""
    from urllib.parse import urlsplit
    from agent_platform.google_workspace_mcp import endpoint, READ_TOOLS
    from agent_platform.mcp_host import advertised_tool_catalog, modern_discover
    from agent_platform.mcp_network_boundary import child_failure
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 18443), LocalProxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(DRAGONZPYDER_MCP_SDK_AUTO_ENABLED="1",
                      DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED="1",
                      DRAGONZPYDER_MCP_ISOLATED_CHILD="1")
    services = ("gmail", "people", "docs", "sheets", "calendar", "drive")
    semaphore = asyncio.Semaphore(3)
    async def check(service):
        async with semaphore:
            try:
                url = endpoint(service)
                expected = READ_TOOLS[service][0]
                grant = McpGrant("google"+service, url, frozenset({urlsplit(url).hostname}),
                                 {}, frozenset({expected}), "sdk_auto")
                catalog = await advertised_tool_catalog(grant)
                assert expected in {x["name"] for x in catalog}
                tools = await modern_discover(grant)
                assert len(tools) == 1 and tools[0].name == expected
                print("PASS Google Workspace public discovery:", service, flush=True)
                return True
            except Exception as exc:
                print("BLOCKED Google Workspace public discovery:", service, child_failure(exc), flush=True)
                return False
    try:
        outcomes = await asyncio.gather(*(check(service) for service in services))
        if not all(outcomes):
            raise SystemExit(1)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    if len(sys.argv)>1 and sys.argv[1]=="workspace-public":
        asyncio.run(asyncio.wait_for(workspace_public(), timeout=150))
        raise SystemExit(0)
    token = sys.stdin.readline().strip()
    if not token:
        raise SystemExit("Missing ephemeral CI credential")
    try:
        asyncio.run(asyncio.wait_for(main(token), timeout=90))
    except Exception as exc:
        # Do not print exception messages, headers, raw bodies or tokens.
        # All values below are authored constants, not provider text. Exact
        # allowlisting prevents unknown or future error messages leaking data.
        reasons = {
            "Modern MCP SDK or egress qualification unavailable": "sdk_or_egress_gate",
            "Modern MCP SDK unavailable": "sdk_import",
            "Unqualified MCP protocol revision": "protocol_revision",
            "Cross-origin MCP request blocked": "origin_policy",
            "Modern MCP connection or operation unsuccessful": "sdk_transport_or_operation",
            "MCP server did not advertise tools": "tools_not_advertised",
            "MCP discovery item limit exceeded": "discovery_item_limit",
            "MCP discovery page limit exceeded": "discovery_page_limit",
            "MCP tool schema exceeds bound": "schema_bound",
            "MCP provider reported tool failure": "provider_tool_failure",
            "MCP content requires unsupported host handler": "unsupported_content",
            "MCP response requires unsupported continuation": "unsupported_continuation",
            "MCP schema changed before invocation": "schema_changed",
            "Modern MCP wire result validation failed": "wire_result_validation",
            "Modern MCP output schema validation failed": "output_schema_validation",
            "Modern MCP structured content missing": "structured_content_missing",
            "Modern MCP protocol rejected tool call": "protocol_rejected_call",
            "Modern MCP tool call timed out": "tool_call_timeout",
            "Modern MCP tool call unsuccessful": "tool_call_unclassified",
        }
        reason = reasons.get(str(exc), "unclassified_host_failure") if isinstance(exc, McpHostUnavailable) else "unclassified"
        print("BLOCKED:", type(exc).__name__, reason, flush=True)
        raise SystemExit(1) from None
