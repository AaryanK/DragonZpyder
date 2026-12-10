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
    catalog = McpRunCatalog([CatalogGrant(grant, allowed, "GitHub read qualification")])
    schema = await catalog.describe("github", name)
    result = await catalog.invoke("github", name, {
        "owner": "AaryanK", "repo": "DragonZpyder", "path": "AGENTS.md",
    }, schema["schema_sha256"])
    assert result["receipt"]["status"] == "completed"
    assert "DragonZpyder" in json.dumps(result["result"])
    print("PASS authenticated repository read via "+grant.sdk_mode+" catalog and restricted relay", flush=True)
    print("PASS receipt completed; no repository content or credential printed", flush=True)


if __name__ == "__main__":
    token = sys.stdin.readline().strip()
    if not token:
        raise SystemExit("Missing ephemeral CI credential")
    try:
        asyncio.run(asyncio.wait_for(main(token), timeout=90))
    except Exception as exc:
        # Do not print exception messages, headers, raw bodies or tokens.
        print("BLOCKED:", type(exc).__name__, flush=True)
        raise SystemExit(1) from None
