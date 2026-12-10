"""Live smoke of the actual production namespace module; no user credentials."""
import asyncio
import os

import httpx

from agent_platform.mcp_network_boundary import ReviewedOAuthTransport, BoundaryDenied
from agent_platform.mcp_connections import ReviewedProvider, discover_oauth
from agent_platform.mcp_broker import McpGrant, McpRunCatalog, CatalogGrant


async def main():
    assert os.getuid() != 0
    os.environ["DRAGONZPYDER_MCP_NAMESPACE_ENABLED"]="1"
    provider=ReviewedProvider.parse({
        "provider_id":"github",
        "mcp_url":"https://api.githubcopilot.com/mcp",
        "issuer":"https://github.com/login/oauth",
        "readonly_tools":["get_file_contents","issue_read"],
        "requested_scopes":[],
        "registration":"pre_registered",
        "client_id":"qualification-only",
        "token_endpoint_auth_method":"client_secret_post",
        "client_secret_env":"DZ_GITHUB_APP_CLIENT_SECRET",
    })
    async with httpx.AsyncClient(transport=ReviewedOAuthTransport(provider),trust_env=False,
                                 follow_redirects=False) as client:
        metadata=await discover_oauth(provider,client)
        assert metadata["issuer"]==provider.issuer
        try:
            await client.get("https://example.com/")
        except BoundaryDenied:
            pass
        else:
            raise AssertionError("Unapproved request accepted")
    print("PASS actual production namespace transport and pinned GitHub OAuth discovery",flush=True)
    print("PASS unreviewed OAuth destination denied",flush=True)
    # Independent second provider through the actual SDK v2 subprocess.
    os.environ["DRAGONZPYDER_MCP_SDK_AUTO_ENABLED"]="1"
    os.environ["DRAGONZPYDER_MCP_EGRESS_FIREWALL_ENFORCED"]="1"
    names=frozenset({"microsoft_docs_search"})
    grant=McpGrant("learn","https://learn.microsoft.com/api/mcp",frozenset({"learn.microsoft.com"}),
                   {},names,"sdk_auto",isolated=True)
    catalog=McpRunCatalog([CatalogGrant(grant,names,"Microsoft Learn documentation")])
    schema=await catalog.describe("learn","microsoft_docs_search")
    result=await catalog.invoke("learn","microsoft_docs_search",{"query":"Azure Blob Storage overview"},schema["schema_sha256"])
    assert result["receipt"]["status"]=="completed"
    assert "azure" in str(result["result"]).lower()
    print("PASS second independent provider via actual isolated SDK v2 discovery and invocation",flush=True)


if __name__=="__main__":
    asyncio.run(asyncio.wait_for(main(),timeout=180))
